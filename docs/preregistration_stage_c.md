# Preregistration, Stage C: the day-ahead bidding question

**Committed 2026-11-09, before any Stage C model was fitted.** Written after measuring
the label counts below, but before fitting anything on this design.

## Why a third stage

Stages A and B asked a measurement question: how much predictive value sits behind the
60-day lag, at a short horizon. That is well posed but it has no decision-maker in it,
and the forecast horizon had to be chosen on methodological grounds rather than because
anybody acts on that timescale.

Stage C asks the question a power trader actually faces. Day-ahead bids are due at 10:00
on D-1. At that moment, does the confidential record of how generators bid help you
predict scarcity in day D, and does the 60-day delay on that record cost you anything?

The horizon stops being a free parameter. It is set by the market at 14 to 38 hours
depending on the hour of day D being predicted.

## Target

Unchanged from Stage B at the interval level:

    y(t) = 1 if RTORPA(t) > tau(regime of t)

for every five-minute interval t in operating day D. There is no h shift, because the
whole of day D lies beyond the decision point.

**An hourly target was considered first and rejected before fitting.** Aggregating to
hour-ending and labelling on the hourly maximum leaves 17 training positives, 3
validation and 26 test at the primary threshold. That is too few to fit anything
honestly. Keeping the five-minute label gives 182 / 37 / 150, which is the same power
Stage B had. The measurement is recorded here so the choice is visible rather than
convenient.

## The information cutoff, which is the whole point

Every feature must be knowable at **10:00 on D-1**. Not merely timestamped before day D.

This is stricter than Stage B and rules out things Stage B legitimately used:

* Day-ahead prices and ancillary clearing prices **for day D** are not usable. ERCOT's
  day-ahead market clears after the 10:00 bid deadline, so they do not exist yet. Only
  day D-1's cleared prices and earlier are available.
* Realised load, wind and solar for day D are not usable. Only the **forecasts as
  published at or before 10:00 on D-1**, which is why Stage C needs ERCOT's credentialed
  forecast archives.
* Reserve and adder state is usable only through 10:00 on D-1.

## Tiers

| Tier | Information | Available at 10:00 on D-1? |
|---|---|---|
| T0 | Load, wind and solar forecasts for day D; calendar; realised prices and adders through 10:00 D-1 | Yes |
| T1 | T0 plus outage capacity forecast and reserve state through 10:00 D-1 | Yes |
| T2' | T1 plus the DAM disclosure through operating day **D-1** | No, this is the counterfactual |
| T3' | T1 plus the DAM disclosure through operating day **D-60** | Yes, this is the actual rule |

**Why T2' is D-1 and not D.** Day D's own day-ahead bids do not exist at 10:00 on D-1,
since that market has not cleared. So even instant disclosure could not reveal them
before the deadline. The strongest coherent counterfactual is therefore "ERCOT publishes
each day's bids as soon as that day's market clears", which puts day D-1's bids in your
hands. This is a cleaner test of the delay than Stage B's, because both arms are
physically possible.

The confidential block comes from the **60-day DAM disclosure**, not the SCED
disclosure. A day-ahead trader bids into the day-ahead market, so the day-ahead bidding
record is the relevant one.

## Splits

Unchanged from Stage B, and across the ORDC change on purpose.

| split | dates | regime |
|---|---|---|
| train | 2024-05-23 to 2024-10-31 | pre |
| validation (hyperparameters) | 2024-11-01 to 2024-12-31 | pre |
| test | 2025-01-01 to 2025-12-04 | post |

## Thresholds, and measured positive counts

Per-regime quantiles of the nonzero adder, as in Stage B, plus fixed dollar levels.

| spec | pre $ | post $ | train | validation | test |
|---|---|---|---|---|---|
| regime_q90 (primary) | 2.97 | 0.51 | 182 | 37 | 150 |
| regime_q95 | 10.00 | 2.37 | 81 | 26 | 75 |
| fixed_$1 | 1.00 | 1.00 | 245 | 48 | 109 |
| fixed_$10 | 10.00 | 10.00 | 81 | 26 | 28 |

There is no horizon grid. The market fixes the horizon.

## Models and how gaps are computed

Logistic regression, decision tree, random forest and a small MLP, with the same feature
pipeline, splits and tuning budget for every tier. Hyperparameters are selected on the
fixed validation window and refitted on train plus validation.

**Gaps are computed from both logistic regression and random forest scores, and both are
reported.** Stage B fixed the random forest in advance, it turned out to degrade as
features were added, and its gap estimates changed sign with the horizon. Committing to
one model again would repeat that mistake. Reporting both is preregistered here so that
neither can be chosen after the fact.

## Results to report, every cell

1. PR-AUC with base rate and lift for T0, T1, T2', T3' by 4 models by 4 thresholds.
2. The persistence baseline in every cell. Note that at a day-ahead horizon persistence
   means the adder at 10:00 on D-1, which should be far weaker than it was at 30 minutes.
3. The gaps T2'-T0, T3'-T0, T2'-T3', T2'-T1 and T3'-T1, each with a 95% paired block
   bootstrap interval, under both gap models.
4. Validity checks: scale-free leak canary, shuffle control, in-sample monotonicity,
   and alignment tests including that no feature post-dates 10:00 on D-1.
5. Permutation importance over the confidential block.
6. Whether the Stage B conclusion, that the hidden data helps but the delay costs little,
   holds at the day-ahead horizon.

## Interpretation rules, unchanged

* A null result is acceptable and is reported as one.
* "T2' is about the same as T0" and "T2' beats T0 but T3' does not" are different
  findings and are never blurred.
* No tuning only the T2' model, no adding features until a gap appears, no switching
  metrics. Deviations are written down here with reasons.
