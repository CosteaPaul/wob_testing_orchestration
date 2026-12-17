"""Execute per-paper checks across 1..N literature directories with open-discrepancy tracking."""

from dataclasses import dataclass, field
import importlib.util
from pathlib import Path
import sys
import traceback
from typing import Any, Dict, List, Optional, Sequence
import yaml

from wob_physio import load_global_model
from wob_testing.schema import discover_paper_dirs


@dataclass
class PaperRunOutcome:
    paper_id: str
    paper_dir: Path
    status: str  # "passed" | "open_discrepancy" | "resolved_discrepancy" | "regression"
    records: List[Dict[str, Any]] = field(default_factory=list)
    structural_records: List[Dict[str, Any]] = field(default_factory=list)
    distributional_result: Optional[Dict[str, Any]] = None
    distributional_attempted: bool = False
    distributional_error: Optional[str] = None
    error_message: Optional[str] = None
    discrepancy_note: Optional[str] = None
    meta: Dict[str, Any] = field(default_factory=dict)


def _load_paper_module(paper_dir: Path):
    mod_path = paper_dir / "test_paper.py"
    sys.modules.pop("test_paper", None)
    spec = importlib.util.spec_from_file_location(f"wob_lit_{paper_dir.name}", mod_path)
    mod = importlib.util.module_from_spec(spec)
    p_str = str(paper_dir)
    inserted = False
    if p_str not in sys.path:
        sys.path.insert(0, p_str)
        inserted = True
    try:
        spec.loader.exec_module(mod)
        return mod
    finally:
        if inserted and p_str in sys.path:
            sys.path.remove(p_str)


def run_literature_suite(
    roots: Sequence[Path],
    paper_filter: Sequence[str] = (),
    run_distributional: bool = False,
) -> List[PaperRunOutcome]:
    """Run all discovered papers against the installed `wob_human_physiology` model."""
    paper_dirs = discover_paper_dirs(roots, paper_filter=paper_filter)
    r = load_global_model()
    rowing_cache: Dict[str, Any] = {}
    outcomes: List[PaperRunOutcome] = []

    for pdir in paper_dirs:
        meta = yaml.safe_load((pdir / "numbers.yaml").read_text(encoding="utf-8")) or {}
        disc_cfg = meta.get("model_discrepancy") or {}
        discrepancy_status = str(disc_cfg.get("status", "")).lower()
        disc_note = disc_cfg.get("notes") or disc_cfg.get("reason")
        if discrepancy_status == "deferred":
            outcomes.append(
                PaperRunOutcome(
                    paper_id=pdir.name,
                    paper_dir=pdir,
                    status="deferred",
                    discrepancy_note=disc_note,
                    meta=meta,
                )
            )
            continue
        is_known_open = discrepancy_status == "open"

        records: List[Dict[str, Any]] = []
        structural: List[Dict[str, Any]] = []
        dist_res: Optional[Dict[str, Any]] = None
        dist_attempted = False
        dist_err: Optional[str] = None
        err_msg: Optional[str] = None
        unexpected_error = False

        try:
            r.resetAll()
            mod = _load_paper_module(pdir)
            if "rowing_cache" in mod.run_checks.__code__.co_varnames:
                records = mod.run_checks(r=r, rowing_cache=rowing_cache)
            else:
                records = mod.run_checks(r=r)

            if hasattr(mod, "run_structural_checks"):
                r.resetAll()
                raw_struct = mod.run_structural_checks(r=r)
                if not raw_struct:
                    raise ValueError("Structural checks returned no results")
                structural = [
                    sr if isinstance(sr, dict)
                    else {"constraint_id": str(sr[0]), "passed": bool(sr[1]), "observed": str(sr[2])}
                    for sr in raw_struct
                ]

            if run_distributional and hasattr(mod, "run_distributional_checks"):
                dist_attempted = True
                try:
                    dist_res = mod.run_distributional_checks()
                    if not isinstance(dist_res, dict):
                        raise ValueError("Distributional checks must return a result dictionary")
                except Exception as dist_exc:
                    dist_err = "".join(traceback.format_exception_only(type(dist_exc), dist_exc)).strip()
                    raise
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            tb_short = "".join(traceback.format_exception_only(type(exc), exc)).strip()
            err_msg = tb_short
            unexpected_error = not isinstance(exc, AssertionError)

        all_recs_pass = (
            err_msg is None
            and len(records) > 0
            and all(bool(rec.get("passed", False)) for rec in records)
            and all(bool(rec.get("passed", False)) for rec in structural)
            and (dist_res is None or bool(dist_res.get("passed", True)))
        )

        if all_recs_pass:
            status = "resolved_discrepancy" if is_known_open else "passed"
        elif is_known_open and not unexpected_error:
            status = "open_discrepancy"
        else:
            status = "regression"

        outcomes.append(
            PaperRunOutcome(
                paper_id=pdir.name,
                paper_dir=pdir,
                status=status,
                records=records,
                structural_records=structural,
                distributional_result=dist_res,
                distributional_attempted=dist_attempted,
                distributional_error=dist_err,
                error_message=err_msg,
                discrepancy_note=disc_note,
                meta=meta,
            )
        )

    return outcomes
