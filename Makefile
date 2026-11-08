# One command reproduces the study:  make all
#
# Nothing here needs ERCOT credentials. Every download is cached under data/, so
# re-running is cheap and never re-downloads.

PY       := ./.venv/bin/python
START    := 2024-03-24
END      := 2024-12-31
PPTX_SKILL ?= $(HOME)/Library/Application Support/Claude/local-agent-mode-sessions/skills-plugin/9e4ea4e8-b631-4d68-8aad-21a7bdca1640/554f3ed8-d702-438f-9739-5c8fdfe13b1c/skills/pptx

.PHONY: all setup availability ingest test run figures deck clean-reports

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

## Standalone figures that do not depend on a model run.
figures:
	$(PY) -m src.eval.standalone_figures

## Build the PowerPoint deck from the results files.
deck:
	$(PY) -m src.eval.deck_data
	PPTX_SKILL="$(PPTX_SKILL)" NODE_PATH="$(PWD)/node_modules" node scripts/build_deck.js

## Remove generated results and figures (keeps the cached downloads).
clean-reports:
	rm -f reports/results_*.csv reports/validity_*.json reports/deck_data.json
	rm -f reports/figures/*.png reports/*.pptx
