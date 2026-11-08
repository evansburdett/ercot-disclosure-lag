"""Timestamp alignment and leakage tests.

An off-by-one-interval join silently destroys this study: features would describe the
wrong moment and every tier gap would be meaningless. These tests are cheap and run
before any modelling.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.adders import add_target
from src.features.tiers import align_disclosure


@pytest.fixture
def fake_interval_table() -> pd.DataFrame:
    idx = pd.date_range("2024-04-01", "2024-04-03", freq="5min", inclusive="left")
    rng = np.random.default_rng(0)
    return pd.DataFrame(
        {"rtorpa": rng.gamma(0.2, 3.0, len(idx)), "prc": rng.normal(9000, 500, len(idx))},
        index=idx,
    )


@pytest.fixture
def fake_disclosure() -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", "2024-05-01", freq="15min", inclusive="left")
    return pd.DataFrame({"marker": np.arange(len(idx), dtype=float)}, index=idx)


def test_target_is_strictly_future(fake_interval_table):
    """y(t) must equal 1 exactly when adder(t+h) > tau, with no off-by-one."""
    h, tau = 6, 1.0
    out = add_target(fake_interval_table, "rtorpa", tau=tau, h=h)
    manual = (fake_interval_table["rtorpa"].shift(-h) > tau).astype(float)
    manual[fake_interval_table["rtorpa"].shift(-h).isna()] = np.nan
    pd.testing.assert_series_equal(out["y"], manual, check_names=False)
    # The last h rows cannot have a label.
    assert out["y"].tail(h).isna().all()


def test_target_uses_future_not_present(fake_interval_table):
    """A label built from the present value would be a different series."""
    out = add_target(fake_interval_table, "rtorpa", tau=1.0, h=6)
    present = (fake_interval_table["rtorpa"] > 1.0).astype(float)
    assert not out["y"].fillna(-1).equals(present)


def test_disclosure_alignment_never_uses_the_future(fake_disclosure):
    """Every disclosure block used for prediction time t must satisfy block <= t.

    The stamped block boundary is itself NOT safe, because the SCED run executes
    15-35 s after it; the safety offset must push us to the previous block.
    """
    target = pd.date_range("2024-04-10", "2024-04-11", freq="5min", inclusive="left")
    aligned = align_disclosure(
        fake_disclosure, target, shift=pd.Timedelta(0),
        safety_minutes=2, max_staleness_minutes=17,
    )
    # Recover which source block each row came from via the monotone marker.
    used = aligned["marker"].dropna()
    src_times = fake_disclosure.index[used.astype(int).to_numpy()]
    assert (src_times < used.index).all(), "a disclosure block at or after t was used"


def test_disclosure_alignment_block_boundary_is_excluded(fake_disclosure):
    """At t exactly on a 15-minute boundary, the block stamped t must NOT be used."""
    target = pd.DatetimeIndex(["2024-04-10 00:15:00"])
    aligned = align_disclosure(
        fake_disclosure, target, shift=pd.Timedelta(0),
        safety_minutes=2, max_staleness_minutes=17,
    )
    used_idx = int(aligned["marker"].iloc[0])
    assert fake_disclosure.index[used_idx] == pd.Timestamp("2024-04-10 00:00:00")


def test_t3_is_at_least_60_days_stale(fake_disclosure):
    """T3 must never see anything newer than the 60-day disclosure lag allows."""
    target = pd.date_range("2024-04-10", "2024-04-11", freq="5min", inclusive="left")
    aligned = align_disclosure(
        fake_disclosure, target, shift=pd.Timedelta(days=60) + pd.Timedelta(hours=12),
        safety_minutes=2, max_staleness_minutes=17 + 60 * 24 * 60 + 12 * 60,
    )
    used = aligned["marker"].dropna()
    src_times = fake_disclosure.index[used.astype(int).to_numpy()]
    age_days = (used.index - src_times).total_seconds() / 86400.0
    assert age_days.min() >= 60.0, f"T3 feature only {age_days.min():.2f} days stale"


def test_interval_grid_is_regular(fake_interval_table):
    assert fake_interval_table.index.is_monotonic_increasing
    assert fake_interval_table.index.is_unique
    assert (fake_interval_table.index.minute % 5 == 0).all()
