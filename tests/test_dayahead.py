"""Leakage tests for the Stage C day-ahead design.

The single rule this design lives or dies by: nothing a feature sees may post-date
10:00 on D-1. These tests make that checkable rather than a matter of care.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.features.dayahead_tiers import (
    _broadcast_hourly,
    build_dayahead_tiers,
    deadline_for,
    history_features,
)


@pytest.fixture
def interval_table() -> pd.DataFrame:
    idx = pd.date_range("2024-06-01", "2024-06-12", freq="5min", inclusive="left")
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {"rtorpa": rng.gamma(0.2, 2.0, len(idx)),
         "system_lambda": rng.normal(30, 8, len(idx)),
         "prc": rng.normal(9000, 400, len(idx)),
         "rtolcap": rng.normal(12000, 500, len(idx)),
         "rtolhsl": rng.normal(60000, 1500, len(idx)),
         "rtbp": rng.normal(45000, 1200, len(idx))},
        index=idx)


def hourly_frame(days, prefix_value: float) -> pd.DataFrame:
    rows = []
    for d in days:
        for h in range(1, 25):
            rows.append({"operating_day": pd.Timestamp(d).normalize(), "hour_ending": h,
                         "value": prefix_value + h, "outage_total_mw": 1000.0 + h})
    return pd.DataFrame(rows)


def test_deadline_is_ten_am_the_day_before():
    assert deadline_for(pd.Timestamp("2024-06-10")) == pd.Timestamp("2024-06-09 10:00")


def test_history_never_looks_past_the_deadline(interval_table):
    """Poison everything after the deadline. The features must not move."""
    days = pd.DatetimeIndex([pd.Timestamp("2024-06-10")])
    clean = history_features(interval_table, days)

    poisoned = interval_table.copy()
    cutoff = deadline_for(days[0])
    poisoned.loc[poisoned.index > cutoff, :] = 1e9
    after = history_features(poisoned, days)

    pd.testing.assert_frame_equal(clean, after)


def test_history_does_use_data_before_the_deadline(interval_table):
    """The complement: changing pre-deadline data must change the features."""
    days = pd.DatetimeIndex([pd.Timestamp("2024-06-10")])
    clean = history_features(interval_table, days)
    changed = interval_table.copy()
    cutoff = deadline_for(days[0])
    recent = (changed.index > cutoff - pd.Timedelta(hours=12)) & (changed.index <= cutoff)
    changed.loc[recent, "rtorpa"] = 500.0
    after = history_features(changed, days)
    assert clean["hist_rtorpa_max_24h"].iloc[0] != after["hist_rtorpa_max_24h"].iloc[0]


def test_hour_ending_mapping():
    """Hour ending h covers [h-1:00, h:00), so 14:35 belongs to hour ending 15."""
    target = pd.DatetimeIndex(["2024-06-10 14:35", "2024-06-10 00:00", "2024-06-10 23:55"])
    hourly = hourly_frame(["2024-06-10"], 0.0)
    out = _broadcast_hourly(hourly, target, "x_")
    assert out["x_value"].iloc[0] == 15.0
    assert out["x_value"].iloc[1] == 1.0
    assert out["x_value"].iloc[2] == 24.0


def test_confidential_blocks_come_from_the_right_days(interval_table):
    """T2' must read operating day D-1 and T3' must read D-60."""
    idx = interval_table.index
    days = pd.date_range(idx.min().normalize() - pd.Timedelta(days=70),
                         idx.max().normalize(), freq="D")
    # Encode the operating day in the value so we can see which day was read.
    dam = hourly_frame(days, 0.0)
    dam["value"] = dam["operating_day"].map(lambda d: d.toordinal())
    forecasts = hourly_frame(days, 100.0)

    tiers = build_dayahead_tiers(interval_table, forecasts, dam, lag_days=60)
    probe = pd.Timestamp("2024-06-10 12:30")
    day = probe.normalize()

    got_t2 = tiers["T2p"].loc[probe, "t2p_dam_value"]
    got_t3 = tiers["T3p"].loc[probe, "t3p_dam_value"]
    assert got_t2 == (day - pd.Timedelta(days=1)).toordinal()
    assert got_t3 == (day - pd.Timedelta(days=60)).toordinal()


def test_tiers_are_nested(interval_table):
    idx = interval_table.index
    days = pd.date_range(idx.min().normalize() - pd.Timedelta(days=70),
                         idx.max().normalize(), freq="D")
    dam = hourly_frame(days, 0.0)
    forecasts = hourly_frame(days, 100.0)
    t = build_dayahead_tiers(interval_table, forecasts, dam)
    assert set(t["T0"].columns) < set(t["T1"].columns)
    assert set(t["T1"].columns) < set(t["T2p"].columns)
    assert set(t["T1"].columns) < set(t["T3p"].columns)


def test_outage_forecast_is_in_t1_not_t0(interval_table):
    idx = interval_table.index
    days = pd.date_range(idx.min().normalize() - pd.Timedelta(days=70),
                         idx.max().normalize(), freq="D")
    t = build_dayahead_tiers(interval_table, hourly_frame(days, 100.0), hourly_frame(days, 0.0))
    assert not [c for c in t["T0"].columns if "outage" in c]
    assert [c for c in t["T1"].columns if "outage" in c]


def test_daylight_saving_fallback_day_is_marked_missing():
    """ERCOT writes hour ending 25 on the fall-back day. We refuse to join it.

    The wall-clock key can only produce hours 1..24, so both passes through the
    repeated hour would take the same row and the hour-25 row would go unused. Marking
    the day missing is the honest alternative to joining it approximately.
    """
    day = pd.Timestamp("2024-11-03")
    rows = [{"operating_day": day, "hour_ending": h, "value": float(h)}
            for h in range(1, 26)]
    normal = pd.Timestamp("2024-11-04")
    rows += [{"operating_day": normal, "hour_ending": h, "value": 100.0 + h}
             for h in range(1, 25)]
    hourly = pd.DataFrame(rows)

    target = pd.DatetimeIndex(["2024-11-03 05:30", "2024-11-04 05:30"])
    out = _broadcast_hourly(hourly, target, "x_")
    assert pd.isna(out["x_value"].iloc[0]), "fall-back day should be marked missing"
    assert out["x_value"].iloc[1] == 106.0, "the ordinary day should join normally"


# ---------------------------------------------------------------------------
# The vintage filter. This is the whole leakage control for Stage C: a forecast
# published at 10:01 on D-1 is one a bidder could not have had.
# ---------------------------------------------------------------------------
class _FakeApi:
    """Stands in for the ERCOT archive listing, so the test needs no network."""

    def __init__(self, stamps):
        self.stamps = [pd.Timestamp(s) for s in stamps]

    def list_archives(self, emil, start, end, size=1000):
        lo, hi = pd.Timestamp(start), pd.Timestamp(end)
        return [{"postDatetime": s.isoformat(), "docId": i}
                for i, s in enumerate(self.stamps) if lo <= s < hi]


def test_vintage_filter_never_picks_one_published_after_the_deadline():
    from src.data.ingest_dayahead import pick_vintages
    day = pd.Timestamp("2024-06-10")
    api = _FakeApi(["2024-06-09 08:00", "2024-06-09 09:55",
                    "2024-06-09 10:00",   # exactly on the deadline, allowed
                    "2024-06-09 10:05",   # one a bidder could not have had
                    "2024-06-09 23:00"])
    chosen = pick_vintages(api, "np3-565-cd", day, day, deadline_hour=10)
    assert pd.Timestamp(chosen[day]["postDatetime"]) == pd.Timestamp("2024-06-09 10:00")


def test_vintage_filter_takes_the_latest_eligible_not_the_first():
    from src.data.ingest_dayahead import pick_vintages
    day = pd.Timestamp("2024-06-10")
    api = _FakeApi(["2024-06-09 02:00", "2024-06-09 06:00", "2024-06-09 09:50"])
    chosen = pick_vintages(api, "np3-565-cd", day, day, deadline_hour=10)
    assert pd.Timestamp(chosen[day]["postDatetime"]) == pd.Timestamp("2024-06-09 09:50")


def test_day_with_no_eligible_vintage_is_dropped_not_backfilled():
    """A day whose only forecasts arrived after the deadline must be absent, not
    filled from an older day. Missing data is a finding, never an interpolation."""
    from src.data.ingest_dayahead import pick_vintages
    day = pd.Timestamp("2024-06-10")
    api = _FakeApi(["2024-06-08 09:00", "2024-06-09 11:00"])
    chosen = pick_vintages(api, "np3-565-cd", day, day, deadline_hour=10)
    assert day not in chosen


def test_fallback_day_is_dropped_even_when_the_hour_25_row_is_gone():
    """The forecast ingest collapsed each day onto a fixed 1..24 frame, which on a
    fall-back day averaged the two 1am passes together and left no hour-25 row behind.
    A guard that looks for that row therefore cannot see the problem in the forecast
    frame, so the day has to be identified from the time zone database instead."""
    from src.features.dayahead_tiers import _broadcast_hourly
    day = pd.Timestamp("2024-11-03")          # clocks go back, 25 real hours
    normal = pd.Timestamp("2024-11-05")
    hourly = pd.DataFrame([
        {"operating_day": d, "hour_ending": he, "val": 1.0}
        for d in (day, normal) for he in range(1, 25)   # no hour 25 anywhere
    ])
    idx = pd.date_range("2024-11-03", "2024-11-05 23:55", freq="5min")
    out = _broadcast_hourly(hourly, idx, "x_")
    on_fallback = idx.normalize() == day
    on_normal = idx.normalize() == normal
    assert out.loc[on_fallback, "x_val"].isna().all(), "fall-back day must be dropped"
    assert out.loc[on_normal, "x_val"].notna().all(), "a normal day must survive"


def test_spring_forward_day_is_kept():
    """The short day is not ambiguous: the hour simply does not exist, so there is
    nothing to join wrongly and no reason to discard the other 23 hours."""
    from src.features.dayahead_tiers import _broadcast_hourly
    day = pd.Timestamp("2025-03-09")
    hourly = pd.DataFrame([{"operating_day": day, "hour_ending": he, "val": 1.0}
                           for he in range(1, 25)])
    idx = pd.date_range("2025-03-09 03:00", "2025-03-09 23:55", freq="5min")
    out = _broadcast_hourly(hourly, idx, "x_")
    assert out["x_val"].notna().all()
