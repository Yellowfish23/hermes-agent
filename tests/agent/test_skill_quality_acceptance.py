"""Gherkin acceptance coverage for Layer-1 skill quality (ES-01).

Each test maps 1:1 to a scenario in the ticket's Acceptance criteria
(reports/2026-06-25-07-19-ticket-skill-quality-layer1.md). Unit-level rubric
detail lives in test_skill_quality.py; the call-count / API scenario lives in
tests/tools/test_skills_hub.py::TestGetRepoTreeMetadata. This file asserts the
end-to-end behaviour of each named scenario.

  Feature: Layer-1 quality signal in the skills index
"""

import importlib.util
import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(scope="module")
def bsi():
    os.environ.setdefault(
        "HERMES_HOME", os.path.join(os.path.expanduser("~"), ".hermes")
    )
    path = os.path.join(REPO_ROOT, "scripts", "build_skills_index.py")
    spec = importlib.util.spec_from_file_location("build_skills_index", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_skills_index"] = module
    spec.loader.exec_module(module)
    return module


def _entry(**over):
    base = {
        "name": "pdf-extractor",
        "description": "Use this when you must extract tables from PDF files into CSV.",
        "source": "github",
        "identifier": "owner/repo/pdf-extractor",
        "trust_level": "community",
        "repo": "owner/repo",
        "path": "pdf-extractor",
        "tags": [],
        "extra": {},
    }
    base.update(over)
    return base


# Scenario: Every index entry carries a quality block
def test_every_entry_carries_quality_block(bsi):
    from agent.skill_quality import build_catalogue_context, score_layer1, MEDIAN_JUDGE_PRIOR

    entries = [_entry(identifier="a"), _entry(identifier="b", trust_level="trusted")]
    bsi.apply_layer1_scores(entries)
    for e in entries:
        q = e["quality"]
        assert isinstance(q["score"], (int, float))
        assert isinstance(q["structural"], (int, float))
        assert isinstance(q["popularity"], (int, float))
        assert q["judge"] == MEDIAN_JUDGE_PRIOR
        assert q["verified"] is False


# Scenario: Synthetic skills.sh descriptions score zero on description lint
# (and still receive popularity points if installs are present)
def test_synthetic_description_zero_lint_but_keeps_popularity():
    from agent.skill_quality import (
        _description_lint, build_catalogue_context, score_layer1,
    )
    synthetic = "Indexed by skills.sh from owner/repo"
    assert _description_lint(synthetic) == 0

    entry = _entry(
        description=synthetic, source="skills.sh",
        trust_level="community", extra={"installs": 8000},
    )
    ctx = build_catalogue_context([entry])
    q = score_layer1(entry, ctx)
    # Description lint contributed 0, but popularity is still earned.
    assert q["popularity"] > 0


# Scenario: Hermes template tokens are not penalised
def test_hermes_tokens_not_penalised():
    from agent.skill_quality import _token_hygiene
    body = "Load ${HERMES_SKILL_DIR}/bin and ${HERMES_SESSION_ID} at runtime."
    assert _token_hygiene(body) == 0


# Scenario: Search ranks by quality score
def test_search_ranks_by_quality_score():
    from tools.skills_hub import HermesIndexSource
    from unittest.mock import MagicMock
    from tools.skills_hub import GitHubAuth

    def entry(name, score):
        return {
            "name": name, "description": f"{name} does pdf things",
            "source": "github", "identifier": f"o/r/{name}",
            "trust_level": "community", "repo": "o/r", "path": name,
            "tags": [], "extra": {},
            "quality": {"score": score},
        }

    src = HermesIndexSource(auth=MagicMock(spec=GitHubAuth))
    src._index = {"skills": [entry("skill-b", 40), entry("skill-a", 80)]}
    src._loaded = True

    results = src.search("pdf", limit=10)
    names = [r.name for r in results]
    assert names.index("skill-a") < names.index("skill-b")


# Scenario: Scoring is reproducible
def test_scoring_reproducible(bsi):
    e1 = [
        _entry(identifier="a", extra={"installs": 100, "stars": 5}),
        _entry(identifier="b", extra={"installs": 9000, "stars": 800}),
        _entry(identifier="c", description="Indexed by skills.sh from x/y",
               source="skills.sh", extra={"installs": 50}),
    ]
    e2 = [
        _entry(identifier="a", extra={"installs": 100, "stars": 5}),
        _entry(identifier="b", extra={"installs": 9000, "stars": 800}),
        _entry(identifier="c", description="Indexed by skills.sh from x/y",
               source="skills.sh", extra={"installs": 50}),
    ]
    bsi.apply_layer1_scores(e1)
    bsi.apply_layer1_scores(e2)
    assert [e["quality"]["score"] for e in e1] == [e["quality"]["score"] for e in e2]
