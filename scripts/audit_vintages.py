"""Audit which forecast vintage each operating day actually used.

    python scripts/audit_vintages.py

The vintage filter is the whole leakage control for Stage C: every forecast must have
been published at or before 10:00 on D-1, because that is when day-ahead bids close. The
ingest applied that filter but did not record its choices, so this re-lists the archive
and writes the decision for every (product, operating day) to a manifest we can cite.

It makes listing calls only, no downloads, so it is a few dozen requests per product.
"""
from __future__ import annotations

import logging
import sys

import pandas as pd

from src.data.ercot_api import ErcotApi
from src.data.ingest_dayahead import PRODUCTS, pick_vintages
from src.features.dayahead_tiers import DEADLINE_HOUR, deadline_for

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
OUT = "reports/forecast_vintages.csv"


def main() -> int:
    first, last = pd.Timestamp("2024-05-23"), pd.Timestamp("2025-12-04")
    api = ErcotApi()
    rows = []
    for product in PRODUCTS:
        chosen = pick_vintages(api, product, first, last, DEADLINE_HOUR)
        for day, rec in chosen.items():
            posted = pd.Timestamp(rec["postDatetime"])
            rows.append({"product": product, "operating_day": day.date(),
                         "vintage_posted": posted, "deadline": deadline_for(day),
                         "hours_before_deadline":
                             (deadline_for(day) - posted).total_seconds() / 3600.0})
    df = pd.DataFrame(rows)
    df.to_csv(OUT, index=False)

    late = df[df["vintage_posted"] > df["deadline"]]
    print(f"\n{len(df)} (product, day) pairs across {df['operating_day'].nunique()} days")
    print(f"vintages published after the bid deadline: {len(late)}")
    print("\nhours before the deadline, by product:")
    print(df.groupby("product")["hours_before_deadline"].describe()[
        ["min", "25%", "50%", "75%", "max"]].round(2).to_string())
    print(f"\nwrote {OUT}")
    return 1 if len(late) else 0


if __name__ == "__main__":
    sys.exit(main())
