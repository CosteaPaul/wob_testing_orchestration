"""Static HTML site generator (`wob-lit build-site`) projecting literature checks onto a model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


CONCEPT_DEFS: List[Tuple[str, str, str]] = [
    (
        "vo2max",
        "VO2max & Aerobic Capacity",
        "Dynamic VO2max / VO2peak training adaptations, oxygen uptake ceilings, and whole-body aerobic capacity.",
    ),
    (
        "mitochondria",
        "Mitochondria (Mass & Quality)",
        "Mitochondrial volume density (Vv_mito), intrinsic respiratory quality (Q_mito), citrate synthase, and oxidative capacity.",
    ),
    (
        "lactate-power",
        "Lactate, Threshold & Power",
        "Blood/muscle lactate kinetics, MCT transport, MLSS, 4 mM power/velocity, and maintained aerobic power.",
    ),
    (
        "hypertrophy",
        "Muscle Mass, Hypertrophy & Strength",
        "Fibre cross-sectional area (CSA), lean mass, 1RM strength, concurrent interference, and protein synthesis.",
    ),
    (
        "sleep-recovery",
        "Sleep, Glycogen & Overreaching",
        "Sleep restriction, functional overreaching, glycogen depletion/resynthesis, and recovery constraints.",
    ),
    (
        "cardiac",
        "Cardiovascular & Heart Rate",
        "Resting/maximal heart rate, HR kinetics, stroke volume, and myocardial substrate clearance.",
    ),
    (
        "acute-bioenergetics",
        "Acute Muscle Bioenergetics & Fibres",
        "PCr/Cr/ATP/ADP/Pi energetics, Ca2+/SERCA/RyR handling, glycolysis, and fibre-type area composition.",
    ),
    (
        "priors",
        "Population Priors",
        "Cross-sectional cohort baselines stratified by sex, age, and training status (models/priors.yaml).",
    ),
    (
        "other",
        "Other Constraints",
        "Additional physiological parameters and mechanistic checks.",
    ),
]


def classify_concept(model_param: str, param_key: str = "") -> str:
    """Map a model_param / param_key string to a physiological concept slug."""
    mp = (model_param or "").strip()
    pk = (param_key or "").strip()
    mp_l = mp.lower()
    pk_l = pk.lower()
    combined = f"{mp_l} {pk_l}"

    if mp_l.startswith("prior("):
        return "priors"
    if any(tok in combined for tok in ("sleep", "overreach", "glycogen", "for_hvtr", "af_hvtr")):
        return "sleep-recovery"
    if any(tok in combined for tok in ("vv_mito", "q_mito", "aerocap", "mito", "state3", "cristae", "cs_activity")):
        return "mitochondria"
    if any(tok in combined for tok in ("b_lactate", "lactate", "mct", "mlss", "vbla4", "po4mmol", "maintained_power", "tt30")):
        return "lactate-power"
    if any(tok in combined for tok in ("vo2_max", "vo2max", "vo2peak", "vo2_peak")):
        return "vo2max"
    if "lac" in combined:
        return "lactate-power"
    if any(tok in combined for tok in ("csa", "hypertrophy", "leg_mass", "lean_mass", "ffm", "1rm", "strength", "myops")):
        return "hypertrophy"
    if any(tok in combined for tok in ("h_hr", "h_tau", "h_k_clear", "stroke_volume", "sv_scale", "heart_rate")):
        return "cardiac"
    if any(
        tok in combined
        for tok in (
            "pcr",
            "cr]",
            "atp",
            "adp",
            "pi",
            "ca]",
            "ca_sr",
            "serca",
            "ryr",
            "gly",
            "alpha_slow",
            "maxpower",
            "k_basal",
            "k_sig",
            "fiber",
            "fibre",
        )
    ):
        return "acute-bioenergetics"
    return "other"


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for embedding inside an HTML <script> tag."""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


_SHARED_CSS = """
:root {
  --bg: #0f1117;
  --surface: #171a23;
  --surface-2: #1f2430;
  --border: #2b3242;
  --text: #e6e9f2;
  --muted: #9aa4b8;
  --accent: #f5b942;
  --accent-dim: rgba(245, 185, 66, 0.14);
  --pass: #34d399;
  --pass-bg: rgba(52, 211, 153, 0.14);
  --open: #fbbf24;
  --open-bg: rgba(251, 191, 36, 0.14);
  --resolved: #60a5fa;
  --resolved-bg: rgba(96, 165, 250, 0.14);
  --fail: #f87171;
  --fail-bg: rgba(248, 113, 113, 0.14);
  --muted-bg: rgba(154, 164, 184, 0.12);
  --radius: 10px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: var(--sans);
  line-height: 1.55;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.topnav {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(15, 17, 23, 0.92);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--border);
}
.topnav-inner {
  max-width: 1220px;
  margin: 0 auto;
  padding: 12px 20px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-weight: 700;
  font-size: 1rem;
  color: var(--text);
  letter-spacing: -0.01em;
}
.brand:hover { text-decoration: none; color: var(--accent); }
.nav-links {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.nav-link {
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.86rem;
  font-weight: 600;
  color: var(--muted);
  border: 1px solid transparent;
}
.nav-link:hover { color: var(--text); background: var(--surface); text-decoration: none; }
.nav-link.active { color: var(--accent); background: var(--accent-dim); border-color: rgba(245,185,66,0.38); }
.nav-cta {
  padding: 6px 12px;
  border-radius: 8px;
  font-size: 0.85rem;
  font-weight: 600;
  border: 1px solid rgba(245,185,66,0.45);
  background: var(--accent-dim);
  color: var(--accent);
}
.nav-cta:hover { background: rgba(245,185,66,0.22); text-decoration: none; }
.container { max-width: 1220px; margin: 0 auto; padding: 28px 20px 64px; }
.btn {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 9px 15px; border-radius: 8px; font-size: 0.88rem; font-weight: 600;
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
  cursor: pointer; text-decoration: none;
}
.btn:hover { background: var(--surface-2); text-decoration: none; }
.btn-accent { border-color: rgba(245,185,66,0.5); background: var(--accent-dim); color: var(--accent); }
.btn-accent:hover { background: rgba(245,185,66,0.22); }
.badge {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 8px; border-radius: 999px; font-size: 0.74rem; font-weight: 600; white-space: nowrap;
}
.badge-pass { background: var(--pass-bg); color: var(--pass); }
.badge-open { background: var(--open-bg); color: var(--open); }
.badge-resolved { background: var(--resolved-bg); color: var(--resolved); }
.badge-fail { background: var(--fail-bg); color: var(--fail); }
.badge-muted { background: var(--muted-bg); color: var(--muted); }
.mono { font-family: var(--mono); font-size: 0.81rem; }
footer {
  margin-top: 48px;
  padding-top: 18px;
  border-top: 1px solid var(--border);
  color: var(--muted);
  font-size: 0.82rem;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 10px;
}
"""


def _render_nav_html(model_name: str, active: str) -> str:
    def cls(name: str) -> str:
        return "nav-link active" if active == name else "nav-link"

    return f"""<nav class="topnav" aria-label="Primary">
  <div class="topnav-inner">
    <a class="brand" href="./index.html">🐝 {model_name}</a>
    <div class="nav-links">
      <a class="{cls('home')}" href="./index.html">Guide &amp; Overview</a>
      <a class="{cls('evidence')}" href="./evidence.html">Evidence Dashboard</a>
      <a class="{cls('distributional')}" href="./distributional.html">Individual Variation (MC)</a>
      <a class="nav-cta" href="https://webofbees.com" target="_blank" rel="noopener">Play on webofbees.com ↗</a>
    </div>
  </div>
</nav>"""


def _render_home_html(payload: Dict[str, Any]) -> str:
    data_json = _safe_json_for_script(payload)
    model_name = payload["meta"]["model_name"]
    nav = _render_nav_html(model_name, "home")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{model_name} — Open Exercise Physiology Model</title>
<style>
{_SHARED_CSS}
.hero {{
  background: radial-gradient(circle at top right, rgba(245, 185, 66, 0.10), transparent 55%), var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  padding: 34px 32px;
  margin-bottom: 24px;
}}
.hero-eyebrow {{
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 0.78rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--accent); margin-bottom: 10px;
}}
.hero h1 {{
  margin: 0 0 12px;
  font-size: clamp(1.65rem, 3vw, 2.25rem);
  line-height: 1.2;
  letter-spacing: -0.025em;
  max-width: 820px;
}}
.hero p {{
  color: var(--muted);
  font-size: 1.02rem;
  max-width: 740px;
  margin: 0 0 22px;
}}
.hero-actions {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
.stats {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px; margin-bottom: 34px;
}}
.stat-card {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 16px 18px;
}}
.stat-label {{ font-size: 0.76rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
.stat-value {{ font-size: 1.7rem; font-weight: 700; margin-top: 4px; }}
.stat-sub {{ font-size: 0.82rem; color: var(--muted); margin-top: 4px; line-height: 1.4; }}
.section-head {{
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end;
  gap: 12px; margin: 34px 0 16px;
}}
.section-head h2 {{ margin: 0; font-size: 1.35rem; letter-spacing: -0.015em; }}
.section-head p {{ margin: 4px 0 0; color: var(--muted); font-size: 0.92rem; max-width: 720px; }}
.system-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
}}
.system-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.15s ease;
}}
.system-card:hover {{ border-color: rgba(245,185,66,0.45); }}
.system-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }}
.system-title {{ font-weight: 700; font-size: 1.02rem; display: flex; align-items: center; gap: 8px; }}
.system-body {{ color: var(--muted); font-size: 0.89rem; margin: 0; flex: 1; }}
.system-foot {{
  display: flex; justify-content: space-between; align-items: center;
  padding-top: 10px; border-top: 1px solid var(--border); font-size: 0.83rem;
}}
.spotlight-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
  gap: 14px;
}}
.spotlight-card {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 18px 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}}
.spotlight-meta {{ color: var(--muted); font-size: 0.8rem; }}
.spotlight-title {{ font-weight: 700; font-size: 0.98rem; line-height: 1.35; }}
.spotlight-row {{
  display: flex; justify-content: space-between; align-items: center; gap: 12px;
  background: var(--surface-2); border: 1px solid var(--border); border-radius: 8px;
  padding: 10px 12px; font-size: 0.85rem;
}}
.spotlight-nums {{ display: flex; gap: 14px; align-items: baseline; flex-wrap: wrap; }}
.next-grid {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px; margin-top: 16px;
}}
.next-card {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 20px; display: flex; flex-direction: column; gap: 8px;
}}
.next-card h3 {{ margin: 0; font-size: 1.02rem; }}
.next-card p {{ margin: 0; color: var(--muted); font-size: 0.88rem; flex: 1; }}
.principles {{
  background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--accent);
  border-radius: var(--radius); padding: 18px 22px; margin-top: 28px;
}}
.principles h3 {{ margin: 0 0 8px; font-size: 1rem; }}
.principles ul {{ margin: 0; padding-left: 18px; color: var(--muted); font-size: 0.9rem; }}
.principles li {{ margin-bottom: 6px; }}
.provenance-mini {{
  font-size: 0.8rem; color: var(--muted); display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
}}
.provenance-mini code {{ font-family: var(--mono); color: var(--text); font-size: 0.78rem; }}
</style>
</head>
<body>
{nav}
<div class="container">
  <section class="hero">
    <div class="hero-eyebrow">🐝 Open-Source Mechanistic Exercise Physiology</div>
    <h1>One physiological model, tested continuously against real human training studies.</h1>
    <p>
      Most fitness apps use black-box scores or rules of thumb. <strong>{model_name}</strong> is a single
      differential-equation model of how your heart, muscles, mitochondria, and energy systems respond to training —
      continuously checked against primary sports-science papers, with every pass <em>and</em> every failure published openly.
    </p>
    <div class="hero-actions" id="hero-actions"></div>
  </section>

  <div class="stats" id="home-stats"></div>

  <div class="section-head">
    <div>
      <h2>How the model works (no PhD required)</h2>
      <p>
        Instead of hard-coding separate formulas for "Zone 2" or "HIIT", training outcomes emerge from shared biology.
        Click any system below to inspect the exact studies constraining it.
      </p>
    </div>
    <a class="btn" href="./evidence.html">Browse all checks →</a>
  </div>
  <div class="system-grid" id="system-grid"></div>

  <div class="section-head">
    <div>
      <h2>Model vs. real studies — live spotlights</h2>
      <p>
        Every number below is computed live from the current model commit against published human data — including studies where we still disagree.
      </p>
    </div>
    <a class="btn" href="./evidence.html#tab-targets">See open discrepancies →</a>
  </div>
  <div class="spotlight-grid" id="spotlight-grid"></div>

  <div class="principles">
    <h3>Why we publish our failures on the front page</h3>
    <ul>
      <li><strong>No paper-specific hacks:</strong> Every study is simulated by the exact same physiology equations. When a paper breaks our model, we track it publicly as an <em>Open Target</em> instead of hiding it.</li>
      <li><strong>Honest uncertainty, not fake precision:</strong> Two athletes doing the same plan respond differently. Our <a href="./distributional.html">Individual Variation (Monte Carlo)</a> report tests whether our predicted 95% spread matches real human biopsy and VO<sub>2max</sub> cohorts.</li>
      <li><strong>Community-auditable:</strong> Papers marked ⏳ were extracted automatically and welcome human double-checking — every row in the Evidence Dashboard has a one-click <em>Misread?</em> link.</li>
    </ul>
  </div>

  <div class="section-head">
    <div>
      <h2>Where to go next</h2>
      <p>Read the receipts here, or jump into the interactive simulator when you want to experiment with your own training.</p>
    </div>
  </div>
  <div class="next-grid">
    <div class="next-card">
      <h3>📊 Inspect the Evidence</h3>
      <p>Filter all quantitative checks by physiological system, search any study or author, and see every open discrepancy.</p>
      <a href="./evidence.html">Open Evidence Dashboard →</a>
    </div>
    <div class="next-card">
      <h3>🎲 Individual Variation (MC)</h3>
      <p>See how well our predicted athlete-to-athlete spread matches real individual responses across training cohorts.</p>
      <a href="./distributional.html">Open Monte Carlo Report →</a>
    </div>
    <div class="next-card">
      <h3>🧪 Play with the Model</h3>
      <p>Want to test training blocks, explore athlete profiles, or run interactive simulations? Head over to the interactive app.</p>
      <a href="https://webofbees.com" target="_blank" rel="noopener">Launch webofbees.com ↗</a>
    </div>
  </div>

  <footer>
    <div class="provenance-mini" id="home-provenance"></div>
    <div id="home-footer-links"></div>
  </footer>
</div>

<script id="wob-home-data" type="application/json">{data_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("wob-home-data").textContent);
const META = DATA.meta;
const SC = DATA.scorecard;
const CATALOG = DATA.catalog;
const CONCEPTS = DATA.concepts;
const DIST = DATA.distributional;

function esc(s) {{
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}
function shortSha(sha) {{ return sha ? String(sha).slice(0, 7) : "local"; }}
function fmtNum(v) {{
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") {{
    if (Math.abs(v) >= 1000 || (Math.abs(v) > 0 && Math.abs(v) < 0.001)) return v.toExponential(2);
    return Number(v.toPrecision(4)).toString();
  }}
  return String(v);
}}
function fmtFriendly(v, unit) {{
  if (typeof v !== "number") return fmtNum(v);
  if (unit === "fold_change") {{
    const pct = (v - 1) * 100;
    const sign = pct >= 0 ? "+" : "";
    return `${{sign}}${{pct.toFixed(1)}}%`;
  }}
  if (unit === "%" || unit === "percent") return `${{fmtNum(v)}}%`;
  return unit ? `${{fmtNum(v)}} ${{unit}}` : fmtNum(v);
}}

const modelUrl = `https://github.com/${{META.model_repo}}`;
const litUrl = `https://github.com/${{META.lit_repo}}`;
const totalChecks = CATALOG.reduce((acc, p) => acc + (p.records ? p.records.length : 0), 0);
const c = SC.counts || {{}};
const passing = (c.passed || 0) + (c.resolved_discrepancy || 0);
const unverified = CATALOG.filter(p => !p.human_verified).length;

document.getElementById("hero-actions").innerHTML = `
  <a class="btn btn-accent" href="./evidence.html">Explore the Evidence (${{totalChecks}} checks) →</a>
  <a class="btn" href="https://webofbees.com" target="_blank" rel="noopener">Play with the Model on webofbees.com ↗</a>
  <a class="btn" href="${{modelUrl}}">Model Repo</a>
  <a class="btn" href="${{litUrl}}">Literature Repo</a>
`;

document.getElementById("home-stats").innerHTML = `
  <div class="stat-card">
    <div class="stat-label">Studies Passing</div>
    <div class="stat-value" style="color:var(--pass)">${{passing}} / ${{SC.total_papers}}</div>
    <div class="stat-sub">Human studies matched by one shared set of equations (${{c.resolved_discrepancy || 0}} newly resolved).</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Open Scientific Targets</div>
    <div class="stat-value" style="color:var(--open)">${{c.open_discrepancy || 0}}</div>
    <div class="stat-sub">Studies where the model still disagrees with reality — tracked openly.</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Quantitative Checks</div>
    <div class="stat-value">${{totalChecks}}</div>
    <div class="stat-sub">Measured endpoints across ${{CONCEPTS.filter(x => x.rows.length > 0).length}} physiological domains.</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Awaiting Human Audit</div>
    <div class="stat-value" style="color:var(--accent)">${{unverified}}</div>
    <div class="stat-sub">Papers marked ⏳ — help verify our number extractions!</div>
  </div>
`;

const SYSTEM_GUIDES = [
  {{
    slug: "vo2max",
    icon: "🫀",
    name: "Aerobic Engine (VO2max)",
    blurb: "How much oxygen your heart and lungs can deliver at full gas — and how endurance training expands your aerobic ceiling over weeks and months.",
  }},
  {{
    slug: "mitochondria",
    icon: "⚡",
    name: "Cellular Power Plants (Mitochondria)",
    blurb: "Easy volume builds more mitochondrial mass (Vv_mito), high intensity sharpens mitochondrial quality (Q_mito), and excessive overload damages them.",
  }},
  {{
    slug: "lactate-power",
    icon: "🔥",
    name: "Lactate, Threshold & Pacing",
    blurb: "Lactate isn't waste — it's fuel shuttled between fast and slow fibres. Your threshold power is where lactate production finally outruns clearance.",
  }},
  {{
    slug: "hypertrophy",
    icon: "💪",
    name: "Muscle Size & Strength",
    blurb: "Heavy tension grows muscle fibres and strength, while adding mass dilutes mitochondrial density unless aerobic volume keeps pace.",
  }},
  {{
    slug: "acute-bioenergetics",
    icon: "🔋",
    name: "Second-by-Second Muscle Energy",
    blurb: "ATP, phosphocreatine (PCr), glycogen, and calcium signaling — the acute biochemistry that separates a 30-second sprint from a 2-hour steady effort.",
  }},
  {{
    slug: "sleep-recovery",
    icon: "😴",
    name: "Recovery, Glycogen & Overreaching",
    blurb: "Why piling on more training eventually backfires: muscle glycogen depletion, sleep restriction, and whole-body metabolic ceilings.",
  }},
];

const conceptBySlug = Object.fromEntries(CONCEPTS.map(x => [x.slug, x]));
document.getElementById("system-grid").innerHTML = SYSTEM_GUIDES.map(g => {{
  const sec = conceptBySlug[g.slug] || {{ rows: [] }};
  const total = sec.rows.length;
  const passCount = sec.rows.filter(r => r.passed).length;
  const badgeCls = total === 0 ? "badge-muted" : (passCount === total ? "badge-pass" : "badge-open");
  const badgeText = total === 0 ? "Coming soon" : `${{passCount}} / ${{total}} passing`;
  return `<div class="system-card">
    <div class="system-top">
      <div class="system-title"><span>${{g.icon}}</span><span>${{esc(g.name)}}</span></div>
      <span class="badge ${{badgeCls}}">${{badgeText}}</span>
    </div>
    <p class="system-body">${{esc(g.blurb)}}</p>
    <div class="system-foot">
      <span style="color:var(--muted)">${{total}} checks</span>
      <a href="./evidence.html#concept-${{g.slug}}">Inspect papers →</a>
    </div>
  </div>`;
}}).join("");

// Dynamic spotlights: prefer recognizable training studies if present, else pick first 3 with records
const PREFERRED_SPOTLIGHTS = [
  "botella_2025_mict_vs_sit_individual",
  "bergman_1999_training_lactate_kinetics",
  "dohlmann_2018_hit_intrinsic_mito",
  "filipas_2022_pyramidal_vs_polarized",
];
const byId = Object.fromEntries(CATALOG.map(p => [p.paper_id, p]));
const chosen = [];
for (const id of PREFERRED_SPOTLIGHTS) {{
  if (byId[id] && (byId[id].records || []).length > 0) chosen.push(byId[id]);
  if (chosen.length >= 3) break;
}}
if (chosen.length < 3) {{
  for (const p of CATALOG) {{
    if (chosen.length >= 3) break;
    if (!chosen.includes(p) && (p.records || []).length > 0) chosen.push(p);
  }}
}}

document.getElementById("spotlight-grid").innerHTML = chosen.map(p => {{
  const rec = (p.records || []).find(r => typeof r.model_value === "number") || p.records[0];
  const isPass = p.status === "passed" || p.status === "resolved_discrepancy";
  const badge = isPass
    ? `<span class="badge badge-pass">✅ Passing</span>`
    : `<span class="badge badge-open">🎯 Open Target</span>`;
  const modelStr = fmtFriendly(rec.model_value, rec.unit);
  const empStr = fmtFriendly(rec.reported_value, rec.unit);
  const litRef = META.lit_commit || "main";
  const paperUrl = `${{litUrl}}/blob/${{litRef}}/papers/${{p.paper_id}}/paper.md`;
  return `<div class="spotlight-card">
    <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
      <span class="spotlight-meta">${{esc(p.authors || p.paper_id)}} (${{esc(p.year || "")}})</span>
      ${{badge}}
    </div>
    <div class="spotlight-title">${{esc(p.title || p.paper_id)}}</div>
    <div class="spotlight-row">
      <div>
        <div style="color:var(--muted);font-size:0.74rem;text-transform:uppercase;letter-spacing:0.04em">Sample check</div>
        <div class="mono" style="font-size:0.79rem;margin-top:2px;word-break:break-word">${{esc(rec.param_key || rec.model_param)}}</div>
      </div>
      <div class="spotlight-nums">
        <div style="text-align:right">
          <div style="color:var(--muted);font-size:0.72rem">Model</div>
          <strong>${{esc(modelStr)}}</strong>
        </div>
        <div style="text-align:right">
          <div style="color:var(--muted);font-size:0.72rem">Study</div>
          <span>${{esc(empStr)}}</span>
        </div>
      </div>
    </div>
    <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.83rem;margin-top:auto">
      <a href="${{paperUrl}}">Read paper notes</a>
      <a href="./evidence.html?q=${{encodeURIComponent(p.paper_id)}}">View all checks →</a>
    </div>
  </div>`;
}}).join("") || `<div style="color:var(--muted)">No studies loaded yet.</div>`;

const modelCommitHtml = META.model_commit
  ? `<a href="${{modelUrl}}/commit/${{META.model_commit}}"><code>${{shortSha(META.model_commit)}}</code></a>`
  : `<code>local</code>`;
const litCommitHtml = META.lit_commit
  ? `<a href="${{litUrl}}/commit/${{META.lit_commit}}"><code>${{shortSha(META.lit_commit)}}</code></a>`
  : `<code>local</code>`;
document.getElementById("home-provenance").innerHTML = `
  <span>Model: <strong>${{esc(META.model_name)}}</strong> <code>v${{esc(SC.wob_human_physiology_version)}}</code> @ ${{modelCommitHtml}}</span>
  <span>Literature: ${{litCommitHtml}}</span>
  <span>Built: <code>${{esc((SC.generated_at || "").slice(0, 19).replace("T", " "))}} UTC</code></span>
  <span>JSON: <a href="./data/scorecard.json">scorecard</a> · <a href="./data/catalog.json">catalog</a> · <a href="./data/distributional.json">distributional</a></span>
`;
document.getElementById("home-footer-links").innerHTML = `
  <a href="${{modelUrl}}">Model Repo</a> ·
  <a href="${{litUrl}}">Literature Repo</a> ·
  <a href="${{litUrl}}/issues/new?title=${{encodeURIComponent('New empirical paper / dataset suggestion')}}">Submit Paper</a>
`;
</script>
</body>
</html>
"""


def _render_evidence_html(payload: Dict[str, Any]) -> str:
    data_json = _safe_json_for_script(payload)
    model_name = payload["meta"]["model_name"]
    nav = _render_nav_html(model_name, "evidence")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{model_name} — Empirical Evidence Dashboard</title>
<style>
{_SHARED_CSS}
header {{
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  border-bottom: 1px solid var(--border);
  padding-bottom: 20px;
  margin-bottom: 20px;
}}
h1 {{ margin: 0 0 6px; font-size: 1.65rem; letter-spacing: -0.02em; }}
.subtitle {{ color: var(--muted); font-size: 0.94rem; max-width: 720px; margin: 0; }}
.header-links {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }}
.provenance {{
  display: flex; flex-wrap: wrap; gap: 14px; align-items: center;
  font-size: 0.82rem; color: var(--muted);
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 10px 14px; margin-bottom: 20px;
}}
.provenance code {{ font-family: var(--mono); color: var(--text); font-size: 0.8rem; }}
.stats {{
  display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
  gap: 12px; margin-bottom: 24px;
}}
.stat-card {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  padding: 14px 16px;
}}
.stat-label {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }}
.stat-value {{ font-size: 1.65rem; font-weight: 700; margin-top: 4px; }}
.stat-sub {{ font-size: 0.78rem; color: var(--muted); margin-top: 2px; }}
.tabs {{
  display: flex; flex-wrap: wrap; gap: 8px;
  border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 20px;
}}
.tab {{
  padding: 8px 16px; border-radius: 8px; border: 1px solid transparent;
  background: transparent; color: var(--muted); font-weight: 600; font-size: 0.9rem; cursor: pointer;
}}
.tab:hover {{ color: var(--text); background: var(--surface); }}
.tab.active {{ background: var(--accent-dim); color: var(--accent); border-color: rgba(245,185,66,0.4); }}
.controls {{
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 18px;
}}
input[type="search"], select {{
  background: var(--surface); border: 1px solid var(--border); color: var(--text);
  border-radius: 8px; padding: 8px 12px; font-size: 0.88rem;
}}
input[type="search"] {{ min-width: 260px; flex: 1; }}
.concept-pills {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }}
.pill {{
  padding: 6px 12px; border-radius: 999px; font-size: 0.82rem; font-weight: 500;
  border: 1px solid var(--border); background: var(--surface); color: var(--text);
  cursor: pointer;
}}
.pill.active {{ border-color: var(--accent); background: var(--accent-dim); color: var(--accent); }}
.concept-section {{
  background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  margin-bottom: 20px; overflow: hidden;
}}
.concept-header {{
  padding: 16px 18px; border-bottom: 1px solid var(--border);
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px;
}}
.concept-header h2 {{ margin: 0; font-size: 1.15rem; }}
.concept-desc {{ color: var(--muted); font-size: 0.86rem; margin: 4px 0 0; }}
.table-wrap {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.84rem; }}
table.checks-table {{ table-layout: fixed; }}
th, td {{ padding: 10px 10px; text-align: left; border-bottom: 1px solid var(--border); vertical-align: middle; overflow-wrap: anywhere; }}
th {{ font-size: 0.73rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); background: rgba(255,255,255,0.02); }}
tr:last-child td {{ border-bottom: none; }}
.col-param {{ width: 27%; }}
.col-model {{ width: 9%; }}
.col-emp {{ width: 13%; }}
.col-ci {{ width: 11%; }}
.col-fit {{ width: 15%; }}
.col-paper {{ width: 16%; }}
.col-actions {{ width: 9%; }}
.val-sub {{ display: block; color: var(--muted); font-size: 0.73rem; font-weight: 400; }}
.fit-cell {{ display: flex; flex-direction: column; align-items: flex-start; gap: 3px; }}
.legend {{ font-size: 0.82rem; color: var(--muted); margin: -6px 0 16px; display: flex; flex-wrap: wrap; gap: 14px; }}
.actions {{ display: flex; flex-direction: column; gap: 4px; font-size: 0.78rem; }}
.card-list {{ display: grid; gap: 14px; }}
.target-card {{
  background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--open);
  border-radius: var(--radius); padding: 16px 18px;
}}
.target-card.regression {{ border-left-color: var(--fail); }}
.target-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; margin-bottom: 8px; }}
.target-note {{ color: var(--muted); font-size: 0.88rem; margin: 8px 0 10px; }}
.chip-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }}
.chip {{
  font-family: var(--mono); font-size: 0.76rem; padding: 3px 8px;
  border-radius: 6px; background: var(--surface-2); border: 1px solid var(--border); color: var(--text);
}}
.empty {{ color: var(--muted); padding: 28px; text-align: center; background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); }}
</style>
</head>
<body>
{nav}
<div class="container">
  <header>
    <div>
      <h1>📊 Empirical Evidence Dashboard</h1>
      <p class="subtitle">
        Every quantitative constraint from primary human literature projected onto <strong>{model_name}</strong>.
        Notice a weird prediction or suspect a misread paper? Click <em>Misread?</em> on any row to flag it.
      </p>
    </div>
    <div class="header-links" id="header-links"></div>
  </header>

  <div class="provenance" id="provenance-bar"></div>
  <div class="stats" id="stats-grid"></div>

  <div class="tabs" role="tablist">
    <button class="tab active" data-tab="concepts">By Model Output</button>
    <button class="tab" data-tab="targets">Open Targets</button>
    <button class="tab" data-tab="papers">All Papers</button>
    <a class="tab" href="./distributional.html" id="mc-tab-link">Monte Carlo Intervals ↗</a>
  </div>

  <div id="tab-concepts">
    <div class="controls">
      <input type="search" id="concept-search" placeholder="Filter parameter, paper ID, author, or unit (e.g. VO2max, lactate, PCr)..." />
      <select id="concept-status">
        <option value="all">All check statuses</option>
        <option value="failed">Failing / Open targets only</option>
        <option value="passed">Passing only</option>
      </select>
    </div>
    <div class="legend">
      <span><strong>Fit bar:</strong> shaded band = study pass interval · vertical tick = study mean · dot = model prediction</span>
      <span><strong>⏳</strong> = auto-extracted, awaiting human audit · <strong>✅</strong> = human-verified</span>
    </div>
    <div class="concept-pills" id="concept-pills"></div>
    <div id="concept-container"></div>
  </div>

  <div id="tab-targets" style="display:none">
    <div id="targets-container" class="card-list"></div>
  </div>

  <div id="tab-papers" style="display:none">
    <div class="controls">
      <input type="search" id="paper-search" placeholder="Search paper ID, title, authors, journal..." />
      <select id="paper-status">
        <option value="all">All statuses</option>
        <option value="passed">Passing</option>
        <option value="resolved_discrepancy">Newly Resolved</option>
        <option value="open_discrepancy">Open Target</option>
        <option value="deferred">Deferred</option>
        <option value="regression">Regression</option>
      </select>
      <select id="paper-verified">
        <option value="all">Human verification: All</option>
        <option value="false">Needs human verification (⏳)</option>
        <option value="true">Human verified (✅)</option>
      </select>
      <select id="paper-quality">
        <option value="all">Study quality: All</option>
        <option value="standard">standard</option>
        <option value="low">low</option>
        <option value="trash">trash</option>
      </select>
    </div>
    <div class="concept-section">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Paper</th>
              <th>Citation</th>
              <th>Quality</th>
              <th>Verified</th>
              <th>Status</th>
              <th>Links</th>
            </tr>
          </thead>
          <tbody id="papers-tbody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <footer>
    <div>Generated by <code>wob-lit build-site</code> · Raw JSON: <a href="./data/scorecard.json">scorecard.json</a> · <a href="./data/catalog.json">catalog.json</a> · <a href="./data/distributional.json">distributional.json</a></div>
    <div id="footer-links"></div>
  </footer>
</div>

<script id="wob-data" type="application/json">{data_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("wob-data").textContent);
const META = DATA.meta;
const SC = DATA.scorecard;
const CATALOG = DATA.catalog;
const CONCEPTS = DATA.concepts;
const DIST = DATA.distributional;

function esc(s) {{
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}
function shortSha(sha) {{
  return sha ? String(sha).slice(0, 7) : "local";
}}
function fmtNum(v) {{
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "number") {{
    if (Math.abs(v) >= 1000 || (Math.abs(v) > 0 && Math.abs(v) < 0.001)) return v.toExponential(2);
    return Number(v.toPrecision(4)).toString();
  }}
  return String(v);
}}
function litBase() {{
  const ref = META.lit_commit || "main";
  return `https://github.com/${{META.lit_repo}}/blob/${{ref}}/papers`;
}}
function issueUrl(paperId, paramName) {{
  const title = paramName
    ? `Extraction check: ${{paperId}} (${{paramName}})`
    : `Extraction check: ${{paperId}}`;
  const body = [
    `**Paper:** \\`${{paperId}}\\``,
    paramName ? `**Parameter:** \\`${{paramName}}\\`` : "",
    `**Model:** \\`${{META.model_name}}\\` @ \\`${{shortSha(META.model_commit)}}\\``,
    "",
    "Describe what looks misread or needs verification in the extracted numbers:",
  ].filter(Boolean).join("\\n");
  return `https://github.com/${{META.lit_repo}}/issues/new?title=${{encodeURIComponent(title)}}&body=${{encodeURIComponent(body)}}`;
}}
function statusBadge(status) {{
  const map = {{
    passed: ['badge-pass', '✅ PASS'],
    resolved_discrepancy: ['badge-resolved', '🎉 RESOLVED'],
    open_discrepancy: ['badge-open', '🎯 OPEN TARGET'],
    deferred: ['badge-muted', '⏸ DEFERRED'],
    regression: ['badge-fail', '❌ REGRESSION'],
  }};
  const [cls, label] = map[status] || ['badge-muted', status];
  return `<span class="badge ${{cls}}">${{label}}</span>`;
}}

function rangeSvg(modelVal, reportedVal, ciLo, ciHi, passed, paperStatus) {{
  if (typeof modelVal !== "number" || typeof ciLo !== "number" || typeof ciHi !== "number" || ciHi <= ciLo) {{
    return "";
  }}
  const vals = [modelVal, ciLo, ciHi];
  if (typeof reportedVal === "number") vals.push(reportedVal);
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const span = (hi - lo) || 1;
  const pad = span * 0.12;
  const minX = lo - pad;
  const maxX = hi + pad;
  const toX = (x) => 6 + ((x - minX) / (maxX - minX)) * 128;
  const x1 = toX(ciLo).toFixed(1);
  const x2 = toX(ciHi).toFixed(1);
  const xm = toX(modelVal).toFixed(1);
  const xr = typeof reportedVal === "number" ? toX(reportedVal).toFixed(1) : null;
  const dotColor = passed ? "#34d399" : (paperStatus === "open_discrepancy" ? "#fbbf24" : "#f87171");
  return `<svg width="140" height="22" viewBox="0 0 140 22" title="Model: ${{fmtNum(modelVal)}} vs CI [${{fmtNum(ciLo)}}, ${{fmtNum(ciHi)}}]">
    <line x1="6" y1="11" x2="134" y2="11" stroke="#2b3242" stroke-width="2" />
    <rect x="${{x1}}" y="7" width="${{Math.max(2, x2 - x1).toFixed(1)}}" height="8" rx="3" fill="rgba(154,164,184,0.28)" stroke="#9aa4b8" stroke-width="1" />
    ${{xr !== null ? `<line x1="${{xr}}" y1="4" x2="${{xr}}" y2="18" stroke="#e6e9f2" stroke-width="1.5" />` : ""}}
    <circle cx="${{xm}}" cy="11" r="4.2" fill="${{dotColor}}" stroke="#0f1117" stroke-width="1.2" />
  </svg>`;
}}

// Header & Provenance
const modelUrl = `https://github.com/${{META.model_repo}}`;
const litUrl = `https://github.com/${{META.lit_repo}}`;
document.getElementById("header-links").innerHTML = `
  <a class="btn" href="${{modelUrl}}">Model Repo</a>
  <a class="btn" href="${{litUrl}}">Literature Repo</a>
  <a class="btn btn-accent" href="${{litUrl}}/issues/new?title=${{encodeURIComponent('New empirical paper / dataset suggestion')}}">Submit Paper / Issue</a>
`;
document.getElementById("footer-links").innerHTML = `
  Model bug? <a href="${{modelUrl}}/issues/new">Open issue in ${{esc(META.model_repo)}}</a> ·
  Misread paper? <a href="${{litUrl}}/issues/new">Open issue in ${{esc(META.lit_repo)}}</a>
`;

const modelCommitHtml = META.model_commit
  ? `<a href="${{modelUrl}}/commit/${{META.model_commit}}"><code>${{shortSha(META.model_commit)}}</code></a>`
  : `<code>local</code>`;
const litCommitHtml = META.lit_commit
  ? `<a href="${{litUrl}}/commit/${{META.lit_commit}}"><code>${{shortSha(META.lit_commit)}}</code></a>`
  : `<code>local</code>`;

let mcStatusHtml = `<span class="badge badge-muted">MC not built yet</span>`;
if (DIST && DIST.total_distributional_papers > 0) {{
  const mcSha = DIST.model_commit;
  const upToDate = mcSha && META.model_commit && mcSha === META.model_commit;
  mcStatusHtml = upToDate
    ? `<span class="badge badge-pass">MC up to date (${{shortSha(mcSha)}})</span>`
    : `<span class="badge badge-open">MC last built @ ${{shortSha(mcSha)}}</span>`;
}}
document.getElementById("provenance-bar").innerHTML = `
  <span>Model: <strong>${{esc(META.model_name)}}</strong> <code>v${{esc(SC.wob_human_physiology_version)}}</code> @ ${{modelCommitHtml}}</span>
  <span>Literature: <strong>${{esc(META.lit_repo)}}</strong> @ ${{litCommitHtml}}</span>
  <span>Built: <code>${{esc((SC.generated_at || "").slice(0, 19).replace("T", " "))}} UTC</code></span>
  <a href="./distributional.html" style="margin-left:auto">${{mcStatusHtml}}</a>
`;

// Stats
const c = SC.counts;
const passing = (c.passed || 0) + (c.resolved_discrepancy || 0);
const unverified = CATALOG.filter(p => !p.human_verified).length;
const totalChecks = CATALOG.reduce((acc, p) => acc + (p.records ? p.records.length : 0), 0);
document.getElementById("stats-grid").innerHTML = `
  <div class="stat-card">
    <div class="stat-label">Passing Papers</div>
    <div class="stat-value" style="color:var(--pass)">${{passing}} / ${{SC.total_papers}}</div>
    <div class="stat-sub">${{c.resolved_discrepancy || 0}} newly resolved</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Open Compression Targets</div>
    <div class="stat-value" style="color:var(--open)">${{c.open_discrepancy || 0}}</div>
    <div class="stat-sub">Known discrepancies tracked</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Quantitative Checks</div>
    <div class="stat-value">${{totalChecks}}</div>
    <div class="stat-sub">Across ${{CONCEPTS.filter(x => x.rows.length > 0).length}} physiological domains</div>
  </div>
  <div class="stat-card">
    <div class="stat-label">Awaiting Human Audit</div>
    <div class="stat-value" style="color:var(--accent)">${{unverified}}</div>
    <div class="stat-sub">Papers marked ⏳ — help verify!</div>
  </div>
`;

// Concept pills & rendering
let activeConcept = "all";
function renderConceptPills() {{
  const pills = [{{ slug: "all", title: "All Outputs", count: totalChecks }}].concat(
    CONCEPTS.filter(x => x.rows.length > 0).map(x => ({{ slug: x.slug, title: x.title, count: x.rows.length }}))
  );
  document.getElementById("concept-pills").innerHTML = pills.map(p =>
    `<button class="pill ${{activeConcept === p.slug ? 'active' : ''}}" data-slug="${{p.slug}}">${{esc(p.title)}} (${{p.count}})</button>`
  ).join("");
  document.querySelectorAll("#concept-pills .pill").forEach(btn => {{
    btn.addEventListener("click", () => {{
      activeConcept = btn.dataset.slug;
      if (activeConcept !== "all") history.replaceState(null, "", `#concept-${{activeConcept}}`);
      else history.replaceState(null, "", "#");
      renderConceptPills();
      renderConcepts();
    }});
  }});
}}

function fmtCellVal(v, unit, bold) {{
  if (typeof v !== "number") return fmtNum(v);
  if (unit === "fold_change") {{
    const pct = (v - 1) * 100;
    const sign = pct >= 0 ? "+" : "";
    const main = `${{sign}}${{pct.toFixed(1)}}%`;
    return `${{bold ? `<strong>${{main}}</strong>` : main}}<span class="val-sub">${{fmtNum(v)}}×</span>`;
  }}
  const main = fmtNum(v);
  return bold ? `<strong>${{main}}</strong>` : main;
}}

function renderConcepts() {{
  const q = document.getElementById("concept-search").value.trim().toLowerCase();
  const st = document.getElementById("concept-status").value;
  const container = document.getElementById("concept-container");
  const sections = CONCEPTS.filter(sec => sec.rows.length > 0 && (activeConcept === "all" || sec.slug === activeConcept));
  let html = "";
  for (const sec of sections) {{
    const rows = sec.rows.filter(r => {{
      if (st === "passed" && !r.passed) return false;
      if (st === "failed" && r.passed) return false;
      if (!q) return true;
      return `${{r.paper_id}} ${{r.authors}} ${{r.model_param}} ${{r.param_key}} ${{r.unit}}`.toLowerCase().includes(q);
    }});
    if (rows.length === 0) continue;
    const passCount = rows.filter(r => r.passed).length;
    html += `<section class="concept-section" id="concept-${{sec.slug}}">
      <div class="concept-header">
        <div>
          <h2>${{esc(sec.title)}}</h2>
          <p class="concept-desc">${{esc(sec.description)}}</p>
        </div>
        <span class="badge ${{passCount === rows.length ? 'badge-pass' : 'badge-open'}}">${{passCount}} / ${{rows.length}} passing</span>
      </div>
      <div class="table-wrap">
        <table class="checks-table">
          <thead>
            <tr>
              <th class="col-param">Model Parameter</th>
              <th class="col-model">Model</th>
              <th class="col-emp">Empirical (± SE)</th>
              <th class="col-ci">Pass Interval</th>
              <th class="col-fit">Fit</th>
              <th class="col-paper">Paper</th>
              <th class="col-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
            ${{rows.map(r => {{
              const se = r.reported_se !== null && r.reported_se !== undefined ? ` ± ${{fmtNum(r.reported_se)}}` : "";
              const hv = r.human_verified ? "✅" : "⏳";
              const icon = r.passed ? '<span class="badge badge-pass">PASS</span>' : (r.paper_status === 'open_discrepancy' ? '<span class="badge badge-open">OPEN</span>' : '<span class="badge badge-fail">FAIL</span>');
              const empHtml = r.unit === "fold_change"
                ? `${{fmtCellVal(r.reported_value, r.unit, false)}}<span class="val-sub">${{se ? `SE${{se}} · ` : ""}}fold_change</span>`
                : `${{fmtNum(r.reported_value)}}${{se}} <span style="color:var(--muted)">${{esc(r.unit || "")}}</span>`;
              return `<tr>
                <td class="mono">${{esc(r.model_param || r.param_key)}}</td>
                <td class="mono">${{fmtCellVal(r.model_value, r.unit, true)}}</td>
                <td class="mono">${{empHtml}}</td>
                <td class="mono">[${{fmtNum(r.ci[0])}}, ${{fmtNum(r.ci[1])}}]</td>
                <td><div class="fit-cell">${{rangeSvg(r.model_value, r.reported_value, r.ci[0], r.ci[1], r.passed, r.paper_status)}} ${{icon}}</div></td>
                <td><a href="${{litBase()}}/${{r.paper_id}}/paper.md">${{esc(r.paper_id)}}</a> <span title="${{r.human_verified ? 'Human verified' : 'Awaiting human audit'}}">${{hv}}</span></td>
                <td><div class="actions">
                  <a href="${{litBase()}}/${{r.paper_id}}/numbers.yaml">numbers.yaml</a>
                  <a href="${{issueUrl(r.paper_id, r.model_param || r.param_key)}}">Misread?</a>
                </div></td>
              </tr>`;
            }}).join("")}}
          </tbody>
        </table>
      </div>
    </section>`;
  }}
  container.innerHTML = html || `<div class="empty">No parameter checks match the current filter.</div>`;
}}

// Open Targets
function renderTargets() {{
  const targets = CATALOG.filter(p => p.status === "open_discrepancy" || p.status === "regression");
  const el = document.getElementById("targets-container");
  if (!targets.length) {{
    el.innerHTML = `<div class="empty">No open discrepancies or regressions!</div>`;
    return;
  }}
  el.innerHTML = targets.map(p => {{
    const failedParams = (p.records || []).filter(r => !r.passed).map(r => r.param_key || r.model_param);
    const failedStruct = (p.structural_records || []).filter(s => !s.passed).map(s => s.constraint_id);
    return `<div class="target-card ${{p.status === 'regression' ? 'regression' : ''}}">
      <div class="target-head">
        <div>
          <strong><a href="${{litBase()}}/${{p.paper_id}}/paper.md">${{esc(p.paper_id)}}</a></strong>
          <span style="color:var(--muted); margin-left:8px">${{esc(p.authors || "")}} (${{esc(p.year || "")}})</span>
        </div>
        <div>${{statusBadge(p.status)}}</div>
      </div>
      <div class="target-note">${{esc(p.discrepancy_note || p.error_message || "Tracked discrepancy.")}}</div>
      <div class="chip-row">
        ${{failedParams.map(k => `<span class="chip">param: ${{esc(k)}}</span>`).join("")}}
        ${{failedStruct.map(k => `<span class="chip">structural: ${{esc(k)}}</span>`).join("")}}
      </div>
      <div class="actions">
        <a href="${{litBase()}}/${{p.paper_id}}/paper.md">Read paper.md</a>
        <a href="${{litBase()}}/${{p.paper_id}}/numbers.yaml">Inspect numbers.yaml</a>
        <a href="${{issueUrl(p.paper_id)}}">Misread paper?</a>
      </div>
    </div>`;
  }}).join("");
}}

// All Papers
function renderPapers() {{
  const q = document.getElementById("paper-search").value.trim().toLowerCase();
  const st = document.getElementById("paper-status").value;
  const hv = document.getElementById("paper-verified").value;
  const sq = document.getElementById("paper-quality").value;
  const rows = CATALOG.filter(p => {{
    if (st !== "all" && p.status !== st) return false;
    if (hv === "true" && !p.human_verified) return false;
    if (hv === "false" && p.human_verified) return false;
    if (sq !== "all" && p.study_quality !== sq) return false;
    if (!q) return true;
    return `${{p.paper_id}} ${{p.title}} ${{p.authors}} ${{p.journal}} ${{p.year}}`.toLowerCase().includes(q);
  }});
  document.getElementById("papers-tbody").innerHTML = rows.map(p => `<tr>
    <td class="mono"><a href="${{litBase()}}/${{p.paper_id}}/paper.md">${{esc(p.paper_id)}}</a></td>
    <td>${{esc(p.authors || "")}} (${{esc(p.year || "")}}), <em>${{esc(p.journal || "")}}</em></td>
    <td><span class="badge badge-muted">${{esc(p.study_quality)}}</span></td>
    <td>${{p.human_verified ? "✅" : "⏳"}}</td>
    <td>${{statusBadge(p.status)}}</td>
    <td class="actions">
      <a href="${{litBase()}}/${{p.paper_id}}/numbers.yaml">numbers.yaml</a>
      <a href="${{issueUrl(p.paper_id)}}">Misread?</a>
    </td>
  </tr>`).join("") || `<tr><td colspan="6" style="text-align:center;color:var(--muted)">No matching papers.</td></tr>`;
}}

function switchTab(target) {{
  document.querySelectorAll(".tab[data-tab]").forEach(b => {{
    b.classList.toggle("active", b.dataset.tab === target);
  }});
  ["concepts", "targets", "papers"].forEach(id => {{
    document.getElementById(`tab-${{id}}`).style.display = id === target ? "" : "none";
  }});
}}

// Tab switching & deep-link anchors
document.querySelectorAll(".tab[data-tab]").forEach(btn => {{
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
}});

["concept-search", "concept-status"].forEach(id => document.getElementById(id).addEventListener("input", renderConcepts));
["paper-search", "paper-status", "paper-verified", "paper-quality"].forEach(id => document.getElementById(id).addEventListener("input", renderPapers));

const params = new URLSearchParams(location.search);
if (params.get("q")) {{
  document.getElementById("concept-search").value = params.get("q");
}}
if (location.hash === "#tab-targets") {{
  switchTab("targets");
}} else if (location.hash === "#tab-papers") {{
  switchTab("papers");
}} else if (location.hash && location.hash.startsWith("#concept-")) {{
  const slug = location.hash.replace("#concept-", "");
  if (CONCEPTS.some(c => c.slug === slug)) activeConcept = slug;
}}
renderConceptPills();
renderConcepts();
renderTargets();
renderPapers();
</script>
</body>
</html>
"""


def _render_distributional_html(payload: Dict[str, Any]) -> str:
    data_json = _safe_json_for_script(payload)
    model_name = payload["meta"]["model_name"]
    nav = _render_nav_html(model_name, "distributional")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{model_name} — Individual Variation &amp; Monte Carlo Calibration</title>
<style>
{_SHARED_CSS}
header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 16px; border-bottom: 1px solid var(--border); padding-bottom: 20px; margin-bottom: 22px; }}
h1 {{ margin: 0 0 6px; font-size: 1.65rem; letter-spacing: -0.02em; }}
.subtitle {{ color: var(--muted); font-size: 0.94rem; max-width: 740px; margin: 0; }}
.explainer {{
  background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--accent);
  border-radius: var(--radius); padding: 14px 18px; margin-bottom: 18px; font-size: 0.9rem; color: var(--muted);
}}
.explainer strong {{ color: var(--text); }}
.banner {{
  background: var(--surface); border: 1px solid var(--border); border-left: 4px solid var(--accent);
  border-radius: var(--radius); padding: 14px 18px; margin-bottom: 22px;
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px;
  font-size: 0.88rem;
}}
.banner.uptodate {{ border-left-color: var(--pass); }}
.banner.stale {{ border-left-color: var(--open); }}
.banner code {{ font-family: var(--mono); font-size: 0.83rem; }}
.paper-card {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); margin-bottom: 18px; overflow: hidden; }}
.paper-head {{ padding: 14px 18px; border-bottom: 1px solid var(--border); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }}
.table-wrap {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
th, td {{ padding: 9px 14px; text-align: left; border-bottom: 1px solid var(--border); }}
th {{ font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); background: rgba(255,255,255,0.02); }}
tr:last-child td {{ border-bottom: none; }}
.note {{ padding: 11px 18px; color: var(--muted); font-size: 0.84rem; border-top: 1px solid var(--border); background: rgba(255,255,255,0.015); }}
.note summary {{ cursor: pointer; font-weight: 600; color: var(--muted); }}
.note summary:hover {{ color: var(--text); }}
.note p {{ margin: 8px 0 0; }}
.empty {{ background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 32px; text-align: center; color: var(--muted); }}
</style>
</head>
<body>
{nav}
<div class="container">
  <header>
    <div>
      <h1>🎲 Individual Variation &amp; Monte Carlo Calibration</h1>
      <p class="subtitle">
        Testing whether our predicted athlete-to-athlete spread (95% Monte Carlo intervals &amp; individual-participant PIT uniformity)
        matches real human training cohorts.
      </p>
    </div>
    <div style="display:flex;gap:10px;flex-wrap:wrap">
      <a class="btn" href="./evidence.html">← Evidence Dashboard</a>
      <a class="btn" href="./data/distributional.json">Raw JSON</a>
    </div>
  </header>

  <div class="explainer">
    <strong>Why this matters:</strong> Group averages hide huge real-world variation — two athletes on the same 8-week plan do not get identical VO<sub>2max</sub> or mitochondrial gains.
    A model that cheats by making its uncertainty bars huge fails our <strong>PIT uniformity</strong> test just as strictly as one that is overconfident and too narrow.
  </div>

  <div id="commit-banner"></div>
  <div id="mc-content"></div>
</div>

<script id="wob-mc-data" type="application/json">{data_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("wob-mc-data").textContent);
const META = DATA.meta;
const DIST = DATA.distributional;

function esc(s) {{ return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;"); }}
function shortSha(s) {{ return s ? String(s).slice(0, 7) : "local"; }}
function fmt(v) {{ return typeof v === "number" ? Number(v.toPrecision(4)).toString() : (v ?? "—"); }}

const modelUrl = `https://github.com/${{META.model_repo}}`;
const litUrl = `https://github.com/${{META.lit_repo}}`;

const banner = document.getElementById("commit-banner");
const content = document.getElementById("mc-content");

if (!DIST || !DIST.papers || DIST.papers.length === 0) {{
  banner.innerHTML = `<div class="banner">
    <div><strong>No Monte Carlo distributional build recorded yet.</strong></div>
    <span class="badge badge-muted">Run workflow with run_distributional=true</span>
  </div>`;
  content.innerHTML = `<div class="empty">
    Trigger the GitHub Pages workflow manually (<code>workflow_dispatch</code> → <code>run_distributional: true</code>) or run
    <code>wob-lit run ... --distributional --distributional-report distributional.json</code> locally to populate this page.
  </div>`;
}} else {{
  const mcCommit = DIST.model_commit;
  const curCommit = META.model_commit;
  const upToDate = Boolean(mcCommit && curCommit && mcCommit === curCommit);
  const mcCommitLink = mcCommit ? `<a href="${{modelUrl}}/commit/${{mcCommit}}"><code>${{shortSha(mcCommit)}}</code></a>` : `<code>local</code>`;
  const curCommitLink = curCommit ? `<a href="${{modelUrl}}/commit/${{curCommit}}"><code>${{shortSha(curCommit)}}</code></a>` : `<code>local</code>`;
  const litCommitLink = DIST.lit_commit ? `<a href="${{litUrl}}/commit/${{DIST.lit_commit}}"><code>${{shortSha(DIST.lit_commit)}}</code></a>` : `<code>local</code>`;

  banner.innerHTML = `<div class="banner ${{upToDate ? 'uptodate' : 'stale'}}">
    <div>
      <div><strong>Last Monte Carlo build:</strong> model ${{mcCommitLink}} (<code>v${{esc(DIST.wob_human_physiology_version)}}</code>) · literature ${{litCommitLink}} · <code>${{esc((DIST.generated_at || "").slice(0, 19).replace("T", " "))}} UTC</code></div>
      <div style="color:var(--muted);font-size:0.83rem;margin-top:4px">
        ${{upToDate
          ? "Matches the current model commit deployed on the main dashboard."
          : `Current model HEAD is ${{curCommitLink}}. Trigger a forced MC run to refresh distributional intervals against the latest commit.`}}
      </div>
    </div>
    <div>
      <span class="badge ${{upToDate ? 'badge-pass' : 'badge-open'}}">${{upToDate ? "✅ Up to date" : "⏳ Built on earlier commit"}}</span>
      <span class="badge badge-muted" style="margin-left:6px">${{DIST.passed_count}} / ${{DIST.total_distributional_papers}} passing</span>
    </div>
  </div>`;

  content.innerHTML = DIST.papers.map(p => {{
    const litRef = DIST.lit_commit || "main";
    const paperHref = `${{litUrl}}/blob/${{litRef}}/papers/${{p.paper_id}}/paper.md`;
    const badge = p.passed
      ? `<span class="badge badge-pass">✅ PASS</span>`
      : `<span class="badge badge-open">🎯 FAIL / OPEN</span>`;
    let bodyHtml = "";
    const res = p.result || {{}};
    if (p.kind === "mc_interval" && res.arms) {{
      const rows = Object.entries(res.arms).map(([arm, st]) => `<tr>
        <td class="mono">${{esc(arm)}}</td>
        <td class="mono">${{fmt(st.mc_mean)}}</td>
        <td class="mono">[${{fmt(st.mc_ci95_lo)}}, ${{fmt(st.mc_ci95_hi)}}]</td>
        <td class="mono">${{fmt(st.emp_mean)}} ± ${{fmt(st.emp_sd)}}</td>
        <td class="mono">${{typeof st.contained_mass === "number" ? (st.contained_mass * 100).toFixed(1) + "%" : "—"}}</td>
        <td>${{st.passed ? '<span class="badge badge-pass">PASS</span>' : '<span class="badge badge-open">FAIL</span>'}}</td>
      </tr>`).join("");
      bodyHtml = `<div class="table-wrap"><table>
        <thead><tr><th>Endpoint / Arm</th><th>MC Mean</th><th>MC 95% Interval</th><th>Empirical Mean ± SD</th><th>Contained Mass</th><th>Status</th></tr></thead>
        <tbody>${{rows}}</tbody>
      </table></div>`;
    }} else if (p.kind === "pit_ks" && res.per_endpoint) {{
      const rows = Object.entries(res.per_endpoint).map(([ep, st]) => `<tr>
        <td class="mono">${{esc(ep)}}</td>
        <td class="mono">${{fmt(st.p_value)}}</td>
        <td class="mono">${{typeof st.coverage_95 === "number" ? (st.coverage_95 * 100).toFixed(1) + "%" : "—"}}</td>
        <td class="mono">${{fmt(st.ks_stat ?? st.statistic)}}</td>
      </tr>`).join("");
      bodyHtml = `<div style="padding:10px 18px;font-size:0.84rem;color:var(--muted)">
        Pooled post-intervention PIT KS <code>p = ${{fmt(res.post_pooled_ks_p)}}</code> · Pre-intervention 95% coverage: <code>${{typeof res.pre_coverage_95 === "number" ? (res.pre_coverage_95 * 100).toFixed(1) + "%" : "—"}}</code>
      </div>
      <div class="table-wrap"><table>
        <thead><tr><th>Cohort × Endpoint</th><th>PIT KS p-value</th><th>95% Coverage</th><th>KS Statistic</th></tr></thead>
        <tbody>${{rows}}</tbody>
      </table></div>`;
    }}
    let noteHtml = "";
    if (p.error) {{
      noteHtml = `<div class="note"><strong style="color:var(--fail)">Error:</strong> ${{esc(p.error)}}</div>`;
    }} else if (p.discrepancy_note) {{
      noteHtml = `<details class="note"><summary>Tracked literature note (overall study status, may predate latest MC numbers)</summary><p>${{esc(p.discrepancy_note)}}</p></details>`;
    }}
    return `<div class="paper-card">
      <div class="paper-head">
        <div>
          <strong><a href="${{paperHref}}">${{esc(p.paper_id)}}</a></strong>
          <span style="color:var(--muted);margin-left:8px">${{esc(p.authors || "")}} (${{esc(p.year || "")}})</span>
        </div>
        <div>${{badge}}</div>
      </div>
      ${{bodyHtml}}
      ${{noteHtml}}
    </div>`;
  }}).join("");
}}
</script>
</body>
</html>
"""


def build_site(
    *,
    scorecard: Dict[str, Any],
    catalog: List[Dict[str, Any]],
    output_dir: Path,
    model_name: str = "wob-human-physiology",
    model_repo: str = "CosteaPaul/wob_human_physiology",
    lit_repo: str = "CosteaPaul/wob_literature",
    model_commit: Optional[str] = None,
    lit_commit: Optional[str] = None,
    distributional: Optional[Dict[str, Any]] = None,
) -> Path:
    """Write a self-contained static HTML evidence site + JSON data artifacts into output_dir."""
    output_dir.mkdir(parents=True, exist_ok=True)
    data_dir = output_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    resolved_model_commit = model_commit or scorecard.get("model_commit")
    resolved_lit_commit = lit_commit or scorecard.get("lit_commit")

    buckets: Dict[str, List[Dict[str, Any]]] = {slug: [] for slug, _, _ in CONCEPT_DEFS}
    for paper in catalog:
        for rec in paper.get("records") or []:
            slug = classify_concept(rec.get("model_param") or "", rec.get("param_key") or "")
            buckets[slug].append({
                "paper_id": paper["paper_id"],
                "authors": paper.get("authors") or "",
                "year": paper.get("year"),
                "human_verified": bool(paper.get("human_verified", False)),
                "study_quality": paper.get("study_quality") or "standard",
                "paper_status": paper.get("status"),
                "param_key": rec.get("param_key"),
                "model_param": rec.get("model_param"),
                "model_value": rec.get("model_value"),
                "reported_value": rec.get("reported_value"),
                "reported_se": rec.get("reported_se"),
                "ci": rec.get("ci") or [None, None],
                "unit": rec.get("unit"),
                "passed": bool(rec.get("passed", False)),
            })

    concepts = [
        {"slug": slug, "title": title, "description": desc, "rows": buckets[slug]}
        for slug, title, desc in CONCEPT_DEFS
    ]

    payload = {
        "meta": {
            "model_name": model_name,
            "model_repo": model_repo,
            "lit_repo": lit_repo,
            "model_commit": resolved_model_commit,
            "lit_commit": resolved_lit_commit,
        },
        "scorecard": scorecard,
        "catalog": catalog,
        "concepts": concepts,
        "distributional": distributional,
    }

    (data_dir / "scorecard.json").write_text(json.dumps(scorecard, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (data_dir / "distributional.json").write_text(
        json.dumps(distributional or {}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    (output_dir / "index.html").write_text(_render_home_html(payload), encoding="utf-8")
    (output_dir / "evidence.html").write_text(_render_evidence_html(payload), encoding="utf-8")
    dist_page_payload = {
        "meta": payload["meta"],
        "distributional": distributional,
    }
    (output_dir / "distributional.html").write_text(_render_distributional_html(dist_page_payload), encoding="utf-8")
    return output_dir / "index.html"
