"""Assemble the Stage C tiers: what a trader knows at the day-ahead bid deadline.

THE RULE THAT GOVERNS THIS FILE
-------------------------------
Every feature must be knowable at **10:00 on D-1**, the day-ahead bid deadline. Not
merely timestamped before day D. That is stricter than Stage B and it rules out things
Stage B could legitimately use:

* day D's own day-ahead prices, because that market clears after the deadline;
* realised load, wind and solar for day D, so we use the forecast vintages published at
  or before the deadline instead;
* any reserve or adder reading from after 10:00 on D-1.

Tiers:
  T0   day-ahead forecasts for day D, calendar, and realised price/adder history
       truncated at the deadline
  T1   T0 plus the outage capacity forecast and reserve history, same truncation
  T2'  T1 plus the DAM disclosure for operating day D-1  (immediate-disclosure
       counterfactual; day D's own bids do not exist yet, so D-1 is the strongest
       physically possible arm)
  T3'  T1 plus the DAM disclosure for operating day D-60 (the actual rule)
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from src.data.regimes import ORDC_CHANGE

logger = logging.getLogger(__name__)

DEADLINE_HOUR = 10
ERCOT_TZ = "America/Chicago"
HISTORY_WINDOWS = {"24h": pd.Timedelta(hours=24), "7d": pd.Timedelta(days=7)}
HISTORY_COLS = ("rtorpa", "system_lambda", "prc", "rtolcap", "rtolhsl", "rtbp")
RESERVE_COLS = ("prc", "rtolcap", "rtoffcap", "rtolhsl", "rtbp")


def deadline_for(day: pd.Timestamp) -> pd.Timestamp:
    """The bid deadline that governs operating day ``day``."""
    return (day.normalize() - pd.Timedelta(days=1)) + pd.Timedelta(hours=DEADLINE_HOUR)


def history_features(interval_table: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Realised market state per operating day, truncated at that day's bid deadline.

    For each operating day we look back from the deadline over 24 hours and 7 days and
    summarise what had actually happened by then. Nothing after the deadline is touched,
    which is what makes these usable at all.
    """
    idx = interval_table.index
    rows = []
    for day in days:
        cutoff = deadline_for(day)
        rec: dict[str, float] = {"operating_day": day.normalize()}
        for label, span in HISTORY_WINDOWS.items():
            window = interval_table.loc[(idx > cutoff - span) & (idx <= cutoff)]
            if window.empty:
                continue
            for col in HISTORY_COLS:
                if col not in window.columns:
                    continue
                s = window[col].astype(float)
                rec[f"hist_{col}_mean_{label}"] = s.mean()
                rec[f"hist_{col}_max_{label}"] = s.max()
                rec[f"hist_{col}_min_{label}"] = s.min()
            if "rtorpa" in window.columns:
                a = window["rtorpa"].astype(float)
                rec[f"hist_spike_frac_{label}"] = float((a > 1.0).mean())
        # The most recent reading of each series at the deadline.
        last = interval_table.loc[idx <= cutoff]
        if not last.empty:
            tail = last.iloc[-1]
            for col in HISTORY_COLS:
                if col in last.columns:
                    rec[f"hist_{col}_at_deadline"] = float(tail[col]) if pd.notna(tail[col]) else np.nan
            rec["hist_hours_since_last_obs"] = float(
                (cutoff - last.index[-1]).total_seconds() / 3600.0)
        rows.append(rec)
    return pd.DataFrame(rows).set_index("operating_day")


def calendar_features(index: pd.DatetimeIndex) -> pd.DataFrame:
    minute_of_day = index.hour * 60 + index.minute
    return pd.DataFrame({
        "cal_hour": index.hour,
        "cal_dayofweek": index.dayofweek,
        "cal_month": index.month,
        "cal_minute_of_day": minute_of_day,
        "cal_is_weekend": (index.dayofweek >= 5).astype(int),
        "cal_sin_day": np.sin(2 * np.pi * minute_of_day / 1440.0),
        "cal_cos_day": np.cos(2 * np.pi * minute_of_day / 1440.0),
        "cal_sin_year": np.sin(2 * np.pi * index.dayofyear / 365.25),
        "cal_cos_year": np.cos(2 * np.pi * index.dayofyear / 365.25),
    }, index=index)


def _fallback_days(index: pd.DatetimeIndex) -> list[pd.Timestamp]:
    """The days in ``index`` that have 25 wall-clock hours in ERCOT's local time.

    Taken from the time zone database rather than from a calendar rule, so it stays
    correct if the United States changes when the clocks go back. ERCOT settles on
    Central time, and our timestamps are local wall-clock readings.
    """
    out = []
    for day in pd.DatetimeIndex(sorted(index.normalize().unique())):
        hours = pd.date_range(day, day + pd.Timedelta(hours=23, minutes=59),
                              freq="h", tz=ERCOT_TZ)
        if len(hours) == 25:
            out.append(day)
    return out


def _broadcast_hourly(hourly: pd.DataFrame, target_index: pd.DatetimeIndex,
                      prefix: str) -> pd.DataFrame:
    """Map a per (operating_day, hour_ending) frame onto the five-minute grid.

    Hour ending h covers [h-1:00, h:00), so the interval at 14:35 belongs to hour
    ending 15 of its own operating day.
    """
    key = pd.DataFrame({
        "operating_day": target_index.normalize(),
        "hour_ending": target_index.hour + 1,
    }, index=target_index)
    merged = key.merge(hourly, on=["operating_day", "hour_ending"], how="left")
    merged.index = target_index
    out = merged.drop(columns=["operating_day", "hour_ending"])

    # Daylight saving. On the autumn fall-back day the 1am hour happens twice, so the
    # day has 25 real hours; ERCOT writes the second pass as hour ending 25. Our join key
    # is a wall-clock hour and can only produce 1..24, so on such a day both passes would
    # take the same row and one hour's true value would go unused. We refuse to join
    # approximately and mark the affected days missing instead, which the usable mask then
    # drops. Two separate causes have to be caught, because they leave different traces:
    #
    #   1. The target day is itself a fall-back day. This is the case for the forecast
    #      frame, where the ingest collapsed the day onto a fixed 1..24 frame and averaged
    #      the two 1am passes together, destroying the evidence. So we identify these days
    #      from the time zone database rather than from the data.
    #   2. A source day carrying an hour-25 row was shifted onto this day. This is the
    #      case for the DAM frames, which are shifted by whole operating days, and there
    #      the hour-25 row survives as evidence.
    #
    # Spring forward needs no handling: that day has 23 hours, the missing one keys to a
    # row of NaN, and the five-minute grid has no intervals in it either.
    bad_days: set[pd.Timestamp] = set(_fallback_days(target_index))
    if "hour_ending" in hourly.columns:
        bad_days |= set(pd.Timestamp(d).normalize()
                        for d in hourly.loc[hourly["hour_ending"] > 24, "operating_day"])
    if bad_days:
        affected = target_index.normalize().isin(bad_days)
        if affected.any():
            logger.warning("%sdaylight saving: marking %d intervals on %s missing rather "
                           "than joining them approximately", prefix, int(affected.sum()),
                           sorted(str(pd.Timestamp(d).date()) for d in bad_days))
            out.loc[affected, :] = np.nan
    return out.add_prefix(prefix)


def build_dayahead_tiers(
    interval_table: pd.DataFrame,
    forecasts: pd.DataFrame,
    dam: pd.DataFrame,
    lag_days: int = 60,
) -> dict[str, pd.DataFrame]:
    """Return {'T0', 'T1', 'T2p', 'T3p'} aligned to the interval table's index.

    ``forecasts`` is the day-ahead vintage frame, one row per (operating_day,
    hour_ending). ``dam`` is the reduced DAM disclosure, same keys.
    """
    idx = interval_table.index
    days = pd.DatetimeIndex(sorted(idx.normalize().unique()))

    cal = calendar_features(idx)
    hist = history_features(interval_table, days)
    hist_on_grid = pd.DataFrame(
        hist.reindex(idx.normalize()).to_numpy(), index=idx, columns=hist.columns)

    fc = _broadcast_hourly(forecasts, idx, "t0_fc_")
    # Outage capacity is operational detail rather than a market-wide forecast, so it
    # belongs to T1 along with the reserve history.
    outage_cols = [c for c in fc.columns if "outage" in c]
    fc_t0 = fc.drop(columns=outage_cols)

    hist_price = hist_on_grid[[c for c in hist_on_grid.columns
                               if any(k in c for k in ("rtorpa", "system_lambda", "spike"))]]
    hist_reserve = hist_on_grid[[c for c in hist_on_grid.columns
                                 if any(k in c for k in RESERVE_COLS)]]

    x0 = pd.concat([cal, fc_t0.add_prefix(""), hist_price.add_prefix("t0_")], axis=1)
    x1 = pd.concat([x0, fc[outage_cols], hist_reserve.add_prefix("t1_")], axis=1)

    # The confidential block, shifted by whole operating days.
    def dam_shifted(shift_days: int, prefix: str) -> pd.DataFrame:
        d = dam.copy()
        d["operating_day"] = d["operating_day"] + pd.Timedelta(days=shift_days)
        return _broadcast_hourly(d, idx, prefix)

    d_recent = dam_shifted(1, "t2p_dam_")           # disclosure through D-1
    d_lagged = dam_shifted(lag_days, "t3p_dam_")    # disclosure through D-60

    x2 = pd.concat([x1, d_recent], axis=1)
    x3 = pd.concat([x1, d_lagged], axis=1)
    for name, frame in (("T0", x0), ("T1", x1), ("T2p", x2), ("T3p", x3)):
        logger.info("%s: %d features", name, frame.shape[1])
    return {"T0": x0, "T1": x1, "T2p": x2, "T3p": x3}


def assert_no_future_features(forecasts: pd.DataFrame, dam: pd.DataFrame) -> None:
    """Cheap guards against the two mistakes this design is most likely to make."""
    if "vintage" in forecasts.columns:
        late = forecasts[pd.to_datetime(forecasts["vintage"]) >
                         forecasts["operating_day"].map(deadline_for)]
        if len(late):
            raise AssertionError(f"{len(late)} forecast rows post-date the bid deadline")
    if dam["operating_day"].max() >= pd.Timestamp.today().normalize():
        raise AssertionError("DAM disclosure contains a future operating day")
