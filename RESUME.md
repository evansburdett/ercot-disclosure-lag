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

## WHERE IT STOPPED (usage limit, 2026-11-08)

### Stage B: run COMPLETE, written up, one piece pending

`reports/results_stage_b.csv`, `gaps_stage_b.csv`, `validity_stage_b.json` and
`STAGE_B_RESULTS.md` are all written, plus three grid heatmaps. The report's Experiment
section is written from them.

**Headline:** the preregistered analysis is inconclusive, and the report says so. The
random forest (the preregistered gap model) scores 0.316 on T0 but 0.255 on T2 — it gets
*worse* with more information — so its tier gaps flip sign with the horizon. Logistic
regression on the same features is monotone as hypothesised (T0 0.204, T1 0.357,
T2 0.412, T3 0.390) and beats persistence (0.199), which nothing managed in Stage A.

### The one job still running when the limit hit

`python -m src.eval.lr_gaps` — logistic-regression tier gaps across all 16 cells, plus a
regime-aware leak canary. It was started in the background and may well have finished on
its own. Check:

```bash
ls -la reports/results_stage_b_lr.csv reports/gaps_stage_b_lr.csv reports/validity_stage_b_lr.json
```

If those files are missing or truncated, just run it again (~15 min, nothing is cached
mid-run):

```bash
./.venv/bin/python -m src.eval.lr_gaps
```

### Then three things finish the report

1. **Fill two `FILL` markers in `paper/report.tex`** — search for `[FILL`. One needs the
   logistic-regression gap intervals from `gaps_stage_b_lr.csv`; the other needs the
   `scale_free_ratio` value from `validity_stage_b_lr.json` (it should be near 1.0; if it
   is, the leak canary passes and the 0.808 raw-adder reading is explained by the
   regime-dependent threshold, exactly as the text argues).
2. **Write Section 5, Conclusion.** The stub lists its planned content. The key points to
   land: the three gaps and their uncertainty; that the result is model-dependent and
   therefore weak evidence; the comparison with Brown et al. (2025), whose finding that
   firm-specific information adds little beyond aggregate market-level variables is
   structurally the same shape as our T2 − T1 null; and the limitations already listed.
3. **Rebuild the artifacts:**

```bash
cd paper && latexmk -pdf report.tex && cd ..
./.venv/bin/python -m src.eval.deck_data
make deck
```

Note the Nov 10 deck still shows **Stage A** numbers. That is correct for the talk — Stage A
is the preliminary pilot result and the deck is labelled as such. Only rebuild it from
Stage B if you want the talk to carry the full-study numbers instead.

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
