"""Reduce ERCOT's 60-day DAM disclosure to hourly system-level features.

WHY THIS, AND NOT ONLY THE SCED DISCLOSURE
------------------------------------------
The SCED disclosure shows how generators offered into real-time dispatch. The DAM
disclosure shows how they bid into the *day-ahead market*, which is the market a trader
is actually bidding into when they submit at the 10:00 deadline. For a day-ahead
question this is the right record of "how generators bid", and it is published on the
same sixty-day delay.

Each daily file carries one row per resource per hour: a ten-point offer curve, start-up
and minimum-generation costs, operating limits, what was awarded, and every ancillary
service award with its clearing price. About 32,000 rows and 48 columns per day.

As with the SCED reduction we collapse to system level at ingest and never hold raw
row-level data for more than one day.

A note on what is and is not usable as a feature: awards and clearing prices
(``Awarded Quantity``, the various MCPCs) are market *outcomes*. They are fine as
history arriving on the sixty-day delay, but they must never be joined to the operating
day being predicted.
"""
from __future__ import annotations

import logging
import zipfile

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

N_CURVE = 10
PRICE_THRESHOLDS = (0.0, 25.0, 50.0, 100.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0)
TRACKED_TYPES = ("WIND", "PVGR", "PWRSTR", "CCGT90", "CCLE90", "SCLE90", "SCGT90", "GSREH")

BASE_COLS = [
    "Delivery Date", "Hour Ending", "QSE", "Resource Name", "Resource Type",
    "Start Up Cold", "Min Gen Cost", "HSL", "LSL", "Resource Status",
    "Awarded Quantity", "Energy Settlement Point Price",
    "RegUp Awarded", "RegDown Awarded", "RRSPFR Awarded", "RRSFFR Awarded",
    "RRSUFR Awarded", "ECRSSD Awarded", "NonSpin Awarded",
]
CURVE_COLS = [f"QSE submitted Curve-{k}{i}" for i in range(1, N_CURVE + 1) for k in ("MW", "Price")]


def _supply_stack(mw: np.ndarray, price: np.ndarray, cap: np.ndarray) -> dict[str, np.ndarray]:
    """Megawatts each resource offered at or below each price threshold."""
    out = {}
    for thresh in PRICE_THRESHOLDS:
        eligible = np.where(price <= thresh, mw, np.nan)
        with np.errstate(invalid="ignore"):
            mw_at = np.nanmax(np.where(np.isnan(eligible), -np.inf, eligible), axis=1)
        mw_at = np.where(np.isfinite(mw_at), mw_at, 0.0)
        out[f"dam_offer_mw_le_{int(thresh)}"] = np.minimum(np.maximum(mw_at, 0.0), cap)
    return out


def reduce_day(zip_path: str) -> pd.DataFrame:
    """Collapse one daily DAM disclosure zip to one row per operating hour."""
    with zipfile.ZipFile(zip_path) as zf:
        members = [n for n in zf.namelist() if "DAM_Gen_Resource_Data" in n]
        if not members:
            raise FileNotFoundError(f"no DAM_Gen_Resource_Data member in {zip_path}")
        with zf.open(members[0]) as fh:
            df = pd.read_csv(fh, usecols=lambda c: c in set(BASE_COLS + CURVE_COLS),
                             low_memory=False)

    day = pd.to_datetime(df["Delivery Date"], errors="coerce")
    if day.isna().any():
        raise ValueError(f"{zip_path}: unparseable Delivery Date values")
    df["operating_day"] = day.dt.normalize()
    df["hour_ending"] = pd.to_numeric(
        df["Hour Ending"].astype(str).str.split(":").str[0], errors="coerce").astype("Int64")

    for col in [c for c in BASE_COLS + CURVE_COLS if c in df.columns and c not in
                ("Delivery Date", "Hour Ending", "QSE", "Resource Name", "Resource Type",
                 "Resource Status")]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    mw_cols = [f"QSE submitted Curve-MW{i}" for i in range(1, N_CURVE + 1)]
    mw = df[mw_cols].to_numpy(dtype=float)
    price = df[[f"QSE submitted Curve-Price{i}" for i in range(1, N_CURVE + 1)]].to_numpy(dtype=float)
    cap = np.nan_to_num(df["HSL"].to_numpy(dtype=float), nan=0.0)

    # Only about 14% of resource-hours submit a day-ahead energy offer curve at all.
    # Wind, solar and many thermal units do not bid DAM energy. Those rows must not be
    # read as "offered, but above every threshold"; they are simply not offered, so the
    # supply stack and everything derived from it is computed over offering rows only.
    df["has_offer"] = df[mw_cols].notna().any(axis=1)
    offering = df["has_offer"].to_numpy()
    for name, vals in _supply_stack(mw, price, cap).items():
        df[name] = np.where(offering, vals, 0.0)
    df["hsl_offered"] = np.where(offering, cap, 0.0)

    df["rrs_awarded"] = df[["RRSPFR Awarded", "RRSFFR Awarded", "RRSUFR Awarded"]].sum(axis=1)

    g = df.groupby(["operating_day", "hour_ending"])
    out = pd.DataFrame({
        "n_resources": g.size(),
        "n_offering": g["has_offer"].sum(),
        "n_qse": g["QSE"].nunique(),
        "dam_hsl_offered": g["hsl_offered"].sum(),
        "dam_sum_hsl": g["HSL"].sum(),
        "dam_sum_lsl": g["LSL"].sum(),
        "dam_sum_awarded": g["Awarded Quantity"].sum(),
        "dam_mean_min_gen_cost": g["Min Gen Cost"].mean(),
        "dam_sum_startup_cold": g["Start Up Cold"].sum(),
        "dam_as_regup": g["RegUp Awarded"].sum(),
        "dam_as_regdown": g["RegDown Awarded"].sum(),
        "dam_as_rrs": g["rrs_awarded"].sum(),
        "dam_as_ecrs": g["ECRSSD Awarded"].sum(),
        "dam_as_nonspin": g["NonSpin Awarded"].sum(),
    })
    for col in [c for c in df.columns if c.startswith("dam_offer_mw_le_")]:
        out[col] = g[col].sum()

    # Capacity offered only at high prices, measured against the capacity that was
    # actually offered rather than against the whole fleet.
    out["dam_offer_mw_gt_100"] = (out["dam_hsl_offered"] - out["dam_offer_mw_le_100"]).clip(lower=0)
    out["dam_offer_mw_gt_1000"] = (out["dam_hsl_offered"] - out["dam_offer_mw_le_1000"]).clip(lower=0)
    out["dam_frac_fleet_offering"] = (out["dam_hsl_offered"] / out["dam_sum_hsl"]).replace(
        [np.inf, -np.inf], np.nan)
    out["dam_unawarded_mw"] = (out["dam_sum_hsl"] - out["dam_sum_awarded"]).clip(lower=0)

    for rtype in TRACKED_TYPES:
        sub = df[df["Resource Type"] == rtype]
        if sub.empty:
            continue
        gt = sub.groupby(["operating_day", "hour_ending"])
        out[f"dam_hsl_{rtype.lower()}"] = gt["HSL"].sum()
        out[f"dam_awarded_{rtype.lower()}"] = gt["Awarded Quantity"].sum()

    return out.fillna(0.0).reset_index().sort_values(["operating_day", "hour_ending"])
