# Preregistration — Stage A

**Committed 2026-11-08, before any tier model was fitted.** Its purpose is to make a null
result defensible rather than looking like a failed search. Everything listed under
"Results to report" is reported whether or not it is flattering.

## Question

How much predictive value sits behind ERCOT's 60-day disclosure lag?

## Target

`y(t) = 1 if RTORPA(t + h) > tau else 0`, where RTORPA is ERCOT's Real-Time On-Line
Reserve Price Adder ($/MWh) — the ORDC scarcity adder. Chosen over nodal prices because
it isolates system-wide scarcity from local transmission congestion.

## Fixed before fitting

| Item | Value | Basis |
|---|---|---|
| Primary `tau` | **$10/MWh** | 90th percentile of nonzero 2024 RTORPA (quantile-based) |
| Secondary `tau` | **$1/MWh** | higher-power check; "any material adder" |
| Round-dollar `tau` (Stage B) | $25/MWh | round level near nonzero-q95 ($20) |
| Primary `h` | **6 intervals = 30 min** | measured persistence AP: h=1 → 0.909, h=3 → 0.754, h=6 → 0.584, h=12 → 0.293. h=1 is near-trivial |
| Stage B `h` grid | {1, 3, 6, 12} | 5/15/30/60 min ahead |
| Train window | 2024-05-23 → 2024-09-30 | starts at earliest date with any T3 coverage |
| Test window | 2024-10-01 → 2024-12-31 | later in time; contains scarcity events |
| Primary metric | average precision (PR-AUC) | rare positive class |
| Secondary | recall at 5 alarms/week | operationally meaningful |
| Diagnostic only | ROC-AUC | flattered by this class balance |
| Seed | 20261108 | all models, all bootstraps |
| Tuning budget | identical grid + `TimeSeriesSplit(3)` per tier | nothing differs across tiers but information |
| Uncertainty | paired block bootstrap, 24 h blocks, 500 draws | spikes cluster in time |

Measured positive counts at the primary `(tau, h)`: **train 65, test 41**; base rates
0.00172 and 0.00155. These are small. Stage A is labelled **preliminary** for that reason.

## Results to report — every cell, not the best one

1. PR-AUC with base rate and lift for T0, T1, T2, T3 × {logistic regression, random forest}.
2. The persistence baseline (current adder as the score).
3. The three headline gaps **T2−T0**, **T3−T0**, **T2−T3**, each with a 95% interval.
4. The T1-relative gaps **T2−T1** and **T3−T1**. Reported because T2 and T3 are *built on
   T1* (§2.2), so T1 is their true counterfactual; T0 here is price + calendar only.
5. Validity checks: leak canary, shuffle control, in-sample monotonicity, alignment tests.
6. Both `tau` values above.

## Interpretation rules, fixed in advance

* A null result is an acceptable outcome and is reported as one.
* **"T2 ≈ T0" and "T2 > T0 but T3 ≈ T0" are different findings and will never be blurred.**
  The second is the more interesting result and the one expected: it would say the hidden
  data carries real short-horizon signal that the 60-day delay destroys.
* No tuning only the T2 model, no adding features until a gap appears, no switching
  metrics. Deviations from this file get written down in `docs/decisions.md` with reasons.

## Known limitations fixed in advance

* T0 is **price + calendar + adder history only**. ERCOT deletes public load, wind, solar
  and weather after 5–31 days (`docs/data_availability.md`), so a historical T0 of the
  originally specified breadth is not constructible from free data. This makes T2−T0 an
  **upper bound on the information gap**; T2−T1 is the conservative version. Stated
  wherever the gaps are quoted.
* T2/T3 disclosure features are 15-minute quantities (ERCOT publishes 96 intervals/day,
  not 288), aligned onto the 5-minute target grid using only blocks that provably
  completed before the prediction time. T2 is therefore conservative, never inflated.
* Single ISO, single target, one pre-change regime, ~7 months.
