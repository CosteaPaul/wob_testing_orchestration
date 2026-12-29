"""CLI entrypoint (`wob-lit`) for linting, running, indexing, and compiling literature packs."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Sequence

from wob_testing.compiler import compile_candidate_priors
from wob_testing.report import (
    build_distributional_report,
    build_literature_catalog,
    build_scorecard,
    generate_markdown_report,
    write_json,
)
from wob_testing.runner import run_literature_suite
from wob_testing.schema import VALID_TIERS, lint_suite
from wob_testing.site import build_site


def _load_optional_json(path: Optional[Path]) -> Optional[Dict[str, Any]]:
    if path is None or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data else None
    except Exception:
        return None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wob-lit",
        description="Empirical literature referee & scorecard CLI for wob-human-physiology.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_lint = sub.add_parser("lint", help="Validate folder structure, YAML schema, and anti-bloat rules.")
    p_lint.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_lint.add_argument("--paper", action="append", default=[], help="Restrict to specific paper_id(s).")
    p_lint.add_argument("--tier", action="append", default=[], choices=VALID_TIERS, help="Restrict to specific validation tier(s).")
    p_lint.add_argument("--strict-abstract", action="store_true", help="Fail if '## Verbatim Abstract' is missing.")

    p_run = sub.add_parser("run", help="Execute paper checks against wob-human-physiology.")
    p_run.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_run.add_argument("--paper", action="append", default=[], help="Restrict to specific paper_id(s).")
    p_run.add_argument("--tier", action="append", default=[], choices=VALID_TIERS, help="Restrict to specific validation tier(s).")
    p_run.add_argument("--distributional", action="store_true", help="Also run MC PIT KS distributional checks.")
    p_run.add_argument("--workers", type=int, default=1, help="Parallel worker processes (0 = auto CPU count; >1 enables live streaming).")
    p_run.add_argument("--stream", action="store_true", help="Stream per-paper progress and failures live as they finish.")
    p_run.add_argument("--report", type=Path, default=None, help="Optional path to write Markdown REPORT.md.")
    p_run.add_argument("--scorecard", type=Path, default=None, help="Optional path to write scorecard.json.")
    p_run.add_argument("--catalog", type=Path, default=None, help="Optional path to write literature_catalog.json.")
    p_run.add_argument("--distributional-report", type=Path, default=None, help="Optional path to write distributional.json.")
    p_run.add_argument("--distributional-cache", type=Path, default=None, help="Optional prior distributional.json to carry forward when --distributional is not set.")
    p_run.add_argument("--site-dir", type=Path, default=None, help="Optional directory to render the static HTML evidence site.")
    p_run.add_argument("--model-name", default="wob-human-physiology", help="Display name of the evaluated model.")
    p_run.add_argument("--model-repo", default="CosteaPaul/wob_human_physiology", help="GitHub owner/repo for the model.")
    p_run.add_argument("--model-commit", default=None, help="Git commit SHA of the evaluated model.")
    p_run.add_argument("--lit-repo", default="CosteaPaul/wob_literature", help="GitHub owner/repo for the literature pack.")
    p_run.add_argument("--lit-commit", default=None, help="Git commit SHA of the literature pack.")
    p_run.add_argument("--cta-url", default=None, help="Optional external CTA URL for the site top navigation bar.")
    p_run.add_argument("--cta-label", default=None, help="Optional external CTA label for the site top navigation bar.")
    p_run.add_argument(
        "--no-fail-on-regression",
        action="store_true",
        help="Exit 0 even when regressions are detected (useful when publishing a live status dashboard).",
    )

    p_site = sub.add_parser("build-site", help="Render static HTML evidence site from existing scorecard + catalog JSON.")
    p_site.add_argument("--scorecard", type=Path, required=True, help="Path to scorecard.json.")
    p_site.add_argument("--catalog", type=Path, required=True, help="Path to literature_catalog.json.")
    p_site.add_argument("--out-dir", type=Path, required=True, help="Output directory for static HTML site.")
    p_site.add_argument("--distributional-report", type=Path, default=None, help="Optional distributional.json (current or cached).")
    p_site.add_argument("--model-name", default="wob-human-physiology", help="Display name of the evaluated model.")
    p_site.add_argument("--model-repo", default="CosteaPaul/wob_human_physiology", help="GitHub owner/repo for the model.")
    p_site.add_argument("--model-commit", default=None, help="Git commit SHA of the evaluated model.")
    p_site.add_argument("--lit-repo", default="CosteaPaul/wob_literature", help="GitHub owner/repo for the literature pack.")
    p_site.add_argument("--lit-commit", default=None, help="Git commit SHA of the literature pack.")
    p_site.add_argument("--cta-url", default=None, help="Optional external CTA URL for the site top navigation bar.")
    p_site.add_argument("--cta-label", default=None, help="Optional external CTA label for the site top navigation bar.")

    p_cat = sub.add_parser("build-catalog", help="Run suite and write compact literature_catalog.json.")
    p_cat.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_cat.add_argument("--out", type=Path, required=True, help="Output JSON path.")
    p_cat.add_argument("--workers", type=int, default=1, help="Parallel worker processes (0 = auto CPU count).")

    p_comp = sub.add_parser(
        "compile-priors",
        help="Deliberately pool literature observations into a candidate priors.yaml for human review.",
    )
    p_comp.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_comp.add_argument("--out", type=Path, required=True, help="Output candidate YAML path.")

    args = parser.parse_args(argv)

    if args.cmd == "lint":
        results = lint_suite(args.paths, paper_filter=args.paper, tier_filter=args.tier, strict_abstract=args.strict_abstract)
        n_err = 0
        for r in results:
            for w in r.warnings:
                print(f"[WARN]  {r.paper_id}: {w}")
            for e in r.errors:
                print(f"[ERROR] {r.paper_id}: {e}", file=sys.stderr)
                n_err += 1
        print(f"Linted {len(results)} paper(s): {len(results) - sum(not x.ok for x in results)} clean, {n_err} error(s).")
        return 1 if n_err > 0 else 0

    if args.cmd in ("run", "build-catalog"):
        paper_f = getattr(args, "paper", [])
        tier_f = getattr(args, "tier", [])
        dist_f = getattr(args, "distributional", False)
        workers = getattr(args, "workers", 1)
        stream = bool(getattr(args, "stream", False) or workers != 1)
        model_commit = getattr(args, "model_commit", None)
        model_repo = getattr(args, "model_repo", None)
        lit_commit = getattr(args, "lit_commit", None)
        lit_repo = getattr(args, "lit_repo", None)

        def _format_failure_detail(o) -> str:
            parts = []
            if o.error_message:
                parts.append(o.error_message)
            for rec in o.records:
                if not rec.get("passed", False):
                    mv = rec.get("model_value")
                    mv_s = f"{mv:.4g}" if isinstance(mv, (int, float)) else str(mv)
                    parts.append(f"{rec.get('param_key', '?')}={mv_s} outside [{rec.get('ci_min')}, {rec.get('ci_max')}]")
            for sr in o.structural_records:
                if not sr.get("passed", False):
                    parts.append(f"STRUCT:{sr.get('constraint_id', '?')} ({sr.get('observed', '')})")
            return " | ".join(parts) or "check failed"

        def _on_outcome(o, done: int, total: int) -> None:
            if not stream:
                return
            qtag = f" [quality={o.study_quality}]" if o.study_quality not in ("standard", "high", "") else ""
            if o.status == "regression":
                label = "LOW-QUAL FAIL" if o.study_quality in ("low", "trash") else "REGRESSION"
                print(f"  [{label}]{qtag} ({done}/{total}) {o.paper_id}: {_format_failure_detail(o)}", flush=True)
            elif o.status == "resolved_discrepancy":
                print(f"  [RESOLVED!]   ({done}/{total}) {o.paper_id}: previously open discrepancy now passes!", flush=True)
            elif done % 25 == 0 or done == total:
                print(f"  ... progress {done}/{total}", flush=True)

        outcomes = run_literature_suite(
            args.paths,
            paper_filter=paper_f,
            tier_filter=tier_f,
            run_distributional=dist_f,
            workers=workers,
            on_outcome=_on_outcome if stream else None,
        )
        sc = build_scorecard(
            outcomes,
            model_commit=model_commit,
            model_repo=model_repo,
            lit_commit=lit_commit,
            lit_repo=lit_repo,
            distributional_included=dist_f,
        )
        c = sc["counts"]
        low_qual_regs = sum(1 for o in outcomes if o.status == "regression" and o.study_quality in ("low", "trash"))
        print(
            f"Processed {sc['total_papers']} paper(s) against wob-human-physiology ({sc['wob_human_physiology_version']}): "
            f"{c['passed']} passed, {c['resolved_discrepancy']} newly resolved, "
            f"{c['open_discrepancy']} tracked open targets, {c['deferred']} deferred, "
            f"{c['regression']} regressions ({low_qual_regs} low-quality)."
        )
        for o in outcomes:
            if o.status == "regression":
                qtag = f" [quality={o.study_quality}]" if o.study_quality not in ("standard", "high", "") else ""
                label = "LOW-QUAL FAIL" if o.study_quality in ("low", "trash") else "REGRESSION"
                print(f"  [{label}]{qtag}  {o.paper_id}: {_format_failure_detail(o)}", file=sys.stderr)
            elif o.status == "resolved_discrepancy":
                print(f"  [RESOLVED!]   {o.paper_id}: previously open discrepancy now passes!")
            elif o.status == "open_discrepancy":
                print(f"  [OPEN TARGET] {o.paper_id}: {o.discrepancy_note or 'check failed'}")
                if o.error_message:
                    print(f"    {o.error_message}")
                for rec in o.records:
                    if not rec.get("passed", False):
                        print(f"    Failed parameter: {rec.get('param_key', 'unknown')}")
                for rec in o.structural_records:
                    if not rec.get("passed", False):
                        print(f"    Failed structural check: {rec.get('constraint_id', 'unknown')}")
            elif o.status == "deferred":
                print(f"  [DEFERRED]    {o.paper_id}: {o.discrepancy_note or 'not evaluated'}")

        if args.cmd == "build-catalog":
            write_json(build_literature_catalog(outcomes), args.out)
            print(f"Wrote literature catalog ({len(outcomes)} entries) -> {args.out}")
            return 1 if c["regression"] > 0 else 0

        if args.report is not None:
            generate_markdown_report(outcomes, output_path=args.report, model_commit=model_commit)
            print(f"Wrote Markdown report -> {args.report}")
        if args.scorecard is not None:
            write_json(sc, args.scorecard)
            print(f"Wrote scorecard -> {args.scorecard}")
        catalog_data = build_literature_catalog(outcomes) if (args.catalog is not None or args.site_dir is not None) else None
        if args.catalog is not None and catalog_data is not None:
            write_json(catalog_data, args.catalog)
            print(f"Wrote catalog -> {args.catalog}")

        dist_data: Optional[Dict[str, Any]] = None
        if dist_f:
            dist_data = build_distributional_report(
                outcomes,
                model_commit=model_commit,
                model_repo=model_repo,
                lit_commit=lit_commit,
                lit_repo=lit_repo,
            )
            if args.distributional_report is not None:
                write_json(dist_data, args.distributional_report)
                print(f"Wrote distributional report -> {args.distributional_report}")
        elif args.distributional_cache is not None:
            dist_data = _load_optional_json(args.distributional_cache)

        if args.site_dir is not None and catalog_data is not None:
            idx = build_site(
                scorecard=sc,
                catalog=catalog_data,
                output_dir=args.site_dir,
                model_name=args.model_name,
                model_repo=args.model_repo,
                lit_repo=args.lit_repo,
                model_commit=model_commit,
                lit_commit=lit_commit,
                distributional=dist_data,
                cta_url=args.cta_url,
                cta_label=args.cta_label,
            )
            print(f"Wrote static evidence site -> {idx}")
        if c["regression"] > 0 and not getattr(args, "no_fail_on_regression", False):
            return 1
        return 0

    if args.cmd == "build-site":
        sc = json.loads(args.scorecard.read_text(encoding="utf-8"))
        catalog_data = json.loads(args.catalog.read_text(encoding="utf-8"))
        dist_data = _load_optional_json(args.distributional_report)
        idx = build_site(
            scorecard=sc,
            catalog=catalog_data,
            output_dir=args.out_dir,
            model_name=args.model_name,
            model_repo=args.model_repo,
            lit_repo=args.lit_repo,
            model_commit=args.model_commit,
            lit_commit=args.lit_commit,
            distributional=dist_data,
            cta_url=args.cta_url,
            cta_label=args.cta_label,
        )
        print(f"Wrote static evidence site -> {idx}")
        return 0

    if args.cmd == "compile-priors":
        counts = compile_candidate_priors(args.paths, args.out)
        print(f"Compiled candidate priors for {len(counts)} parameters -> {args.out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
