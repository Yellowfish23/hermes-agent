# Ticket: Skill Quality Signal — Layer 1 (data capture + schema + deterministic score)

Parent design: `reports/2026-06-25-05-26-hermes-skill-quality-signal-design.md` (APPROVED)
Scope: **build-order step 1 + step 2 (Layer 1 only).** No LLM judge, no body fetch, no
sandbox. This is the standalone-shippable v1.
Repo: NousResearch/hermes-agent · Branch off `main`
Status: IMPLEMENTED on `feat/skill-quality-layer1` (3 commits, unmerged)
As-built / audit report: `reports/2026-06-25-08-22-delivery-skill-quality-layer1.md`

---

## Why

`hermes skills search` ranks nothing — results are string-match order, so users pick blind.
The cheapest real fix is already-discarded data: the GitHub `/repos/{repo}` call keeps only
`default_branch` and throws away stars + recency, and skills.sh `installs` is scraped but
never used for ranking. This ticket captures that data, adds a `quality` block to every
index entry, and ranks search by a deterministic Layer-1 score. Ships without any of the
deeper layers.

## Out of scope (explicitly deferred to later tickets)

- LLM judge / `judge` subtotal / auto-tags (Layer 2).
- SKILL.md body fetching of any kind.
- `verified` sandbox badge (Layer 3).
- First-party Hermes usage telemetry (v3).

`quality.judge` ships as the **neutral median prior** value, `verified` ships `false`,
`tags` is left untouched. The 0–100 scale is therefore fixed from day one (see design doc,
"Composite score") so Layer 2 later shifts only the judge delta, no rescale.

---

## Tasks (file:line precise)

1. **Capture stars + recency in the repo fetch.**
   `tools/skills_hub.py` `_get_repo_tree` (around `:615`) already reads
   `resp.json().get("default_branch")` from `/repos/{repo}` — the same response carries
   `stargazers_count` and `pushed_at`. Extend the per-repo cache tuple (`:420`, `:637-638`)
   from `(default_branch, tree_entries)` to also carry `(stargazers_count, pushed_at)`.
   One call per **unique repo** (the cache already dedupes) — do not add a call per skill.

2. **Carry skills.sh installs through to the entry.**
   `installs` (`:1545/:1557`) and `weekly_installs` (`:1602/:1611`) are already on the
   skills.sh detail dict and survive into `extra` (`:1789`). Ensure both reach
   `_meta_to_dict` (`tools/skills_hub.py:862` and `scripts/build_skills_index.py:52`) as
   structured numbers, not just baked into the description string.

3. **Add the `quality` schema block to every written entry.**
   In both `_meta_to_dict` writers, emit:
   ```json
   "quality": {
     "score": 0, "structural": 0, "popularity": 0,
     "judge": "<catalogue-median-prior>", "verified": false,
     "signals": ["structural","popularity"],
     "content_hash": null, "scorer_version": "1.0",
     "scored_at": "<build-time ISO8601>"
   }
   ```
   Raw inputs (`stars`, `installs`, `weekly_installs`, `pushed_at`, `trust_level`) also kept
   on the entry (under `extra` is fine) so scores are auditable.

4. **New deterministic scorer module** — `agent/skill_quality.py` (importable without the
   tool registry, same constraint as `skill_utils.py`). Pure function
   `score_layer1(entry) -> dict`. Rubric below. Called by `build_skills_index.py` after the
   crawl, before write. Two-pass: pass 1 collects all judge-axis values to compute the
   catalogue median prior; pass 2 writes `quality`.

5. **Rank search by `quality.score`.**
   In `tools/skills_hub.py` `unified_search` / the display path, sort results by
   `quality.score` desc within the relevance match. No UI number yet — order only (a `✓`
   column is a Layer-3 concern).

## Layer-1 rubric (deterministic, max 60)

| Signal | Points | Rule |
|---|---|---|
| Description lint | 0–20 | length 50–600 chars (full marks in band, linear falloff outside); contains a trigger cue (`use this when` / `for …`); **0 if synthetic** — reject `description` matching `^Indexed by skills.sh from ` (`tools/skills_hub.py:1469,1550`). |
| Token hygiene | folded into lint | any unresolved `${...}` **except** the whitelist `${HERMES_SKILL_DIR}`, `${HERMES_SESSION_ID}` (`agent/skill_preprocessing.py`) docks points. |
| Popularity | 0–20 | `log1p(installs or weekly_installs)` + `log1p(stargazers_count)`, each normalised to the catalogue max, summed and scaled. Missing → 0 (no penalty beyond absence). |
| Recency | 0–10 | decay on `pushed_at` (e.g. full marks <90d, zero >2y). Missing → midpoint, not 0. |
| Trust | 0–10 | `trusted`→10, `community`→5, `unknown`/missing→2. |

`structural` = description-lint + token + trust portion; `popularity` = popularity + recency
(keep the subtotals matching the design doc's two named fields). `score` is the
presence-normalised composite with the judge axis at the median prior (design doc).

---

## Acceptance criteria (Gherkin — ES-01)

```gherkin
Feature: Layer-1 quality signal in the skills index

  Scenario: Every index entry carries a quality block
    Given a freshly built skills-index.json
    When I read any entry
    Then it has a "quality" object with numeric "score", "structural", "popularity"
    And "judge" equals the catalogue median prior
    And "verified" is false

  Scenario: Stars and recency are captured without extra API calls
    Given a repo that serves N skills
    When the index is built
    Then GitHub /repos/{repo} is called at most once for that repo
    And each of its skills' entries carries stargazers_count and pushed_at

  Scenario: Synthetic skills.sh descriptions score zero on description lint
    Given an entry whose description starts with "Indexed by skills.sh from "
    When Layer-1 scoring runs
    Then its description-lint contribution is 0
    And it still receives popularity points if installs are present

  Scenario: Hermes template tokens are not penalised
    Given a skill whose body references ${HERMES_SKILL_DIR}
    When Layer-1 scoring runs
    Then no token-hygiene points are deducted for that token

  Scenario: Search ranks by quality score
    Given two skills match the query "pdf"
    And skill A has quality.score 80 and skill B has quality.score 40
    When I run "hermes skills search pdf"
    Then skill A appears above skill B

  Scenario: Scoring is reproducible
    Given the same crawl output and scorer_version "1.0"
    When Layer-1 scoring runs twice
    Then both runs produce identical quality.score for every entry
```

## Tests required

- `tests/agent/test_skill_quality.py` — unit tests for `score_layer1` covering every rubric
  row, the synthetic-description zero, the `${HERMES_*}` whitelist, and determinism.
- Extend `tests/agent/test_external_skills.py` (or sibling) to assert the `quality` block
  is present and well-formed on built entries.
- A test asserting one `/repos/{repo}` call per unique repo (mock the HTTP layer; reuse the
  existing fetch-mock pattern in the skills-hub tests).

## Done criteria

- All Gherkin scenarios pass.
- `score_layer1` is deterministic and importable without triggering tool registration.
- `hermes skills search` order changes to reflect `quality.score` (manual smoke on 3
  queries: `pdf`, `debug`, `deploy`).
- No new GitHub call volume beyond the existing per-repo fetch (verified by the call-count
  test).
- Ranking-correctness eval (design doc Success Criteria) scored by a **fresh reviewer**, not
  the ticket implementer (Iron Law 2).
