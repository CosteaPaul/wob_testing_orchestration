"""Unit tests for the static evidence site generator and MC commit provenance tracking."""

import json
from pathlib import Path
import yaml

from wob_testing.cli import main as wob_lit_main
from wob_testing.site import classify_concept


def _make_dist_paper(base_dir: Path, paper_id: str) -> Path:
    pdir = base_dir / "papers" / paper_id
    pdir.mkdir(parents=True)
    (pdir / "paper.md").write_text(
        f"# {paper_id}\n\n## Verbatim Abstract\n\nSynthetic abstract.\n",
        encoding="utf-8",
    )
    meta = {
        "paper_id": paper_id,
        "title": "Synthetic VO2max & Mito Study",
        "authors": "Smith A",
        "year": 2025,
        "journal": "J Appl Physiol",
        "doi": "10.1000/synth",
        "url": "https://doi.org/10.1000/synth",
        "human_verified": True,
        "source_evidence": {"kind": "primary_dataset", "locator": "Participant file, baseline"},
        "parameters": {
            "vo2_fold": {
                "model_params": ["VO2_max_scale"],
                "reported_value": 1.10,
                "reported_se": 0.02,
                "unit": "fold_change",
                "confidence_interval": [1.02, 1.18],
                "description": "VO2max fold",
            }
        },
    }
    (pdir / "numbers.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf-8")
    (pdir / "test_paper.py").write_text(
        "def run_checks(r=None):\n"
        "    return [{'paper_id': 'smith_2025_mc', 'param_key': 'vo2_fold', "
        "'model_param': 'Dynamic(adaptation.ant): VO2_max_scale_fold', "
        "'model_value': 1.11, 'reported_value': 1.10, 'reported_se': 0.02, "
        "'ci_min': 1.02, 'ci_max': 1.18, 'unit': 'fold_change', 'passed': True}]\n"
        "def run_distributional_checks():\n"
        "    return {'paper_id': 'smith_2025_mc', 'passed': True, 'arms': {"
        "'vo2_fold': {'mc_mean': 1.11, 'mc_ci95_lo': 1.03, 'mc_ci95_hi': 1.19, "
        "'emp_mean': 1.10, 'emp_sd': 0.04, 'contained_mass': 0.96, 'passed': True}}}\n",
        encoding="utf-8",
    )
    return pdir


def test_classify_concept_domains():
    assert classify_concept("Prior(VO2max_rel, M, elite)") == "priors"
    assert classify_concept("Dynamic(adaptation.ant): Dohlmann_6wk_VO2_max_scale_fold") == "vo2max"
    assert classify_concept("Dynamic(adaptation.ant): Dohlmann_6wk_legs_Vv_mito_fold") == "mitochondria"
    assert classify_concept("Dynamic: % drop in [B_lactate] post-training") == "lactate-power"
    assert (
        classify_concept("Dynamic: % drop in [B_lactate] post-training at same absolute 65% pre-VO2peak power")
        == "lactate-power"
    )
    assert classify_concept("M_legs_Slow_A_CSA") == "hypertrophy"
    assert classify_concept("H_HR_max") == "cardiac"
    assert classify_concept("[M_Fast_PCr] + [M_Fast_Cr]") == "acute-bioenergetics"
    assert classify_concept("sleep_deprivation_glycogen") == "sleep-recovery"


def test_site_generation_and_mc_commit_tracking(tmp_path: Path):
    lit_root = tmp_path / "lit"
    _make_dist_paper(lit_root, "smith_2025_mc")

    # 1. Forced MC run at model commit aaa1111
    site_mc = tmp_path / "site_mc"
    dist_json = tmp_path / "dist.json"
    rc = wob_lit_main([
        "run", str(lit_root),
        "--distributional",
        "--distributional-report", str(dist_json),
        "--site-dir", str(site_mc),
        "--model-commit", "aaa111122223333",
        "--lit-commit", "lit999988887777",
    ])
    assert rc == 0
    assert (site_mc / "index.html").is_file()
    assert (site_mc / "evidence.html").is_file()
    assert (site_mc / "distributional.html").is_file()
    assert (site_mc / "data" / "site_data.json").is_file()
    # Without a model-owned index.html, build_site writes a minimal redirect to evidence.html
    home_html = (site_mc / "index.html").read_text(encoding="utf-8")
    assert "./evidence.html" in home_html
    assert "webofbees.com" not in home_html
    ev_html = (site_mc / "evidence.html").read_text(encoding="utf-8")
    assert "Guide &amp; Overview" not in ev_html
    site_data = json.loads((site_mc / "data" / "site_data.json").read_text(encoding="utf-8"))
    assert site_data["meta"]["model_commit"] == "aaa111122223333"
    assert len(site_data["concepts"]) > 0
    dist_payload = json.loads((site_mc / "data" / "distributional.json").read_text(encoding="utf-8"))
    assert dist_payload["model_commit"] == "aaa111122223333"
    assert dist_payload["lit_commit"] == "lit999988887777"
    assert dist_payload["total_distributional_papers"] == 1
    assert dist_payload["passed_count"] == 1

    # 2. Fast push on newer model commit bbb2222 carrying forward prior MC results
    site_fast = tmp_path / "site_fast"
    sc_path = tmp_path / "scorecard.json"
    cat_path = tmp_path / "catalog.json"
    rc2 = wob_lit_main([
        "run", str(lit_root),
        "--scorecard", str(sc_path),
        "--catalog", str(cat_path),
        "--distributional-cache", str(dist_json),
        "--site-dir", str(site_fast),
        "--model-commit", "bbb222233334444",
        "--lit-commit", "lit999988887777",
    ])
    assert rc2 == 0
    sc_fast = json.loads((site_fast / "data" / "scorecard.json").read_text(encoding="utf-8"))
    dist_fast = json.loads((site_fast / "data" / "distributional.json").read_text(encoding="utf-8"))
    assert sc_fast["model_commit"] == "bbb222233334444"
    assert sc_fast["distributional_included"] is False
    # Carried-forward MC report still records the earlier model commit it was built against
    assert dist_fast["model_commit"] == "aaa111122223333"
    assert "aaa111122223333" in (site_fast / "distributional.html").read_text(encoding="utf-8")

    # 3. Standalone build-site preserves a model-owned index.html and wires nav + optional CTA
    site_standalone = tmp_path / "site_standalone"
    site_standalone.mkdir()
    custom_home = "<!DOCTYPE html><html><body>Custom model landing page</body></html>"
    (site_standalone / "index.html").write_text(custom_home, encoding="utf-8")
    rc3 = wob_lit_main([
        "build-site",
        "--scorecard", str(sc_path),
        "--catalog", str(cat_path),
        "--distributional-report", str(dist_json),
        "--out-dir", str(site_standalone),
        "--cta-url", "https://example.com/app",
        "--cta-label", "Launch App ↗",
    ])
    assert rc3 == 0
    assert (site_standalone / "index.html").read_text(encoding="utf-8") == custom_home
    assert (site_standalone / "evidence.html").is_file()
    assert (site_standalone / "distributional.html").is_file()
    ev_custom = (site_standalone / "evidence.html").read_text(encoding="utf-8")
    assert "Guide &amp; Overview" in ev_custom
    assert 'href="https://example.com/app"' in ev_custom
    assert "Launch App ↗" in ev_custom
