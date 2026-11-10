"""Reconstruct what a trader could see at the day-ahead bid deadline.

    python -m src.data.ingest_dayahead --start 2024-05-23 --end 2025-12-04

For each operating day D we take the most recent forecast vintage published at or before
the bid deadline on D-1 (10:00 by default) and keep its rows for day D. That is the
information set a participant actually had when they submitted day-ahead bids.

Anything published after the deadline is leakage, however tempting, which is why we
select on ``postDatetime <= deadline`` rather than simply taking the day's last file.
ERCOT posts these roughly hourly, so a 10:00 cutoff usually lands on a 09:xx vintage.

Products:
  np3-565-cd  seven-day load forecast by model and weather zone
  np4-742-cd  wind power production forecast by geographical region
  np4-745-cd  solar power production forecast by geographical region
  np3-233-cd  hourly resource outage capacity

Output: one Parquet per operating day, 24 rows, under data/processed/dayahead/.
Resumable and idempotent: days already written are skipped.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from collections import defaultdict

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.data.ercot_api import ErcotApi

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("dayahead")

OUT_DIR = "data/processed/dayahead"
LOAD, WIND, SOLAR, OUTAGE = "np3-565-cd", "np4-742-cd", "np4-745-cd", "np3-233-cd"
PRODUCTS = (LOAD, WIND, SOLAR, OUTAGE)
ZONES = ["Coast", "East", "FarWest", "North", "NorthCentral", "SouthCentral", "Southern", "West"]


def hour_to_int(series: pd.Series) -> pd.Series:
    """ERCOT writes hour ending as '1:00' in some products and as 1 in others."""
    s = series.astype(str).str.strip().str.split(":").str[0]
    return pd.to_numeric(s, errors="coerce").astype("Int64")


def out_path(day: pd.Timestamp) -> str:
    return os.path.join(OUT_DIR, f"month={day:%Y-%m}", f"day={day:%Y-%m-%d}.parquet")


def pick_vintages(api: ErcotApi, emil: str, first: pd.Timestamp, last: pd.Timestamp,
                  deadline_hour: int) -> dict[pd.Timestamp, dict]:
    """For every operating day in range, the latest vintage at or before the deadline.

    Listing is done a month at a time rather than a day at a time, which turns tens of
    thousands of API calls into a few dozen.
    """
    chosen: dict[pd.Timestamp, dict] = {}
    by_day: dict[pd.Timestamp, list] = defaultdict(list)
    cursor = (first - pd.Timedelta(days=1)).replace(day=1)
    stop = last
    while cursor <= stop:
        nxt = (cursor + pd.offsets.MonthBegin(1))
        recs = api.list_archives(emil, cursor.strftime("%Y-%m-%dT00:00:00"),
                                 nxt.strftime("%Y-%m-%dT00:00:00"))
        for r in recs:
            ts = pd.Timestamp(r["postDatetime"])
            by_day[ts.normalize()].append((ts, r))
        logger.info("%s: listed %s (%d vintages)", emil, cursor.strftime("%Y-%m"), len(recs))
        cursor = nxt

    for day in pd.date_range(first, last, freq="D"):
        prev = day - pd.Timedelta(days=1)
        deadline = prev + pd.Timedelta(hours=deadline_hour)
        eligible = [(ts, r) for ts, r in by_day.get(prev, []) if ts <= deadline]
        if eligible:
            chosen[day] = max(eligible, key=lambda t: t[0])[1]
    return chosen


def reduce_day(day: pd.Timestamp, frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per hour ending for the operating day, from the chosen vintages."""
    out = pd.DataFrame({"hour_ending": range(1, 25)})
    out["operating_day"] = day.normalize()

    lf = frames.get(LOAD)
    if lf is not None and len(lf):
        lf = lf[lf["InUseFlag"].astype(str).str.upper().str.startswith("Y")].copy()
        lf["d"] = pd.to_datetime(lf["DeliveryDate"], errors="coerce")
        lf = lf[lf["d"].dt.normalize() == day.normalize()]
        lf["hour_ending"] = hour_to_int(lf["HourEnding"])
        agg = {"SystemTotal": "load_fcst_total"}
        agg.update({z: f"load_fcst_{z.lower()}" for z in ZONES if z in lf.columns})
        keep = lf.groupby("hour_ending")[list(agg)].mean().rename(columns=agg)
        out = out.merge(keep, on="hour_ending", how="left")

    wf = frames.get(WIND)
    if wf is not None and len(wf):
        wf = wf.copy()
        wf["d"] = pd.to_datetime(wf["DELIVERY_DATE"], errors="coerce")
        wf = wf[wf["d"].dt.normalize() == day.normalize()]
        wf["hour_ending"] = hour_to_int(wf["HOUR_ENDING"])
        cols = {c: f"wind_{c.lower()}" for c in
                ("STWPF_SYSTEM_WIDE", "COP_HSL_SYSTEM_WIDE", "WGRPP_SYSTEM_WIDE") if c in wf.columns}
        if cols:
            out = out.merge(wf.groupby("hour_ending")[list(cols)].mean().rename(columns=cols),
                            on="hour_ending", how="left")

    sf = frames.get(SOLAR)
    if sf is not None and len(sf):
        sf = sf.copy()
        sf["d"] = pd.to_datetime(sf["DELIVERY_DATE"], errors="coerce")
        sf = sf[sf["d"].dt.normalize() == day.normalize()]
        sf["hour_ending"] = hour_to_int(sf["HOUR_ENDING"])
        cols = {c: f"solar_{c.lower()}" for c in
                ("STPPF_SYSTEM_WIDE", "COP_HSL_SYSTEM_WIDE", "PVGRPP_SYSTEM_WIDE") if c in sf.columns}
        if cols:
            out = out.merge(sf.groupby("hour_ending")[list(cols)].mean().rename(columns=cols),
                            on="hour_ending", how="left")

    of = frames.get(OUTAGE)
    if of is not None and len(of):
        of = of.copy()
        of["d"] = pd.to_datetime(of["Date"], errors="coerce")
        of = of[of["d"].dt.normalize() == day.normalize()]
        of["hour_ending"] = hour_to_int(of["HourEnding"])
        res = [c for c in of.columns if c.startswith("TotalResourceMWZone")]
        irr = [c for c in of.columns if c.startswith("TotalIRRMWZone")]
        if res:
            of["outage_total_mw"] = of[res].sum(axis=1)
            of["outage_irr_mw"] = of[irr].sum(axis=1) if irr else pd.NA
            out = out.merge(of.groupby("hour_ending")[["outage_total_mw", "outage_irr_mw"]].mean(),
                            on="hour_ending", how="left")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--sleep", type=float, default=0.6,
                    help="pause between API calls; ERCOT throttles at 429")
    ap.add_argument("--deadline-hour", type=int, default=10,
                    help="bid deadline on D-1, local ERCOT time (default 10:00)")
    args = ap.parse_args()
    first, last = pd.Timestamp(args.start), pd.Timestamp(args.end)

    api = ErcotApi(sleep_seconds=args.sleep)
    logger.info("selecting vintages published at or before %02d:00 on D-1", args.deadline_hour)
    picks = {p: pick_vintages(api, p, first, last, args.deadline_hour) for p in PRODUCTS}
    for p in PRODUCTS:
        logger.info("%s: %d of %d operating days have a usable vintage",
                    p, len(picks[p]), (last - first).days + 1)

    done = skipped = failed = 0
    failures = []
    for day in pd.date_range(first, last, freq="D"):
        target = out_path(day)
        if os.path.exists(target):
            skipped += 1
            continue
        frames, missing = {}, []
        for p in PRODUCTS:
            rec = picks[p].get(day)
            if rec is None:
                missing.append(p)
                continue
            try:
                frames[p] = api.download_csv(p, rec["docId"])
            except Exception as exc:
                missing.append(f"{p}({type(exc).__name__})")
        if not frames:
            failed += 1
            failures.append(f"{day:%Y-%m-%d}: no products available ({missing})")
            continue
        row = reduce_day(day, frames)
        row["missing_products"] = ",".join(missing)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        row.to_parquet(target)
        done += 1
        if done % 20 == 0:
            logger.info("wrote %d days (latest %s)", done, day.date())

    logger.info("DONE wrote=%d skipped=%d failed=%d", done, skipped, failed)
    if failures:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "ingest_failures.txt"), "w") as fh:
            fh.write("\n".join(failures))
        logger.error("%d days failed; see %s/ingest_failures.txt", len(failures), OUT_DIR)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
