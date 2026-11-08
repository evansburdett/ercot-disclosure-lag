# Measuring the Information Value of ERCOT's 60-Day Disclosure Lag

COMP 5630/6630, Auburn University, Fall 2026 — Evan Burdett and Aubrey Foote.

## What this project asks

**How much predictive value is sitting behind ERCOT's 60-day disclosure lag?**

### The five-minute version, for readers new to power markets

ERCOT runs the electricity grid and market for most of Texas. Every few minutes it asks
every generator, "how much power will you sell, and at what price?", then picks the
cheapest combination that keeps the lights on. Those offers are commercially sensitive,
so ERCOT **hides them and publishes them 60 days later**.

In real time, outsiders see only aggregate numbers. Sixty days later they see everything.
So: *how much better could you forecast a price spike if you could see the hidden data —
and does the 60-day-old version still help?*

We measure this as a forecasting experiment with four nested **information tiers**:

| Tier | What the model may see | Available in real time? |
|---|---|---|
| **T0** | Public baseline: prices, adders, calendar | Yes |
| **T1** | T0 + public operational detail: reserves, online capacity, ramp headroom | Yes |
| **T2** | T1 + the confidential disclosure data, used as if available instantly | **No** — upper bound |
| **T3** | T1 + the same confidential data, lagged 60 days | Yes — the realistic case |

Three numbers are the point of the paper:

* **T2 − T0** — what the hidden information is worth in principle (the cost of the lag)
* **T3 − T0** — what a participant can actually capture today from public archives
* **T2 − T3** — how much value the 60-day delay destroys

### What we predict

ERCOT's **ORDC reserve price adder** (`RTORPA`, in $/MWh). When spare generating capacity
("operating reserves") gets tight, ERCOT adds a scarcity premium on top of the energy
price. We predict whether that adder will exceed a threshold `tau` a short time `h` ahead:

```
y(t) = 1 if RTORPA(t + h) > tau else 0
```

We predict the adder rather than the electricity price itself on purpose: the adder
reflects *system-wide* scarcity, while a local price also moves because of transmission
congestion, which would muddy the question.

## Quick start

```bash
python3 -m venv .venv && ./.venv/bin/python -m pip install -r requirements.txt
```

Download and reduce the confidential disclosure archive (resumable; safe to re-run):

```bash
./.venv/bin/python -m src.data.ingest_disclosure --start 2024-03-24 --end 2024-12-31
```

Run the whole study:

```bash
./.venv/bin/python run.py --config configs/stage_a.yaml
```

Run the tests (timestamp alignment and leakage — these guard the whole result):

```bash
./.venv/bin/python -m pytest tests/ -q
```

## Reading the results

Results land in `reports/results_<run>.csv`, validity checks in
`reports/validity_<run>.json`, figures in `reports/figures/`.

**Always read PR-AUC next to the base rate.** Scarcity is rare — the base rate here is
about 0.0016, i.e. roughly 1 interval in 640. A PR-AUC of 0.2 at that base rate is over
100× better than guessing, even though 0.2 "sounds low". The `lift_over_base` column does
that division for you. ROC-AUC is reported only as a diagnostic because this class
balance flatters it.

## Layout

```
configs/      every number the study depends on (no magic numbers in modules)
src/data/     ERCOT download + reduce-at-ingest
src/features/ the four information tiers, with the leakage rules
src/models/   model fitting, identical budget per tier
src/eval/     metrics, bootstrap intervals, validity checks
tests/        timestamp alignment and leakage tests
docs/         data availability, decisions, preregistration, feature provenance
reports/      results tables and figures
paper/        the written report
data/         gitignored; regenerate with the ingest command
```

## Four things that surprised us, and shaped the whole design

1. **ERCOT's "public" real-time data is not archivally public.** It is deleted after
   5–31 days. The ORDC adder vanishes after 5.5 days. Multi-year history exists only in
   separate annual archive products — or behind a credentialed API.
   See [`docs/data_availability.md`](docs/data_availability.md).
2. **The confidential data is easier to get than the public data.** The 60-day disclosure
   has 959 days of free archive depth; the real-time series it must be compared against
   has 5–31 days. ERCOT archives what it reveals late and discards what it reveals
   immediately.
3. **The disclosure is published at 15-minute cadence, not 5-minute.** ERCOT samples one
   SCED run per settlement interval (96/day, not 288), so T2/T3 features are coarser than
   the target and must be aligned with care.
4. **The trivial baseline is very hard to beat, and it is not a fixed bar.** Scoring each
   interval by the adder's *current* value reaches PR-AUC 0.53-0.56 on the test window —
   but only 0.14 in May and 0.80 in November. A large share of short-horizon scarcity
   "prediction" is autocorrelation, and any study of this kind that omits a persistence
   baseline will overstate what its models achieve.

Methodological choices and their reasons are in [`docs/decisions.md`](docs/decisions.md).
What was fixed before any model was fitted is in
[`docs/preregistration.md`](docs/preregistration.md).
