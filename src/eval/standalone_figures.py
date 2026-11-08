"""Figures that depend only on the adder archive, not on a model run.

    python -m src.eval.standalone_figures
"""
from __future__ import annotations

import pandas as pd

from src.data.adders import build_interval_table
from src.eval.figures import persistence_by_month, persistence_vs_horizon, target_distribution

ARCHIVE = "data/raw/hist_rt_sced_price_adder/RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_{year}.zip"


def main() -> int:
    paths = [ARCHIVE.format(year=y) for y in (2024, 2025)]
    import os
    paths = [p for p in paths if os.path.exists(p)]
    table = build_interval_table(paths, (0.0, 25000.0))

    out = []
    out.append(target_distribution(table["rtorpa"], "reports/figures/target_distribution.png"))
    out.append(persistence_vs_horizon(table.loc["2024"], "reports/figures/persistence_vs_horizon.png"))
    out.append(persistence_by_month(table.loc["2024-05-23":"2024-12-31"],
                                    "reports/figures/persistence_by_month.png", tau=1.0, h=6))
    for p in out:
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
