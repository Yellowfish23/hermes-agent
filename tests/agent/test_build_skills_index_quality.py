"""Integration tests for the Layer-1 quality wiring in build_skills_index.py.

Covers Task 3 (quality block on every written entry) and the two-pass scorer
wiring (Task 4) as exercised by the build script's helpers. The build script is
loaded by file path (it is run as a script, not imported as a package).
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


def test_apply_layer1_scores_adds_quality_block(bsi):
    """Scenario: every index entry carries a quality block."""
    from agent.skill_quality import MEDIAN_JUDGE_PRIOR

    entries = [
        _entry(identifier="a", extra={"installs": 100}),
        _entry(identifier="b", description="Indexed by skills.sh from x/y",
               source="skills.sh", extra={"installs": 9000}),
    ]
    bsi.apply_layer1_scores(entries)

    for e in entries:
        q = e["quality"]
        assert isinstance(q["score"], (int, float))
        assert isinstance(q["structural"], (int, float))
        assert isinstance(q["popularity"], (int, float))
        assert q["judge"] == MEDIAN_JUDGE_PRIOR
        assert q["verified"] is False
        assert q["scorer_version"] == "1.0"


def test_meta_to_dict_emits_placeholder_quality(bsi):
    """The dict writer emits a well-formed placeholder quality block."""
    from tools.skills_hub import SkillMeta
    from agent.skill_quality import MEDIAN_JUDGE_PRIOR

    meta = SkillMeta(
        name="x", description="d", source="github",
        identifier="o/r/x", trust_level="community", repo="o/r", path="x",
    )
    d = bsi._meta_to_dict(meta)
    assert "quality" in d
    assert d["quality"]["judge"] == MEDIAN_JUDGE_PRIOR
    assert d["quality"]["verified"] is False
    assert d["quality"]["scorer_version"] == "1.0"


def test_apply_layer1_scores_ranks_popular_above_unpopular(bsi):
    entries = [
        _entry(identifier="low", extra={"installs": 1}),
        _entry(identifier="high", extra={"installs": 500000}),
    ]
    bsi.apply_layer1_scores(entries)
    by_id = {e["identifier"]: e for e in entries}
    assert by_id["high"]["quality"]["score"] > by_id["low"]["quality"]["score"]


def test_apply_layer1_scores_is_deterministic(bsi):
    entries1 = [
        _entry(identifier="a", extra={"installs": 100, "stars": 5}),
        _entry(identifier="b", extra={"installs": 9000, "stars": 800}),
    ]
    entries2 = [
        _entry(identifier="a", extra={"installs": 100, "stars": 5}),
        _entry(identifier="b", extra={"installs": 9000, "stars": 800}),
    ]
    bsi.apply_layer1_scores(entries1)
    bsi.apply_layer1_scores(entries2)
    assert [e["quality"]["score"] for e in entries1] == \
           [e["quality"]["score"] for e in entries2]
