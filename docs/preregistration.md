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

---

## Amendment 1 — T0 widened (2026-11-08, before any Stage A tier model was fitted)

**What changed.** The original limitation above said a historical T0 of the specified
breadth was not constructible from free data. That was wrong, and a further sweep of
ERCOT's product catalogue found the missing pieces as free annual archives:

| Added to T0 | Product | RTID |
|---|---|---|
| hourly system load, wind generation, solar generation, net load | `ERCOT_<year>_Hourly_WindSolar_Output` | 13424 |
| day-ahead ancillary service clearing prices (REGUP/REGDN/RRS/NSPIN/ECRS) | `DAMASMCPC_<year>` | 13091 |
| day-ahead hub and load-zone prices (6 hubs, current and next hour) | `DAMLZHBSPP_<year>` | 13060 |

T0 is now calendar + real-time prices and adders + system load + wind + solar + net load
+ day-ahead energy and ancillary prices. That is materially what §2.1 specified; only
weather is still absent, and weather acts on this system mainly through load, wind and
solar, which are now present.

**Why this is a conservative amendment, not a favourable one.** A stronger T0 makes the
headline gaps **smaller** and the paper's claim **harder** to support. It cannot
manufacture a positive result; it can only destroy one. This is the direction an
amendment is allowed to go.

**Timing.** Made before any tier model was fitted on the Stage A window. The only prior
model run was a smoke test on 2024-05-23..2024-06-30 at `tau=0.001`, a wiring test whose
numbers are not the study result and are not reported as such.

**Unchanged.** Target, both `tau` values, `h`, the train/test split dates, the metric, the
tuning budget, the bootstrap procedure, and the list of results to report are all exactly
as fixed above.

---

## Amendment 2 — scale-robust features (2026-11-08, AFTER a first look at the test window)

**Disclosed in full because the timing is unfavourable.** Unlike Amendment 1, this change
was made *after* a first Stage A run had been scored on the test window. What that run
showed was not a tier gap but a **modelling failure**: every tier, at both thresholds,
scored well below the trivial persistence baseline.

| | persistence | best tier model |
|---|---|---|
| tau = $10 | 0.529 | 0.152 (T2 RF) |
| tau = $1 | 0.559 | 0.385 (T3 LR) |

A comparison between tiers that all lose to a one-variable rule measures noise, not
information, so this had to be fixed before any gap could be interpreted.

**Diagnosis, carried out on a validation split only.** Holding out September 2024 from
the training window and never touching Oct–Dec:

| features | persistence | RF bal. | RF plain | HistGB | LR bal. | LR plain |
|---|---|---|---|---|---|---|
| raw levels | 0.185 | 0.244 | 0.241 | 0.247 | 0.279 | 0.234 |
| trailing percentile | 0.185 | 0.346 | 0.285 | 0.297 | **0.389** | 0.322 |

On validation the models *do* beat persistence, and scale-robust features beat raw ones
across every learner. The cause is a level shift: training spikes reach $848/MWh in
August while the test window peaks near $163, so learners that split on absolute
thresholds transfer badly, whereas a rank-based score is immune.

**The change.** For every level feature, add its percentile rank within the trailing
7 days (2016 five-minute intervals, strictly backward-looking, no leakage). Nothing is
removed.

**Why it cannot manufacture a result.** The transform is applied **identically to all
four tiers**, including the confidential block. It changes what every model can express,
not what any tier knows, so it cannot create a gap between tiers. The tier nesting
T0 ⊂ T1 ⊂ T2 is preserved.

**Unchanged.** Target, both `tau` values, `h`, train/test split dates, metric, tuning
grid and budget, bootstrap procedure, and the list of results to report.

**Both sets of numbers are reported.** The pre-amendment results above are not discarded;
they appear in the write-up as evidence of the level-shift problem, which is itself a
finding about short-horizon scarcity forecasting.

---

## Amendment 3 — hyperparameter selection protocol (2026-11-08)

**What was fixed.** The preregistered protocol tuned each tier with
`TimeSeriesSplit(3)` forward-chaining CV on the training window. With 65 positives
(tau=$10) that leaves individual folds holding roughly a dozen positive intervals, and
average precision computed on a dozen positives is too noisy to select a hyperparameter.
The symptom was unambiguous and identical in every tier: the search chose `C = 0.01`,
the most heavily shrunk model in the grid, every single time — a model that loses badly
to a one-variable persistence rule.

**The change.** Hyperparameters are now chosen on a **single fixed held-out validation
month, September 2024**, carved from the end of the training window, with the winner
refitted on the whole training window. One block with ~39 positives is a far more stable
selection criterion than three folds with a dozen each.

**Why it cannot manufacture a result.** The validation month, the grid and the refit are
**identical for every tier and every model**. It changes how well each model is tuned,
not what any tier knows. The validation month is inside the training period and is never
the test window, which remains untouched at Oct–Dec 2024.

**What it does not fix.** Better tuning does not make the models beat persistence on the
Oct–Dec test window — see `decisions.md`, "The persistence baseline dominates". That
window is dominated by November's long, strongly autocorrelated scarcity episodes
(persistence PR-AUC 0.80 in that month alone). The amendment ensures the models are
competently tuned, so the finding is about information rather than about a broken search.

**Unchanged.** Target, both `tau` values, `h`, train/test split dates, metric, the grid
itself, the bootstrap procedure, and the list of results to report.
