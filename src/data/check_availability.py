"""Re-measure how much history ERCOT currently holds for each product we rely on.

    python -m src.data.check_availability

Prints one row per product: how many files ERCOT lists right now, the oldest and newest
publish dates, and the span. This is the measurement behind docs/data_availability.md.
Re-run it if anything stops working - ERCOT changes retention and renames products, and
this is the fastest way to see that it happened.
"""
from __future__ import annotations

import sys

import pandas as pd

from src.data.mis import list_documents

PRODUCTS = {
    # The rolling real-time products: "public" but deleted after days.
    13221: "NP6-323 RT ORDC price adders & reserves (rolling)",
    13114: "SCED system lambda (rolling)",
    12300: "LMPs by settlement point, 5-min (rolling)",
    12301: "Settlement point prices, nodes/hubs/zones (rolling)",
    12340: "System-wide actual load (rolling)",
    13028: "Wind production actual + forecast (rolling)",
    13483: "Solar production actual + forecast (rolling)",
    13103: "Hourly resource outage capacity (rolling)",
    # The annual archives this study actually uses.
    13231: "HISTORICAL RT price adders by SCED interval  <- TARGET + reserves",
    13424: "HISTORICAL hourly wind/solar/load            <- T0",
    13091: "HISTORICAL day-ahead AS clearing prices      <- T0",
    13060: "HISTORICAL day-ahead hub/zone prices         <- T0",
    13061: "HISTORICAL RTM hub/zone prices",
    13052: "60-day SCED disclosure                       <- T2/T3",
    13051: "60-day DAM disclosure",
}


def main() -> int:
    rows = []
    for rtid, label in PRODUCTS.items():
        try:
            docs = list_documents(rtid)
            if not docs:
                rows.append({"rtid": rtid, "n": 0, "oldest": "-", "newest": "-",
                             "span_days": 0, "product": label})
                continue
            pub = pd.to_datetime(pd.Series([d.publish_date for d in docs]),
                                 errors="coerce", utc=True)
            rows.append({
                "rtid": rtid, "n": len(docs),
                "oldest": str(pub.min())[:10], "newest": str(pub.max())[:10],
                "span_days": round((pub.max() - pub.min()).total_seconds() / 86400, 1),
                "product": label,
            })
        except Exception as exc:
            rows.append({"rtid": rtid, "n": -1, "oldest": "ERROR", "newest": type(exc).__name__,
                         "span_days": 0, "product": label})

    df = pd.DataFrame(rows).sort_values("span_days")
    print(df.to_string(index=False))
    print("\nA span of a few days means ERCOT keeps only a rolling window of that product.")
    print("Multi-year spans are the annual archive products this study depends on.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
