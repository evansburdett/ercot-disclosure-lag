"""Target variable and public real-time features from ERCOT's historical adder archive.

DOMAIN BACKGROUND (for readers new to power markets)
----------------------------------------------------
When ERCOT's operating reserves run short, it adds a *scarcity adder* on top of the
energy price, computed from the Operating Reserve Demand Curve (ORDC). The online
component is **RTORPA** (Real-Time On-Line Reserve Price Adder, $/MWh). RTORPA is this
study's prediction target: it isolates system-wide scarcity from local transmission
congestion, which a nodal price would conflate.

Do not confuse RTORPA with **RTORDPA**, the Reliability Deployment Price Adder, which
compensates out-of-merit reliability dispatch. They are different quantities; ERCOT's
2025 product rename kept only the latter (docs/data_availability.md).

SOURCE
------
Product "Historical Real-Time Price Adders by SCED Interval" (RTID 13231), annual
archives. Files named ``RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_<year>`` carry 33 columns at
~5-minute SCED resolution and include BOTH the adders and the reserve quantities that
drive them. They cover 2015 through 2025-12-04, when ERCOT split the product.

Everything in this file is public in real time with only seconds-to-minutes of
publication latency, so it is legitimately available at prediction time.
"""
from __future__ import annotations

import io
import logging
import zipfile

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

MONTH_SHEETS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# Columns, with plain-language meaning. These are ERCOT's names.
PRICE_COLS = {
    "System Lamda": "system_lambda",   # ERCOT's spelling of "lambda"; marginal energy price
    "RTORPA": "rtorpa",                # on-line reserve price adder  <- TARGET
    "RTOFFPA": "rtoffpa",              # off-line reserve price adder
    "RTORDPA": "rtordpa",              # reliability deployment price adder (different thing)
}
RESERVE_COLS = {
    "PRC": "prc",                      # Physical Responsive Capability: headline reserve metric
    "RTOLCAP": "rtolcap",              # on-line reserve capacity
    "RTOFFCAP": "rtoffcap",            # off-line reserve capacity
    "RTOLHSL": "rtolhsl",              # sum of online high sustained limits (total online capability)
    "RTBP": "rtbp",                    # sum of base points (total dispatched MW)
    "RTOLNSRS": "rtolnsrs",            # online non-spin
    "RTCLRCAP": "rtclrcap",            # controllable load resource capacity
    "RTOLLASL": "rtollasl",            # online low ancillary service limit
    "RTOLHASL": "rtolhasl",            # online high ancillary service limit
    "RTNCLRRRS": "rtnclrrrs",          # non-controllable load resource RRS
    "RTCST30HSL": "rtcst30hsl",        # capacity startable in 30 min
    "RTOFFNSHSL": "rtoffnshsl",        # offline non-spin HSL
}


def read_annual_archive(zip_path: str) -> pd.DataFrame:
    """Parse one annual adder/reserve archive into a tidy frame.

    The workbook has one sheet per month and a preamble above the header row, so the
    header is located by searching for the 'SCED Timestamp' cell rather than assumed.
    """
    with zipfile.ZipFile(zip_path) as zf:
        payload = zf.read(zf.namelist()[0])

    frames = []
    buf = io.BytesIO(payload)
    for sheet in MONTH_SHEETS:
        try:
            raw = pd.read_excel(buf, sheet_name=sheet, header=None)
        except Exception:
            logger.warning("sheet %s unreadable in %s", sheet, zip_path)
            continue

        header_row = None
        for r in range(min(30, len(raw))):
            if any("SCED Timestamp" in str(v) for v in raw.iloc[r].tolist()):
                header_row = r
                break
        if header_row is None:
            logger.info("sheet %s has no data (empty month)", sheet)
            continue

        cols = [str(c).strip() for c in raw.iloc[header_row].tolist()]
        df = raw.iloc[header_row + 1:].copy()
        df.columns = cols
        df = df.loc[:, [c for c in df.columns if c != "nan"]].dropna(how="all")
        if df.empty:
            continue
        frames.append(df)

    if not frames:
        raise ValueError(f"{zip_path}: no month sheet contained data")
    return pd.concat(frames, ignore_index=True)


def build_interval_table(zip_paths: list[str], prc_valid_range: tuple[float, float]) -> pd.DataFrame:
    """Return one row per 5-minute interval, indexed by interval start.

    SCED executes at irregular wall-clock times (00:00:13, 00:05:10, ...), so each run
    is mapped onto the 5-minute interval it belongs to. Where ERCOT published more than
    one run for an interval we keep the last. Missing intervals are left as gaps -
        never interpolated, because a hole in ERCOT's data is a finding, not noise.
    """
    raw = pd.concat([read_annual_archive(p) for p in zip_paths], ignore_index=True)

    ts = pd.to_datetime(raw["SCED Timestamp"], errors="coerce")
    if ts.isna().any():
        raise ValueError(f"{int(ts.isna().sum())} unparseable SCED timestamps")

    keep = {**PRICE_COLS, **RESERVE_COLS}
    missing = [c for c in keep if c not in raw.columns]
    if missing:
        raise KeyError(f"archive missing expected columns: {missing}")

    out = pd.DataFrame({"interval": ts.dt.floor("5min")})
    for src, dest in keep.items():
        out[dest] = pd.to_numeric(raw[src], errors="coerce")

    out = out.sort_values("interval").drop_duplicates("interval", keep="last").set_index("interval")

    # Reindex onto the complete 5-minute grid so gaps are explicit NaN, not silent.
    grid = pd.date_range(out.index.min(), out.index.max(), freq="5min")
    n_missing = len(grid) - len(out)
    if n_missing:
        logger.warning("%d of %d 5-minute intervals absent from ERCOT archive (left as NaN)",
                       n_missing, len(grid))
    out = out.reindex(grid)
    out.index.name = "interval"

    # Known-corrupt values: ERCOT published PRC = -675,037,184 MW for one 2024 interval.
    lo, hi = prc_valid_range
    bad = (~out["prc"].between(lo, hi)) & out["prc"].notna()
    if bad.any():
        logger.warning("dropping %d implausible PRC value(s) at %s",
                       int(bad.sum()), list(out.index[bad][:5]))
        out.loc[bad, "prc"] = np.nan

    return out


def add_target(df: pd.DataFrame, column: str, tau: float, h: int) -> pd.DataFrame:
    """Attach the binary label y(t) = 1 if adder(t + h) > tau.

    ``h`` is in 5-minute intervals, so h=6 means 30 minutes ahead.
    """
    out = df.copy()
    future = out[column.lower() if column.lower() in out.columns else column].shift(-h)
    out["y"] = (future > tau).astype("float")
    out.loc[future.isna(), "y"] = np.nan   # no label where the future is unknown
    out["y_future_value"] = future
    return out
