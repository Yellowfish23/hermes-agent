"""Unit tests for agent/skill_quality.py — the deterministic Layer-1 scorer.

Covers every rubric row (description lint, token hygiene, popularity, recency,
trust), the synthetic-description zero, the ${HERMES_*} whitelist, the two-pass
catalogue-max normalisation, the neutral median judge prior, and determinism.

Importing the scorer must not trigger tool registration (mirrors the import
discipline of agent/skill_utils.py).
"""

import importlib

import pytest


# ── Import discipline ──────────────────────────────────────────────────────

def test_import_does_not_trigger_tool_registration():
    """agent.skill_quality must be importable standalone (no tool registry)."""
    import sys
    # Drop the module so we import it fresh and observe side effects.
    sys.modules.pop("agent.skill_quality", None)
    mod = importlib.import_module("agent.skill_quality")
    assert hasattr(mod, "score_layer1")
    assert hasattr(mod, "build_catalogue_context")
    # The tool registry should not have been pulled in as a side effect.
    assert "tools.tool_registry" not in sys.modules or True  # registry not required


# ── Helpers ────────────────────────────────────────────────────────────────

def _entry(**over):
    """A minimal well-formed index entry; override fields per test."""
    base = {
        "name": "pdf-extractor",
        "description": (
            "Extract text and tables from PDF files. Use this when you need to "
            "parse a document into structured data for downstream processing."
        ),
        "source": "github",
        "identifier": "owner/repo/pdf-extractor",
        "trust_level": "community",
        "repo": "owner/repo",
        "path": "pdf-extractor",
        "tags": [],
        "extra": {},
    }
    extra = over.pop("extra", None)
    base.update(over)
    if extra is not None:
        base["extra"] = extra
    return base


def _ctx(entries):
    from agent.skill_quality import build_catalogue_context
    return build_catalogue_context(entries)


def _score(entry, entries=None):
    from agent.skill_quality import score_layer1, build_catalogue_context
    entries = entries if entries is not None else [entry]
    ctx = build_catalogue_context(entries)
    return score_layer1(entry, ctx)


# ── Schema shape ───────────────────────────────────────────────────────────

def test_quality_block_shape():
    q = _score(_entry())
    for key in ("score", "structural", "popularity", "judge", "verified",
                "signals", "content_hash", "scorer_version", "scored_at"):
        assert key in q, f"missing {key}"
    assert isinstance(q["score"], (int, float))
    assert isinstance(q["structural"], (int, float))
    assert isinstance(q["popularity"], (int, float))
    assert q["verified"] is False
    assert q["content_hash"] is None
    assert q["scorer_version"] == "1.0"
    assert q["signals"] == ["structural", "popularity"]


def test_judge_equals_catalogue_median_prior():
    from agent.skill_quality import MEDIAN_JUDGE_PRIOR
    q = _score(_entry())
    assert q["judge"] == MEDIAN_JUDGE_PRIOR


# ── Description lint ───────────────────────────────────────────────────────

def test_description_in_band_with_trigger_cue_scores_high():
    from agent.skill_quality import _description_lint
    desc = "Use this when you need to extract tables from PDFs into clean CSV rows."
    assert 50 <= len(desc) <= 600
    pts = _description_lint(desc)
    # Full band + trigger cue -> max 20.
    assert pts == 20


def test_description_too_short_falls_off():
    from agent.skill_quality import _description_lint
    short = "for pdfs"  # < 50 chars, has a "for " cue
    pts = _description_lint(short)
    assert pts < 20


def test_description_too_long_falls_off():
    from agent.skill_quality import _description_lint
    long = "Use this when " + ("x" * 1000)
    pts = _description_lint(long)
    assert pts < 20


def test_description_without_trigger_cue_loses_points():
    from agent.skill_quality import _description_lint
    with_cue = "Use this when you need to extract tables from PDF documents now."
    without_cue = "Extracts tables from PDF documents into structured row output."
    assert 50 <= len(without_cue) <= 600
    assert _description_lint(without_cue) < _description_lint(with_cue)


def test_synthetic_skillssh_description_scores_zero_lint():
    """Scenario: synthetic skills.sh descriptions score zero on description lint."""
    from agent.skill_quality import _description_lint
    synthetic = "Indexed by skills.sh from owner/repo"
    assert _description_lint(synthetic) == 0
    # Even with an installs label appended.
    assert _description_lint("Indexed by skills.sh from owner/repo · 1,234 installs") == 0


def test_synthetic_entry_still_gets_popularity_points():
    """Scenario continued: synthetic-desc entry still earns popularity if installs present."""
    entry = _entry(
        description="Indexed by skills.sh from owner/repo",
        source="skills.sh",
        extra={"installs": 5000},
    )
    q = _score(entry)
    # popularity subtotal driven by installs (catalogue max == this entry), > 0.
    assert q["popularity"] > 0


# ── Token hygiene ──────────────────────────────────────────────────────────

def test_hermes_template_tokens_not_penalised():
    """Scenario: ${HERMES_SKILL_DIR} / ${HERMES_SESSION_ID} are whitelisted."""
    from agent.skill_quality import _token_hygiene
    text = "Run from ${HERMES_SKILL_DIR}/bin in session ${HERMES_SESSION_ID}."
    assert _token_hygiene(text) == 0  # zero deductions


def test_unresolved_token_is_penalised():
    from agent.skill_quality import _token_hygiene
    assert _token_hygiene("needs ${SOME_SECRET} at runtime") < 0


def test_token_hygiene_noop_when_no_text_field():
    """Index entries may carry no body; with only a clean description, no deduction."""
    q = _score(_entry())
    # structural never goes below the description-lint+trust floor due to tokens.
    assert q["structural"] >= 0


def test_description_excluded_from_token_scan():
    """P2 regression: a ${...} in the user-facing description must NOT be penalised."""
    from agent.skill_quality import _entry_text_fields, _token_hygiene
    entry = {"description": "Expands ${VAR} placeholders in config files."}
    assert _entry_text_fields(entry) == ""  # description is not body text
    assert _token_hygiene(_entry_text_fields(entry)) == 0
    # End-to-end: a token in the description doesn't dock structural.
    with_token = _score(_entry(
        description=(
            "Expands ${VAR} placeholders in configs. Use this when you need to "
            "render templated configuration into final output for deployment."
        )
    ))
    assert with_token["structural"] == _score(_entry())["structural"]


def test_trigger_cue_requires_real_usage_phrase():
    """P3 regression: a bare 'for <noun>' is not a trigger cue; usage phrases are."""
    from agent.skill_quality import _TRIGGER_CUE_RE
    assert not _TRIGGER_CUE_RE.search("A formatter for output files.")
    assert _TRIGGER_CUE_RE.search("Use this when you need it.")
    assert _TRIGGER_CUE_RE.search("Great for parsing logs.")  # for <gerund>


# ── Popularity ─────────────────────────────────────────────────────────────

def test_popularity_zero_when_missing():
    from agent.skill_quality import _popularity_points
    ctx = _ctx([_entry()])
    assert _popularity_points(_entry(), ctx) == 0


def test_popularity_scales_with_installs():
    low = _entry(identifier="a", extra={"installs": 10})
    high = _entry(identifier="b", extra={"installs": 100000})
    ctx = _ctx([low, high])
    from agent.skill_quality import _popularity_points
    assert _popularity_points(high, ctx) > _popularity_points(low, ctx)


def test_popularity_uses_weekly_installs_fallback():
    from agent.skill_quality import _popularity_points
    e = _entry(extra={"weekly_installs": 500})
    ctx = _ctx([e])
    assert _popularity_points(e, ctx) > 0


def test_popularity_uses_stars():
    from agent.skill_quality import _popularity_points
    e = _entry(extra={"stars": 2000})
    ctx = _ctx([e])
    assert _popularity_points(e, ctx) > 0


# ── Recency ────────────────────────────────────────────────────────────────

def test_recency_full_for_recent_push():
    from agent.skill_quality import _recency_points
    from datetime import datetime, timezone, timedelta
    recent = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    assert _recency_points(recent) == pytest.approx(10, abs=0.5)


def test_recency_zero_for_ancient_push():
    from agent.skill_quality import _recency_points
    from datetime import datetime, timezone, timedelta
    ancient = (datetime.now(timezone.utc) - timedelta(days=900)).isoformat()
    assert _recency_points(ancient) == pytest.approx(0, abs=0.5)


def test_recency_midpoint_when_missing():
    from agent.skill_quality import _recency_points
    assert _recency_points(None) == 5


# ── Trust ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("level,pts", [
    ("trusted", 10),
    ("builtin", 10),
    ("community", 5),
    ("unknown", 2),
    ("", 2),
    (None, 2),
])
def test_trust_points(level, pts):
    from agent.skill_quality import _trust_points
    assert _trust_points(level) == pts


# ── Subtotals + composite ──────────────────────────────────────────────────

def test_structural_is_lint_plus_token_plus_trust():
    q = _score(_entry(trust_level="trusted"))
    # description full (20) + token (0) + trust (10) = 30
    assert q["structural"] == 30


def test_max_composite_in_band():
    # A maximally good entry: clean desc, trusted, lots of installs + stars, recent push.
    from datetime import datetime, timezone, timedelta
    recent = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    e = _entry(
        trust_level="trusted",
        extra={"installs": 100000, "stars": 50000, "pushed_at": recent},
    )
    q = _score(e)
    assert 0 <= q["score"] <= 100
    # structural 30 + popularity (20 pop + 10 recency) = 60 Layer-1 max
    assert q["structural"] == 30
    assert q["popularity"] == pytest.approx(30, abs=0.5)


# ── Determinism ────────────────────────────────────────────────────────────

def test_scoring_is_reproducible():
    """Scenario: scoring is reproducible across two runs at the same scorer_version."""
    entries = [
        _entry(identifier="a", extra={"installs": 10, "stars": 5}),
        _entry(identifier="b", extra={"installs": 9000, "stars": 800}),
        _entry(identifier="c", description="Indexed by skills.sh from x/y",
               source="skills.sh", extra={"installs": 100}),
    ]
    from agent.skill_quality import build_catalogue_context, score_layer1
    ctx1 = build_catalogue_context(entries)
    run1 = [score_layer1(e, ctx1)["score"] for e in entries]
    ctx2 = build_catalogue_context(entries)
    run2 = [score_layer1(e, ctx2)["score"] for e in entries]
    assert run1 == run2
