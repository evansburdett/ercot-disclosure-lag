"""Reduce ERCOT's 60-day SCED disclosure to system-level per-interval features.

DOMAIN BACKGROUND (for readers new to power markets)
----------------------------------------------------
Every few minutes ERCOT runs SCED (Security-Constrained Economic Dispatch): it collects
each generator's *offer curve* (how much power it will sell at what price), then picks
the cheapest feasible combination to meet demand. Offer curves are commercially
sensitive, so ERCOT hides them and republishes them **60 days later** in the "60-day
SCED disclosure". That 60-day lag is the subject of this study.

Each daily zip holds one row *per generating resource per interval* (~1,125 resources x
96 intervals = ~108,000 rows, 188 columns, ~91 MB uncompressed). Over a 20-month window
that is billions of cells - far too much to hold in memory on a laptop.

So we **reduce at ingest**: stream one day, collapse it to ~45 system-level numbers per
interval, write slim Parquet, and keep only the raw zip on disk. Raw row-level data is
never held for more than one day at a time.

MEASURED STRUCTURAL FACTS (see docs/data_availability.md)
---------------------------------------------------------
* Operating day = publish date - 60 days, but we read it from the data, never assume it.
* The disclosure is published at **15-minute cadence** (96 intervals/day), NOT the ~288
  SCED runs an actual day contains. ERCOT samples one SCED execution per settlement
  interval. Consequently T2/T3 features are 15-minute quantities aligned onto a
  5-minute target grid downstream, forward-filled only from snapshots at or before the
  prediction time.
"""
from __future__ import annotations

import logging
import os
import zipfile
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Price thresholds ($/MWh) at which we measure the system supply stack. ERCOT's offer
# cap over the study window is $5,000/MWh; -$250 is the offer floor.
SUPPLY_STACK_THRESHOLDS = (0.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0)

# Fuel/technology types we track separately. Storage (PWRSTR) and solar (PVGR) matter
# because they have become the marginal scarcity resources in ERCOT.
TRACKED_TYPES = ("WIND", "PVGR", "PWRSTR", "CCGT90", "SCGT90", "SCLE90", "CLLIG", "HYDRO")

N_CURVE_POINTS = 35

_BASE_COLS = [
    "SCED Time Stamp",
    "Resource Name",
    "Resource Type",
    "Telemetered Resource Status",
    "HSL",
    "HASL",
    "HDL",
    "LSL",
    "LASL",
    "LDL",
    "Base Point",
    "Telemetered Net Output ",  # trailing space is ERCOT's, not a typo
    "Ancillary Service REGUP",
    "Ancillary Service REGDN",
    "Ancillary Service RRS",
    "Ancillary Service RRSFFR",
    "Ancillary Service NSRS",
    "Ancillary Service ECRS",
]
_CURVE_COLS = [f"SCED1 Curve-{k}{i}" for i in range(1, N_CURVE_POINTS + 1) for k in ("MW", "Price")]


def _supply_stack(mw: np.ndarray, price: np.ndarray, cap: np.ndarray) -> dict[str, np.ndarray]:
    """Megawatts offered at or below each price threshold, per resource.

    ``mw``/``price`` are (n_resources, 35) arrays describing each resource's monotone
    offer curve. For a threshold P the resource is willing to produce the largest MW
    whose offer price is <= P. We cap that at ``cap`` (HASL, the highest level the
    resource may be dispatched to after ancillary-service commitments).
    """
    out = {}
    for thresh in SUPPLY_STACK_THRESHOLDS:
        eligible = np.where(price <= thresh, mw, np.nan)
        with np.errstate(invalid="ignore"):
            mw_at = np.nanmax(np.where(np.isnan(eligible), -np.inf, eligible), axis=1)
        mw_at = np.where(np.isfinite(mw_at), mw_at, 0.0)
        out[f"offer_mw_le_{int(thresh)}"] = np.minimum(np.maximum(mw_at, 0.0), cap)
    return out


def reduce_day(zip_path: str) -> pd.DataFrame:
    """Collapse one daily disclosure zip into one row per 15-minute interval.

    Returns a dataframe indexed by ``interval`` (the floor-to-15-minute SCED timestamp)
    with system-level aggregates. Raises if the expected member file is absent, rather
    than returning partial data - a missing file is a finding, not something to paper over.
    """
    with zipfile.ZipFile(zip_path) as zf:
        members = [n for n in zf.namelist() if "Gen_Resource_Data" in n]
        if not members:
            raise FileNotFoundError(f"no Gen_Resource_Data member in {zip_path}")
        with zf.open(members[0]) as fh:
            df = pd.read_csv(fh, usecols=_BASE_COLS + _CURVE_COLS, low_memory=False)

    ts = pd.to_datetime(df["SCED Time Stamp"], format="%m/%d/%Y %H:%M:%S", errors="coerce")
    if ts.isna().any():
        raise ValueError(f"{zip_path}: {int(ts.isna().sum())} unparseable SCED timestamps")
    df["interval"] = ts.dt.floor("15min")

    num = _BASE_COLS[4:] + _CURVE_COLS
    for col in num:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    status = df["Telemetered Resource Status"].astype(str)
    online = status.str.startswith("ON")
    df["is_online"] = online

    mw = df[[f"SCED1 Curve-MW{i}" for i in range(1, N_CURVE_POINTS + 1)]].to_numpy(dtype=float)
    price = df[[f"SCED1 Curve-Price{i}" for i in range(1, N_CURVE_POINTS + 1)]].to_numpy(dtype=float)
    cap = df["HASL"].to_numpy(dtype=float)
    cap = np.where(np.isfinite(cap), cap, 0.0)
    for name, vals in _supply_stack(mw, price, cap).items():
        df[name] = np.where(online.to_numpy(), vals, 0.0)

    df["headroom_mw"] = np.where(online, (df["HASL"] - df["Base Point"]).clip(lower=0), 0.0)
    df["downroom_mw"] = np.where(online, (df["Base Point"] - df["LASL"]).clip(lower=0), 0.0)

    agg: dict[str, pd.Series] = {}
    g = df.groupby("interval")
    agg["n_resources"] = g.size()
    agg["n_online"] = g["is_online"].sum()
    agg["n_out"] = g.apply(lambda d: int((d["Telemetered Resource Status"] == "OUT").sum()), include_groups=False)

    onl = df[online]
    gon = onl.groupby("interval")
    for src, dest in [
        ("HSL", "sum_hsl_online"), ("LSL", "sum_lsl_online"), ("HASL", "sum_hasl_online"),
        ("LASL", "sum_lasl_online"), ("HDL", "sum_hdl_online"), ("LDL", "sum_ldl_online"),
        ("Base Point", "sum_basepoint"), ("Telemetered Net Output ", "sum_telem_output"),
        ("Ancillary Service REGUP", "as_regup"), ("Ancillary Service REGDN", "as_regdn"),
        ("Ancillary Service RRS", "as_rrs"), ("Ancillary Service RRSFFR", "as_rrsffr"),
        ("Ancillary Service NSRS", "as_nsrs"), ("Ancillary Service ECRS", "as_ecrs"),
    ]:
        agg[dest] = gon[src].sum()

    for col in ["headroom_mw", "downroom_mw"] + [f"offer_mw_le_{int(t)}" for t in SUPPLY_STACK_THRESHOLDS]:
        agg[col] = g[col].sum()

    for rtype in TRACKED_TYPES:
        sub = onl[onl["Resource Type"] == rtype]
        gt = sub.groupby("interval")
        agg[f"hsl_{rtype.lower()}"] = gt["HSL"].sum()
        agg[f"output_{rtype.lower()}"] = gt["Telemetered Net Output "].sum()
        agg[f"headroom_{rtype.lower()}"] = gt["headroom_mw"].sum()

    out = pd.DataFrame(agg)
    # Capacity offered only at scarcity prices: the economically interesting slice.
    out["offer_mw_gt_1000"] = (out["sum_hasl_online"] - out["offer_mw_le_1000"]).clip(lower=0)
    out["offer_mw_gt_100"] = (out["sum_hasl_online"] - out["offer_mw_le_100"]).clip(lower=0)
    out = out.fillna(0.0).sort_index()
    out.index.name = "interval"
    return out


def operating_day_of(zip_path: str) -> pd.Timestamp:
    """Read the operating day from inside the file (never inferred from the filename)."""
    with zipfile.ZipFile(zip_path) as zf:
        members = [n for n in zf.namelist() if "Gen_Resource_Data" in n]
        with zf.open(members[0]) as fh:
            head = pd.read_csv(fh, usecols=["SCED Time Stamp"], nrows=5)
    return pd.to_datetime(head["SCED Time Stamp"].iloc[0], format="%m/%d/%Y %H:%M:%S").normalize()
