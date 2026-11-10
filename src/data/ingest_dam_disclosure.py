"""Resumable ingest of the 60-day DAM disclosure.

    python -m src.data.ingest_dam_disclosure --start 2024-03-24 --end 2025-12-04

For each operating day: download the daily zip (cached), reduce it to 24 hourly rows of
system-level day-ahead bidding features, and write one slim Parquet. Re-running skips
days already written and never re-downloads.

Needs no credentials. The operating day is read from the file's own Delivery Date rather
than inferred from the publish date.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from src.data.dam_disclosure import reduce_day
from src.data.mis import download_cached, list_documents

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ingest_dam")

RTID_SIXTY_DAY_DAM = 13051
RAW_DIR = "data/raw/dam_disclosure"
OUT_DIR = "data/processed/dam_disclosure"
LAG_DAYS = 60


def out_path(day: pd.Timestamp) -> str:
    return os.path.join(OUT_DIR, f"month={day:%Y-%m}", f"day={day:%Y-%m-%d}.parquet")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="first OPERATING day, YYYY-MM-DD")
    ap.add_argument("--end", required=True, help="last OPERATING day, YYYY-MM-DD")
    args = ap.parse_args()
    start, end = pd.Timestamp(args.start), pd.Timestamp(args.end)

    docs = list_documents(RTID_SIXTY_DAY_DAM)
    logger.info("ERCOT currently holds %d DAM disclosure documents", len(docs))

    wanted = []
    for d in docs:
        pub = pd.to_datetime(d.publish_date, errors="coerce", utc=True)
        if pd.isna(pub):
            continue
        est = pub.tz_convert("US/Central").tz_localize(None).normalize() - pd.Timedelta(days=LAG_DAYS)
        if start <= est <= end:
            wanted.append((est, d))
    wanted.sort(key=lambda t: t[0])
    logger.info("matched %d documents for operating days %s..%s", len(wanted), start.date(), end.date())
    if not wanted:
        logger.error("no documents matched; refusing to proceed silently")
        return 2

    done = skipped = failed = 0
    failures: list[str] = []
    for est_day, doc in wanted:
        if os.path.exists(out_path(est_day)):
            skipped += 1
            continue
        try:
            zpath = download_cached(
                doc, RAW_DIR,
                filename=f"pub_{pd.to_datetime(doc.publish_date).strftime('%Y%m%d')}.zip")
            reduced = reduce_day(zpath)
            for day, chunk in reduced.groupby(reduced["operating_day"]):
                p = out_path(pd.Timestamp(day))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                chunk.to_parquet(p, index=False)
            done += 1
            if done % 25 == 0:
                logger.info("reduced %d days (latest %s)", done, est_day.date())
        except Exception as exc:
            failed += 1
            failures.append(f"{est_day.date()}: {type(exc).__name__}: {exc}")
            logger.exception("FAILED operating day %s", est_day.date())

    logger.info("DONE reduced=%d skipped=%d failed=%d", done, skipped, failed)
    if failures:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, "ingest_failures.txt"), "w") as fh:
            fh.write("\n".join(failures))
        logger.error("%d failures recorded", len(failures))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
