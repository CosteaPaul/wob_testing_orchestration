"""Execute per-paper checks across 1..N literature directories with open-discrepancy tracking."""

import concurrent.futures
from dataclasses import dataclass, field
import importlib.util
import os
from pathlib import Path
import sys
import traceback
from typing import Any, Callable, Dict, List, Optional, Sequence
import yaml

from wob_physio import load_global_model
from wob_testing.schema import discover_paper_dirs, has_primary_source, paper_tier

_WORKER_MODEL = None
_WORKER_ROWING_CACHE: Dict[str, Any] = {}


@dataclass
class PaperRunOutcome:
    paper_id: str
    paper_dir: Path
    status: str  # "passed" | "open_discrepancy" | "resolved_discrepancy" | "regression" | "deferred"
    records: List[Dict[str, Any]] = field(default_factory=list)
    structural_records: List[Dict[str, Any]] = field(default_factory=list)
    distributional_result: Optional[Dict[str, Any]] = None
    distributional_attempted: bool = False
    distributional_error: Optional[str] = None
    error_message: Optional[str] = None
    discrepancy_note: Optional[str] = None
    study_quality: str = "standard"
    tier: str = "longitudinal"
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


def _run_single_paper(
    pdir: Path,
    run_distributional: bool = False,
    r=None,
    rowing_cache: Optional[Dict[str, Any]] = None,
) -> PaperRunOutcome:
    numbers_path = pdir / "numbers.yaml"
    test_path = pdir / "test_paper.py"
    if not numbers_path.is_file() or not test_path.is_file():
        return PaperRunOutcome(
            paper_id=pdir.name,
            paper_dir=pdir,
            status="deferred",
            discrepancy_note="Incomplete paper folder (missing numbers.yaml or test_paper.py)",
            meta={},
        )
    meta = yaml.safe_load(numbers_path.read_text(encoding="utf-8")) or {}
    disc_cfg = meta.get("model_discrepancy") or {}
    discrepancy_status = str(disc_cfg.get("status", "")).lower()
    disc_note = disc_cfg.get("notes") or disc_cfg.get("reason")
    qual_cfg = meta.get("study_quality") or {}
    study_quality = str(qual_cfg.get("confidence", "standard") or "standard").lower()
    tier = paper_tier(meta)

    if discrepancy_status == "deferred" or study_quality == "trash":
        note = disc_note or qual_cfg.get("caveat") or qual_cfg.get("notes") or "Excluded (study_quality=trash)"
        return PaperRunOutcome(
            paper_id=pdir.name,
            paper_dir=pdir,
            status="deferred",
            discrepancy_note=note,
            study_quality=study_quality,
            tier=tier,
            meta=meta,
        )
    if not has_primary_source(meta):
        return PaperRunOutcome(
            paper_id=pdir.name,
            paper_dir=pdir,
            status="deferred",
            discrepancy_note="Awaiting full-text extraction with source locator",
            study_quality=study_quality,
            tier=tier,
            meta=meta,
        )
    is_known_open = discrepancy_status == "open"

    global _WORKER_MODEL, _WORKER_ROWING_CACHE
    if r is None:
        if _WORKER_MODEL is None:
            _WORKER_MODEL = load_global_model()
        r = _WORKER_MODEL
    if rowing_cache is None:
        rowing_cache = _WORKER_ROWING_CACHE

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

    return PaperRunOutcome(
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
        study_quality=study_quality,
        tier=tier,
        meta=meta,
    )


def _worker_entry(args):
    pdir_str, run_distributional = args
    return _run_single_paper(Path(pdir_str), run_distributional=run_distributional)


def run_literature_suite(
    roots: Sequence[Path],
    paper_filter: Sequence[str] = (),
    tier_filter: Sequence[str] = (),
    run_distributional: bool = False,
    workers: int = 1,
    on_outcome: Optional[Callable[[PaperRunOutcome, int, int], None]] = None,
) -> List[PaperRunOutcome]:
    """Run all discovered papers against the installed `wob_human_physiology` model.

    When ``workers > 1`` (or ``workers == 0`` for auto CPU count), executes papers in
    parallel across worker processes and invokes ``on_outcome(outcome, done, total)``
    as each paper completes, returning results sorted in deterministic discovery order.
    """
    paper_dirs = discover_paper_dirs(roots, paper_filter=paper_filter, tier_filter=tier_filter)
    total = len(paper_dirs)
    if workers == 0:
        workers = min(12, os.cpu_count() or 1)
    workers = max(1, int(workers))

    if workers == 1 or total <= 1:
        r = load_global_model()
        rowing_cache: Dict[str, Any] = {}
        outcomes: List[PaperRunOutcome] = []
        for idx, pdir in enumerate(paper_dirs, start=1):
            o = _run_single_paper(pdir, run_distributional=run_distributional, r=r, rowing_cache=rowing_cache)
            outcomes.append(o)
            if on_outcome is not None:
                on_outcome(o, idx, total)
        return outcomes

    # Pre-warm on-disk compiled RoadRunner cache once in parent before spawning workers
    load_global_model()

    order = {p.name: i for i, p in enumerate(paper_dirs)}
    by_id: Dict[str, PaperRunOutcome] = {}
    done = 0
    with concurrent.futures.ProcessPoolExecutor(max_workers=min(workers, total)) as pool:
        futs = [pool.submit(_worker_entry, (str(p), run_distributional)) for p in paper_dirs]
        for fut in concurrent.futures.as_completed(futs):
            o = fut.result()
            by_id[o.paper_id] = o
            done += 1
            if on_outcome is not None:
                on_outcome(o, done, total)

    return [by_id[p.name] for p in sorted(paper_dirs, key=lambda p: order[p.name])]
