"""Deliberate offline compiler (`wob-lit compile-priors`) for candidate `priors.yaml` files.

Per Governance Rules: `wob_human_physiology/models/priors.yaml` is NEVER auto-updated
on every paper PR. Maintainers invoke this compiler deliberately to inspect how newly
verified cohorts would shift leaf group intervals before freezing a new `priors.yaml`.
"""

from pathlib import Path
from typing import Dict, List, Sequence
from scipy.stats import norm
import yaml

from wob_physio import Observation, build_leaf_priors
from wob_testing.schema import discover_paper_dirs, has_primary_source

_Z95 = float(norm.ppf(0.975))


def collect_observations(roots: Sequence[Path]) -> List[Observation]:
    """Collect all `observations` blocks across 1..N literature directories."""
    obs: List[Observation] = []
    for pdir in discover_paper_dirs(roots):
        ny = pdir / "numbers.yaml"
        if not ny.is_file():
            continue
        data = yaml.safe_load(ny.read_text(encoding="utf-8")) or {}
        disc_cfg = data.get("model_discrepancy") or {}
        if not has_primary_source(data) or str(disc_cfg.get("status", "")).lower() == "deferred":
            continue
        paper_id = str(data.get("paper_id", pdir.name))
        sq = data.get("study_quality") or {}
        quality = str(sq.get("confidence", "standard")).lower()

        for raw in data.get("observations") or []:
            st = raw.get("stratum") or {}
            age_rng = st.get("age_range")
            age_tuple = (float(age_rng[0]), float(age_rng[1])) if age_rng is not None else None
            raw_z = st.get("fitness_z")
            fz = float(raw_z) if raw_z not in (None, "all") else None
            obs.append(
                Observation(
                    paper_id=paper_id,
                    param=str(raw["param"]),
                    unit=str(raw.get("unit", "")),
                    mean=float(raw["mean"]),
                    sd=float(raw["sd"]),
                    n=int(raw["n"]),
                    sex=str(st.get("sex", "all")),
                    age_range=age_tuple,
                    fitness_z=fz,
                    condition=st.get("condition"),
                    quality=str(raw.get("quality", quality)).lower(),
                )
            )
    return obs


def compile_candidate_priors(roots: Sequence[Path], output_path: Path) -> Dict[str, int]:
    """Pool observations across `roots` into a pure standalone `priors.yaml` candidate."""
    obs = collect_observations(roots)
    params = sorted({o.param for o in obs if o.quality_weight > 0.0})

    lines = ["schema_version: 3.0.0", "parameters:"]
    counts: Dict[str, int] = {}
    for param in params:
        leaves = build_leaf_priors(param, observations=obs)
        if not leaves:
            continue
        counts[param] = len(leaves)
        unit = leaves[0].unit
        lines.append(f"  {param}:")
        lines.append("    unit: '%'" if unit == "%" else f"    unit: {unit}")
        lines.append("    leaf_priors:")
        for lp in leaves:
            parts = dict(kv.split("=", 1) for kv in lp.stratum_label.split(", "))
            mean = round(float(lp.mean), 4)
            sd = round(float(lp.sd_individual), 4)
            lo = round(float(lp.mean - _Z95 * lp.sd_individual), 4)
            hi = round(float(lp.mean + _Z95 * lp.sd_individual), 4)
            z_out = parts["z"]
            lines.append(f"    - sex: {parts['sex']}")
            lines.append(f"      fitness_z: {z_out if z_out == 'all' else float(z_out)}")
            lines.append(f"      mean: {mean}")
            lines.append(f"      sd: {sd}")
            lines.append(f"      interval_95: [{lo}, {hi}]")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return counts
