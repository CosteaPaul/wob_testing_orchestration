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


def _sanitize_json(val: Any) -> Any:
    """Recursively convert values to compact JSON-safe primitives, omitting bulky raw sample arrays."""
    if val is None or isinstance(val, (bool, int, str)):
        return val
    if isinstance(val, float):
        if val != val or val in (float("inf"), float("-inf")):
            return None
        return round(val, 6)
    if hasattr(val, "item") and callable(val.item):
        return _sanitize_json(val.item())
    if isinstance(val, dict):
        out: Dict[str, Any] = {}
        for k, v in val.items():
            if str(k) in ("pit_values", "samples"):
                continue
            out[str(k)] = _sanitize_json(v)
        return out
    if isinstance(val, (list, tuple)):
        return [_sanitize_json(x) for x in val]
    return str(val)


def build_scorecard(
    outcomes: Sequence[PaperRunOutcome],
    *,
    model_commit: Optional[str] = None,
    model_repo: Optional[str] = None,
    lit_commit: Optional[str] = None,
    lit_repo: Optional[str] = None,
    distributional_included: bool = False,
) -> Dict[str, Any]:
    counts = {
        "passed": 0,
        "resolved_discrepancy": 0,
        "open_discrepancy": 0,
        "deferred": 0,
        "regression": 0,
    }
    for o in outcomes:
        counts[o.status] = counts.get(o.status, 0) + 1
    sc: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "wob_human_physiology_version": _physio_version(),
        "distributional_included": bool(distributional_included),
        "total_papers": len(outcomes),
        "counts": counts,
        "regressions": [o.paper_id for o in outcomes if o.status == "regression"],
        "deferred_papers": [o.paper_id for o in outcomes if o.status == "deferred"],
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
    if model_commit:
        sc["model_commit"] = model_commit
    if model_repo:
        sc["model_repo"] = model_repo
    if lit_commit:
        sc["lit_commit"] = lit_commit
    if lit_repo:
        sc["lit_repo"] = lit_repo
    return sc


def build_distributional_report(
    outcomes: Sequence[PaperRunOutcome],
    *,
    model_commit: Optional[str] = None,
    model_repo: Optional[str] = None,
    lit_commit: Optional[str] = None,
    lit_repo: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a compact JSON report of Monte Carlo / PIT-KS distributional checks with commit provenance."""
    papers: List[Dict[str, Any]] = []
    passed_count = 0
    failed_count = 0
    for o in outcomes:
        if not o.distributional_attempted and o.distributional_result is None:
            continue
        m = o.meta
        res = o.distributional_result
        err = o.distributional_error
        passed = err is None and res is not None and bool(res.get("passed", True))
        if passed:
            passed_count += 1
        else:
            failed_count += 1
        kind = "other"
        if isinstance(res, dict):
            if "arms" in res:
                kind = "mc_interval"
            elif "per_endpoint" in res or "post_pooled_ks_p" in res:
                kind = "pit_ks"
        papers.append({
            "paper_id": o.paper_id,
            "title": m.get("title"),
            "authors": m.get("authors"),
            "year": m.get("year"),
            "journal": m.get("journal"),
            "status": o.status,
            "passed": passed,
            "error": err,
            "kind": kind,
            "discrepancy_note": o.discrepancy_note,
            "result": _sanitize_json(res) if res is not None else None,
        })
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "wob_human_physiology_version": _physio_version(),
        "model_repo": model_repo,
        "model_commit": model_commit,
        "lit_repo": lit_repo,
        "lit_commit": lit_commit,
        "total_distributional_papers": len(papers),
        "passed_count": passed_count,
        "failed_count": failed_count,
        "papers": papers,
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
            "source_evidence": m.get("source_evidence"),
            "study_quality": sq.get("confidence", "standard"),
            "status": o.status,
            "error_message": o.error_message,
            "discrepancy_note": o.discrepancy_note,
            "records": [
                {
                    "param_key": r.get("param_key"),
                    "model_param": r.get("model_param"),
                    "model_value": _sanitize_json(r.get("model_value")),
                    "reported_value": _sanitize_json(r.get("reported_value")),
                    "reported_se": _sanitize_json(r.get("reported_se")),
                    "ci": [_sanitize_json(r.get("ci_min")), _sanitize_json(r.get("ci_max"))],
                    "criterion": r.get("criterion"),
                    "unit": r.get("unit"),
                    "passed": bool(r.get("passed", False)),
                }
                for r in o.records
            ],
            "structural_records": [
                {
                    "constraint_id": sr.get("constraint_id"),
                    "passed": bool(sr.get("passed", False)),
                    "observed": str(sr.get("observed", "")),
                }
                for sr in o.structural_records
            ],
        })
    return catalog


def _allowed(record: Dict[str, Any]) -> str:
    lo, hi = record.get("ci_min"), record.get("ci_max")
    if lo is None or hi is None:
        return record.get("criterion") or "n/a"
    return f"[{lo}, {hi}]"


def generate_markdown_report(
    outcomes: Sequence[PaperRunOutcome],
    output_path: Optional[Path] = None,
    paper_link_prefix: str = "./papers",
    model_commit: Optional[str] = None,
) -> str:
    """Compile Markdown confidence & discrepancy report across all evaluated papers."""
    sc = build_scorecard(outcomes)
    c = sc["counts"]

    lines = [
        "# Model vs. Literature Empirical Scorecard",
        "",
        f"Evaluated against `wob-human-physiology` (`{model_commit or sc['wob_human_physiology_version']}`).",
        "",
        f"- **Total Papers:** `{sc['total_papers']}`",
        f"- **Passing:** `{c['passed'] + c['resolved_discrepancy']}` "
        f"(`{c['resolved_discrepancy']}` newly resolved discrepancies)",
        f"- **Tracked Open Compression Targets:** `{c['open_discrepancy']}`",
        f"- **Deferred Papers:** `{c['deferred']}`",
        f"- **Unexpected Regressions:** `{c['regression']}`",
        "- Distributional checks are optional (`--distributional`); their results are not detailed here.",
        "- Open-target status is paper-level and does not distinguish new failures within an already-open paper.",
        "",
        "## Quantitative misses",
        "",
        "Signed gap from the nearest allowed bound (negative = low, positive = high). "
        "Sorted by absolute gap divided by interval width, not statistical significance. "
        "Structural checks are listed separately below.",
        "",
        "| Paper | Endpoint | Model | Reported | Allowed | Gap | Unit | Widths outside |",
        "| :--- | :--- | ---: | ---: | :--- | ---: | :--- | ---: |",
    ]
    misses = []
    for o in outcomes:
        for r in o.records:
            if r.get("passed"):
                continue
            value, lo, hi = (r.get(k) for k in ("model_value", "ci_min", "ci_max"))
            gap_text = width_text = "n/a"
            widths = -1.0
            if all(isinstance(x, (int, float)) for x in (value, lo, hi)) and (value < lo or value > hi):
                gap = value - (lo if value < lo else hi)
                gap_text = f"{gap:+.4g}"
                if hi > lo:
                    widths = abs(gap) / (hi - lo)
                    width_text = f"{widths:.3g}"
            misses.append((widths, (
                f"| [`{o.paper_id}`]({paper_link_prefix}/{o.paper_id}/numbers.yaml) "
                f"| `{r.get('param_key') or r.get('model_param')}` | {_sanitize_json(value)} "
                f"| {_sanitize_json(r.get('reported_value'))} | {_allowed(r)} "
                f"| {gap_text} | {r.get('unit', '')} | {width_text} |"
            )))
    lines.extend(row for _, row in sorted(misses, reverse=True))
    lines.extend([
        "",
        f"{len(misses)} quantitative misses; "
        f"{sum(not s.get('passed') for o in outcomes for s in o.structural_records)} structural misses; "
        f"{sum(bool(o.error_message) for o in outcomes)} execution errors or assertions.",
        "",
        "## 1. Literature Sources & Validation Status",
        "",
        "| Paper | Citation | Study Quality | Human Verified | Status | Notes |",
        "| :--- | :--- | :---: | :---: | :---: | :--- |",
    ])

    badge_map = {
        "passed": "✅ PASS",
        "resolved_discrepancy": "🎉 RESOLVED",
        "open_discrepancy": "🎯 OPEN TARGET",
        "deferred": "⏸ DEFERRED",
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
                f"| `{_allowed(r)}` "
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
