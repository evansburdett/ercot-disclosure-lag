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

### The one thing that must finish first

The 2025 disclosure ingest. It is **resumable and idempotent** — just re-run it:

```bash
./.venv/bin/python -m src.data.ingest_disclosure --start 2025-01-01 --end 2025-12-04
```

Check progress at any time:

```bash
find data/processed/disclosure -name '*.parquet' | wc -l     # target: 620
```

620 = operating days 2024-03-24 → 2025-12-04. Roughly 11.7 MB per day downloaded, about
4 GB in total for 2025; 52 GB was free when this started.

### Then run Stage B

```bash
./.venv/bin/python run_grid.py --config configs/stage_b.yaml
```

Expect this to take a while: 16 cells × 4 tiers × 4 models. Hyperparameters are tuned
once per (tier, model) at the reference cell and reused, which is what keeps it
tractable. To get a result sooner, drop the slowest model or skip importance:

```bash
./.venv/bin/python run_grid.py --models logistic_regression,random_forest --skip-importance
```

Outputs: `reports/results_stage_b.csv`, `reports/gaps_stage_b.csv`,
`reports/validity_stage_b.json`.

### Then refresh the deliverables

```bash
./.venv/bin/python -m src.eval.deck_data      # results summary + deck data
make deck                                     # rebuild the PowerPoint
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
