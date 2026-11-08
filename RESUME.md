# Where this project stands, and how to pick it up

Last updated 2026-11-08. Written so the work can resume cleanly after any interruption.
Everything below is committed to git; nothing important lives only in a chat window.

## Deadlines

| Deliverable | Due | Status |
|---|---|---|
| Presentation | **Nov 10** | **DONE** — `reports/ERCOT_disclosure_lag_presentation.pptx` |
| Written report | **Dec 10** | skeleton only — `paper/` (needs the instructor's LaTeX template) |

## Stage A — complete

Headline, replicated at both preregistered thresholds:

| | T2 − T0 | T3 − T0 |
|---|---|---|
| tau = $10 | **[+0.005, +0.374]** clears zero | [−0.005, +0.134] includes zero |
| tau = $1 | **[+0.031, +0.288]** clears zero | [−0.010, +0.161] includes zero |

Caveats that travel with it: T2 − T3 includes zero (so "the delay destroys it" is likely,
not settled); T2 − T1 includes zero (the gain is over the *basic* public baseline, not
over public data that already has reserves); and **no tier beats the persistence
baseline** (0.529 vs best 0.140).

Reproduce: `make run` → `reports/results_stage_a_pilot.csv`, `..._tau1.csv`,
`reports/STAGE_A_RESULTS.md`.

## Stage B — in progress

Preregistered and committed **before** any Stage B fitting: see the Stage B section of
`docs/preregistration.md`. Window 2024-05-23 → 2025-12-04; train and tune entirely before
the January 2025 ORDC change, test entirely after it; per-regime quantile thresholds;
16-cell (tau, h) grid; all four models.

### What is already built

- `configs/stage_b.yaml` — the whole protocol
- `src/data/regimes.py` — per-regime thresholds across the ORDC change
- `src/models/mlp.py` — PyTorch MLP, sklearn-compatible, weighted loss for the rare class
- `run_grid.py` — the 16-cell grid, gaps with bootstrap intervals, validity checks,
  permutation importance on T2

### Data ingest — COMPLETE

All **620/620** operating days (2024-03-24 → 2025-12-04) are reduced to Parquet with
zero failures. Verify any time:

```bash
find data/processed/disclosure -name '*.parquet' | wc -l     # expect 620
```

The ingest is resumable and idempotent, so re-running it is harmless:

```bash
./.venv/bin/python -m src.data.ingest_disclosure --start 2024-03-24 --end 2025-12-04
```

### Stage B run — LAUNCHED 2026-11-08

```bash
./.venv/bin/python run_grid.py --config configs/stage_b.yaml
```

16 grid cells × 4 tiers × 4 models, roughly 1.5–2 hours on this machine. It writes three
files; if they exist and are recent, the run finished:

- `reports/results_stage_b.csv`
- `reports/gaps_stage_b.csv`
- `reports/validity_stage_b.json`

If it was interrupted, just run it again — nothing is cached mid-run, so it restarts from
the beginning, but the expensive part (the data) is already on disk. To get a result
faster, trim it:

```bash
./.venv/bin/python run_grid.py --models logistic_regression,random_forest --skip-importance
```

### Then turn it into deliverables

```bash
./.venv/bin/python -m src.eval.stage_b_report   # STAGE_B_RESULTS.md + three grid heatmaps
./.venv/bin/python -m src.eval.deck_data        # refresh deck data
make deck                                       # rebuild the PowerPoint
```

### Two things to check in the Stage B output

Both looked wrong in a smoke test that had only 8 test positives, so they may well be
fine at the real 150 — but confirm rather than assume:

1. **Leak canary** should be near 1.0. It read 0.37 in the smoke run.
2. **Decision tree** returned exactly the base rate (lift 1.0x) in every tier, i.e. a
   useless ranking. If that persists with real positive counts, the tree is degenerate
   and should be reported as such rather than quietly dropped.

## STATUS: Stage A and Stage B both complete; report written

### Stage B result

The preregistered analysis (random-forest gap model) is **inconclusive and reported as
such**: its gaps flip sign with the horizon because the forest degrades as features are
added (T0 0.316 vs T2 0.255 at the reference cell).

A secondary logistic-regression analysis, disclosed as post-hoc, is coherent:

| gap | cells clearing zero | reference cell |
|---|---|---|
| T2 − T0 | 8/16 positive, 0 negative | [+0.118, +0.326] |
| T3 − T0 | 8/16 positive, 0 negative | [+0.077, +0.317] |
| T2 − T1 | 3/16 positive, 3/16 negative | [+0.013, +0.104] |
| T2 − T3 | **0/16 in either direction** | [−0.062, +0.091] |

**Headline: the hidden data is worth something, and essentially all of it is still there
sixty days later.** The quantity the study set out to measure — what the delay destroys —
is indistinguishable from zero everywhere.

**This reverses the Stage A pilot**, which found T2 − T0 positive and T3 − T0 null and so
read as "the delay destroys the value". That pilot had 41 test positives against 150
here; the asymmetry did not survive. The report says so explicitly.

Also established: models beat the persistence baseline only at h = 6 and h = 12 (8/16
cells), never at h = 1 or h = 3. The decision tree is degenerate in 51/64 cells. The leak
canary reads 0.808 on the raw adder because the label threshold is regime-dependent; in
scale-free form it reads **0.9968**, so the pipeline is sound.

### The written report — complete

`paper/report.tex` builds clean to PDF (`latexmk -pdf report.tex`, zero undefined
citations). All five sections written. Five references verified against publisher records.

### Deliverables — both rebuilt around Stage B

`reports/ERCOT_disclosure_lag_presentation.pptx` — **12 slides, Stage B**. Validates
clean, geometry audited, no stretched images. Its narrative centre is slide 9, "The two
models disagree, and that is the result": the preregistered random forest side by side
with the logistic regression, and an honest explanation of why we report the inconclusive
preregistered answer first. Slide 12 states the correction to our own pilot.

The Stage A generator is preserved at `scripts/build_deck_stage_a.js` if the pilot deck
is ever needed again.

Rebuild either with:

```bash
./.venv/bin/python -m src.eval.deck_data_b   # Stage B numbers -> reports/deck_data_stage_b.json
make deck
```

## Things a newcomer will otherwise trip over

1. **No ERCOT credentials are needed anywhere.** An early version thought they were. The
   target lives in a free annual archive, RTID 13231. See `docs/data_availability.md`.
2. **RTID 13231 serves two different products.** Only
   `RTM_ORDC_REL_DPLY_PRC_ADDR_RSRV_*` contains `RTORPA`; the renamed
   `HIST_RT_SCED_PRC_ADDR_*` does not, and its 2025 file is empty. The ingest pins the
   prefix so a rename fails loudly.
3. **The disclosure is 15-minute, not 5-minute** (96 intervals/day, not 288).
4. **Always read PR-AUC next to the base rate.** No-skill here is ~0.0016, not 0.5.
5. **The persistence baseline is strong and variable** — 0.14 in May 2024, 0.80 in
   November. Any model comparison that omits it will look better than it is.
6. `node_modules/` belongs to the slide generator only (pptxgenjs). `make deck` sets
   `NODE_PATH` itself.

## Still outstanding

- The instructor's LaTeX template for the Dec 10 report.
- Stage B run and write-up.
- Related Work: every citation must be verified against the actual paper.
