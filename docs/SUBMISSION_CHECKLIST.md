# AEGIS MVP – Submission checklist (MBA Big Data & AI)

Brief §6 (deliverables), §7.2 (minimum acceptance), §7.3 (reviewer-time test) · owner: tech-writer · 14 December 2026

> **Deadline: Wednesday 16 December 2026, 12:00 (Paris time). Nothing is accepted late.**
> Target: everything checked by Tuesday 15 December evening; Wednesday morning for rehearsal and submission.

Status key: **Ready** = file exists and was checked · **To do** = action still needed by the team · **N/A** = deliverable of another programme.

Official runs: reference `RUN-20261214-152919-reference-539c` (REF), its replay `RUN-20261214-152928-reference-7c3d`, test `RUN-20261214-152922-test-592b` (TEST). All under `runs/` and committed to git (D-034).

## 1. Brief §6.1 – Technical deliverables (Big Data & AI)

| Deliverable | Proof (file) | Status |
|---|---|---|
| Source code | `aegis/`, `app/`, `scripts/` | Ready |
| Separate configuration files | `config/` (profile, control catalogue v1.1, evidence checklist, matching rule, app settings, reviewer-time, governance) | Ready |
| Software and library versions | `requirements.txt` (pinned); `evidence_v1/environment.json` in REF and TEST | Ready |
| Saved datasets | `data/raw/` (+ `SOURCE_RECORD.md`), `data/reference/reference_v1.csv` + meta, `data/test/test_v1.csv` + meta | Ready |
| Separate error register | `data/sealed/error_register_v1.json` + `REGISTER_HASH.txt` (hash check "matches" in TEST/`evaluation.json`) | Ready |
| Working detection component (≥ 3 methods, ≥ 1 rule) | `aegis/detection/` (M1 rules, M2, M3, M4) + `aegis/pipeline/quality.py` (M0 rules); [METHODS.md](METHODS.md) | Ready |
| Working explanation component | `aegis/pipeline/explain.py`; summaries in REF/`stage4_alerts.json` | Ready |
| Working reviewer component | `aegis/pipeline/review.py`; Review page | Ready |
| Working evidence component | `aegis/evidence/`; REF/ and TEST/`evidence_v1/` | Ready |
| Searchable list of saved runs | Runs page (`app/pages/4_Runs.py`); `python -m aegis list` | Ready |
| Automated tests: reference data, deliberate errors, missing evidence | `tests/` – e.g. `test_FR_DQ_reference_is_clean`, `test_FR_DET_reference_counts_stable`, `test_detection.py` (each error type on synthetic data), `test_FR_EVD_05_missing_blocker_marks_incomplete`; [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) | Ready |
| Executive MBA / Project Management technical deliverables | – | N/A |

## 2. Brief §6.2 – Reporting deliverables (Big Data & AI)

| Deliverable | Proof (file / screen) | Status |
|---|---|---|
| Dashboard with ranked alerts and filters for country, period, severity, method, review status | Alerts page (`app/pages/1_Alerts.py`); screenshot `docs/screenshots/01_alerts.png` | Ready |
| Check results, alert counts, evidence completion, observations explaining each alert | Alerts page KPI row and alert detail; `docs/screenshots/01b_alert_detail.png`; Evidence page | Ready |
| Detection results required by §3.2 (found / missed, % alerts matching, % errors detected, other alerts discussed separately) | TEST/`evaluation.md` and `evaluation.json`: 11/11 found, recall 100%, precision 28.0% (23/82 alerts; 12/54 groups); unmatched alerts discussed in [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §6 and [LIMITATIONS.md](LIMITATIONS.md) §6 | Ready |
| Evidence report for the reference run (Appendix B) | REF/`evidence_v1/report.html` + JSON files + `manifest.json` | Ready |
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
| How another team can use the submission | [README.md](../README.md) (setup, run, §8 new use case) | Ready |
| Technical terms defined at first use | [GLOSSARY.md](GLOSSARY.md); definitions in each document | Ready |
| Requirements linked to evidence | [TRACEABILITY.md](TRACEABILITY.md) | Ready |
| How failures, missing information and exceptions are handled | [LIMITATIONS.md](LIMITATIONS.md) §9 (failure table); control catalogue `on_failure` | Ready |
| What is implemented/tested vs a design proposal | [LIMITATIONS.md](LIMITATIONS.md) §4; [TRACEABILITY.md](TRACEABILITY.md) status column | Ready |
| Evidence-retention assumption | 5 years, profile `evidence.retention_years`; [LIMITATIONS.md](LIMITATIONS.md) A1 | Ready |
| Public-data restriction | [LIMITATIONS.md](LIMITATIONS.md) §3 | Ready |
| Datasets and fields | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | Ready |
| Deliberate test changes (types, counts, parameters) | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) §8; [01_ANALYSIS.md](01_ANALYSIS.md) §7.1; per change in TEST/`evaluation.md` | Ready |
| Detection methods and alert limits | [METHODS.md](METHODS.md) | Ready |
| Evidence fields | [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) | Ready |
| Setup and repeat-a-run instructions | [README.md](../README.md) §1–3; `evidence_v1/reproduce.md` in each run | Ready |

## 4. Brief §6.4 – Presentation

| Item | Proof | Status |
|---|---|---|
| Live demo (12 min + 8 min questions per brief §6.4): both datasets, a reviewer decision, generated evidence, reproduction of a saved run | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | Script ready; **rehearsal to do** |
| Backup plan if the live demo fails | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) §2–3 | Ready |

## 5. Brief §7.2 – Minimum acceptance thresholds (each one blocks acceptance)

| Threshold | Proof | Result |
|---|---|---|
| ≥ 95% of applicable evidence-checklist items complete (Appendix B calculation) | REF/`evidence_v1/completeness.json`, TEST/`evidence_v1/completeness.json` (numerator, denominator, exclusions, missing list) | **100%** on both (REF 566/566 items, TEST 728/728; 0 missing) – PASS |
| 100% of alerts with reason code and supporting observations | `completeness.json` alert items; `test_SRS6_4_every_alert_reason_code_observations_80_words` | 61/61 (REF), 82/82 (TEST) – PASS |
| Saved input data present (blocker) | REF/`input/reference_v1.csv` + `.sha256`; TEST/`input/test_v1.csv` + `.sha256`; `completeness.json` `blocker_checks` | PASS |
| Execution settings present (blocker) | REF/ and TEST/`config_snapshot/` | PASS |
| Software versions present (blocker) | REF/ and TEST/`evidence_v1/environment.json` | PASS |
| Evidence file index present (blocker) | REF/ and TEST/`evidence_v1/manifest.json` | PASS |
| Remaining gaps identified; packs with missing required evidence marked incomplete | `completeness.json` `missing[]` (empty) and `status`; mechanism tested by `test_FR_EVD_05_*` (INCOMPLETE + AN08) | PASS |
| Reproduce 1 selected run with saved input, configuration and software versions; alert IDs match; score differences within a documented tolerance | REF/`replay_RUN-20261214-152928-reference-7c3d.json`: 61/61 IDs identical, max difference 0; tolerance 1e-9 documented in the profile (`evidence.replay_score_tolerance`) and [README.md](../README.md) §3.1 | PASS |
| Compare saved alerts with the error register only after detection | TEST/`frozen.json` (frozen 15:29:31) before TEST/`evaluation.json` (15:29:35); evaluation refuses unfrozen runs (`test_FR_EVAL_01_*`) | PASS |
| Public-data restriction followed; limitations disclosed | [LIMITATIONS.md](LIMITATIONS.md) §3 and whole document | PASS |

## 6. Brief §7.3 – Controlled reviewer-time test

| Item | Proof | Status |
|---|---|---|
| 10–20 alerts, two formats (bare list vs ranked explained), same alerts | Reviewer time test page; `config/reviewer_time_test_v1.0.yaml` | Tool ready |
| Status from §5.3 per alert; time per decision; order of formats recorded | `reviewer_time/sessions/`, `reviewer_time/decisions/` | Tool ready |
| Median per format, agreement, unresolved, limitations | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §4, §7 | Ready |
| Real results with human reviewers | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §6 | **To do** |
| Time savings claimed only if measured | No claim made | Ready |

## 7. SRS §6 definition of done and final QA

| Item | Proof | Status |
|---|---|---|
| All 10 SRS §6 criteria | [TRACEABILITY.md](TRACEABILITY.md) §12 | See QA report |
| `pytest` green | [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) | Ready (Phase 2: all pass) |
| README setup tested from a clean copy; every criterion PASS | `qa/FINAL_QA_REPORT.md` | **To do** (qa-tester, Phase 3) |
| All documents present: README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST | `README.md`, `docs/` | Ready (FINAL_QA_REPORT pending) |

## 8. Manual tasks left for the team (before Wed 16 Dec, 12:00)

1. **Real reviewer-time test** with at least 2 human reviewers (orders AB and BA, label REAL), then fill [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) §6.
2. **Rehearse the demo** twice with [DEMO_SCRIPT.md](DEMO_SCRIPT.md), including one rehearsal of the backup plan; agree the 12-minute cut.
3. Optional but useful: a business reviewer looks at the 11 open-question groups in [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §5.
4. **Final check:** `python -m pytest -q` green, `python -m aegis verify` intact on the three official runs, `git status` clean, final commit.
5. **Submit** the repository (or a zip of it, including `runs/` official runs, `data/` and `docs/`) through the official channel **before Wednesday 16 December 2026, 12:00 Paris**. Keep the submission receipt.
