> **🐝 Want to play around with the models in your browser (no setup needed)? Check out [webofbees.com](https://webofbees.com)** — run the live [Adaptation Apps](https://webofbees.com/adaptations/) or spin up a live Marimo sandbox with your own AI.

# `wob_testing_orchestration`

The **Empirical Referee & Multi-Repo Literature Harness (`wob-lit`)** for [`wob_human_physiology`](https://github.com/CosteaPaul/wob_human_physiology).

## Why This Exists

Separating the mechanistic ODEs (`wob_human_physiology`), the referee rules (`wob_testing_orchestration`), and the empirical paper packs (`wob_literature`, plus any domain-specific `wob_lit_*` packs) enforces scientific honesty via repository boundaries:

1. **Literature PRs cannot alter `models/*.ant` or `models/priors.yaml`:** Debates over study extraction, sample sizes, biopsy assays, or `study_quality` (`standard` / `low` / `trash`) stay inside literature repos.
2. **Model PRs cannot quietly relax `numbers.yaml` confidence intervals:** `wob-lit` evaluates `wob_human_physiology` across `1..N` pinned literature packs and tracks **Passing**, **Newly Resolved**, **Open Compression Targets**, and **Regressions**.
3. ** Scales cleanly to 100k+ papers:** Enforces strict text-only `<paper_id>/` isolation (blocking `.pdf`, binary, and oversized files) and compiles compact `literature_catalog.json` indexes and deliberate candidate `priors.yaml` artifacts.

Paper status includes quantitative and structural checks. Unexpected exceptions are
regressions even for a paper with a known discrepancy; an assertion failure on a known
open target remains open. Papers marked `model_discrepancy.status: deferred` remain in
the catalog but are skipped by the runner and prior compiler. Distributional checks
run only with `--distributional`. Both scoring and candidate prior compilation
require `source_evidence: {kind: full_text, locator: "Table 2"}` in `numbers.yaml`.
This attests to an extraction from the complete paper, including documented
prior extractions. Use `primary_dataset` only for original data releases, not
article abstracts. A DOI or `human_verified` alone is not evidence of full text.
Catalogs are optional generated reports, not model inputs.
Open-target tracking is currently paper-level: inspect its failed checks and errors
for additional failures rather than assuming they were all previously known.

## CLI Usage (`wob-lit`)

```bash
# 1. Lint schema, folder structure, and anti-bloat rules across 1..N literature repos:
wob-lit lint ../wob_literature

# 2. Run checks against the installed wob-human-physiology and generate REPORT.md + scorecard:
wob-lit run ../wob_literature \
  --report ../wob_literature/REPORT.md \
  --scorecard ./scorecard.json \
  --catalog ./literature_catalog.json

# 3. Run including Monte Carlo PIT Kolmogorov-Smirnov calibration suites & static Pages site:
wob-lit run ../wob_literature \
  --distributional \
  --distributional-report ./distributional.json \
  --site-dir ./_site

# 4. Rebuild static HTML evidence site from existing JSON artifacts:
wob-lit build-site \
  --scorecard ./scorecard.json \
  --catalog ./literature_catalog.json \
  --distributional-report ./distributional.json \
  --out-dir ./_site

# 5. Deliberately compile a candidate priors.yaml for human inspection (never automatic!):
wob-lit compile-priors ../wob_literature --out ./candidate_priors.yaml
```

## License

Copyright © Paul Costea (`CosteaPaul`).

Licensed under the **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)** — see [`LICENSE`](./LICENSE). For commercial licensing inquiries, contact Paul Costea via [GitHub (`@CosteaPaul`)](https://github.com/CosteaPaul). See [`CONTRIBUTING.md`](./CONTRIBUTING.md) for contributor licensing terms.

