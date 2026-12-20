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


def _is_paper_dir(path: Path) -> bool:
    return (
        path.is_dir()
        and not path.name.startswith((".", "_"))
        and ((path / "numbers.yaml").is_file() or (path / "test_paper.py").is_file())
    )


def discover_paper_dirs(roots: Sequence[Path], paper_filter: Sequence[str] = ()) -> List[Path]:
    """Discover self-contained `<paper_id>/` folders across 1..N literature paths.

    Each root may be:
    - A single `<paper_id>/` directory itself,
    - A literature repo root containing `papers/<paper_id>/` or `literature/<paper_id>/`, or
    - A flat parent directory directly containing `<paper_id>/` subdirectories.
    """
    found: Dict[str, Path] = {}
    allowed = set(paper_filter) if paper_filter else None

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


def lint_suite(roots: Sequence[Path], paper_filter: Sequence[str] = (), strict_abstract: bool = False) -> List[LintResult]:
    dirs = discover_paper_dirs(roots, paper_filter=paper_filter)
    return [lint_paper_dir(d, strict_abstract=strict_abstract) for d in dirs]
