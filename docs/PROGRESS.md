# AEGIS MVP – Progress (Lead)

Deadline: Wed 16 Dec 2026, 12:00 Paris. Target: done and verified Tue 15 Dec evening.

## Phase status

| Phase | Status | Gate | Last update |
|---|---|---|---|
| 0 Foundations | Done | GATE PASSED (35 passed, 1 skipped) | 2026-12-14 |
| 1 Build the parts | Done | GATE PASSED (201 passed) | 2026-12-14 |
| 2 Integrate | Done | GATE PASSED (228 passed; §6 items 1,4,5,6,7 PASS; 2 mechanics PASS) | 2026-12-14 |
| 3 Results, docs, demo | Done | FINAL ACCEPTANCE GATE PASSED – all 10 SRS §6 items PASS from a clean copy (qa/FINAL_QA_REPORT.md); 229 tests; D-01..D-05 Verified | 2026-12-14 |

## Tasks

| Phase | Task | Owner | SRS IDs | Status | Open defects | Updated |
|---|---|---|---|---|---|---|
| 0 | git init, folder layout, PROGRESS/DECISIONS, agents installed, .venv | Lead | – | Done | 0 | 2026-12-14 |
| 0 | requirements, models, config, context, io_utils, CLI skeleton, setup.bat, run_app.bat | pipeline-engineer | NFR-01..05, FR-GOV-02 | Done | 0 | 2026-12-14 |
| 0 | pytest setup, test_config, test_sealing | qa-tester | FR-DATA-06, NFR-08 | Done (D-01 catalogue defect found, fixed via v1.1, Verified) | 0 | 2026-12-14 |
| 1 | reference + test datasets, sealed register, data dictionary | data-engineer | FR-DATA-02..05, 07 | Delivered (15 self-checks pass; ref sha b70be208…, test sha b9c87598…, register sha c38b2cb3…) – QA PASSED (tests/test_data.py, 10 tests) | 0 | 2026-12-14 |
| 1 | stage 1 Load, stage 2 Quality, runs reader, runner; + stage 4 Explain, stage 5 Review (stretch) | pipeline-engineer | FR-LOAD-*, FR-DQ-*, FR-EXP-*, FR-REV-*, FR-EVD-12 | Delivered (ref run 2.4 s) – QA PASSED (119 tests); D-02 fixed & Verified | 0 | 2026-12-14 |
| 1 | M1 rules, M2, M3, M4, ranking, METHODS.md | detection-scientist | FR-DET-01..05, 07..10 | Delivered (ref: 61 alerts / 44 groups; M2 7/15/13; no DT-02/DT-03) – QA PASSED (24 tests) | 0 | 2026-12-14 |
| 1 | checklist, matching rule, manifest, completeness, environment, report, verify | evidence-engineer | FR-EVD-01..11, FR-EVAL-01..03 | Delivered (ref 100% COMPLETE, test 100%, FAILED_LOAD → INCOMPLETE+AN08, replay identical) – QA PASSED (154 tests); + EV controls, reviewer-time backend, governance change delivered (QA in Phase 2) | 0 | 2026-12-14 |
| 1 | theme + 9 pages (fixture + real runs wired) | ui-ux-designer | FR-UI-01..12 | Delivered + wired to real backends – QA PASSED (23 AppTest tests) | 0 | 2026-12-14 |
| 2 | D-03 runs-folder override (AEGIS_APP_SETTINGS / AEGIS_RUNS_DIR) | pipeline-engineer | NFR-05 | Done, Verified | 0 | 2026-12-14 |
| 2 | End-to-end tests SRS §6 items 1-7 (CLI + UI review → v2, governance, reviewer-time) | qa-tester | §6 1-7 | Done: GATE PASSED (tests/test_e2e.py 29 tests); D-04 fixed & Verified (229 passed) | 0 | 2026-12-14 |
| 3 | Official runs, replay, freeze, evaluate (11/11), reviewer-time tool rehearsal | Lead | §6 items 2, 6, 8 | Done | 0 | 2026-12-14 |
| 3 | METHODS.md official results section | detection-scientist | FR-EVAL-03 | Done | 0 | 2026-12-14 |
| 3 | README + 8 deliverable docs | tech-writer | §6 item 10, FR-EVAL-04/05 | Done | 0 | 2026-12-14 |
| 3 | UI polish + 14 screenshots (role-selector bug fixed) | ui-ux-designer | FR-UI-12 | Done | 0 | 2026-12-14 |
| 3 | Final acceptance from clean copy, FINAL_QA_REPORT | qa-tester | §6 all | Done: GATE PASSED (D-05 local-only access fixed & Verified) | 0 | 2026-12-14 |

## Official runs

| Run | run_id | Status | Notes |
|---|---|---|---|
| Reference | RUN-20261214-152919-reference-539c | COMPLETED, evidence v1 100% COMPLETE | 1,188 rows, 11/11 checks PASS, 61 alerts (High 11, Medium 50) in groups; replayed as RUN-20261214-152928-reference-7c3d: 61/61 IDs identical, max score diff 0; verify: 22/22 files intact |
| Test | RUN-20261214-152922-test-592b | COMPLETED, evidence v1 100% COMPLETE; frozen (alert ids sha 8b570c59…) then evaluated | 82 alerts (High 22, Medium 60). **Found 11/11 (recall 100%)**, precision 23/82 = 28.0% (groups 12/54 = 22.2%). All 59 unmatched alerts have the same alert_id as an alert on the untouched reference (genuine movements); all 22 alerts new in the test set match a deliberate error. Register hash matches. |

## Remaining manual tasks (team)
1. Real reviewer-time test with humans (page 6, label "real"), then fill docs/REVIEWER_TIME_TEST.md §6.
2. Rehearse the demo (docs/DEMO_SCRIPT.md); confirm slot length (brief §6.4 says 12 min + 8 min questions).
3. Submit before Wed 16 Dec 2026, 12:00 Paris (docs/SUBMISSION_CHECKLIST.md).

---
# UI redesign mission (React) – branch v1

Plan: docs/05_UI_REDESIGN.md. Chosen design: docs/design/D_*.dc.html. Business logic in aegis/ frozen.

| Batch | Content | Owners | Status | Gate | Updated |
|---|---|---|---|---|---|
| B1 | API skeleton + React shell (top bar 2 logos, side menu, routing, empty pages) | pipeline-engineer, ui-ux-designer | Done | GATE PASSED (308 tests) | 2026-12-14 |
| B2 | Start a check (real runs, live progress) | pipeline-engineer, ui-ux-designer | Done (open Minor D-06 narrow top bar, D-07 host-error JSON) | GATE PASSED (308 tests) | 2026-12-14 |
| B3 | Things to check (table, filters, detail, chart) | pipeline-engineer, ui-ux-designer | Done (D-06, D-07 verified; D-08 Minor open) | GATE PASSED (393) | 2026-12-14 |
| B4 | You decide (forms, API errors, history, close review → v2) | pipeline-engineer, ui-ux-designer | Done | GATE PASSED (470) | 2026-12-14 |
| B5 | Proof folder (verify, replay, report, downloads) | pipeline-engineer, ui-ux-designer | Done (+ user nav fix D-054; Minor D-09/D-10 open) | GATE PASSED (471) | 2026-12-14 |
| B6 | Practice, past checks, timing test, trends, settings | pipeline-engineer, ui-ux-designer | Delivered (5 screens, D-08/09/10 fixed) – QA in progress | – | 2026-12-15 |
| B7 | Polish + QA + screenshots + docs | ui-ux-designer, tech-writer, qa-tester | Done (+ user features: import D-060..62, online mode D-063/64) | FINAL UI QA GATE PASSED (558 tests, final walk) | 2026-12-15 |

**Paused 2026-12-14 at the user's request.** To resume: finish B6 screens (web/src/pages/{Practice,Checks,TimingTest,Trends,Settings}.tsx, D-08/D-09/D-10), QA B6, then B7 (polish, B7 list of D-052, screenshots, README/DEMO_SCRIPT/TRACEABILITY, qa/UI_QA_REPORT.md, final Lead run of evaluate on a new practice check).

**Lead end-to-end check (2026-12-15 09:58, scratch runs folder, not official):** new practice check RUN-20261215-095803-test-9d83 started through the new API → 82 alerts, alert-list fingerprint 8b570c59… (identical to the official test run) → locked (freeze) → compared (evaluate, run by the Lead as allowed by CLAUDE.md §5.3): 11 of 11 found, precision 0.2805 (23/82), group precision 0.2222 – identical to the official evaluation. Practice results page renders it with no page error. Official runs untouched.

**2026-12-15:** Final UI QA GATE PASSED (qa/UI_QA_REPORT.md, 558 tests, final browser walk, D-01..D-18 Verified). Online demo live via Cloudflare quick tunnel (public mode, answer key not deployed); public-mode security QA in progress.

**2026-12-15:** Public-mode security QA GATE PASSED (D-19 Minor fixed, API docs hidden online; 576 tests). Jury sheet docs/CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx (31 controls compared).

## M5 Isolation Forest (user request 2026-12-15)

| Step | Owner | SRS | Status |
|---|---|---|---|
| M5 in pure numpy (no scikit-learn, D-014), profile v1.1 with M5 on, tests, METHODS.md | detection-scientist | FR-DET-06, FR-DET-09 | Done (16 tests; reference 4 M5 alerts, 65 total) |
| Screens: M5 label, reason UNUSUAL_COMBINATION, Low badge, alert detail table | ui-ux-designer (French instance) | FR-UI-* | In progress |
| Activate v1.1, new reference + practice runs, freeze, evaluate | Lead | §6.2, §6.6 | Waiting |
| QA gate | qa-tester | all | Waiting |
| Docs (README, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES) | tech-writer | §6.10 | Waiting |

## Email sign-in (user request 2026-12-15, in parallel with M5)

| Step | Owner | Status |
|---|---|---|
| /api/identity, cookie, server fills every identity field, masking online, tests | pipeline-engineer | Done (38 tests, D-069) |
| /sign-in page, gate, top bar email + sign out, 9 "who are you" fields removed | ui-ux-designer | Done (dist rebuilt) |
| QA gate (sign-in + French + M5) | qa-tester | In progress |

## French language (user request 2026-12-15, in parallel)

| Step | Owner | Status |
|---|---|---|
| Step 1: i18n provider, French dictionary, API message map, EN/FR switch (new files only) | ui-ux-designer (2nd instance) | Done |
| Step 2: wire into every screen after sign-in merge, rebuild, screenshots | ui-ux-designer | Done (d15cb3d, ~760 French texts) |

**Lead scratch evaluation, profile v1.1 (not official):** RUN-20261215-122238-test-706d → frozen → evaluated: 11 of 11 found, precision 25/85 (29.4%, was 28.0%), groups 13/55; M5 contributed to 1 sustained shift. Official v1.0 runs untouched.

## AI suggestion for reviewers (user request 2026-12-15, D-070)

| Step | Owner | Status |
|---|---|---|
| API: provider setting, Claude Opus 5.5 call with structured output, AI log jsonl, RV-03 numbers, mocked tests | pipeline-engineer | In progress |
| Screens EN+FR: "Ask AI for a suggestion", "AI suggestion – you decide" card, RV-03 panel | ui-ux-designer (French instance) | In progress |
| One real API call check (after the user sets the key) | Lead | Waiting for key |
| QA gate | qa-tester | Waiting |

## Closing v1 (2026-12-15 afternoon, user: "finish v1 first, then V2")

| Step | Owner | Status |
|---|---|---|
| AI log append-only in evidence (checklist v1.1, D-071) | evidence-engineer | Done (98ae6bf) |
| Profile v1.1 activated through governance (replaces user TEST v1.2) | Lead | Done |
| New official runs v1.1: reference RUN-20261215-145947-reference-0bb2 (65 alerts, COMPLETE, verify 22/22); replay RUN-20261215-150002-reference-6b69 (65/65 identical, diff 0); practice RUN-20261215-145950-test-4bf3 (85 alerts, frozen, 11/11, precision 25/85 = 29.4 %) | Lead | Done (6f4ebec) |
| QA re-check (D-20/21/22, AI assistant, test isolation from governance) | qa-tester | GATE PASSED (732 passed, 9 smokes; D-23, D-24 Minor open) |
| Docs (README, notes, limitations, traceability, demo, checklist, roadmap v2) | tech-writer | Done (DATA_DICTIONARY in progress) |
| Push GitHub, refresh online copy + link | Lead | Waiting |

| 2026-12-15 18:25 | V2 online | Render free (Frankfurt) + Neon free (Frankfurt), D-083 | https://aegis-v2-vys8.onrender.com live; Neon storage verified (159 files saved); model service reachable (85 ms) | Lead | done |
| 2026-12-15 19:25 | V2 live test on Render | all features | 82 checks + 16 after restart (Neon restore) PASS; 3 script mistakes corrected; no defect | QA + Lead | done |
| 2026-12-15 21:50 | V2: language-model opinion (Ministral) | D-084 | QA GATE PASSED (864 passed, llm_smoke, v2_smoke); live on Render: DT-01 same as AEGIS, answer in 104 s; off on practice data | v2-model-client, v2-ui, QA, Lead | done |
| 2026-12-15 23:20 | V2: Ministral also on practice data | D-085 | settings v1.3 (v1.2 kept); 866 passed, llm_smoke PASS; live on Render on practice check 23:15 (RUN-20261215-231518-test-0bb3): DT-03 same as AEGIS, answer in 50 s | Lead | done |
| 2026-12-16 01:20 | V2: French explanations + names, Ministral in the screen language, "Detection validation" wording, raw BIS import | D-086, D-087, D-088, D-089 | built by fr-server, fr-ui, bis-import, tw-docs; targeted tests green (920 passed before last edits); full QA gate running | pipeline-engineer, ui-ux-designer, data-engineer, tech-writer | in QA |
| 2026-12-16 01:20 | Presentation deck (6 slides, team design + logos, our content) | — | artifact checked in Chrome, all 6 slides OK | slides, Lead | done |
| 2026-12-16 01:20 | Submission folder livrables/ (deck PDF+PPTX, script, video, documentation PDFs) | D-090 | in progress | slides, ui-ux-designer, tech-writer | in progress |
| 2026-12-16 05:20 | D-086..D-089 live + submission folder | D-086..D-090 | QA GATE PASSED (940 passed, all smokes, 1 Minor fixed); deployed on Render 786d7fa, checked live (FR explanations, validation 11/11 · 29 %); livrables/ complete: deck PDF+PPTX, script PDF+DOCX, demo video 5:44 MP4 with chapters, 20 documentation PDFs + index | Lead, QA, slides, ui-ux-designer, tech-writer | done |
