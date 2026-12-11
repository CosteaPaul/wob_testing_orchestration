"""Scorecard, Markdown report, and compact literature catalog builders."""

from datetime import datetime, timezone
import importlib.metadata
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from wob_testing.runner import PaperRunOutcome


def _physio_version() -> str:
    try:
        return importlib.metadata.version("wob-human-physiology")
    except importlib.metadata.PackageNotFoundError:
        return "local"


def build_scorecard(outcomes: Sequence[PaperRunOutcome]) -> Dict[str, Any]:
    counts = {"passed": 0, "resolved_discrepancy": 0, "open_discrepancy": 0, "regression": 0}
    for o in outcomes:
        counts[o.status] = counts.get(o.status, 0) + 1
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "wob_human_physiology_version": _physio_version(),
        "total_papers": len(outcomes),
        "counts": counts,
        "regressions": [o.paper_id for o in outcomes if o.status == "regression"],
        "open_discrepancies": [
            {
                "paper_id": o.paper_id,
                "note": o.discrepancy_note,
                "error": o.error_message,
                "failed_parameters": [r.get("param_key") or "unknown" for r in o.records if not r.get("passed", False)],
                "failed_structural_checks": [
                    r.get("constraint_id") or "unknown" for r in o.structural_records if not r.get("passed", False)
                ],
            }
            for o in outcomes
            if o.status == "open_discrepancy"
        ],
        "resolved_discrepancies": [o.paper_id for o in outcomes if o.status == "resolved_discrepancy"],
    }


def build_literature_catalog(outcomes: Sequence[PaperRunOutcome]) -> List[Dict[str, Any]]:
    """Build a compact JSON-serializable catalog across all papers (scales cleanly to 100k papers)."""
    catalog: List[Dict[str, Any]] = []
    for o in outcomes:
        m = o.meta
        sq = m.get("study_quality") or {}
        catalog.append({
            "paper_id": o.paper_id,
            "title": m.get("title"),
            "authors": m.get("authors"),
            "year": m.get("year"),
            "journal": m.get("journal"),
            "doi": m.get("doi"),
            "url": m.get("url"),
            "human_verified": bool(m.get("human_verified", False)),
            "study_quality": sq.get("confidence", "standard"),
            "status": o.status,
            "discrepancy_note": o.discrepancy_note,
            "records": [
                {
                    "param_key": r.get("param_key"),
                    "model_param": r.get("model_param"),
                    "model_value": r.get("model_value"),
                    "reported_value": r.get("reported_value"),
                    "ci": [r.get("ci_min"), r.get("ci_max")],
                    "unit": r.get("unit"),
                    "passed": bool(r.get("passed", False)),
                }
                for r in o.records
            ],
        })
    return catalog


def generate_markdown_report(
    outcomes: Sequence[PaperRunOutcome],
    output_path: Optional[Path] = None,
    paper_link_prefix: str = "./papers",
) -> str:
    """Compile Markdown confidence & discrepancy report across all evaluated papers."""
    sc = build_scorecard(outcomes)
    c = sc["counts"]

    lines = [
        "# Model vs. Literature Empirical Scorecard",
        "",
        f"Evaluated against `wob-human-physiology` (`{sc['wob_human_physiology_version']}`).",
        "",
        f"- **Total Papers:** `{sc['total_papers']}`",
        f"- **Passing:** `{c['passed'] + c['resolved_discrepancy']}` "
        f"(`{c['resolved_discrepancy']}` newly resolved discrepancies)",
        f"- **Tracked Open Compression Targets:** `{c['open_discrepancy']}`",
        f"- **Unexpected Regressions:** `{c['regression']}`",
        "- Distributional checks are optional (`--distributional`); their results are not detailed here.",
        "- Open-target status is paper-level and does not distinguish new failures within an already-open paper.",
        "",
        "## 1. Literature Sources & Validation Status",
        "",
        "| Paper | Citation | Study Quality | Human Verified | Status | Notes |",
        "| :--- | :--- | :---: | :---: | :---: | :--- |",
    ]

    badge_map = {
        "passed": "✅ PASS",
        "resolved_discrepancy": "🎉 RESOLVED",
        "open_discrepancy": "🎯 OPEN TARGET",
        "regression": "❌ REGRESSION",
    }

    for o in outcomes:
        m = o.meta
        hv = "✅" if m.get("human_verified") else "⏳"
        sq = (m.get("study_quality") or {}).get("confidence", "standard")
        failed_constraints = [
            str(sr.get("constraint_id", "unnamed structural check"))
            for sr in o.structural_records if not sr.get("passed", False)
        ]
        note = "; ".join(filter(None, (o.error_message, ", ".join(failed_constraints), o.discrepancy_note)))
        note_clean = str(note).replace("\n", " ").replace("|", "/")[:140]
        lines.append(
            f"| [`{o.paper_id}`]({paper_link_prefix}/{o.paper_id}/paper.md) "
            f"| {m.get('authors', '')} ({m.get('year', '')}), *{m.get('journal', '')}* "
            f"| `{sq}` | {hv} | {badge_map.get(o.status, o.status)} | {note_clean} |"
        )

    lines.extend([
        "",
        "## 2. Parameter & Cohort Interval Checks",
        "",
        "| Paper | Model Parameter | Model Value | Reported (± SE) | Pass Interval | Unit | Status |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ])

    for o in outcomes:
        for r in o.records:
            p_icon = "✅" if r.get("passed") else ("🎯" if o.status == "open_discrepancy" else "❌")
            se_str = f" ± {r['reported_se']}" if r.get("reported_se") is not None else ""
            mv = r.get("model_value")
            mv_str = f"{mv:.4g}" if isinstance(mv, (int, float)) else str(mv)
            lines.append(
                f"| `{o.paper_id}` | `{r.get('model_param', '')}` | `{mv_str}` "
                f"| `{r.get('reported_value', '')}{se_str}` "
                f"| `[{r.get('ci_min', '')}, {r.get('ci_max', '')}]` "
                f"| {r.get('unit', '')} | {p_icon} |"
            )

    if any(o.structural_records for o in outcomes):
        lines.extend([
            "",
            "## 3. Structural & Mechanistic Invariance Constraints",
            "",
            "| Paper | Constraint ID | Observed | Status |",
            "| :--- | :--- | :--- | :---: |",
        ])
        for o in outcomes:
            for sr in o.structural_records:
                p_icon = "✅" if sr.get("passed") else ("🎯" if o.status == "open_discrepancy" else "❌")
                obs = str(sr.get("observed", "")).replace("|", "/")
                lines.append(f"| `{o.paper_id}` | `{sr.get('constraint_id', '')}` | {obs} | {p_icon} |")

    text = "\n".join(lines) + "\n"
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text, encoding="utf-8")
    return text


def write_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
