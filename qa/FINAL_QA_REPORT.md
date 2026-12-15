# AEGIS MVP – Final QA report (SRS §6 definition of done)

## v1 re-acceptance (15 December 2026)

Owner: QA and automation (person 5) · Branch `QA-et-automatisation` (from `v1` ed9cefc) · Python 3.12.10, Windows 11 · Verdict: **GATE PASSED – all 10 criteria PASS, 0 defects open**

v1 replaces the Streamlit screens by a React interface served by a local FastAPI API (`run_app.bat`; the classic interface stays available with `run_app_classic.bat`) and adds sign-in, French/English, method M5 (Isolation Forest, profile v1.1) and the optional AI suggestion for reviewers. The official runs are new (profile v1.1).

| # | Criterion | Result | Evidence (v1) |
|---|---|---|---|
| 1 | Both datasets run end-to-end from UI and CLI | **PASS** | Official runs `RUN-20261215-145947-reference-0bb2` (COMPLETED, 65 alerts: High 11, Medium 50, Low 4) and `RUN-20261215-145950-test-4bf3` (COMPLETED, 85 alerts: High 22, Medium 60, Low 3), profile 1.1. UI: `tests/browser/final_walk.py` starts a check from the React screens; API/CLI: `tests/test_e2e.py`, `tests/test_api*.py`. |
| 2 | Test run frozen, then evaluated (target ≥ 9/11) | **PASS** | `frozen.json` SHA-256 = SHA-256 of `stage4_alerts.json` (recomputed: equal), frozen 15:00:05 < evaluated 15:00:06. `evaluation.json`: **11 of 11 found, 0 missed, recall 1.0, precision 0.2941 (25/85)**, group precision 0.2364 (13/55). By type: spike/drop 3, level shift 2, repeated value 2, missing row 1, missing value 1, cross-series 1, duplicate row 1. QA did not run `aegis evaluate` and did not open `data/sealed/`. |
| 3 | Reference run alerts explained | **PASS** | `docs/REFERENCE_RUN_NOTES.md` names the v1 reference run `RUN-20261215-145947-reference-0bb2`; `tests/test_official_runs_v11.py`. |
| 4 | 100% of alerts with reason code + supporting observations; summaries ≤ 80 words | **PASS** | Reference 65/65, longest summary 75 words; test 85/85, longest 76 words. |
| 5 | Evidence completion ≥ 95%; COMPLETE only when nothing is missing | **PASS** | Both official runs: `evidence_v1/completeness.json` COMPLETE, 100.0% (threshold 95%). `aegis verify`: 22 of 22 files unchanged on both runs. |
| 6 | Replay identical (IDs, score difference ≤ 1e-9) | **PASS** | `replay_RUN-20261215-150002-reference-6b69.json`: same input SHA-256, 65 vs 65 alert IDs identical, largest score difference 0 (tolerance 1e-09). |
| 7 | Review decision in the UI with required fields enforced; evidence v2 | **PASS** | `final_walk.py`: refused incomplete decision, then a saved one, close review → proof folder v2 → verify. `tests/test_pipeline_review.py`, `tests/test_api*.py`. |
| 8 | Reviewer-time tool works; results document ready | **PASS** | `/timing-test` screen (`final_walk.py`, D-15), `tests/test_e2e.py::test_FR_UI_08_*`; `docs/REVIEWER_TIME_TEST.md` (rehearsal clearly labelled; real session still to do by the team). |
| 9 | `pytest` green | **PASS** | `.venv\Scripts\python -m pytest -q`: **736 passed, 0 failed, 0 xfail** (297.8 s). Browser tests: see below. |
| 10 | All docs present + this report | **PASS** | README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST all present. |

**Defects.** D-01 to D-24 all Verified ([DEFECTS.md](DEFECTS.md)). The last two were fixed on this branch:
- D-23 (AI assistant): an unexpected error from the AI client now gives the plain message "The AI service had a problem. Please try again later.", the failed call is written to the AI log and only the error type reaches the server log.
- D-24 (governance): a run started without a profile version now uses the active profile of the governance file named in the app settings, the same one the Settings screen shows. New test file `tests/test_governance_qa.py`.

**Browser tests (Playwright + Edge, commit 153cd4f).** **9 of 9 PASS**: `b1_smoke`, `b3_smoke`, `b4_smoke`, `b5_smoke`, `b6_smoke`, `final_walk` (§8 walk: start a check → alert → refused then saved decision → close review → proof v2 → verify → run again → practice results; import of your own file; 360/390/1280 px), `online_smoke` (public mode), `signin_fr_smoke` (sign-in, French, M5), `ai_smoke` (AI suggestion with a fake client; no real AI service called). Each served from a `git archive` copy without `data/sealed/`, on a free port, stopped by PID; real folders unchanged. Install for these tests: `.venv\Scripts\python -m pip install -r requirements-dev.txt`.

**Still to do by people (outside QA):** the real reviewer-time session with human reviewers, the demo rehearsal, the submission before Wednesday 16 December 2026, 12:00 Paris.

---

## v0 acceptance (14 December 2026, kept for history)

Owner: qa-tester · Date: 14 December 2026 · Commit tested: `25cdefa` (phase-3) · Verdict: **GATE PASSED – all 10 criteria PASS**

## 1. How the acceptance was run

- **Clean copy.** `git clone C:\Users\PC\desktop\Datathon <scratch>\aegis_clean` (a fresh folder with no `.venv`, no cache, no local files). Then only the steps in [README.md](../README.md) were followed.
- **Setup (README Quick start, step 2).** `setup.bat` was run non-interactively (`cmd /c "<clone>\setup.bat" < nul`). It created `.venv`, installed `requirements.txt` (pip exit 0) and printed `AEGIS 1.0.0 is ready.` As expected on this PC, it also printed the scikit-learn note (Windows application control, D-014). This is not a failure: setup completed and the app runs.
  - Note for testers only: on this PC, `cmd /c setup.bat` started from a terminal opened `cmd` in another folder. This is a local `cmd` setting. Double-clicking works, and `setup.bat` itself moves to its own folder (`cd /d "%~dp0"`). Not a defect.
- **Environment.** Windows 11 Pro, Python 3.12.10, streamlit 1.68.0, pytest 9.2.0.
- **Safety rules kept.**
  - New CLI and UI runs in the clone went to scratch folders (`AEGIS_RUNS_DIR`).
  - `aegis evaluate` was **not** run anywhere, and the "Open error register and compare" button was never clicked.
  - `data/sealed/` was never opened.
  - Only aggregate facts about the test run are reported here.
  - The Streamlit server was stopped by its PID.
  - The clone was deleted at the end.
  - The real `runs/`, `reviewer_time/`, `governance/`, `data/` folders are unchanged (`git status`: only `docs/PROGRESS.md` modified, by the Lead).

## 2. SRS §6 checklist

| # | Criterion | Result | Evidence (files, tests, commands, key output) |
|---|---|---|---|
| 1 | Both datasets run end-to-end from UI and CLI | **PASS** | **CLI (clean clone):** `.venv\Scripts\python -m aegis run --dataset reference --run-by qa.final` → COMPLETED, 1188 rows, 11/11 checks passed, 61 alerts (High 11, Medium 50), evidence v1 100% COMPLETE, 2.9 s. `--dataset test` → COMPLETED, 1188 rows, 82 alerts (High 22, Medium 60), evidence v1 100% COMPLETE, 2.7 s. The test set's quality checks flag its deliberate problems (9 pass / 1 warn / 1 fail), and the run still completes as designed. Alert IDs of both clone runs are identical to the official runs (61/61 and 82/82; largest score difference 0). **UI (clean clone, AppTest):** Home page, button "Run AEGIS" for reference → COMPLETED, 61 alerts, COMPLETE 100%; for test → COMPLETED, 82 alerts, COMPLETE 100%; 0 exceptions. Tests: `tests/test_e2e.py::test_SRS6_1_cli_run_completed_with_complete_evidence[reference/test]`, `test_SRS6_1_cli_list_and_verify`, `test_SRS6_1_ui_run_button_creates_completed_run[reference/test]`. `aegis list` shows the runs with status, alert count and completion. |
| 2 | Test run frozen, then evaluated: found/missed, precision, recall (target ≥ 9/11) | **PASS** | Official test run [runs/RUN-20261214-152922-test-592b](../runs/RUN-20261214-152922-test-592b) (frozen and evaluated by the Lead; QA did not run evaluate). [frozen.json](../runs/RUN-20261214-152922-test-592b/frozen.json): `sha256` = SHA-256 of `stage4_alerts.json` (`2bd177ec…4fed4b`, recomputed: equal); `alert_ids_sha256` = SHA-256 of the sorted alert IDs joined by newlines (`8b570c59…a12c7f`, recomputed: equal); `alert_count` 82. Order: `frozen_at` 15:29:31 < `evaluated_at` 15:29:35 (file times agree: frozen.json written 15:29:31.14, evaluation.json/.md 15:29:35.82). [evaluation.json](../runs/RUN-20261214-152922-test-592b/evaluation.json) / [evaluation.md](../runs/RUN-20261214-152922-test-592b/evaluation.md): **11 of 11 found, 0 missed, recall 1.0, precision 0.2805 (23/82)**, group precision 0.2222 (12/54). By type: spike/drop 3/3, level shift 2/2, repeated value 2/2, missing row 1/1, missing value 1/1, cross-series 1/1, duplicate row 1/1. The register hash check reads "matches the recorded hash". The matching-rule SHA-256 recorded = `config/matching_rule_v1.0.yaml` = the run's `config_snapshot` copy. `aegis verify` on this run: 22/22 files intact; frozen/evaluation files are listed as added after evidence v1 (expected). Mechanics tests (synthetic register only): `test_SRS6_2_freeze_then_evaluate_mechanics`, `test_CLI_evaluate_refused_before_freeze`, `test_CLI_evaluate_refused_after_alerts_changed`, `tests/test_evidence.py::test_FR_EVAL_*`. |
| 3 | Reference run alerts explained in `REFERENCE_RUN_NOTES.md` | **PASS** | [docs/REFERENCE_RUN_NOTES.md](../docs/REFERENCE_RUN_NOTES.md) (2,743 words) covers the official reference run `RUN-20261214-152919-reference-539c`. A script compared the group IDs in its [stage4_alerts.json](../runs/RUN-20261214-152919-reference-539c/stage4_alerts.json) with the notes: **44 of 44 groups (61 alerts) appear, none missing, none extra**. Each appears in a table row with at least 6 filled cells (rank, methods, numbers, possible cause, possible outcome). The notes say "possible issue", give hypotheses (not confirmed errors) and list 11 open questions. |
| 4 | 100% of alerts with reason code + supporting observations; summaries ≤ 80 words | **PASS** | Official runs: reference 61/61 alerts with `reason_code` and `supporting_observations`, longest summary 75 words; test 82/82, longest 76 words. Tests: `test_SRS6_4_every_alert_reason_code_observations_80_words[reference/test]`, `tests/test_pipeline_explain.py::test_FR_EXP_01*/03*/04*` (exact numbers, ≤ 80 words, INCOMPLETE when reference values are missing). |
| 5 | Evidence completion ≥ 95% on both runs; COMPLETE only when nothing required is missing | **PASS** | Official reference and test runs: `evidence_v1/completeness.json` status COMPLETE, 100.0%, nothing missing. Clean-clone CLI and UI runs: 100.0% COMPLETE. Negative case: `tests/test_evidence.py::test_FR_EVD_05_*` (missing blocker → INCOMPLETE + AN08; FAILED_LOAD run → INCOMPLETE pack), `test_SRS6_5_completion_and_complete_rule[reference/test]`. |
| 6 | Replay of a saved run: identical alert IDs, score differences ≤ 1e-9 | **PASS** | Clean clone: `.venv\Scripts\python -m aegis replay RUN-20261214-152919-reference-539c` (exit 0) → replay `RUN-20261214-154701-reference-26b3`, `same_input` True (input SHA-256 `b70be208…e31603` both sides), `ids_identical` True, 61 vs 61, `max_score_diff` 0.0, tolerance 1e-09, `identical` True. The committed official replay [replay_RUN-20261214-152928-reference-7c3d.json](../runs/RUN-20261214-152919-reference-539c/replay_RUN-20261214-152928-reference-7c3d.json) shows the same result. `aegis verify RUN-20261214-152919-reference-539c` (exit 0): 22 of 22 files unchanged. Tests: `test_SRS6_6_cli_replay_identical[reference/test]`, `tests/test_evidence.py::test_FR_EVD_09_replay_identical_ids_and_scores[*]`. |
| 7 | Review decision recorded in the UI with required fields enforced; evidence v2 generated | **PASS** | `tests/test_e2e.py::test_SRS6_7_ui_review_decision_then_close_review`: on the Review page a Business reviewer records "Expected movement" (reviewer ID, reason and "why valid" filled) → `reviews.jsonl` version 1; "Close review & regenerate evidence" → `evidence_v2` COMPLETE, `reviews.jsonl` in its manifest; `evidence_v1` byte-identical; verify v1 and v2 intact. Enforcement: `tests/test_ui.py::test_FR_REV_02_review_page_refuses_missing_fields` (missing reason → "not saved", `reviews.jsonl` unchanged), `test_FR_UI_11_review_disabled_for_other_roles`, `tests/test_pipeline_review.py` (30 tests, 5 statuses and their required fields). All pass in the clean clone. |
| 8 | Reviewer-time test tool works; results document ready (clearly labelled if rehearsal data) | **PASS** | Tool: `test_FR_UI_08_reviewer_time_record_and_summarize`, `…_fewer_than_10_alerts_refused`, `…_status_new_refused`, `…_invalid_session_writes_nothing` (pass); page 6 starts in AppTest. Rehearsal data: `reviewer_time/sessions/` and `reviewer_time/decisions/` (2 sessions, orders AB and BA, 48 decisions); [reviewer_time/REHEARSAL_SUMMARY.md](../reviewer_time/REHEARSAL_SUMMARY.md). Clean clone `.venv\Scripts\python -m aegis reviewer-time` → label `rehearsal`, "REHEARSAL data – not a measurement with real reviewers", time-saving note "Not measured yet". [docs/REVIEWER_TIME_TEST.md](../docs/REVIEWER_TIME_TEST.md): protocol, how to run the real session, section 5 "Tool rehearsal … NOT a human measurement", section 6 for the real results left empty on purpose. |
| 9 | `pytest` green; README setup tested from a clean copy | **PASS** | Clean clone, README §4 command `.venv\Scripts\python -m pytest -q`: **229 passed, 0 failed, 0 xfail in 64.9 s**. The suite did not change the clone (`git status` clean after the run). README setup (`setup.bat`) worked from the clean clone (section 1). App start per README §2 (`.venv\Scripts\python -m streamlit run app\Home.py`, run headless on port 8599): `/_stcore/health` = `ok` after about 1 s, `/` HTTP 200; process stopped by PID and confirmed gone, port free. All 9 pages start in AppTest with 0 exceptions and 0 error messages, both on the committed official reference run and on a UI-created test run. |
| 10 | All docs present (README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST) + this report with every criterion PASS | **PASS** | Word counts (all non-trivial): README 3,267; DATA_DICTIONARY 2,421; METHODS 3,461; EVIDENCE_FIELDS 2,340; GLOSSARY 2,058; TRACEABILITY 2,424; LIMITATIONS 2,278; REFERENCE_RUN_NOTES 2,743; REVIEWER_TIME_TEST 1,540; DEMO_SCRIPT 2,180; SUBMISSION_CHECKLIST 1,341. Link check of every relative link in README, TRACEABILITY, SUBMISSION_CHECKLIST and the other 8 docs (file and `#anchor`): 166 links; the only unresolved one was `../qa/FINAL_QA_REPORT.md` (twice, in TRACEABILITY), which this report now provides. Screenshots `docs/screenshots/*.png` and the official run files linked from README resolve in the clone. |

## 3. Other checks

| Check | Result | Evidence |
|---|---|---|
| Data hashes equal the meta files in a fresh clone (LD-03, `.gitattributes` D-033) | PASS | Clone `data/reference/reference_v1.csv` and `data/test/test_v1.csv`: SHA-256 = meta `sha256`, and equal to the working-copy files. LD-03 passed in every clone run. |
| `data/raw/` unchanged | PASS | Both BIS zips and `SOURCE_RECORD.md`: working copy = clone (byte hash). `tests/test_data.py::test_FR_DATA_01_raw_hashes_match_source_record` passes (working copy and clone). `git status`: no change under `data/`. |
| Sealing | PASS | `tests/test_sealing.py::test_FR_DATA_06_no_sealed_access_outside_evaluation` + 2 self-tests pass (working copy and clone). The sealed files' existence is checked with `Path.exists()` only. |
| Open defects | None | [qa/DEFECTS.md](DEFECTS.md): D-01 (Major) to D-05 all Verified, 0 Open. D-05 (Minor, found in this acceptance: server listened on all network interfaces and, when headless, looked up the public IP) was fixed with `[server] address = "localhost"` in `.streamlit/config.toml` (README §2 and LIMITATIONS updated). Re-test: headless start answers on localhost (health ok), is refused on the LAN address, prints one local URL only (no public-IP lookup); stopped by PID. |
| Real folders untouched by QA | PASS | Real `runs/`, `reviewer_time/`, `governance/`, `data/`: no change (`git status`/`git diff HEAD`); all acceptance runs were in the clone or in scratch folders. |

## 4. Verdict

**GATE PASSED.** All 10 SRS §6 criteria PASS from a clean copy, following the README only. No defect is open (D-01 to D-05 Verified). Final full suite after the D-05 fix, working copy: **229 passed, 0 failed, 0 xfail** (63.4 s).

What still needs people (outside QA scope):
- the real reviewer-time session with human reviewers (fill in `docs/REVIEWER_TIME_TEST.md` §6);
- the demo rehearsal;
- the submission before Wednesday 16 December 2026, 12:00 Paris.
