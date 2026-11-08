# Written report (due 2026-12-10)

**The instructor's LaTeX template is not in this repository yet.** `report_skeleton.tex`
below is a NeurIPS-style stand-in with exactly the required section structure, so the
prose can be written now and pasted into the real template when it arrives. Drop the
template in this folder as `template.tex` and the content transfers section for section.

Section mapping, per the project specification:

| Section | Content | Where the material lives |
|---|---|---|
| Abstract | question, four-tier ablation, headline result with uncertainty, one-sentence implication | `reports/results_*.csv`, `reports/validity_*.json` |
| 1 Introduction | what ERCOT is, why scarcity pricing matters, the 60-day lag, contributions | `README.md` |
| 2 Related Work | Brown et al. (2025); Brown, Eckert & Lin (2018); Hortaçsu & Puller; spike-forecasting literature | **to write — every citation must be verified against the actual paper** |
| 3 Method | label definition and the (τ, h) choice, four tiers, model sequence, evaluation protocol, structural break | `docs/decisions.md`, `docs/preregistration.md`, `docs/feature_provenance.md` |
| 4 Experiment | data and window, EDA, tier comparison with intervals, (τ, h) grid, validity checks, feature importance | `reports/figures/`, `reports/results_*.csv` |
| 5 Conclusion | the three gaps, implications for disclosure policy, limitations, future work | `docs/decisions.md` |

## Still to do before the report

- Obtain the instructor's template.
- **Verify every citation against the actual paper.** Do not invent authors, years, venues
  or page numbers.
- Stage B: extend across the January 2025 ORDC change, full (τ, h) grid, decision tree and
  MLP, permutation importance on the T2 model, uncertainty on every grid cell.
