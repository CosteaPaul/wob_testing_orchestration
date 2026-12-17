# Empirical Testing & Prior Governance (`wob_testing_orchestration`)

## 1. Strict `<paper_id>/` Isolation Rule
Every paper lives inside `papers/<paper_id>/` in its literature repository and contains only:
- `paper.md`: Full citation, `## Verbatim Abstract`, and physiological notes.
- `numbers.yaml`: Quantitative reported values, SEs, pass confidence intervals, optional `observations`, `cohort_baseline`, `training_program(s)`, `individual_participants`, `study_quality`, and optional `model_discrepancy`.
- `test_paper.py`: `run_checks(r=None)`, optional `run_structural_checks(r=None)`, and optional `run_distributional_checks()`.
- Optional `view_paper.py`: Paper-specific Marimo interactive notebook.

No `.pdf`, binary images, `.ant` models, or `priors.yaml` files are permitted in literature repositories.

## 2. Study Quality Rubric (`study_quality.confidence`)
- `standard` (weight `1.0`): Clean experimental methodology, verified units, physiological measurement assay.
- `low` (weight `0.25`): Small/noisy sample, indirect surrogate assay, or protocol confounders.
- `trash` (weight `0.0`): Contradictory/corrupted data or severe unmodeled confounders; retained as a documented cautionary record but excluded from prior pooling.

## 3. Open Model Discrepancies (`model_discrepancy`)
When a verified, high-quality paper genuinely breaks the current `wob_human_physiology` ODEs:
- **Never** reject the paper from `wob_literature`, and **never** widen CIs to fake a pass.
- Record `model_discrepancy: {status: "open", notes: "..."}` in `numbers.yaml`.
- `wob-lit run` tracks it under **Open Compression Targets** on the scorecard without failing literature CI, and flags **`RESOLVED!`** as soon as a future `wob_human_physiology` release compresses the underlying mechanism.

Use `model_discrepancy: {status: "deferred", notes: "..."}` when a study is
temporarily not comparable to the model's declared resolution. Deferred papers
remain in the literature pack and reports, but `wob-lit run` skips their checks
and `wob-lit compile-priors` excludes their observations until the mapping is
resolved. This is not a judgment on study quality.
