"""wob_testing: Empirical courtroom & multi-repo literature harness for wob_human_physiology."""

from wob_testing.compiler import collect_observations, compile_candidate_priors
from wob_testing.report import build_literature_catalog, generate_markdown_report
from wob_testing.runner import PaperRunOutcome, run_literature_suite
from wob_testing.schema import discover_paper_dirs, lint_paper_dir, lint_suite

__all__ = [
    "PaperRunOutcome",
    "build_literature_catalog",
    "collect_observations",
    "compile_candidate_priors",
    "discover_paper_dirs",
    "generate_markdown_report",
    "lint_paper_dir",
    "lint_suite",
    "run_literature_suite",
]
