"""Figures for the talk and the paper.

Design rules applied (see docs/decisions.md for why these and not defaults):
* T0 -> T1 -> T2 -> T3 is an ORDINAL ladder of increasing information, so the tiers use a
  single-hue blue ramp stepped light->dark, validated for monotone lightness, adjacent
  lightness gaps and light-end contrast against the chart surface.
* T2 is additionally HATCHED. T2 is not available in real time, and that distinction must
  not be carried by color alone.
* The base rate is drawn on every PR-AUC chart. A PR-AUC without its base rate is
  unreadable: here no-skill is ~0.0016, not 0.5.
* One y-axis per chart, recessive grid, text in ink colors rather than series colors,
  selective direct labels rather than a number on every mark.
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SURFACE = "#ffffff"
INK = "#000000"
INK_2 = "#444444"
GRID = "#cccccc"
NEUTRAL = "#e8e8e8"          # persistence baseline: a reference, not a tier
# Plain grayscale ramp, light to dark across the tiers. No colour anywhere: these
# figures sit in a black-and-white report and print the same way they display.
TIER_COLORS = {
    "T0": "#d9d9d9",
    "T1": "#a6a6a6",
    "T2": "#737373",
    "T3": "#262626",
}
TIER_ORDER = ["T0", "T1", "T2", "T3"]
# Spelled out under each bar, because "T2" on its own tells a reader nothing.
TIER_AXIS_LABEL = {
    "T0": "T0\npublic data",
    "T1": "T1\n+ grid state",
    "T2": "T2\n+ secret data,\nstraight away",
    "T3": "T3\n+ secret data,\n60 days old",
}


def _style(ax):
    ax.set_facecolor(SURFACE)
    ax.figure.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
        ax.spines[side].set_linewidth(1.0)
    ax.tick_params(colors=INK_2, labelsize=9, length=3, width=1.0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8, alpha=0.9)
    ax.set_axisbelow(True)


def tier_comparison(results: pd.DataFrame, model: str, out_path: str, label: str = "") -> str:
    """The headline chart: PR-AUC by information tier, with the no-skill base rate."""
    t = results[(results.split == "test")]
    tiers = t[t.model == model].set_index("tier")
    pers = t[t.tier == "persistence"]
    base = float(tiers["base_rate"].iloc[0])

    fig, ax = plt.subplots(figsize=(7.8, 4.6))
    _style(ax)

    xs, heights, colors, hatches, names = [], [], [], [], []
    if len(pers):
        xs.append(0); heights.append(float(pers["average_precision"].iloc[0]))
        colors.append(NEUTRAL); hatches.append(""); names.append("lazy guess")
    for i, tier in enumerate(TIER_ORDER, start=len(xs)):
        if tier not in tiers.index:
            continue
        xs.append(i); heights.append(float(tiers.loc[tier, "average_precision"]))
        colors.append(TIER_COLORS[tier])
        hatches.append("////" if tier == "T2" else "")
        names.append(TIER_AXIS_LABEL.get(tier, tier))

    bars = ax.bar(xs, heights, width=0.62, color=colors, edgecolor=INK, linewidth=0.9)
    for b, h in zip(bars, hatches):
        if h:
            b.set_hatch(h)
            b.set_edgecolor(INK)

    # The no-skill line sits very near zero at these base rates, so labelling it on the
    # plot would collide with the bars. It is named in the subtitle instead.
    ax.axhline(base, color=INK_2, linestyle=(0, (4, 3)), linewidth=1.4, zorder=3)

    for x, h in zip(xs, heights):
        lift = h / base if base > 0 else float("nan")
        ax.annotate(f"{h:.3f}\n{lift:,.0f}x guessing", xy=(x, h), xytext=(0, 5),
                    textcoords="offset points", ha="center", va="bottom",
                    fontsize=9, color=INK, linespacing=1.25)

    ax.set_xticks(xs)
    ax.set_xticklabels(names, color=INK, fontsize=10)
    ax.set_ylabel("spike-catching score  (1.0 would be perfect)", color=INK_2, fontsize=10)
    ax.set_ylim(0, max(heights) * 1.30 if heights else 1)

    title = f"Does the secret data forecast a shortage better?  ({model.replace('_', ' ')})"
    ax.set_title(title, color=INK, fontsize=12, pad=40, loc="left")
    line1 = "The striped bar is the best case: the secret data arriving the instant it is made,"
    line2 = "which nobody can actually have."
    if label:
        line1 = f"[{label.upper()}]  " + line1
    ax.annotate(line1, xy=(0, 1.105), xycoords="axes fraction", fontsize=8.5, color=INK_2)
    ax.annotate(f"{line2}  Dotted line is random guessing, which scores {base:.5f}.",
                xy=(0, 1.045), xycoords="axes fraction", fontsize=8.5, color=INK_2)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path


def gap_intervals(gaps: dict, out_path: str, label: str = "") -> str:
    """The three headline gaps with 95% paired block-bootstrap intervals."""
    keys = [k for k in ["T2-T0", "T3-T0", "T2-T3", "T2-T1", "T3-T1"] if k in gaps]
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    _style(ax)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8); ax.yaxis.grid(False)

    for i, k in enumerate(keys):
        lo, hi = gaps[k]
        mid = (lo + hi) / 2.0
        crosses = lo <= 0 <= hi
        color = NEUTRAL if crosses else TIER_COLORS["T2"]
        ax.plot([lo, hi], [i, i], color=color, linewidth=2.4, solid_capstyle="round", zorder=3)
        ax.plot([mid], [i], "o", color=color, markersize=8, zorder=4,
                markeredgecolor=SURFACE, markeredgewidth=1.5)
        ax.annotate(f"[{lo:+.3f}, {hi:+.3f}]" + ("  (could be nothing)" if crosses else ""),
                    xy=(hi, i), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=8.5, color=INK_2)

    ax.axvline(0, color=INK_2, linewidth=1.2, linestyle=(0, (4, 3)), zorder=2)
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels(keys, color=INK, fontsize=10)
    ax.invert_yaxis()
    ax.set_xlabel("difference in spike-catching score (bar = the range we are 95% sure of)",
                  color=INK_2, fontsize=10)
    ax.set_title("Is the difference real, or could it be nothing?", color=INK, fontsize=12,
                 pad=22, loc="left")
    note = "A gray bar touches zero, which means we cannot tell it apart from no difference at all."
    if label:
        note = f"[{label.upper()}]  " + note
    ax.annotate(note, xy=(0, 1.06), xycoords="axes fraction", fontsize=8.5, color=INK_2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path


def target_distribution(adder: pd.Series, out_path: str, taus=(1.0, 10.0, 25.0)) -> str:
    """How rare scarcity is, and how much the January 2025 ORDC change moved it."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.0, 3.9))
    for a in (ax1, ax2):
        _style(a)

    nz = adder[adder > 0].dropna()
    ax1.hist(np.log10(nz), bins=60, color=TIER_COLORS["T1"], edgecolor=INK, linewidth=0.4)
    ax1.set_xlabel(r"size of the shortage price, \$/MWh (log scale; only moments above zero)",
                   color=INK_2, fontsize=9.5)
    ax1.set_ylabel("intervals", color=INK_2, fontsize=9.5)
    ax1.set_title(f"A shortage price is charged in only {100*len(nz)/len(adder.dropna()):.2f}% of all moments",
                  color=INK, fontsize=11, loc="left", pad=10)
    # Stagger the threshold labels: log-spaced thresholds sit close together and
    # collide if all are drawn at the same height.
    top = ax1.get_ylim()[1]
    for i, tau in enumerate(taus):
        ax1.axvline(np.log10(tau), color=INK_2, linewidth=1.1, linestyle=(0, (3, 3)))
        ax1.annotate(f"${tau:g}", xy=(np.log10(tau), top), xytext=(3, -10 - 13 * (i % 2)),
                     textcoords="offset points", fontsize=8, color=INK_2)

    monthly = adder.groupby(adder.index.to_period("M")).apply(lambda s: float((s > 10.0).mean()))
    xs = np.arange(len(monthly))
    ax2.bar(xs, monthly.to_numpy() * 100, width=0.68, color=TIER_COLORS["T2"],
            edgecolor=INK, linewidth=0.8)
    ax2.set_xticks(xs)
    ax2.set_xticklabels([str(p) for p in monthly.index], rotation=60, ha="right", fontsize=7.5)
    ax2.set_ylabel(r"% of the month spent over \$10", color=INK_2, fontsize=9.5)
    ax2.set_title("How often shortages happen, month by month", color=INK, fontsize=11,
                  loc="left", pad=10)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path


def persistence_vs_horizon(table: pd.DataFrame, out_path: str) -> str:
    """Why h=6: at h=1 the trivial baseline is already near-perfect."""
    from sklearn.metrics import average_precision_score
    rows = []
    a = table["rtorpa"]
    for tau in (1.0, 10.0, 25.0):
        for h in (1, 3, 6, 12):
            y = (a.shift(-h) > tau)
            m = a.notna() & a.shift(-h).notna()
            if y[m].sum() < 2:
                continue
            rows.append({"tau": tau, "h": h,
                         "ap": average_precision_score(y[m].astype(int), a[m])})
    df = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    _style(ax)
    ramp = ["#999999", "#555555", "#000000"]
    marks = ["o", "s", "^"]
    for (color, mk), (tau, g) in zip(zip(ramp, marks), df.groupby("tau")):
        ax.plot(g["h"] * 5, g["ap"], marker=mk, markersize=7, linewidth=1.8, color=color,
                label=f"a spike means over ${tau:g}", markeredgecolor=SURFACE, markeredgewidth=1.4)
    ax.set_xlabel("how far ahead we are forecasting (minutes)", color=INK_2, fontsize=10)
    ax.set_ylabel('score for just saying "it stays how it is now"', color=INK_2, fontsize=10)
    ax.set_xticks([5, 15, 30, 60])
    ax.set_xlim(0, 66)
    ax.set_title("Why we forecast thirty minutes ahead", color=INK, fontsize=12, loc="left", pad=22)
    ax.annotate('Five minutes out, "no change" is already almost right, so every level would look alike.',
                xy=(0, 1.06), xycoords="axes fraction", fontsize=8.5, color=INK_2)
    leg = ax.legend(frameon=False, fontsize=9, loc="upper right")
    for txt in leg.get_texts():
        txt.set_color(INK_2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path


def persistence_by_month(table: pd.DataFrame, out_path: str, tau: float = 1.0, h: int = 6) -> str:
    """How strong the trivial baseline is, month by month.

    This is the context the headline result needs. Persistence is not a fixed bar: in a
    month whose scarcity arrives as a few long, strongly autocorrelated episodes it is
    very hard to beat, and in a month of scattered short spikes it is weak. The test
    window happens to be the former.
    """
    from sklearn.metrics import average_precision_score
    a = table["rtorpa"]
    fut = a.shift(-h)
    rows = []
    for period, grp in a.groupby(a.index.to_period("M")):
        f = fut.reindex(grp.index)
        y = (f > tau)
        m = grp.notna() & f.notna()
        if y[m].sum() < 3:
            rows.append({"month": str(period), "ap": np.nan, "pos": int(y[m].sum())})
            continue
        rows.append({"month": str(period),
                     "ap": average_precision_score(y[m].astype(int), grp[m]),
                     "pos": int(y[m].sum())})
    df = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    _style(ax)
    xs = np.arange(len(df))
    colors = [TIER_COLORS["T2"] if pd.notna(v) else GRID for v in df["ap"]]
    ax.bar(xs, df["ap"].fillna(0), width=0.66, color=colors, edgecolor=INK, linewidth=0.8)
    for x, (v, n) in enumerate(zip(df["ap"], df["pos"])):
        if pd.notna(v):
            ax.annotate(f"{v:.2f}\nn={n}", xy=(x, v), xytext=(0, 4), textcoords="offset points",
                        ha="center", fontsize=8, color=INK, linespacing=1.2)
        else:
            ax.annotate("too few\nspikes", xy=(x, 0.01), xytext=(0, 4), textcoords="offset points",
                        ha="center", fontsize=7.5, color=INK_2, linespacing=1.2)
    ax.set_xticks(xs)
    ax.set_xticklabels(df["month"], rotation=45, ha="right", fontsize=9)
    ax.set_ylabel('score for saying "no change"', color=INK_2, fontsize=10)
    ax.set_ylim(0, max(0.1, float(np.nanmax(df["ap"].to_numpy())) * 1.32))
    ax.set_title(f"Some months are much easier than others  (a spike is over ${tau:g}, {h*5} min ahead)",
                 color=INK, fontsize=12, loc="left", pad=22)
    ax.annotate("A month of long, drawn-out shortages is nearly impossible to beat. A month of short scattered spikes is not.",
                xy=(0, 1.06), xycoords="axes fraction", fontsize=8.5, color=INK_2)
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, facecolor=SURFACE)
    plt.close(fig)
    return out_path
