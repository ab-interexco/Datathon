# AEGIS – Evidence fields

What every evidence file contains, in plain words, and where each item of brief Appendix B is found.
Implements SRS FR-EVD-01…12 and FR-EVAL-01…03. Owner: evidence-engineer. Checklist: **V2:** `config/evidence_checklist_v1.2.yaml` for new runs (v1.2 = v1.1 + the model opinion log `model_opinions.jsonl` as an append-only file, D-074; sections, items, blockers and counting rules unchanged). v1: `config/evidence_checklist_v1.1.yaml` (v1.1 = v1.0 + the AI log as an append-only file, D-071). Runs made before keep their saved copy (v1.0 or v1.1).

An **alert** is a possible issue that a person must review. It is never a confirmed error.
A **hash** (SHA-256) is a 64-character fingerprint of a file: if one byte of the file changes, the fingerprint changes.

## 1. Where things are

Every run has its own folder `runs/<run_id>/`. Nothing in it is ever overwritten: a new review, a correction or a regeneration creates a **new evidence version** (`evidence_v1`, `evidence_v2`, …); older versions stay as they are.

| Brief Appendix B component | Files |
|---|---|
| 1. Run identity | `run.json` |
| 2. Input | `input/<dataset file>` + `input/<file>.sha256` + `input/<file>.meta.json`, `stage1_load.json` |
| 3. Configuration | `config_snapshot/` (profile, control catalogue, evidence checklist, matching rule copies) |
| 4. Model | `model_evidence.json`, `stage3_detect.json` |
| 5. Execution | `execution_log.jsonl`, `stage2_quality.json`, `stage2_clean.csv` |
| 6. Alerts | `stage4_alerts.json`, `stage4_alerts.csv`, `evidence_v<k>/an08_alert.json` (only if the pack is incomplete) |
| 7. Review | `reviews.jsonl`; `model_opinions.jsonl` (V2, only if someone clicked "Ask the models", D-074); `ai_suggestions.jsonl` (v1 only, if someone asked for an AI suggestion, D-070, D-071) |
| 8. Output | `evidence_v<k>/report.html`, `evidence_v<k>/alerts_dataset.csv`, `evidence_v<k>/summary_metrics.json` |
| 9. Reproducibility | `evidence_v<k>/environment.json`, `evidence_v<k>/reproduce.md`, `replay_<run_id>.json` |
| 10. File index | `evidence_v<k>/manifest.json`, `evidence_v<k>/completeness.json` |

Test runs only (evaluation): `frozen.json`, `evaluation.json`, `evaluation.md`.

**Project-level records (not part of any run's evidence pack):** V2 adds `users/` (`users.json` = current accounts, `users_log.jsonl` = every account change and sign-in, append-only, including a `deleted` entry when an admin deletes an account (D-081): the account leaves `users.json`, but its history and the email in past decisions and runs are kept; [DATA_DICTIONARY.md](DATA_DICTIONARY.md)). `reviewer_time/` (reviewer-time test sessions and timed decisions, settings in `config/reviewer_time_test_v1.0.yaml`) and `governance/` (`change_log.jsonl`, `active_profile.jsonl`, `archive/`, and in V2 `change_approvals.jsonl` = every four-eyes approve/reject decision; settings in `config/governance_v1.0.yaml`). They are append-only like run evidence, but they are not listed in any `manifest.json` and not counted by the checklist.

## 2. Run-level files (written by the pipeline, listed in the manifest)

| File | Main fields | Meaning |
|---|---|---|
| `run.json` | `run_id`, `started_at`, `ended_at`, `run_by`, `dataset`, `dataset_file`, `status` (COMPLETED or FAILED_<STAGE>), `profile_id`, `profile_version`, `catalogue_version`, `checklist_version`, `aegis_version`, `retention_years`, `retention_until`, `replay_of` | Who ran what and when. Retention comes from the profile (`evidence.retention_years`), never from code. |
| `input/<file>` + `.sha256` | exact copy of the dataset; its hash | The saved input (FR-EVD-08). |
| `stage1_load.json` | `source_urls`, `sources`, `download_date`, `file_name`, `sha256`, `recorded_sha256`, `schema_version`, `load_timestamp`, `row_count`, `checks[]` (LD-01…05) | Where the data came from and the load controls. |
| `config_snapshot/*.yaml` | copies of the settings files | The exact settings used (thresholds, countries, series, seeds). |
| `stage2_quality.json` | `checks[]` (DQ-01…05), `counts` (`rows_in`, `rows_excluded`, `rows_passed`), `excluded_rows`, `alerts` | Data-quality results. |
| `stage3_detect.json` | `methods_run`, `skipped[]` (method, series, reason), raw method output | What detection ran. |
| `model_evidence.json` | `run_id`, `random_seed`, `methods[]`: `method`, `name`, `version`, `parameters`, `history_window`, `seed` (+ `seed_note` for M0) | One record per method. "No seed" is written in two ways: M0 has `seed: null` plus `seed_note` ("not applicable: deterministic rules, no randomness"); M1–M4 have `seed: "not applicable"` (text). See section 3.3 for how the checklist counts each. **M5** (profile v1.1, `M5_IFOREST v1.0`) is the only method with randomness: it records its real seed (`seed: 42`) and every setting in `parameters` (200 trees, 256 points per tree, limit 0.70, severity Low, features, standardisation, usual-range width), so a replay rebuilds the same forest bit for bit. |
| `execution_log.jsonl` | one line per event: `ts`, `run_id`, `stage`, `event` (start, end, warning, failure, info), `message` + counts | Step log. Append-only. |
| `stage4_alerts.json` | `run_id`, `alerts[]`, `groups[]`, `ex01`, `counts` | All alerts with explanation (fields in `docs/DATA_DICTIONARY.md`). |
| `reviews.jsonl` | one line per decision: `alert_id`, `version`, `status`, `reviewer_id`, `decided_at`, `reason` + status-specific fields | Human decisions. Append-only; latest version = current status. In the new app `reviewer_id` is the signed-in email (D-065). |
| `model_opinions.jsonl` (V2) | One line per request to the team's model service (`"type": "model_opinion"`), failed and skipped requests included: `opinion_id` (e.g. `MO-20261215-101500-1a2b3c4d`), `run_id`, `target` (`{"kind": "alert", alert_id, country, period, series_id, method}` or `{"kind": "quality"}`), `at`, `by` (signed-in email), `service` (`url` actually used, `settings_version`), `model_versions`, `models_answer_sha256`, `feature_check` (only when the service lists other input names), `calls[]` (per part: `part`, `endpoint`, `request` = exact values sent, `status_code`, `latency_ms`, `ok`, `answer` = raw answer, `parsed`, `error`), `plausibility_inputs` / `volume_inputs` (values, how each was computed, what could not be computed and why), the parsed `plausibility` / `controls` / `volume_stability`, `ok`, `error`, `experimental: true`. Never the key, never headers. | The **experimental model opinion – for information only** (D-074, [API.md](API.md) §14). It changes no score, importance, alert ID or evaluation. Append-only (checklist v1.2); it joins the proof folder, with its fingerprint, at the next **Close review**. Growth after that is reported by Verify as "appended", an edited line as "changed". In the file index it is in component "Review". |
| `ai_suggestions.jsonl` (v1 only; V2 writes none, D-075) | Two kinds of lines. **`"type": "suggestion"`** (one per AI call, failed calls included): `suggestion_id`, `alert_id`, `run_id`, `at`, `by` (signed-in email), `provider`, `model`, `effort`, `prompt_version`, `settings_version`, `request` (exact system text, messages and answer schema sent), `ok`, `stop_reason`, `raw_answer` (full API answer), `suggestion` (the checked suggestion: status, draft reason, feedback label, confidence, things to check), `problems` (why an answer was refused), `usage` (tokens), `request_id`, `model_served`, `error`. **`"type": "outcome"`**: `suggestion_id`, `alert_id`, `outcome` (`accepted_unchanged`, `edited` or `rejected`), `source`, `decision_version`, `decision_status`, `at`, `by` | The AI log (D-070). Written only when someone clicks "Ask AI for a suggestion"; absent otherwise (absent in the official runs). Append-only (D-071): checklist v1.1 lists it in `append_only_files`, so later lines are accepted but a changed or cut earlier line is an integrity problem. It is **not** a checklist item and does not change the completion %. It enters the file index (component Review, with its SHA-256) at the next evidence version, i.e. after **Close review**. The API key is never written in it. Full field list: [API.md](API.md) §13. Its counts give control RV-03 (share accepted unchanged vs 80%). |

## 3. Evidence version files (`evidence_v<k>/`, written by `build_evidence`)

### 3.1 `manifest.json` – file index (FR-EVD-02)

| Field | Meaning |
|---|---|
| `run_id`, `evidence_version`, `created_at`, `trigger` | Which run, which version, when, and why it was built (`run` = end of run, `failure` = after a failed stage, `review` = after "Close review", `manual`). |
| `hash_algorithm` | Always `sha256`. |
| `checklist_version`, `completion_pct`, `evidence_status` | Copy of the completeness result. |
| `file_count`, `missing_count` | Files listed as OK / expected files not found. Zeros are written. |
| `append_only_files` | Logs that may grow later (`execution_log.jsonl`, `reviews.jsonl`, `ai_suggestions.jsonl` from checklist v1.1 / D-071, and `model_opinions.jsonl` from checklist v1.2 / D-074); verify accepts growth if the recorded bytes are unchanged. |
| `append_only_sources` | Where that list comes from: the run's saved checklist, plus the active checklist when it names more logs (e.g. `ai_suggestions.jsonl` for a run saved with checklist v1.0, D-071, or `model_opinions.jsonl` for a run saved with v1.0 or v1.1, such as the official runs, D-074). Absent in manifests built before 2026-12-15. |
| `files[]` | One entry per file of the run (earlier evidence versions included) and per file of this version except `manifest.json` itself. |
| `files[].path` | Path relative to the run folder (forward slashes). |
| `files[].format` | json, jsonl, csv, yaml, html, markdown, sha256, … |
| `files[].component` | Brief Appendix B component (Run identity, Input, …). |
| `files[].sha256` | Hash of the file when the version was built (`null` if missing). |
| `files[].size_bytes` | Size when hashed. |
| `files[].created_at` | The file's last-write time (file-system time, profile time zone) when the evidence version was built. Run files are written once and never changed, so in practice this is the time the file was created. Exception: the input copy keeps the original dataset file's time, because the copy preserves file times. |
| `files[].status` | `OK` (present and hashed) or `MISSING` (expected by the checklist but absent; `note` says which). |

The manifest does not list itself; the next evidence version records its hash, so versions form a chain.

### 3.2 `completeness.json` – evidence completeness (FR-EVD-03/04/05, EV-01, EV-02)

| Field | Meaning |
|---|---|
| `run_id`, `evidence_version`, `created_at`, `trigger`, `run_status` | Context. |
| `checklist_id`, `checklist_version`, `checklist_effective_date`, `checklist_source` | The checklist used (`snapshot` = the run's own copy). |
| `numerator` | Complete applicable items. |
| `denominator` | Applicable items (excluded items are not counted). |
| `pct` | 100 × numerator ÷ denominator, 2 decimals (0 when nothing is applicable). |
| `threshold_pct`, `threshold_source` | EV-01 threshold from the profile (95%). |
| `status` | `COMPLETE` only if pct ≥ threshold **and** no required item is missing **and** no blocker is missing; else `INCOMPLETE`. |
| `status_reason` | One plain sentence explaining the status. |
| `items_total`, `excluded_count`, `missing_count`, `missing_required_count` | Counts (zeros written). |
| `items[]` | Every item: `item_id` (`<section>.<record>.<field>`), `section`, `appendix_b`, `record` (run, method code, stage, alert_id, `alert_id#v<n>` for a decision, file path), `field`, `label`, `status` (COMPLETE / MISSING / EXCLUDED), `required`, `blocker`, `detail`. |
| `missing[]` | The missing items (`item_id`, `section`, `record`, `field`, `label`, `required`, `detail`). |
| `exclusions[]` | Items that do not apply, each with its `reason` (see 3.3). |
| `blockers[]` | Missing EV-02 blockers (`id`, `label`, `detail`); empty when all present. |
| `blocker_checks[]` | All four blockers with `ok` true/false. |
| `sections{}` | Per section: `appendix_b`, `numerator`, `denominator`, `pct`, `excluded`, `missing`. |
| `controls{}` | Result of each evidence control (decision D-021): `EV-01` (completion and required items), `EV-02` (blockers), `EV-03` (re-check of the previous evidence version; `NOT_RUN` for v1), `EV-04` (latest replay identical; `NOT_RUN` if never replayed). In evidence v1, EV-04 is always `NOT_RUN`, even on the official reference run: the replay is done after v1 is built. Its result is in `replay_<new_run_id>.json` and in the next evidence version (v2, v3 …) of the run. Each has `result` PASS / FAIL / NOT_RUN and `detail`. A failed replay is an EV-04 FAIL, not a missing item. |
| `an08_alert_id` | ID of the evidence-gap alert, or `null`. |
| `report_error` | Only if the HTML report could not be rendered. |

### 3.3 Checklist items (one item per field per record)

| Section (App. B) | Record | Items | Exclusion (with reason) |
|---|---|---|---|
| run_identity | the run | run_id, started_at, ended_at, run_by, status = COMPLETED, retention = profile value | – |
| input | the run | source_urls, download_date, file_name, sha256, schema_version, saved input copy + matching hash (**blocker**) | – |
| configuration | the run | profile_version, catalogue_version, checklist_version, thresholds, countries, series, config snapshot (**blocker**) | – |
| model | each method | method, version, parameters, history_window, seed | seed: excluded only when it is empty (`null`) and the method is not random, i.e. M0, with reason "no random component". M1–M4 write the text "not applicable": the checklist counts this as a recorded statement, so their seed item is COMPLETE, not excluded. M5 writes its seed (42): COMPLETE. Either way no seed is missing. history_window: excluded when empty for rule checks (M0, M1); today all methods fill it. |
| execution | each stage (load, quality, detect, explain) + the run | step log per stage; row counts load and quality; control results load, quality, detect, explain (EX-01); warnings list; failures list | – |
| alerts | each alert | score, threshold, rank, reason_code, supporting_observations, summary (≤ 80 words and explanation COMPLETE), severity, triggering_factors (not required) | score, threshold: data-quality (M0) pass/fail rules |
| review | each decision (every version) | status, reviewer_id, decided_at, reason, status-specific fields (FR-REV-02) | alerts still New (one exclusion per alert) |
| output | the run | report.html, alerts_dataset.csv, summary_metrics.json, report.pdf (not required) | PDF: no PDF library installed |
| reproducibility | the run | environment.json (**blocker**), reproduce.md, replay comparison | replay: not yet replayed (EV-04 is on demand) |
| file_index | the run + each file | manifest built (**blocker**), all expected files present, each file hashed and consistent with any earlier recorded hash | – |

A missing source file (e.g. a run that stopped at load has no `stage4_alerts.json`) counts as one missing item for that section, plus one missing item per expected file in the file index. A failed run is therefore always `INCOMPLETE` but its pack is still written.

### 3.4 `an08_alert.json` – evidence gap alert (FR-EVD-05, decision D-007)

Written only when the pack is `INCOMPLETE`. Same fields as any alert (`docs/DATA_DICTIONARY.md`), with:
`alert_id` = `AN08-RUN-EVIDENCE-V<k>-EV`, `group_id` = `G-RUN-EVIDENCE-V<k>`, `series_id` = `RUN.EVIDENCE`, `country` = `RUN`, `series` = `EVIDENCE`, `period` = `N/A`, `method` = `EV`, `control_id` = `EV-02` if a blocker is missing else `EV-01`, `anomaly_code` = `AN08`, `reason_code` = `EVIDENCE_GAP`, `severity` = High, `score` = completion %, `threshold` = required %, `reference_values` (numerator, denominator, missing items, blockers), `supporting_observations` (completion %, missing items, blockers missing), `triggering_factors` (first 10 missing items), `summary` (≤ 80 words). The same alert is added as the last row of `alerts_dataset.csv`.

### 3.5 `environment.json` – software versions (FR-EVD-07)

`python_version` (full), `python_version_short`, `python_implementation`, `platform`, `machine`, `packages[]` (`name`, `version` of every installed package), `pip_freeze[]` (`name==version`), `git_commit` (or `no-git`) and `git_note`, `aegis_version`, `aegis_source_sha256` (fingerprint of all AEGIS source files – shows if the code changed between two runs), `versions` (profile id/version, catalogue, checklist id/version/source, matching rule, per-method versions), `config_files[]` (snapshot path + hash), `seeds` (profile seed, isolation-forest seed and whether it is enabled, per-method seeds), `timezone`, `generated_at`, `trigger`. It describes the software when the evidence version was built.

### 3.6 `summary_metrics.json` – counts (zeros always written)

`rows` (`loaded`, `rows_in`, `rows_excluded`, `rows_passed`) · `checks` (`total`, `PASS`, `WARN`, `FAIL`, `by_control`) · `alerts` (`total`, `groups`, `by_severity`, `by_method` M0–M5/EV, `by_anomaly_code` AN01–AN08, `by_reason_code`, `by_review_status` (5 statuses), `explanation_incomplete`, `unresolved` = New + Deferred) · `methods` (`run`, `skipped_count`, `skipped_by_method`) · `log` (`records`, `warnings`, `failures`) · `reviews` (`decisions_recorded`, `alerts_reviewed`) · `retention` (`years`, `until`) · `evidence` (`completion_pct`, `status`, `numerator`, `denominator`, `missing_count`, `missing_required_count`, `excluded_count`, `blockers_missing`, `evidence_gap_alerts`) · `run_level_alerts` (`AN08`: 0 or 1).

### 3.7 `alerts_dataset.csv` – output dataset

One row per alert in rank order: `rank, group_id, alert_id, run_id, series_id, country, series, period, observed_value, method, method_version, control_id, anomaly_code, reason_code, severity, score, threshold, expected_low, expected_high, comparison_group` (`;`-separated), `summary, explanation_status, review_status` (current), `review_version, reviewer_id, decided_at, review_reason`. Empty cell = not applicable. UTF-8, comma separator, `.` decimal.

### 3.8 `report.html` – readable report (FR-EVD-06)

Self-contained HTML page (no internet needed) with 10 sections matching Appendix B: run identity, input, configuration and thresholds, methods, execution and control results, alerts with summaries, review decisions, completeness (blockers, missing items, exclusions), reproducibility, file index.
**PDF:** not produced. No pure-Python PDF library is installed in the tested environment and adding one was not needed for the brief; the checklist records the PDF item as *excluded* with this reason. A PDF can be made from the HTML with the browser's "Print → Save as PDF".

### 3.9 `reproduce.md`

Exact commands to verify and replay the run on Windows and Linux, the input and settings files with their hashes, software versions, seed and replay tolerance.

## 4. Integrity check – `python -m aegis verify <run_id>` (EV-03, FR-EVD-10)

Recomputes every hash of the latest (or a chosen) evidence version and compares with its manifest. Nothing is written. Result fields:

| Field | Meaning |
|---|---|
| `intact` | `true` when no listed file is changed or missing. |
| `version`, `versions_available`, `manifest_path`, `verified_at` | What was checked and when. |
| `checked`, `ok` | Files listed as OK in the manifest / files whose hash still matches. |
| `changed[]` | Files whose hash differs. |
| `missing[]` | Files that no longer exist. |
| `appended[]` | Append-only logs that grew while their recorded part is unchanged (not a problem). |
| `expected_missing[]` | Files already missing when the evidence was built. |
| `new_files[]` | Files added to the run afterwards (later evidence versions, replays); not a problem. |
| `files[]` | Per file: `path`, `result` (OK, CHANGED, MISSING, APPENDED, EXPECTED_MISSING, ADDED_LATER), `detail`. |
| `message` | One plain sentence. |

## 5. Replay – `python -m aegis replay <run_id>` (EV-04, FR-EVD-09)

Reruns stages 1–4 (and the new run's own evidence v1) from `input/` and `config_snapshot/` of the original run. Writes `replay_<new_run_id>.json` in both run folders (the new run's `run.json` has `replay_of`). Fields: `original_run_id`, `replay_run_id`, `replayed_at`, `replayed_by`, `control_id` (EV-04), `replay_status`, `tolerance` (from the profile copy, 1e-9), `input_sha256_original`, `input_sha256_replay`, `same_input`, `profile_version`, `catalogue_version`, `ids_identical`, `alerts_original`, `alerts_replay`, `only_in_original[]`, `only_in_replay[]`, `max_score_diff`, `scores_over_tolerance[]`, `severity_changes[]`, `rank_changes[]`, `identical` (IDs identical and every score within tolerance), `ok`, `message`, `compared[]` (per alert: `alert_id`, `score_original`, `score_replay`, `abs_diff`, `same_severity`, `same_rank`).
The replay comparison becomes a checklist item in the next evidence version of the original run.

## 6. Evaluation files (test runs only)

| File | Fields |
|---|---|
| `frozen.json` | `run_id`, `frozen_at`, `file` (`stage4_alerts.json`), `sha256`, `alert_count`, `alert_ids_sha256`, `frozen_by`. Written once by `python -m aegis freeze <run_id>`; the comparison refuses runs without it or whose alerts changed since. |
| `evaluation.json` | `run_id`, `evaluated_at`, `matching_rule` (id, version, text), `register` (file name, hash, hash check), `errors[]` (per deliberate change: id, type, series, periods, expected code, `found`, `matching_alert_ids`, `methods`), `counts` (errors, found, missed, alerts, alerts matching, alerts unmatched), `recall`, `precision`, `by_error_type`, `unmatched_alerts[]` (with a note: may be a genuine movement). |
| `evaluation.md` | The same in plain words. |
