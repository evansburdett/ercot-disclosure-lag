# One command reproduces the study:  make all
#
# Nothing here needs ERCOT credentials. Every download is cached under data/, so
# re-running is cheap and never re-downloads.

PY       := ./.venv/bin/python
START    := 2024-03-24
END      := 2024-12-31
PPTX_SKILL ?= $(HOME)/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/9e4ea4e8-b631-4d68-8aad-21a7bdca1640/554f3ed8-d702-438f-9739-5c8fdfe13b1c/skills/pptx

.PHONY: all setup availability ingest test run figures deck clean-reports \
        ingest-dayahead ingest-dam audit-vintages stage-c deck-v2 check-deck

all: test ingest run deck

## Create the virtualenv and install Python dependencies.
setup:
	python3 -m venv .venv
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt

## Re-measure how much history ERCOT currently holds for each product we use.
availability:
	$(PY) -m src.data.check_availability

## Download and reduce the 60-day SCED disclosure. Resumable and idempotent.
ingest:
	$(PY) -m src.data.ingest_disclosure --start $(START) --end $(END)

## Timestamp alignment and leakage tests. These guard the whole result.
test:
	$(PY) -m pytest tests/ -q

## Both preregistered thresholds, both models, with bootstrap intervals.
run:
	$(PY) run.py --config configs/stage_a.yaml      --models logistic_regression,random_forest --n-boot 500
	$(PY) run.py --config configs/stage_a_tau1.yaml --models logistic_regression,random_forest --n-boot 500

## Every figure the talk and the report use, rebuilt from the saved results.
## None of these refits a model, so this is cheap and safe to re-run after a
## wording change.
figures:
	$(PY) -m src.eval.standalone_figures
	PYTHONPATH=. $(PY) scripts/tier_chart_stage_b.py
	$(PY) -m src.eval.stage_b_report
	$(PY) -m src.eval.stage_c_report
	$(PY) -m src.eval.bidding_figure

## Build the PowerPoint deck from the results files.
deck:
	$(PY) -m src.eval.deck_data
	PPTX_SKILL="$(PPTX_SKILL)" NODE_PATH="$(PWD)/node_modules" node scripts/build_deck.js

## ---------------------------------------------------------------------------
## Stage C: the day-ahead study. Needs ERCOT credentials in .env, because the
## forecast vintages and the DAM disclosure are not in the free annual archives.
## ---------------------------------------------------------------------------

## Pull the day-ahead forecast vintages published at or before the bid deadline.
ingest-dayahead:
	$(PY) -m src.data.ingest_dayahead

## Pull and reduce the 60-day DAM disclosure.
ingest-dam:
	$(PY) -m src.data.ingest_dam_disclosure

## Confirm every chosen forecast vintage predates the 10:00 bid deadline on D-1.
## This is the whole leakage control for Stage C, so it is audited, not asserted.
audit-vintages:
	PYTHONPATH=. $(PY) scripts/audit_vintages.py

## Fit the day-ahead grid, then the analyses that interpret it.
stage-c:
	$(PY) run_stage_c.py --config configs/stage_c.yaml
	$(PY) run_stage_c_importance.py --config configs/stage_c.yaml
	PYTHONPATH=. $(PY) scripts/stage_c_followups.py
	PYTHONPATH=. $(PY) scripts/bidding_structure.py
	$(PY) -m src.eval.stage_c_report
	$(PY) -m src.eval.bidding_figure

## Build the version 2 deck. Version 1 is the fallback for the talk and nothing
## in this target writes to it.
deck-v2:
	$(PY) -m src.eval.deck_data_c
	PPTX_SKILL="$(PPTX_SKILL)" NODE_PATH="$(PWD)/node_modules" node scripts/build_deck_v2.js
	$(PY) scripts/check_deck_layout.py reports/presentation_v2_NOV10.pptx

## Check a built deck for stretched pictures, overlapping shapes and anything
## running off the slide. There is no renderer on this machine, so this is how
## layout gets verified.
check-deck:
	$(PY) scripts/check_deck_layout.py reports/presentation_v2_NOV10.pptx

## Remove generated results and figures (keeps the cached downloads).
## The version 1 report and deck are frozen deliverables and are never removed
## here: they are the fallback for the talk. Only the regenerable files go.
clean-reports:
	rm -f reports/results_*.csv reports/validity_*.json reports/gaps_*.csv
	rm -f reports/deck_data*.json reports/importance_stage_c.json
	rm -f reports/canary_dilution_stage_c.json reports/bidding_structure.*
	rm -f reports/forecast_vintages.csv reports/STAGE_*_RESULTS.md
	rm -f reports/figures/*.png
	rm -f reports/ERCOT_disclosure_lag_presentation.pptx
	rm -f reports/presentation_v2_NOV10.pptx
