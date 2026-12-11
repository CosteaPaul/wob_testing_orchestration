"""CLI entrypoint (`wob-lit`) for linting, running, indexing, and compiling literature packs."""

import argparse
from pathlib import Path
import sys
from typing import Sequence

from wob_testing.compiler import compile_candidate_priors
from wob_testing.report import (
    build_literature_catalog,
    build_scorecard,
    generate_markdown_report,
    write_json,
)
from wob_testing.runner import run_literature_suite
from wob_testing.schema import lint_suite


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wob-lit",
        description="Empirical literature referee & scorecard CLI for wob-human-physiology.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_lint = sub.add_parser("lint", help="Validate folder structure, YAML schema, and anti-bloat rules.")
    p_lint.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_lint.add_argument("--paper", action="append", default=[], help="Restrict to specific paper_id(s).")
    p_lint.add_argument("--strict-abstract", action="store_true", help="Fail if '## Verbatim Abstract' is missing.")

    p_run = sub.add_parser("run", help="Execute paper checks against wob-human-physiology.")
    p_run.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_run.add_argument("--paper", action="append", default=[], help="Restrict to specific paper_id(s).")
    p_run.add_argument("--distributional", action="store_true", help="Also run MC PIT KS distributional checks.")
    p_run.add_argument("--report", type=Path, default=None, help="Optional path to write Markdown REPORT.md.")
    p_run.add_argument("--scorecard", type=Path, default=None, help="Optional path to write scorecard.json.")
    p_run.add_argument("--catalog", type=Path, default=None, help="Optional path to write literature_catalog.json.")

    p_cat = sub.add_parser("build-catalog", help="Run suite and write compact literature_catalog.json.")
    p_cat.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_cat.add_argument("--out", type=Path, required=True, help="Output JSON path.")

    p_comp = sub.add_parser(
        "compile-priors",
        help="Deliberately pool literature observations into a candidate priors.yaml for human review.",
    )
    p_comp.add_argument("paths", nargs="+", type=Path, help="One or more literature repo/pack paths.")
    p_comp.add_argument("--out", type=Path, required=True, help="Output candidate YAML path.")

    args = parser.parse_args(argv)

    if args.cmd == "lint":
        results = lint_suite(args.paths, paper_filter=args.paper, strict_abstract=args.strict_abstract)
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
        dist_f = getattr(args, "distributional", False)
        outcomes = run_literature_suite(args.paths, paper_filter=paper_f, run_distributional=dist_f)
        sc = build_scorecard(outcomes)
        c = sc["counts"]
        print(
            f"Evaluated {sc['total_papers']} paper(s) against wob-human-physiology ({sc['wob_human_physiology_version']}): "
            f"{c['passed']} passed, {c['resolved_discrepancy']} newly resolved, "
            f"{c['open_discrepancy']} tracked open targets, {c['regression']} regressions."
        )
        for o in outcomes:
            if o.status == "regression":
                failed_constraints = [
                    str(s.get("constraint_id", "unnamed structural check"))
                    for s in o.structural_records if not s.get("passed", False)
                ]
                detail = o.error_message or ", ".join(failed_constraints) or "check failed"
                print(f"  [REGRESSION]  {o.paper_id}: {detail}", file=sys.stderr)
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

        if args.cmd == "build-catalog":
            write_json(build_literature_catalog(outcomes), args.out)
            print(f"Wrote literature catalog ({len(outcomes)} entries) -> {args.out}")
            return 1 if c["regression"] > 0 else 0

        if args.report is not None:
            generate_markdown_report(outcomes, output_path=args.report)
            print(f"Wrote Markdown report -> {args.report}")
        if args.scorecard is not None:
            write_json(sc, args.scorecard)
            print(f"Wrote scorecard -> {args.scorecard}")
        if args.catalog is not None:
            write_json(build_literature_catalog(outcomes), args.catalog)
            print(f"Wrote catalog -> {args.catalog}")
        return 1 if c["regression"] > 0 else 0

    if args.cmd == "compile-priors":
        counts = compile_candidate_priors(args.paths, args.out)
        print(f"Compiled candidate priors for {len(counts)} parameters -> {args.out}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
