# Where this project stands, and how to pick it up

Last updated 2026-11-09, late evening. Written so the work can resume cleanly after any
interruption. Everything below is committed to git; nothing important lives only in a
chat window.

## Deadlines

| Deliverable | Due | Status |
|---|---|---|
| Presentation | **Nov 10** | two decks ready, pick one on the day. See below. |
| Written report | **Dec 10, 11:59pm** | `paper/report_final.tex` -> Overleaf. 15 pts, pdf upload, **each member submits separately**. Template, 8-page target and the AI-authorship policy are in `docs/report_master_prompt.md`. |

## Which deck to present

Both are built and both pass the layout check.

| File | Slides | Covers |
|---|---|---|
| `reports/presentation_v1_NOV10.pptx` | 12 | the 30-minute study only. **Frozen fallback. Nothing writes to it.** |
| `reports/presentation_v2_NOV10.pptx` | 17 | both studies, and the mechanism behind the day-ahead null |

Version 2 is the better talk: it ends on an explanation rather than on a null. Version 1
is safe and shorter. Nothing in the build or in `make clean-reports` touches version 1.

## The three studies

**Stage A and B, thirty-minute horizon.** The hidden data carries short-horizon value
over a basic public baseline. T2 − T0 clears zero positively in 8 of 16 grid cells under
logistic regression and in none negatively, `[+0.118, +0.326]` at the reference cell.
T2 − T3 clears zero in no cell: the sixty-day-old version does just as well. The
preregistered model, the random forest, disagrees and gives an incoherent answer, and we
report that first because we committed to it.

**Stage C, day-ahead bid deadline.** Same target, same splits, same models. Only the
information set changes: everything must be knowable at 10:00 on D-1. All forty intervals
include zero.

**The day-ahead null is a limit of the estimator, not an absence of information.** Three
measurements, in `reports/validity_stage_c.json` and
`reports/canary_dilution_stage_c.json`:

- In sample the tiers separate 0.307, 0.497, 0.713. The confidential block adds more in
  sample than the whole public operational tier does.
- A feature that determines the label by construction scores 1.000 alone and 0.84 to 0.86
  once it sits among 113 others. About a seventh of a perfect signal is lost to dilution.
- Refitting with the confidential block scrambled in time scores 0.072 against 0.032 for
  the real thing. The hidden data is not inert, it is actively misleading.

**Why, from `reports/bidding_structure.csv`.** Predicting each confidential feature from
public forecasts over all 13,463 operating hours rather than 150 spike intervals. Within
one regime the coarse shape of the market is inferable: total capability 0.93, capacity
offered but not awarded 0.90, total awarded 0.86, and 18 of 41 features above 0.5. Across
the January 2025 change, 18 of 41 go to negative R squared. So the hidden data splits in
two and the halves fail for opposite reasons: what is inferable is redundant, and what is
not inferable does not persist. On that reading the sixty-day lag is not the binding
constraint.

## Reproducing it

```
make test            # 19 tests, all leakage and alignment guards
make ingest run      # Stages A and B, free data, no credentials
make stage-c         # the day-ahead study, needs ERCOT credentials in .env
make deck-v2         # version 2 deck, with the layout check
make check-deck      # layout check on its own
```

`make clean-reports` removes only regenerable files. It will not touch
`presentation_v1_NOV10.pptx`, `report_v1.tex` or `report_v1.pdf`.

## What is honestly unfinished

- **The instructor's LaTeX template never arrived.** The report uses our own stand-in
  with the required section structure, so the bodies transfer when it does.
- **The across-regime comparison conflates three things** we cannot separate: the ORDC
  rule change, a year of battery and solar buildout, and ordinary drift. The collapse is
  real; attributing it to the rule change specifically would overreach.
- **We tested the market, not the firm.** The disclosure was reduced to system-level
  aggregates at ingest for the memory budget, so "does a given trading entity bid
  consistently" is unasked and the archive supports asking it. This is the most promising
  next study.
- **One citation is only partly verified.** Brown et al. 2025 is behind a paywall our
  access does not reach. The report states only what their abstract says and says so
  explicitly. Worth confirming from a library copy before the December submission.
- **Decay rate is unmeasured.** If the obstacle is drift rather than secrecy, the useful
  quantity is how fast bidding behaviour loses its predictive content. Refitting at a
  sequence of lags would give a half-life to compare the sixty-day rule against.
