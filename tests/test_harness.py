"""Unit tests for the `wob-lit` schema linter, discrepancy runner, catalog, and prior compiler."""

import json
from pathlib import Path
import yaml

from wob_testing.cli import main as wob_lit_main
from wob_testing.compiler import collect_observations
from wob_testing.report import generate_markdown_report
from wob_testing.runner import PaperRunOutcome
from wob_testing.schema import lint_paper_dir


def _make_paper(
    base_dir: Path,
    paper_id: str,
    passed: bool = True,
    open_discrepancy: bool = False,
    deferred: bool = False,
) -> Path:
    pdir = base_dir / "papers" / paper_id
    pdir.mkdir(parents=True)
    (pdir / "paper.md").write_text(
        f"# {paper_id}\n\n## Verbatim Abstract\n\nSynthetic test abstract.\n",
        encoding="utf-8",
    )
    meta = {
        "paper_id": paper_id,
        "title": f"Title {paper_id}",
        "authors": "Doe J",
        "year": 2025,
        "journal": "J Appl Physiol",
        "doi": "10.1000/test",
        "url": "https://doi.org/10.1000/test",
        "human_verified": True,
        "source_evidence": {"kind": "full_text", "locator": "Table 1"},
        "parameters": {
            "vo2_check": {
                "model_params": ["VO2max_rel"],
                "reported_value": 52.8,
                "reported_se": 1.2,
                "unit": "mL/kg/min",
                "confidence_interval": [45.0, 60.0],
                "description": "Synthetic check",
            }
        },
        "observations": [
            {
                "param": "VO2max_rel",
                "unit": "mL/kg/min",
                "mean": 52.5,
                "sd": 6.0,
                "n": 20,
                "stratum": {"sex": "M", "age_range": [20, 35], "fitness_z": 1.0},
            }
        ],
    }
    if open_discrepancy:
        meta["model_discrepancy"] = {"status": "open", "notes": "Known open mechanistic compression target"}
    if deferred:
        meta["model_discrepancy"] = {"status": "deferred", "notes": "Not currently comparable"}
    (pdir / "numbers.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")

    (pdir / "test_paper.py").write_text(
        "from wob_physio import resolve_prior\n"
        "def run_checks(r=None):\n"
        "    pr = resolve_prior('VO2max_rel', sex='M', age_yr=25, fitness_z=1.0)\n"
        f"    ok = {passed!r} and (pr is not None)\n"
        "    return [{'paper_id': 'x', 'param_key': 'vo2_check', 'model_param': 'VO2max_rel', "
        "'model_value': pr.mean, 'reported_value': 52.8, 'reported_se': 1.2, "
        "'ci_min': 45.0, 'ci_max': 60.0, 'unit': 'mL/kg/min', 'passed': ok}]\n",
        encoding="utf-8",
    )
    return pdir


def test_lint_allows_pdf_and_blocks_antimony_files(tmp_path: Path):
    pdir = _make_paper(tmp_path, "doe_2025_clean")
    assert lint_paper_dir(pdir, strict_abstract=True).ok

    (pdir / "fulltext.pdf").write_bytes(b"%PDF-1.4")
    (pdir / "hack.ant").write_text("model x() end", encoding="utf-8")
    res = lint_paper_dir(pdir)
    assert not res.ok
    assert len(res.errors) == 1
    assert "hack.ant" in res.errors[0]


def test_runner_distinguishes_open_discrepancy_vs_regression(tmp_path: Path):
    pack_a = tmp_path / "pack_a"
    pack_b = tmp_path / "pack_b"
    _make_paper(pack_a, "alpha_2025_pass", passed=True)
    _make_paper(pack_b, "beta_2025_open_target", passed=False, open_discrepancy=True)

    report_md = tmp_path / "REPORT.md"
    scorecard_json = tmp_path / "scorecard.json"
    catalog_json = tmp_path / "catalog.json"

    rc = wob_lit_main([
        "run", str(pack_a), str(pack_b),
        "--report", str(report_md),
        "--scorecard", str(scorecard_json),
        "--catalog", str(catalog_json),
    ])
    assert rc == 0
    sc = json.loads(scorecard_json.read_text(encoding="utf-8"))
    assert sc["counts"]["passed"] == 1
    assert sc["counts"]["open_discrepancy"] == 1
    assert sc["counts"]["regression"] == 0
    assert report_md.is_file() and "OPEN TARGET" in report_md.read_text(encoding="utf-8")
    assert len(json.loads(catalog_json.read_text(encoding="utf-8"))) == 2

    # Adding an unflagged failing paper triggers a non-zero regression exit code
    _make_paper(pack_b, "gamma_2025_broken", passed=False, open_discrepancy=False)
    rc_fail = wob_lit_main(["run", str(pack_a), str(pack_b)])
    assert rc_fail == 1


def test_deferred_paper_is_skipped_and_reported(tmp_path: Path):
    pdir = _make_paper(tmp_path, "doe_2025_deferred", passed=False, deferred=True)
    report = tmp_path / "REPORT.md"
    scorecard = tmp_path / "scorecard.json"

    assert wob_lit_main(["run", str(tmp_path), "--report", str(report), "--scorecard", str(scorecard)]) == 0
    result = json.loads(scorecard.read_text(encoding="utf-8"))
    assert result["counts"]["deferred"] == 1
    assert result["deferred_papers"] == ["doe_2025_deferred"]
    assert "DEFERRED" in report.read_text(encoding="utf-8")

    assert collect_observations([tmp_path]) == []


def test_missing_full_text_defers_even_verified_open_papers(tmp_path: Path):
    for i, evidence in enumerate([None, {"kind": "abstract", "locator": "Results"},
                                  {"kind": "full_text", "locator": " "}]):
        paper = _make_paper(tmp_path, f"pending_{i}", passed=False, open_discrepancy=True)
        path = paper / "numbers.yaml"
        meta = yaml.safe_load(path.read_text())
        meta["source_evidence"] = evidence
        path.write_text(yaml.safe_dump(meta))
        (paper / "test_paper.py").write_text("raise RuntimeError('must not execute')")
    score = tmp_path / "score.json"
    assert wob_lit_main(["run", str(tmp_path), "--scorecard", str(score)]) == 0
    assert json.loads(score.read_text())["counts"]["deferred"] == 3
    assert collect_observations([tmp_path]) == []


def test_report_orders_signed_misses_by_interval_width(tmp_path: Path):
    outcome = PaperRunOutcome("study", tmp_path, "regression", records=[
        dict(param_key="low", model_value=8, ci_min=10, ci_max=20, passed=False),
        dict(param_key="high", model_value=3, ci_min=1, ci_max=2, passed=False),
        dict(param_key="exact", model_value=2, ci_min=1, ci_max=1, passed=False),
        dict(param_key="contrast", model_value=0, criterion="positive", passed=False),
    ])
    report = generate_markdown_report([outcome])
    assert report.index("`high`") < report.index("`low`")
    assert "[10, 20] | -2 |  | 0.2 |" in report
    assert "[1, 2] | +1 |  | 1 |" in report
    assert "[1, 1] | +1 |  | n/a |" in report
    assert "positive | n/a" in report


def test_compile_candidate_priors_cli(tmp_path: Path):
    pack = tmp_path / "pack"
    _make_paper(pack, "doe_2025_obs", passed=True)
    out_yaml = tmp_path / "candidate_priors.yaml"

    rc = wob_lit_main(["compile-priors", str(pack), "--out", str(out_yaml)])
    assert rc == 0
    doc = yaml.safe_load(out_yaml.read_text(encoding="utf-8"))
    assert "paper_id" not in out_yaml.read_text(encoding="utf-8")
    leaf = doc["parameters"]["VO2max_rel"]["leaf_priors"][0]
    assert leaf["interval_95"][0] < leaf["mean"] < leaf["interval_95"][1]


def test_structural_failures_and_unexpected_errors_are_not_hidden(tmp_path: Path):
    pdir = _make_paper(tmp_path, "alpha_2025_structural")
    with (pdir / "test_paper.py").open("a", encoding="utf-8") as f:
        f.write("def run_structural_checks(r=None):\n    return [{'constraint_id': 'structure', 'passed': False}]\n")
    scorecard = tmp_path / "scorecard.json"
    assert wob_lit_main(["run", str(tmp_path), "--scorecard", str(scorecard)]) == 1
    assert json.loads(scorecard.read_text())["regressions"] == ["alpha_2025_structural"]

    meta_path = pdir / "numbers.yaml"
    meta = yaml.safe_load(meta_path.read_text())
    meta["model_discrepancy"] = {"status": "open", "notes": "Known failure"}
    meta_path.write_text(yaml.safe_dump(meta), encoding="utf-8")
    assert wob_lit_main(["run", str(tmp_path), "--scorecard", str(scorecard)]) == 0
    open_scorecard = json.loads(scorecard.read_text())
    assert open_scorecard["counts"]["open_discrepancy"] == 1
    assert open_scorecard["open_discrepancies"][0]["failed_structural_checks"] == ["structure"]

    with (pdir / "test_paper.py").open("a", encoding="utf-8") as f:
        f.write("def run_structural_checks(r=None):\n    raise KeyError('missing state')\n")
    assert wob_lit_main(["run", str(tmp_path), "--scorecard", str(scorecard)]) == 1
    assert json.loads(scorecard.read_text())["regressions"] == ["alpha_2025_structural"]


def test_distributional_assertion_changes_status_when_requested(tmp_path: Path):
    pdir = _make_paper(tmp_path, "alpha_2025_distribution")
    with (pdir / "test_paper.py").open("a", encoding="utf-8") as f:
        f.write("def run_distributional_checks():\n    raise AssertionError('PIT failed')\n")
    assert wob_lit_main(["run", str(tmp_path)]) == 0
    assert wob_lit_main(["run", str(tmp_path), "--distributional"]) == 1


def test_empty_structural_results_are_errors(tmp_path: Path):
    pdir = _make_paper(tmp_path, "alpha_2025_empty", open_discrepancy=True)
    with (pdir / "test_paper.py").open("a", encoding="utf-8") as f:
        f.write("def run_structural_checks(r=None):\n    return []\n")
    assert wob_lit_main(["run", str(tmp_path)]) == 1
