"""Schema, isolation, and anti-bloat validation for literature paper folders."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence
import yaml

REQUIRED_YAML_KEYS = {
    "paper_id",
    "title",
    "authors",
    "year",
    "journal",
    "doi",
    "url",
    "human_verified",
    "parameters",
}

VALID_TIERS = ("constants", "acute", "longitudinal")

FORBIDDEN_EXTENSIONS = {".tif", ".tiff", ".mp4", ".mov", ".avi", ".zip", ".tar", ".gz", ".ant"}
MAX_FILE_BYTES = 2 * 1024 * 1024  # 2 MB cap per file so 100k-paper git repos stay fast


@dataclass
class LintResult:
    paper_id: str
    paper_dir: Path
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def has_primary_source(meta: dict) -> bool:
    evidence = meta.get("source_evidence")
    if not isinstance(evidence, dict):
        return False
    locator = evidence.get("locator")
    return (
        evidence.get("kind") in ("full_text", "primary_dataset")
        and isinstance(locator, str)
        and bool(locator.strip())
    )


def paper_tier(meta: dict) -> str:
    """Return a paper's validation tier: 'constants', 'acute', or 'longitudinal' (default)."""
    raw = str(meta.get("tier") or "longitudinal").strip().lower()
    return raw if raw in VALID_TIERS else "longitudinal"


def _is_paper_dir(path: Path) -> bool:
    return (
        path.is_dir()
        and not path.name.startswith((".", "_"))
        and ((path / "numbers.yaml").is_file() or (path / "test_paper.py").is_file())
    )


def discover_paper_dirs(
    roots: Sequence[Path],
    paper_filter: Sequence[str] = (),
    tier_filter: Sequence[str] = (),
) -> List[Path]:
    """Discover self-contained `<paper_id>/` folders across 1..N literature paths.

    Each root may be:
    - A single `<paper_id>/` directory itself,
    - A literature repo root containing `papers/<paper_id>/` or `literature/<paper_id>/`, or
    - A flat parent directory directly containing `<paper_id>/` subdirectories.
    """
    found: Dict[str, Path] = {}
    allowed = set(paper_filter) if paper_filter else None
    allowed_tiers = {str(t).strip().lower() for t in tier_filter} if tier_filter else None

    for raw_root in roots:
        root = Path(raw_root).resolve()
        if not root.exists():
            raise FileNotFoundError(f"Literature path does not exist: {root}")

        if _is_paper_dir(root):
            candidates = [root]
        else:
            search_bases = []
            for sub in ("papers", "literature"):
                if (root / sub).is_dir():
                    search_bases.append(root / sub)
            if not search_bases:
                search_bases = [root]

            candidates = []
            for base in search_bases:
                for child in sorted(base.iterdir()):
                    if child.is_dir() and not child.name.startswith((".", "_")) and child.name not in ("tests", ".github"):
                        candidates.append(child)

        for c in candidates:
            if allowed is not None and c.name not in allowed:
                continue
            if allowed_tiers is not None:
                ny = c / "numbers.yaml"
                if not ny.is_file():
                    continue
                try:
                    meta = yaml.safe_load(ny.read_text(encoding="utf-8")) or {}
                except Exception:
                    continue
                if paper_tier(meta) not in allowed_tiers:
                    continue
            found[c.name] = c

    return [found[k] for k in sorted(found)]


def lint_paper_dir(paper_dir: Path, strict_abstract: bool = False) -> LintResult:
    """Validate structure, schema, isolation, and file-size rules for one `<paper_id>/` folder."""
    res = LintResult(paper_id=paper_dir.name, paper_dir=paper_dir)

    paper_md = paper_dir / "paper.md"
    numbers_yaml = paper_dir / "numbers.yaml"
    test_py = paper_dir / "test_paper.py"

    if not paper_md.is_file():
        res.errors.append("Missing paper.md")
    else:
        md_text = paper_md.read_text(encoding="utf-8")
        if "## Verbatim Abstract" not in md_text:
            msg = "paper.md should contain a '## Verbatim Abstract' section"
            if strict_abstract:
                res.errors.append(msg)
            else:
                res.warnings.append(msg)

    if not test_py.is_file():
        res.errors.append("Missing test_paper.py")

    if not numbers_yaml.is_file():
        res.errors.append("Missing numbers.yaml")
    else:
        try:
            meta = yaml.safe_load(numbers_yaml.read_text(encoding="utf-8")) or {}
        except Exception as exc:
            res.errors.append(f"Invalid YAML in numbers.yaml: {exc}")
            meta = {}

        if isinstance(meta, dict) and meta:
            missing = sorted(REQUIRED_YAML_KEYS - set(meta.keys()))
            if missing:
                res.errors.append(f"numbers.yaml missing required keys: {missing}")
            if "human_verified" in meta and not isinstance(meta["human_verified"], bool):
                res.errors.append("numbers.yaml 'human_verified' must be a boolean")
            if meta.get("paper_id") and str(meta["paper_id"]) != paper_dir.name:
                res.errors.append(f"paper_id {meta['paper_id']!r} does not match folder {paper_dir.name!r}")
            if "tier" in meta and str(meta["tier"]).strip().lower() not in VALID_TIERS:
                res.errors.append(f"Invalid tier {meta['tier']!r}; must be one of {VALID_TIERS}")

    for f in paper_dir.rglob("*"):
        if not f.is_file() or "__pycache__" in f.parts or "__marimo__" in f.parts:
            continue
        if f.suffix.lower() == ".pdf":
            continue
        if f.name == "priors.yaml" or f.suffix.lower() in FORBIDDEN_EXTENSIONS:
            res.errors.append(
                f"Forbidden file '{f.name}' in paper directory (no binary/PDF bloat or model .ant/priors.yaml files allowed)"
            )
        elif f.stat().st_size > MAX_FILE_BYTES:
            res.errors.append(f"File '{f.name}' exceeds {MAX_FILE_BYTES // 1024} KB text budget")

    return res


def lint_suite(
    roots: Sequence[Path],
    paper_filter: Sequence[str] = (),
    tier_filter: Sequence[str] = (),
    strict_abstract: bool = False,
) -> List[LintResult]:
    dirs = discover_paper_dirs(roots, paper_filter=paper_filter, tier_filter=tier_filter)
    return [lint_paper_dir(d, strict_abstract=strict_abstract) for d in dirs]
