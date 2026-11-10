"""Resumable, idempotent ingest of the 60-day SCED disclosure.

Usage:
    python -m src.data.ingest_disclosure --start 2024-04-01 --end 2024-06-30

For each operating day in range: download the daily zip (cached), reduce it to
system-level 15-minute features, and write one slim Parquet per operating day,
partitioned by month. Re-running skips days already written and never re-downloads.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.data.disclosure import reduce_day
from src.data.mis import RTID_SIXTY_DAY_SCED, download_cached, list_documents

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ingest_disclosure")

RAW_DIR = "data/raw/sced_disclosure"
OUT_DIR = "data/processed/disclosure"
DISCLOSURE_LAG_DAYS = 60  # ERCOT publishes operating day D at about D+60. Verified in data.


def out_path(day: pd.Timestamp) -> str:
    return os.path.join(OUT_DIR, f"month={day:%Y-%m}", f"day={day:%Y-%m-%d}.parquet")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="first OPERATING day, YYYY-MM-DD")
    ap.add_argument("--end", required=True, help="last OPERATING day, YYYY-MM-DD")
    ap.add_argument("--keep-zips", action="store_true", default=True)
    args = ap.parse_args()

    start, end = pd.Timestamp(args.start), pd.Timestamp(args.end)
    docs = list_documents(RTID_SIXTY_DAY_SCED)
    logger.info("ERCOT currently holds %d disclosure documents", len(docs))

    rows = []
    for d in docs:
        pub = pd.to_datetime(d.publish_date, errors="coerce", utc=True)
        if pd.isna(pub):
            continue
        est_day = pub.tz_convert("US/Central").tz_localize(None).normalize() - pd.Timedelta(days=DISCLOSURE_LAG_DAYS)
        rows.append((est_day, d))

    wanted = sorted([(day, d) for day, d in rows if start <= day <= end], key=lambda t: t[0])
    logger.info("matched %d documents for operating days %s..%s", len(wanted), start.date(), end.date())
    if not wanted:
        logger.error("no documents matched - refusing to proceed silently")
        return 2

    done = skipped = failed = 0
    failures: list[str] = []
    for est_day, doc in wanted:
        target = out_path(est_day)
        if os.path.exists(target):
            skipped += 1
            continue
        try:
            zpath = download_cached(doc, RAW_DIR, filename=f"pub_{pd.to_datetime(doc.publish_date).strftime('%Y%m%d')}.zip")
            reduced = reduce_day(zpath)
            # Trust the data's own dates, not the +60 estimate: a backfill bundle can
            # contain more than one operating day.
            for day, chunk in reduced.groupby(reduced.index.normalize()):
                p = out_path(pd.Timestamp(day))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                chunk.to_parquet(p)
            done += 1
            if done % 10 == 0:
                logger.info("reduced %d days (latest %s)", done, est_day.date())
        except Exception as exc:
            failed += 1
            failures.append(f"{est_day.date()}: {type(exc).__name__}: {exc}")
            logger.exception("FAILED operating day %s", est_day.date())

    logger.info("DONE reduced=%d skipped=%d failed=%d", done, skipped, failed)
    if failures:
        # A gap is a finding about data availability, reported - never interpolated.
        logger.error("FAILURES (%d):\n%s", len(failures), "\n".join(failures))
        with open("data/processed/disclosure_ingest_failures.txt", "w") as fh:
            fh.write("\n".join(failures))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
