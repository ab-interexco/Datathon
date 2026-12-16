# AEGIS MVP – Submission checklist (MBA Big Data & AI)

Brief §6 (deliverables), §7.2 (minimum acceptance), §7.3 (reviewer-time test) · owner: tech-writer · 14 December 2026, updated 15 December 2026 (new interface; v1 features and the new official runs of profile v1.1)

> **Deadline: Wednesday 16 December 2026, 12:00 (Paris time). Nothing is accepted late.**
> Target: everything checked by Tuesday 15 December evening; Wednesday morning for rehearsal and submission.

Status key: **Ready** = file exists and was checked · **To do** = action still needed by the team · **N/A** = deliverable of another programme.

Official runs (profile v1.1, with M5): reference `RUN-20261215-145947-reference-0bb2` (REF), its replay `RUN-20261215-150002-reference-6b69`, validation (test dataset, called practice before 16 December) `RUN-20261215-145950-test-4bf3` (TEST). Previous official runs (profile v1.0): `RUN-20261214-152919-reference-539c`, `RUN-20261214-152928-reference-7c3d`, `RUN-20261214-152922-test-592b`, kept unchanged. All six are under `runs/` and committed to git (D-034).

**How the jury starts AEGIS:** `run_app.bat` = the **new app** (React interface + local web API, <http://localhost:8501>, no Node.js needed); `run_app_classic.bat` = the **fallback** classic Streamlit app (<http://localhost:8502>). Both use the same `runs/` folder and the same unchanged `aegis/` code ([README.md](../README.md) "Start the app").

## 1. Brief §6.1 – Technical deliverables (Big Data & AI)

| Deliverable | Proof (file) | Status |
|---|---|---|
| Source code | `aegis/` (business logic), `api/` (thin web API), `web/` (React interface; built copy `web/dist`), `app/` (classic Streamlit fallback), `scripts/` | Ready |
| Separate configuration files | `config/` (profiles v1.0 and v1.1 – active –, control catalogue v1.1, evidence checklist v1.1, matching rule, app settings, reviewer-time, governance, identity, AI assistant, deploy, import settings). No secret is in `config/`: the AI key lives only in the git-ignored `secrets.local.env` | Ready |
| Software and library versions | `requirements.txt` (pinned); `web/package-lock.json` (interface build tools); `evidence_v1/environment.json` in REF and TEST | Ready |
| Saved datasets | `data/raw/` (+ `SOURCE_RECORD.md`), `data/reference/reference_v1.csv` + meta, `data/test/test_v1.csv` + meta. **Not part of the submission:** user files in `data/imported/` ("Import new data", D-060); only its `README.md` is committed (D-061, `.gitignore`) | Ready |
| Separate error register | `data/sealed/error_register_v1.json` + `REGISTER_HASH.txt` (hash check "matches" in TEST/`evaluation.json`) | Ready |
| Working detection component (≥ 3 methods, ≥ 1 rule) | `aegis/detection/` (M1 rules, M2, M3, M4, M5 isolation forest in `iforest.py`) + `aegis/pipeline/quality.py` (M0 rules); [METHODS.md](METHODS.md) (M5: §5b) | Ready |
| Working explanation component | `aegis/pipeline/explain.py`; summaries in REF/`stage4_alerts.json` | Ready |
| Working reviewer component | `aegis/pipeline/review.py`; **You decide** page (classic: Review page); email sign-in records the reviewer (D-065); optional AI suggestion + RV-03 (`api/assist.py`, D-070); screenshots `docs/screenshots/react/04_you_decide.png`, `05_refused_decision.png` | Ready |
| Working evidence component | `aegis/evidence/`; REF/ and TEST/`evidence_v1/` | Ready |
| Searchable list of saved runs | **All past checks** page (`web/src/pages/Checks.tsx`; classic: Runs page `app/pages/4_Runs.py`); `python -m aegis list`; screenshot `docs/screenshots/react/09_past_checks.png` | Ready |
| Automated tests: reference data, deliberate errors, missing evidence | `tests/` – e.g. `test_FR_DQ_reference_is_clean`, `test_FR_DET_reference_counts_stable`, `test_detection.py` (each error type on synthetic data), `test_FR_EVD_05_missing_blocker_marks_incomplete`; web API and interface: `tests/test_api*.py`, `tests/test_web_static.py`, optional browser walks `tests/browser/`; [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) | Ready |
| Executive MBA / Project Management technical deliverables | – | N/A |

## 2. Brief §6.2 – Reporting deliverables (Big Data & AI)

| Deliverable | Proof (file / screen) | Status |
|---|---|---|
| Dashboard with ranked alerts and filters for country, period, severity, method, review status | **Things to check** page (`web/src/pages/Alerts.tsx`: filters country, quarter, importance, found by, your decision; classic: Alerts page `app/pages/1_Alerts.py`); screenshot `docs/screenshots/react/02_things_to_check.png` | Ready |
| Check results, alert counts, evidence completion, observations explaining each alert | **Start a check** ("Your last check" counts), **Things to check** detail panel, **Proof folder** (completion); screenshots `docs/screenshots/react/01_start_a_check.png`, `03_alert_detail.png`, `06_proof_folder.png`; classic: Alerts and Evidence pages | Ready |
| Detection results required by §3.2 (found / missed, % alerts matching, % errors detected, other alerts discussed separately) | TEST/`evaluation.md` and `evaluation.json`: 11/11 found, recall 1.0, precision 0.2941 (25/85 alerts; groups 13/55 = 0.2364); previous v1.0 run: 23/82, 12/54; **Detection validation** page (called Practice results before 16 December), screenshots `docs/screenshots/react/validation_en_1280.png` and `08_practice_results.png`; unmatched alerts discussed in [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §6 and [LIMITATIONS.md](LIMITATIONS.md) §6 | Ready |
| Evidence report for the reference run (Appendix B) | REF/`evidence_v1/report.html` + JSON files + `manifest.json` (Proof folder → "Open the report") | Ready |
| Evidence report for the test run (Appendix B) | TEST/`evidence_v1/report.html` + JSON files + `manifest.json` | Ready |
| Reviewer-time results (§7.3) | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md): tool rehearsal (labelled); **real human session to do** | **To do** (real session) |

## 3. Brief §6.3 – Documentation

| Required content | Proof (file) | Status |
|---|---|---|
| Scope | [LIMITATIONS.md](LIMITATIONS.md) §1; [02_SRS.md](02_SRS.md) §1 | Ready |
| Assumptions | [LIMITATIONS.md](LIMITATIONS.md) §2 (A1–A5); [DECISIONS.md](DECISIONS.md) | Ready |
| Responsibilities | [LIMITATIONS.md](LIMITATIONS.md) §9; [01_ANALYSIS.md](01_ANALYSIS.md) §3; control owners in the catalogue | Ready |
| Dependencies | [LIMITATIONS.md](LIMITATIONS.md) §9; `requirements.txt` | Ready |
| Limitations | [LIMITATIONS.md](LIMITATIONS.md) §4–7 | Ready |
| Unresolved decisions | [LIMITATIONS.md](LIMITATIONS.md) §8 | Ready |
| How another team can use the submission | [README.md](../README.md) (start the app, setup §3, CLI §4, §9 new use case) | Ready |
| Technical terms defined at first use | [GLOSSARY.md](GLOSSARY.md) (§2: simple words in the app ↔ official terms); definitions in each document | Ready |
| Requirements linked to evidence | [TRACEABILITY.md](TRACEABILITY.md) | Ready |
| How failures, missing information and exceptions are handled | [LIMITATIONS.md](LIMITATIONS.md) §9 (failure table); control catalogue `on_failure` | Ready |
| What is implemented/tested vs a design proposal | [LIMITATIONS.md](LIMITATIONS.md) §4; [TRACEABILITY.md](TRACEABILITY.md) status column | Ready |
| Evidence-retention assumption | 5 years, profile `evidence.retention_years`; [LIMITATIONS.md](LIMITATIONS.md) A1 | Ready |
| Public-data restriction | [LIMITATIONS.md](LIMITATIONS.md) §3 | Ready |
| Datasets and fields | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | Ready |
| Deliberate test changes (types, counts, parameters) | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) §8; [01_ANALYSIS.md](01_ANALYSIS.md) §7.1; per change in TEST/`evaluation.md` | Ready |
| Detection methods and alert limits | [METHODS.md](METHODS.md) | Ready |
| Evidence fields | [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) | Ready |
| Setup and repeat-a-run instructions | [README.md](../README.md) "Start the app", §3 setup, §4.1 replay; `evidence_v1/reproduce.md` in each run | Ready |

## 4. Brief §6.4 – Presentation

| Item | Proof | Status |
|---|---|---|
| Live demo (12 min + 8 min questions per brief §6.4): both datasets, a reviewer decision, generated evidence, reproduction of a saved run | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | Script ready; **rehearsal to do** |
| Backup plan if the live demo fails (fallback = classic app on 8502) | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) §3–4 | Ready |

## 5. Brief §7.2 – Minimum acceptance thresholds (each one blocks acceptance)

| Threshold | Proof | Result |
|---|---|---|
| ≥ 95% of applicable evidence-checklist items complete (Appendix B calculation) | REF/`evidence_v1/completeness.json`, TEST/`evidence_v1/completeness.json` (numerator, denominator, exclusions, missing list) | **100%** on both (REF 603/603 items, TEST 757/757; 0 missing) – PASS |
| 100% of alerts with reason code and supporting observations | `completeness.json` alert items; `test_SRS6_4_every_alert_reason_code_observations_80_words` | 65/65 (REF), 85/85 (TEST); EX-01 PASS on both – PASS |
| Saved input data present (blocker) | REF/`input/reference_v1.csv` + `.sha256`; TEST/`input/test_v1.csv` + `.sha256`; `completeness.json` `blocker_checks` | PASS |
| Execution settings present (blocker) | REF/ and TEST/`config_snapshot/` | PASS |
| Software versions present (blocker) | REF/ and TEST/`evidence_v1/environment.json` | PASS |
| Evidence file index present (blocker) | REF/ and TEST/`evidence_v1/manifest.json` | PASS |
| Remaining gaps identified; packs with missing required evidence marked incomplete | `completeness.json` `missing[]` (empty) and `status`; mechanism tested by `test_FR_EVD_05_*` (INCOMPLETE + AN08) | PASS |
| Reproduce 1 selected run with saved input, configuration and software versions; alert IDs match; score differences within a documented tolerance | REF/`replay_RUN-20261215-150002-reference-6b69.json`: 65/65 IDs identical, max difference 0; tolerance 1e-9 documented in the profile (`evidence.replay_score_tolerance`) and [README.md](../README.md) §4.1; in the app: Proof folder → "Run it again and compare", screenshot `docs/screenshots/react/07_run_again.png` | PASS |
| Compare saved alerts with the error register only after detection | TEST/`frozen.json` (frozen 2026-12-15 15:00:05, SHA-256 `afb7af73…`) before TEST/`evaluation.json` (15:00:06); evaluation refuses unfrozen runs (`test_FR_EVAL_01_*`) | PASS |
| Public-data restriction followed; limitations disclosed | [LIMITATIONS.md](LIMITATIONS.md) §3 (incl. the two user-approved exceptions: AI suggestion D-070 and online host D-063, public BIS data only) and whole document | PASS |

## 6. Brief §7.3 – Controlled reviewer-time test

| Item | Proof | Status |
|---|---|---|
| 10–20 alerts, two formats (bare list vs ranked explained), same alerts | **Reviewer timing test** page (classic: Reviewer time test page); `config/reviewer_time_test_v1.0.yaml`; screenshot `docs/screenshots/react/10_timing_test.png` | Tool ready |
| Status from §5.3 per alert; time per decision; order of formats recorded | `reviewer_time/sessions/`, `reviewer_time/decisions/` | Tool ready |
| Median per format, agreement, unresolved, limitations | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §4, §7 | Ready |
| Real results with human reviewers | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §6 | **To do** |
| Time savings claimed only if measured | No claim made | Ready |

## 7. SRS §6 definition of done and final QA

| Item | Proof | Status |
|---|---|---|
| All 10 SRS §6 criteria | [TRACEABILITY.md](TRACEABILITY.md) §12 | See QA report |
| `pytest` green | `.venv\Scripts\python -m pytest -q`; [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) (see its latest run) | **QA re-check in progress** (AI assistant; D-20/D-21 Verified; D-22, D-23, D-24 Minor open) |
| README setup tested from a clean copy; every criterion PASS | [qa/FINAL_QA_REPORT.md](../qa/FINAL_QA_REPORT.md) (MVP, PASS); [qa/UI_QA_REPORT.md](../qa/UI_QA_REPORT.md) (new app GATE PASSED §5, online §6; sign-in/French/M5 §7 to be re-checked) | **To confirm** after the QA re-check |
| All documents present: README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST (+ ROADMAP_V2, API, jury sheet `CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx`) | `README.md`, `docs/` | Ready |

## 8. Manual tasks left for the team (before Wed 16 Dec, 12:00)

1. **Real reviewer-time test** with at least 2 human reviewers, each signed in with their own email (orders AB and BA, label REAL), then fill [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §6.
2. **(v1 only) AI key file (team PC only).** V2 needs instead the line `AEGIS_MODEL_API_KEY=…` in the same file, and the V2 presentation follows [DEMO_SCRIPT_V2.md](DEMO_SCRIPT_V2.md). For the demo, create `secrets.local.env` in the project folder with Notepad (one line `ANTHROPIC_API_KEY=…`, README §1.3) and check that **Ask AI for a suggestion** works once. **Never submit this file**: do not `git add` it (it is in `.gitignore`), and if you send a zip of the PC folder, delete it from the zip first. Revoke the key in the Anthropic account if it was ever shared.
3. **Rehearse the demo** twice with [DEMO_SCRIPT.md](DEMO_SCRIPT.md) on the new app (`run_app.bat`), including sign-in, the AI suggestion (and its "AI not available" backup) and one rehearsal of the classic-app backup (`run_app_classic.bat`); time the 12-minute and 5-minute versions.
4. Optional but useful: a business reviewer looks at the 12 open-question groups in [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §5.
5. **Final check:** `python -m pytest -q` green, `python -m aegis verify` intact on the official runs (at least the three v1.1 runs), `run_app.bat` opens the new app on a PC without Node.js, `run_app_classic.bat` opens the fallback, `git status` clean (and `secrets.local.env` **not** listed by `git ls-files`), final commit.
6. **Online link (if shown to the jury):** refresh the online copy from the final commit (without `data/sealed/`, without `secrets.local.env`) and check the link opens.
7. **Submit** the repository (or a zip of it, including `runs/` official runs, `data/`, `docs/` and the built interface `web/dist/`; `web/node_modules/` is not needed; **leave out** `secrets.local.env`, the user files in `data/imported/` (only its `README.md` belongs to the submission) and every run folder other than the six official ones – a check on an imported file keeps a copy of that file in `runs/<run_id>/input/`. git already ignores all of these (`.gitignore`), so a submission from the repository is clean; a zip of the PC folder is not) through the official channel **before Wednesday 16 December 2026, 12:00 Paris**. Keep the submission receipt.
