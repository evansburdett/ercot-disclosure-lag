"""The bidding-structure figure.

    python -m src.eval.bidding_figure

One chart, one claim: within a stable regime the shape of the day-ahead market is
partly inferable from public forecasts, and across the January 2025 change that
inferability collapses. A dumbbell per confidential feature, sorted by how predictable
it is within the regime, with the across-break value joined to it so the drop is the
thing the eye measures.

Plain black and gray, so it prints the same way it displays.
"""
from __future__ import annotations

import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.eval.figures import GRID, INK, INK_2, SURFACE, _style

FLOOR = -1.0          # R2 below this is off the scale and marked rather than drawn
OUT = "reports/figures/bidding_structure.png"


def pretty(name: str) -> str:
    """Feature names as a reader without ERCOT background can follow them.

    The raw names carry ERCOT's resource-type codes, which are opaque unless you work
    in the market: CCGT90 is a combined cycle gas turbine above 90 MW, PWRSTR is battery
    storage, GSREH is a gas steam unit with reheat, and so on. The figure has to be
    readable without that glossary, so the codes are spelled out here.
    """
    RESOURCE = {
        "ccgt90": "combined cycle gas, large", "ccle90": "combined cycle gas, small",
        "scgt90": "simple cycle gas, large", "scle90": "simple cycle gas, small",
        "gsreh": "gas steam, reheat", "pwrstr": "battery storage",
        "pvgr": "solar", "wind": "wind",
    }
    SERVICE = {"regup": "regulation up", "regdown": "regulation down",
               "rrs": "responsive reserve", "ecrs": "contingency reserve",
               "nonspin": "non-spinning reserve"}
    parts = name.replace("dam_", "").split("_")

    if parts[:3] == ["offer", "mw", "le"]:
        return f"capacity offered at or below ${parts[3]}"
    if parts[:3] == ["offer", "mw", "gt"]:
        return f"capacity offered above ${parts[3]}"
    if parts[0] == "as" and len(parts) > 1:
        return SERVICE.get(parts[1], parts[1]) + " awarded"
    # Only when the second token really is a resource code: hsl_offered is a total,
    # not a resource type, and would otherwise read "capability of offered".
    if parts[0] == "awarded" and len(parts) > 1 and parts[1] in RESOURCE:
        return "awarded to " + RESOURCE[parts[1]]
    if parts[0] == "hsl" and len(parts) > 1 and parts[1] in RESOURCE:
        return "capability of " + RESOURCE[parts[1]]
    return {
        "sum_hsl": "total capability in the market",
        "sum_lsl": "total must-run capacity",
        "sum_awarded": "total capacity awarded",
        "unawarded_mw": "capacity offered but not awarded",
        "hsl_offered": "capability actually offered",
        "frac_fleet_offering": "share of the fleet offering",
        "n_offering": "resources submitting an offer",
        "n_resources": "resources in the market",
        "n_qse": "participating trading entities",
        "mean_min_gen_cost": "mean minimum generation cost",
        "sum_startup_cold": "total cold start-up cost",
    }.get("_".join(parts), " ".join(parts))


def chart(df: pd.DataFrame, summary: dict, out_path: str = OUT) -> str:
    d = df[~df["definitional"]].copy().sort_values("r2_within_post", ascending=True)
    within = d["r2_within_post"].to_numpy()
    across = d["r2_across_break"].to_numpy()
    y = np.arange(len(d))

    fig, ax = plt.subplots(figsize=(10.2, 0.30 * len(d) + 2.6))
    _style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)

    wc, ac = np.clip(within, FLOOR, 1.0), np.clip(across, FLOOR, 1.0)
    for i in y:
        ax.plot([ac[i], wc[i]], [i, i], color=GRID, linewidth=1.6, zorder=2,
                solid_capstyle="round")
    # Off-scale values are marked, never silently moved onto the axis.
    off_w, off_a = within < FLOOR, across < FLOOR
    ax.scatter(ac[~off_a], y[~off_a], marker="s", s=38, facecolor="#9e9e9e",
               edgecolor=SURFACE, linewidth=0.8, zorder=3,
               label="fitted before the change, scored after it")
    ax.scatter(wc[~off_w], y[~off_w], marker="o", s=44, facecolor=INK,
               edgecolor=SURFACE, linewidth=0.8, zorder=4,
               label="fitted and scored within the later regime")
    for arr, off, mk, col in ((ac, off_a, "s", "#9e9e9e"), (wc, off_w, "o", INK)):
        if off.any():
            ax.scatter(arr[off], y[off], marker=mk, s=38, facecolor=SURFACE,
                       edgecolor=col, linewidth=1.3, zorder=5)

    ax.axvline(0, color=INK, linewidth=1.2, linestyle=(0, (4, 3)), zorder=1)
    ax.set_yticks(y)
    ax.set_yticklabels([pretty(n) for n in d["feature"]], fontsize=8.6, color=INK)
    ax.set_xlim(FLOOR - 0.08, 1.06)
    ax.set_xlabel("out-of-sample $R^2$ predicting the confidential feature from public forecasts alone",
                  color=INK_2, fontsize=10)
    ax.set_title("Can a public observer reconstruct how generators bid?",
                 color=INK, fontsize=13, loc="left", pad=34)
    n = summary["n_features_scored"]
    ax.annotate(f"{summary['n_hours']:,} operating hours. {n} confidential features; "
                f"2 that public forecasts reproduce by definition are excluded.\n"
                f"Hollow markers sit at the floor: their $R^2$ is below {FLOOR:+.0f} "
                f"(worst {df.r2_within_post.min():.0f}). Zero means no better than "
                f"predicting the average.",
                xy=(0, 1.0), xycoords="axes fraction", xytext=(0, 11),
                textcoords="offset points", fontsize=8.5, color=INK_2, linespacing=1.5)

    handles, labels = ax.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    leg = fig.legend(handles, labels, frameon=False, fontsize=9, loc="lower center",
                     bbox_to_anchor=(0.5, 0.004), ncol=2)
    for t in leg.get_texts():
        t.set_color(INK_2)
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path


def main() -> int:
    df = pd.read_csv("reports/bidding_structure.csv")
    summary = json.load(open("reports/bidding_structure.json"))
    print("wrote", chart(df, summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
