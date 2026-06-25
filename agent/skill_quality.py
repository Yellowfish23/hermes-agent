"""Deterministic Layer-1 quality scorer for skills-index entries.

This module intentionally avoids importing the tool registry, CLI config, or any
heavy dependency chain (mirrors the import discipline of ``agent/skill_utils.py``).
It is safe to import at module level without triggering tool registration or
provider resolution — it depends only on the Python standard library.

Layer 1 is the universal, deterministic quality signal computed for 100% of
index entries inside ``scripts/build_skills_index.py`` from data already crawled
(or near-free). No SKILL.md body fetch, no LLM judge — those are Layer 2.

Rubric (Layer-1 max = 60)
-------------------------
  * Description lint   0–20  length 50–600 (full in band, linear falloff outside)
                             + a trigger cue ("use this when" / "for ").
                             0 if synthetic (``^Indexed by skills.sh from ``).
  * Token hygiene      ≤0    deduction for any unresolved ``${...}`` EXCEPT the
                             whitelist ``${HERMES_SKILL_DIR}`` /
                             ``${HERMES_SESSION_ID}``. Applied to whatever text
                             fields the entry carries (index entries usually have
                             no body — then it is a no-op; see ``_token_hygiene``).
  * Popularity         0–20  log1p(installs or weekly_installs) + log1p(stars),
                             each normalised to the catalogue max, summed/scaled.
                             Missing -> 0.
  * Recency            0–10  decay on ``pushed_at`` (full <90d, zero >2y).
                             Missing -> midpoint (5), NOT 0.
  * Trust              0–10  trusted/builtin->10, community->5, unknown/missing->2.

Named subtotals (match the design doc)
  * ``structural``  = description-lint + token-hygiene + trust   (max 40)
  * ``popularity``  = popularity + recency                        (max 30)

Composite ``score`` (0–100, fixed denominator)
----------------------------------------------
Every skill is scored out of the SAME max so Layer 2 later shifts only the judge
delta — no leaderboard rescale (design doc, "Composite score"). The axes are
Layer-1 max 60, Layer-2 (judge) max 50, denominator 110.

The Layer-1 raw is the sum of the five rubric axes (description-lint 0–20,
token hygiene ≤0, trust 0–10, popularity 0–20, recency 0–10), clamped to 60.
The named subtotals reported on the block are ``structural`` (lint + token +
trust, max 40) and ``popularity`` (popularity + recency, max 30).

Concretely (see ``score_layer1``):

    layer1_raw = description_lint + token + trust + popularity + recency
               = (0–20) + (≤0) + (0–10) + (0–20) + (0–10)
               = 0–60                                              [LAYER1_MAX]
    judge      = MEDIAN_JUDGE_PRIOR (neutral prior; no real judge in Layer 1)
    denom      = LAYER1_MAX + LAYER2_MAX = 60 + 50 = 110           [SCORE_DENOM]
    score      = round((layer1_raw + judge) / SCORE_DENOM * 100, 2)

Worked example — a strong skill:
    description_lint 20, token 0, trust 10, popularity 20, recency 10
    layer1_raw = 60 ; judge = 25
    score = (60 + 25) / 110 * 100 = 77.27

Worked example — a synthetic skills.sh entry with installs but nothing else:
    description_lint 0, token 0, trust 5 (community), popularity ~20, recency 5
    layer1_raw ≈ 30 ; judge = 25
    score = (30 + 25) / 110 * 100 ≈ 50.0

MEDIAN_JUDGE_PRIOR
------------------
With no real judges in Layer 1 the "catalogue-median judge prior" is a documented
constant: ``25`` = half of the Layer-2 judge max (50). Chosen so an unjudged skill
sits at the neutral midpoint of the judge axis — judging later can move it up OR
down, but never penalises a skill merely for having been judged (design doc,
"neutral judge prior"). The constant keeps ``SCORE_DENOM`` stable across the
Layer-2 rollout so the leaderboard is not rescaled wholesale.

Determinism: given identical inputs + ``scorer_version`` the score is reproducible.
``build_catalogue_context`` computes catalogue maxima in pass 1; ``score_layer1``
writes the ``quality`` block in pass 2.
"""

import logging
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

SCORER_VERSION = "1.0"

# Judge axis (Layer 2) — not scored here, but the denominator must already
# account for it so the 0–100 scale is fixed from day one.
LAYER2_MAX = 50
# Neutral catalogue-median judge prior (see module docstring): half of LAYER2_MAX.
MEDIAN_JUDGE_PRIOR = LAYER2_MAX // 2  # = 25

# Layer-1 raw axis maxima.
DESC_LINT_MAX = 20
TRUST_MAX = 10
POPULARITY_MAX = 20
RECENCY_MAX = 10
LAYER1_MAX = DESC_LINT_MAX + TRUST_MAX + POPULARITY_MAX + RECENCY_MAX  # = 60

SCORE_DENOM = LAYER1_MAX + LAYER2_MAX  # = 110

# Synthetic skills.sh placeholder descriptions — these carry no real signal.
_SYNTHETIC_DESC_RE = re.compile(r"^Indexed by skills\.sh from ")

# Trigger cues that signal a usable description. Kept discriminating on purpose:
# a bare "for <word>" matches almost any English sentence, so it would award the
# cue points to nearly everything and stop being a signal. Require a real usage
# phrase or a "for <gerund>" task cue.
_TRIGGER_CUE_RE = re.compile(
    r"\buse (this|it|when|to)\b|\bfor \w+ing\b|\btriggers? on\b|\bhelps? (you|the user)\b",
    re.IGNORECASE,
)

# Any ${...} token; the HERMES_* ones are intentionally unresolved at rest
# (agent/skill_preprocessing.py) and must NOT be penalised.
_TOKEN_RE = re.compile(r"\$\{([^}]*)\}")
_TOKEN_WHITELIST = frozenset({"HERMES_SKILL_DIR", "HERMES_SESSION_ID"})
_TOKEN_PENALTY = 5  # points docked per unresolved non-whitelisted token (capped)
_TOKEN_PENALTY_CAP = 10

# Recency decay bounds.
_RECENCY_FULL_DAYS = 90      # <= 90 days -> full marks
_RECENCY_ZERO_DAYS = 730     # >= 2 years -> zero
_RECENCY_MIDPOINT = RECENCY_MAX / 2  # missing pushed_at -> midpoint, not 0


# ── Description lint ───────────────────────────────────────────────────────

def _description_lint(description: Optional[str]) -> float:
    """Score the description field 0–20.

    0 if synthetic (``^Indexed by skills.sh from ``). Otherwise: length in the
    50–600 band scores the full length component (linear falloff outside it),
    and a trigger cue adds the remaining points.
    """
    if not description:
        return 0.0
    if _SYNTHETIC_DESC_RE.match(description):
        return 0.0

    n = len(description)
    # Length component is 70% of the lint budget; trigger cue is the other 30%.
    length_budget = DESC_LINT_MAX * 0.7   # 14
    cue_budget = DESC_LINT_MAX * 0.3      # 6

    if 50 <= n <= 600:
        length_pts = length_budget
    elif n < 50:
        # Linear falloff from 0 chars (0 pts) to 50 chars (full).
        length_pts = length_budget * (n / 50)
    else:  # n > 600
        # Linear falloff from 600 (full) to 1200 chars (0 pts), floored at 0.
        over = n - 600
        length_pts = length_budget * max(0.0, 1 - over / 600)

    cue_pts = cue_budget if _TRIGGER_CUE_RE.search(description) else 0.0
    return round(length_pts + cue_pts, 4)


# ── Token hygiene ──────────────────────────────────────────────────────────

def _token_hygiene(text: Optional[str]) -> float:
    """Return a <= 0 deduction for unresolved ``${...}`` tokens.

    The whitelist (``HERMES_SKILL_DIR`` / ``HERMES_SESSION_ID``) is exempt.
    Token hygiene is a *body* check: an unresolved ``${...}`` matters in skill
    instructions, not in a one-line marketing description (a description like
    "Expands ${VAR} in configs" is fine prose). Index entries carry no body, so
    callers pass only body/content fields — making this a no-op today — and a
    description is never penalised for mentioning a token. With no offending
    token, or no text, this returns 0.
    """
    if not text:
        return 0.0
    penalty = 0.0
    for m in _TOKEN_RE.finditer(text):
        name = m.group(1).strip()
        if name in _TOKEN_WHITELIST:
            continue
        penalty += _TOKEN_PENALTY
    penalty = min(penalty, _TOKEN_PENALTY_CAP)
    return -penalty


def _entry_text_fields(entry: Dict[str, Any]) -> str:
    """Collect the body text an index entry exposes for token-hygiene scan.

    Token hygiene applies to skill *bodies*, not descriptions (see
    ``_token_hygiene``). Index entries carry no SKILL.md body, so this scans only
    ``body``/``content`` if a future entry shape adds them — a no-op today.
    """
    parts: List[str] = []
    for key in ("body", "content"):
        val = entry.get(key)
        if isinstance(val, str):
            parts.append(val)
    return "\n".join(parts)


# ── Popularity ─────────────────────────────────────────────────────────────

def _entry_installs(entry: Dict[str, Any]) -> float:
    """installs, falling back to weekly_installs. Accepts int or numeric str."""
    extra = entry.get("extra") or {}
    for key in ("installs", "weekly_installs"):
        val = extra.get(key)
        if val is None:
            val = entry.get(key)
        num = _coerce_number(val)
        if num is not None:
            return num
    return 0.0


def _entry_stars(entry: Dict[str, Any]) -> float:
    extra = entry.get("extra") or {}
    for key in ("stars", "stargazers_count"):
        val = extra.get(key)
        if val is None:
            val = entry.get(key)
        num = _coerce_number(val)
        if num is not None:
            return num
    return 0.0


def _coerce_number(val: Any) -> Optional[float]:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _popularity_points(entry: Dict[str, Any], ctx: "CatalogueContext") -> float:
    """0–20 from log1p(installs) + log1p(stars), each normalised to catalogue max.

    Missing both -> 0 (no penalty beyond absence).
    """
    installs = _entry_installs(entry)
    stars = _entry_stars(entry)
    if installs <= 0 and stars <= 0:
        return 0.0

    installs_component = 0.0
    if ctx.max_log_installs > 0:
        installs_component = math.log1p(installs) / ctx.max_log_installs
    stars_component = 0.0
    if ctx.max_log_stars > 0:
        stars_component = math.log1p(stars) / ctx.max_log_stars

    # Each component is in [0,1]; average them and scale to POPULARITY_MAX so a
    # skill topping both axes scores the full 20.
    combined = (installs_component + stars_component) / 2
    return round(combined * POPULARITY_MAX, 4)


# ── Recency ────────────────────────────────────────────────────────────────

def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value or not isinstance(value, str):
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _recency_points(pushed_at: Optional[str]) -> float:
    """0–10 decay on pushed_at: full <90d, zero >2y. Missing -> midpoint (5)."""
    dt = _parse_iso(pushed_at)
    if dt is None:
        return _RECENCY_MIDPOINT
    age_days = (datetime.now(timezone.utc) - dt).total_seconds() / 86400
    if age_days <= _RECENCY_FULL_DAYS:
        return float(RECENCY_MAX)
    if age_days >= _RECENCY_ZERO_DAYS:
        return 0.0
    # Linear decay between the two bounds.
    span = _RECENCY_ZERO_DAYS - _RECENCY_FULL_DAYS
    frac = 1 - (age_days - _RECENCY_FULL_DAYS) / span
    return round(RECENCY_MAX * frac, 4)


# ── Trust ──────────────────────────────────────────────────────────────────

def _trust_points(trust_level: Optional[str]) -> int:
    if trust_level in ("trusted", "builtin"):
        return 10
    if trust_level == "community":
        return 5
    return 2  # unknown / missing / anything else


# ── Catalogue context (pass 1) ─────────────────────────────────────────────

class CatalogueContext:
    """Catalogue-wide maxima for normalisation, computed in pass 1.

    Holds the max of ``log1p(installs)`` and ``log1p(stars)`` across all entries,
    plus the median judge prior. Frozen for the lifetime of a build run so the
    denominator is stable (instrument-freeze).
    """

    __slots__ = ("max_log_installs", "max_log_stars", "median_judge_prior")

    def __init__(self, max_log_installs: float, max_log_stars: float,
                 median_judge_prior: float):
        self.max_log_installs = max_log_installs
        self.max_log_stars = max_log_stars
        self.median_judge_prior = median_judge_prior


def build_catalogue_context(entries: List[Dict[str, Any]]) -> CatalogueContext:
    """Pass 1: gather catalogue maxima for popularity normalisation.

    The "median judge prior" is the documented constant ``MEDIAN_JUDGE_PRIOR``
    (no real judges in Layer 1) — exposed on the context so Layer 2 can later
    swap in a true catalogue median without changing the call sites here.
    """
    max_log_installs = 0.0
    max_log_stars = 0.0
    for entry in entries:
        installs = _entry_installs(entry)
        if installs > 0:
            max_log_installs = max(max_log_installs, math.log1p(installs))
        stars = _entry_stars(entry)
        if stars > 0:
            max_log_stars = max(max_log_stars, math.log1p(stars))
    return CatalogueContext(
        max_log_installs=max_log_installs,
        max_log_stars=max_log_stars,
        median_judge_prior=float(MEDIAN_JUDGE_PRIOR),
    )


# ── Composite (pass 2) ─────────────────────────────────────────────────────

def score_layer1(entry: Dict[str, Any],
                 ctx: Optional[CatalogueContext] = None) -> Dict[str, Any]:
    """Pass 2: compute the deterministic Layer-1 ``quality`` block for one entry.

    Pure function — no I/O, no mutation of ``entry``. ``ctx`` carries the
    catalogue maxima from :func:`build_catalogue_context`; if omitted, a
    single-entry context is built (the entry is its own catalogue).
    """
    if ctx is None:
        ctx = build_catalogue_context([entry])

    description = entry.get("description")
    desc_lint = _description_lint(description)
    token = _token_hygiene(_entry_text_fields(entry))
    trust = _trust_points(entry.get("trust_level"))

    structural = max(0.0, desc_lint + token + trust)

    popularity_pts = _popularity_points(entry, ctx)
    recency_pts = _recency_points(_entry_pushed_at(entry))
    popularity = round(popularity_pts + recency_pts, 4)

    layer1_raw = structural + popularity
    layer1_raw = max(0.0, min(layer1_raw, LAYER1_MAX))

    judge = ctx.median_judge_prior
    score = round((layer1_raw + judge) / SCORE_DENOM * 100, 2)

    return {
        "score": score,
        "structural": round(structural, 2),
        "popularity": round(popularity, 2),
        "judge": judge,
        "verified": False,
        "signals": ["structural", "popularity"],
        "content_hash": None,
        "scorer_version": SCORER_VERSION,
        "scored_at": _now_iso(),
    }


def placeholder_quality() -> Dict[str, Any]:
    """The default ``quality`` block written by the dict serialisers.

    Emitted by both ``_meta_to_dict`` writers so every entry has the block even
    before the two-pass scorer runs. ``apply_layer1_scores`` (in
    ``build_skills_index.py``) overwrites it with real Layer-1 values after the
    crawl. Shape matches the ticket schema; ``judge`` is the neutral median prior.
    """
    return {
        "score": 0,
        "structural": 0,
        "popularity": 0,
        "judge": MEDIAN_JUDGE_PRIOR,
        "verified": False,
        "signals": ["structural", "popularity"],
        "content_hash": None,
        "scorer_version": SCORER_VERSION,
        "scored_at": _now_iso(),
    }


def _entry_pushed_at(entry: Dict[str, Any]) -> Optional[str]:
    extra = entry.get("extra") or {}
    val = extra.get("pushed_at")
    if val is None:
        val = entry.get("pushed_at")
    return val if isinstance(val, str) else None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
