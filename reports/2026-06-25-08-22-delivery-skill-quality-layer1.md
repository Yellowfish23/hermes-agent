# Delivery / Audit Report: Skill Quality Signal — Layer 1

Date: 2026-06-25
Branch: `feat/skill-quality-layer1` (3 commits ahead of `main`; **not pushed, not merged**)
Spec: `reports/2026-06-25-07-19-ticket-skill-quality-layer1.md`
Design: `reports/2026-06-25-05-26-hermes-skill-quality-signal-design.md` (APPROVED, rev 3)
Status: **READY FOR AUDIT** — implementation complete, one open product decision (see §7).

This is the as-built record. It maps every acceptance criterion to the test that
proves it, documents the rubric exactly as coded, and states what was verified and
what remains a decision. An auditor should be able to confirm every claim here from
the diff and the test run in §8.

---

## 1. Scope delivered

Build-order steps 1–2 + step 5 of the ticket (Layer 1 only): capture data the crawl
already fetched, add a `quality` block to every index entry, score it deterministically,
and rank `hermes skills search` by that score.

**Explicitly NOT in this branch** (deferred to later tickets, verified absent in §6):
LLM judge (Layer 2), SKILL.md body fetching, sandbox/`verified` execution (Layer 3),
first-party usage telemetry.

## 2. Commits

| SHA | Subject |
|-----|---------|
| `b39d27179` | feat(skills): add Layer-1 skill quality scorer |
| `3af9e3a41` | feat(skills): wire quality signal into the skills index + rank search |
| `9ef9f6cca` | fix(skills): scope token hygiene to bodies; tighten trigger-cue regex |

## 3. Files changed (`git diff --name-status main..HEAD`)

| Status | File | Purpose |
|--------|------|---------|
| A | `agent/skill_quality.py` | Deterministic Layer-1 scorer (no LLM, no body fetch) |
| M | `tools/skills_hub.py` | Capture stars/recency + installs; quality block in writers; `SkillMeta.from_dict`; rank search |
| M | `scripts/build_skills_index.py` | Quality block in `_meta_to_dict`; two-pass `apply_layer1_scores`; repo stars/recency capture |
| A | `tests/agent/test_skill_quality.py` | Scorer unit tests + P2/P3 regressions |
| A | `tests/agent/test_skill_quality_acceptance.py` | Gherkin acceptance scenarios |
| A | `tests/agent/test_build_skills_index_quality.py` | Build-index integration tests |
| M | `tests/tools/test_skills_hub.py` | Repo-meta, installs, `from_dict`, ranking tests |

Diff size: 1,346 insertions / 43 deletions, all LF (see §8 eol note).

## 4. As-built rubric (`agent/skill_quality.py`)

Two-pass: `build_catalogue_context(entries)` computes normalisation maxima + the median
judge prior; `score_layer1(entry, ctx)` returns the quality block. `score_layer1` is a
pure function of `(entry, ctx)` apart from the `scored_at` timestamp.

| Signal | Range | Rule as implemented |
|--------|------:|---------------------|
| Description lint | 0–20 | Length band 50–600 chars = 14 pts (70%), linear falloff outside; trigger cue = 6 pts (30%); **0 if synthetic** (`^Indexed by skills\.sh from `). |
| Token hygiene | ≤0 | −5 per unresolved `${...}`, capped −10; `HERMES_SKILL_DIR`/`HERMES_SESSION_ID` whitelisted. **Scans body/content only, never the description** (P2 fix). No-op on today's bodyless entries. |
| Popularity | 0–20 | `(log1p(installs or weekly_installs)/maxlog + log1p(stars)/maxlog) / 2 * 20` — **averaged** (see §7 open decision). Missing → 0. |
| Recency | 0–10 | Decay on `pushed_at`: full ≤90d, zero ≥730d; **missing → midpoint 5**, not 0. |
| Trust | 0–10 | `trusted`/`builtin` → 10, `community` → 5, else/missing → 2. |

Subtotals: `structural` = desc-lint + token + trust; `popularity` = popularity + recency.
Layer-1 max = 60. `judge` carries the constant `MEDIAN_JUDGE_PRIOR = 25` (half of the
Layer-2 max of 50) so the denominator is fixed now and Layer 2 later shifts only the
judge delta. `score = round((layer1_raw + judge) / 110 * 100, 2)`, `layer1_raw` clamped
0..60.

## 5. Index schema addition

Every entry written by both `_meta_to_dict` writers gains:

```json
"quality": {
  "score": <0-100>, "structural": <0-40>, "popularity": <0-30>,
  "judge": 25, "verified": false,
  "signals": ["structural","popularity"],
  "content_hash": null, "scorer_version": "1.0", "scored_at": "<ISO8601>"
}
```

`tags` is left untouched (Layer 2 fills it later). `content_hash`/`verified`/`judge` are
placeholders for the deferred layers.

## 6. Acceptance criteria → evidence

Each ticket Gherkin scenario, the source that implements it, and the test that proves it.

| # | Scenario | Implemented at | Proven by |
|---|----------|----------------|-----------|
| 1 | Every entry carries a quality block | `build_skills_index.py apply_layer1_scores`; `skill_quality.score_layer1` | `test_every_entry_carries_quality_block`, `test_apply_layer1_scores_adds_quality_block`, `test_meta_to_dict_emits_placeholder_quality` |
| 2 | Stars/recency captured, no extra API calls | `skills_hub._get_repo_tree` (off the existing `/repos` response); `build_skills_index._fetch_repo_tree` | `test_repo_tree_carries_stars_and_pushed_at`, **`test_one_repos_call_per_unique_repo`** (asserts call count == 1) |
| 3 | Synthetic descriptions score 0 lint, keep popularity | `skill_quality._description_lint` / `_popularity_points` | `test_synthetic_description_zero_lint_but_keeps_popularity`, `test_synthetic_skillssh_description_scores_zero_lint` |
| 4 | Hermes template tokens not penalised | `skill_quality._token_hygiene` whitelist | `test_hermes_tokens_not_penalised`, `test_hermes_template_tokens_not_penalised`, `test_description_excluded_from_token_scan` (P2) |
| 5 | Search ranks by quality score | `skills_hub.HermesIndexSource.search` sort | `test_search_ranks_by_quality_score`, `test_search_ranks_high_score_first`, **`test_search_top_n_by_score_not_match_order`** (limit=1 defeats first-N) |
| 6 | Reproducible scoring | pure `score_layer1` | `test_scoring_reproducible`, `test_apply_layer1_scores_is_deterministic` |

Supporting: installs plumbing — `test_parse_install_count`, `test_detail_to_metadata_weekly_installs_is_numeric`; cache round-trip — `test_from_dict_ignores_unknown_keys`, `test_from_dict_roundtrips_meta_to_dict_with_quality`; trigger-cue tightening (P3) — `test_trigger_cue_requires_real_usage_phrase`.

## 7. Open decision (needs product sign-off before merge)

**Popularity averages installs and stars.** A skills.sh entry carries `installs` but never
GitHub `stars`, so its popularity caps at **10/20**. This is faithful to the approved
ticket text ("summed and scaled"), but skills.sh is the dominant catalogue source, so the
current weighting systematically under-ranks most of the catalogue.

- **Option A:** reweight so a strong single axis can score high (better for the real
  catalogue; a rubric change — would be a 4th commit with tests).
- **Option B:** keep the approved spec; revisit at Layer 2.

No code change made here — this is a deliberate decision left to the owner, not a defect.

## 8. Verification trail (audit reproduction)

**Methodology.** Test-first implementation; two independent fresh-context reviews
(Iron Law 2 — the implementer never blessed its own work):
- Design review (rev 1 → rev 2): caught that the original single-judge design assumed
  SKILL.md bodies + star data the pipeline never fetched. Forced the two-layer split. 5→8/10.
- Implementation review: audited the diff against the Gherkin AC; confirmed non-theatre
  tests; **8/10, SHIP**. Two findings (token-hygiene on descriptions; over-broad
  trigger-cue) were then fixed (commit `9ef9f6cca`) with regression tests.

**Reproduce the test result:**
```bash
git checkout feat/skill-quality-layer1
python -m pytest tests/agent/test_skill_quality.py \
  tests/agent/test_skill_quality_acceptance.py \
  tests/agent/test_build_skills_index_quality.py \
  tests/tools/test_skills_hub.py --timeout-method=thread -q
# Expected: 197 passed, 3 failed
```
Note `--timeout-method=thread`: the repo pins `--timeout-method=signal` in pyproject,
which crashes on Windows (no `SIGALRM`). Per-run override only; **pyproject was not
modified**.

**The 3 failures are pre-existing, not from this work.** Verified by reverting only the
3 tracked files to `main` and re-running: the failures persist on pristine `main`.
They are `TestCheckForSkillUpdates::test_bundle_content_hash_matches_installed_content_hash`,
`::test_bundle_content_hash_mixed_matches_on_disk`, and
`TestOptionalSkillSourceBinaryAssets::test_fetch_preserves_binary_assets`
(`KeyError: 'assets/neutts-cli/samples/jo.wav'`) — binary-asset / bundle-hash paths,
untouched by the quality work.

**Line endings.** An intermediate implementation pass wrote CRLF; all files were
renormalised to LF and the commits rebuilt. Confirm with
`git ls-files --eol agent/skill_quality.py` → `i/lf w/lf`.

**Scope guard.** `git diff --name-status main..HEAD` shows only the 7 files in §3. The
pre-existing WIP files (`agent/file_safety.py`, `tests/agent/test_copilot_acp_client.py`,
`tests/tools/test_file_write_safety.py`) are untouched and remain unstaged on `main`.

## 9. Auditor checklist

- [ ] `git diff main..HEAD` touches only the 7 files in §3; no Layer-2 / body-fetch / sandbox / telemetry code.
- [ ] `quality.judge == 25`, `quality.verified == false`, `tags` unchanged on built entries (§5).
- [ ] Rubric values in `agent/skill_quality.py` match §4 (constants `DESC_LINT_MAX`, `MEDIAN_JUDGE_PRIOR`, `SCORE_DENOM`, recency bounds, trust map).
- [ ] `test_one_repos_call_per_unique_repo` genuinely asserts one GitHub call per repo (the "no new API calls" guarantee).
- [ ] Ranking test `test_search_top_n_by_score_not_match_order` proves highest-score-wins, not first-N.
- [ ] 197 passed / 3 pre-existing-fail reproduced; the 3 fail identically on `main`.
- [ ] Decide §7 (popularity weighting) before merge.
