# Decisions log

Every **DECIDE** point from the specification, the choice made, and why. Deviations from
the approved design are listed last, with reasons — nothing here was changed silently.

## Data route (was an **ASK**; resolved 2026-11-08)

The ORDC adder has only **5.5 days** of retention on the free MIS path, and most T0/T1
public series have 5–31 days (`data_availability.md`). The credentialed ERCOT API archive
was the proposed fix. It turned out to be unnecessary for the target: the product
**"Historical Real-Time Price Adders by SCED Interval" (RTID 13231)** publishes free
annual archives, 2015 → 2025-12-04, at 5-minute SCED resolution — and the same files
carry the reserve quantities that drive the adder. No credentials are used anywhere in
this repo.

## `tau` — spike threshold

**Primary: $10/MWh**, the 90th percentile of nonzero 2024 RTORPA (satisfies the
requirement for a quantile-based threshold). **Secondary: $1/MWh**, preregistered for
statistical power, since the primary leaves only 65 train / 41 test positives. The
round-dollar level **$25** (near the nonzero 95th percentile of $20) goes into the Stage B
grid.

## `h` — forecast horizon

**6 five-minute intervals = 30 minutes ahead.** Chosen against the measured persistence
baseline (using the current adder as the score):

| h | 5 min | 15 min | 30 min | 60 min |
|---|---|---|---|---|
| persistence AP (tau=$10) | 0.909 | 0.754 | **0.584** | 0.293 |

At h=1 persistence is already near-perfect, so every tier would look identical and the
talk would show nothing. h=6 leaves real headroom while staying operationally short.

## Study window

**Prediction times 2024-05-23 → 2024-12-31.** Forced twice over: the disclosure archive
starts at operating day 2024-03-24, and T3 at time *t* needs the disclosure for day
*t*−60, so the earliest *t* with any T3 coverage is 2024-05-23. Disclosure is nevertheless
*ingested* from 2024-03-24 to supply T3.

Splits are time-based: train 2024-05-23 → 2024-09-30, test 2024-10-01 → 2024-12-31. The
test window was chosen because it contains scarcity events (Oct max $58.29, Nov max
$163.03); a quieter stretch would have left PR-AUC undefined. June and December 2024 have
essentially no positives at any sensible `tau`.

## Structural break (January 2025 ORDC change)

Stage A sits **entirely inside the pre-change regime**, so no break handling is needed.
This is deliberate: it avoids conflating a regime change with an information effect in
the first result. The break is visible and large — RTORPA is nonzero in 3.70% of 2024
intervals but only 1.57% of 2025 intervals, and 2025 has almost nothing above $25. Stage B
spans the break and will set `tau` per regime.

## Handling ERCOT data defects

* **One corrupt interval.** 2024-06-25 16:30:13 has `PRC = -675,037,184` MW against a
  median of 9,031. It alone drives PRC's autocorrelation from 0.995 to −0.000. That single
  field is set to missing and excluded. Not interpolated, not smoothed, and recorded here
  and in `data_availability.md`.
* **24 of 105,408 five-minute intervals absent** from the 2024 adder archive (0.02%).
  Left as explicit `NaN`. A hole in ERCOT's data is a finding, not noise to fill.
* **Product rename collision.** RTID 13231 serves both the old
  `RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_*` files (33 columns, with `RTORPA` **and** reserves)
  and the new `HIST_RT_SCED_PRC_ADDR_*` files (19 columns, reliability-deployment adders
  only, **no `RTORPA`**, and the 2025 file is empty). We read only the former and pin the
  filename prefix, so a future rename fails loudly instead of silently loading the wrong
  quantity.

## Deviations from the approved design, and why

1. **T0 is narrower than specified.** The design calls for T0 = prices, system load,
   weather, wind and solar. ERCOT deletes historical public load, wind, solar and weather
   after 5–31 days, so a historical T0 of that breadth is not constructible from free
   data. T0 here is **price + adder history + calendar**. Consequence, stated wherever the
   gaps are quoted: **T2−T0 is an upper bound on the information gap.** We therefore also
   report **T2−T1** and **T3−T1**, the conservative versions, since §2.2 defines T2 and T3
   as extensions of T1 anyway. Recovering hourly load/wind/solar archives is the first
   Stage B task.
2. **The current adder is a T0 feature.** `RTORPA(t)` is genuinely public at time *t*, so
   T0 includes it and its history. This makes T0 at least as strong as the persistence
   baseline. Excluding it would have produced a strawman T0 and inflated every gap.
3. **Shuffle control collapses T2 to T1, not T0.** §2.5 says "T2 must collapse to ≈ T0",
   but T2 = T1 + confidential features, so permuting only the confidential block can
   collapse it no further than T1. We test collapse-to-T1, which is the correct
   counterfactual.
4. **T2 uses a 15-minute-granular snapshot, lagged ~2 minutes.** The disclosure is
   published at 15-minute cadence and each SCED run executes 15–35 s *after* its stamped
   boundary, so a prediction at the boundary must not use that block. T2 uses
   `floor_15(t − 2 min)`. This makes T2 slightly **conservative** — it understates the
   upper bound rather than inflating it.
5. **T3 lag is 60 days + 12 hours.** ERCOT posts operating day D at roughly D+60,
   05:20–11:20 CT. A flat 60-day lag would be unavailable for early-morning prediction
   times, so a 12-hour safety margin is added. Verified by test.
