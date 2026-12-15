# AEGIS – Final UI QA report (React interface, branch v1)

Owner: qa-tester · Reference: `docs/05_UI_REDESIGN.md` §6 (screens) and §8 (done when), `docs/02_SRS.md` FR-UI-01…12, `docs/API.md` v2.0, `docs/DECISIONS.md` D-040…D-061.

| Item | Value |
|---|---|
| Commit tested | `a7d31f2` (branch `v1`); application code identical to `04b82bc` ("import follow-ups … D-18, rows note for short files"); `a7d31f2` changes docs and screenshots only |
| Date | 15 December 2026 |
| Code served | `git archive HEAD` copy, `data/sealed` excluded by pathspec (never extracted, never read); no `node_modules` in the copy |
| Data | scratch copies of the 3 official runs only (`RUN-20261214-152919-reference-539c`, `RUN-20261214-152922-test-592b`, `RUN-20261214-152928-reference-7c3d`) through `AEGIS_RUNS_DIR`; scratch settings / reviewer-time / governance / imports folders (`AEGIS_APP_SETTINGS`, `AEGIS_IMPORTS_DIR`); server on a free port (never 8501/8502), stopped by its PID |
| Browser | installed Microsoft Edge (Playwright, headless), 1280 / 768 / 390 / 360 px |
| Real folders | after every script: official runs in `runs/` byte for byte unchanged (team members' new runs left alone), `config/`, `governance/`, `reviewer_time/`, `data/` (sealed skipped by name) unchanged |
| Verdict | **GATE PASSED** (section 5) |

Legend: **PASS** · **FAIL** (with defect ID). Evidence = test file / test name / screenshot. Run `tests/browser/final_walk.py --shots <folder>` to make the walk screenshots again (`final_1_started.png` … `final_9_narrow360_*.png`); the designer's screenshots are in `docs/screenshots/react/`.

## 1. §8 "Done when"

| # | Criterion (05_UI_REDESIGN §8) | Result | Evidence |
|---|---|---|---|
| 8.1 | All screens of §6 work with the real official runs and with new runs | PASS | `tests/browser/b1_smoke.py`, `b3_smoke.py`, `b4_smoke.py`, `b5_smoke.py`, `b6_smoke.py` (all PASS: official runs and new runs started in the browser); `tests/browser/final_walk.py` PASS (new reference run, new run on an imported file); section 3 |
| 8.2 | Every FR-UI-01…12 requirement works in React | PASS | section 2 |
| 8.3a | Original tests + API tests + frontend tests pass | PASS | `python -m pytest -q`: **558 passed, 0 failed** (2 min 40 s) |
| 8.3b | Browser walk: start a check → open an alert → a refused incomplete decision, then a saved one → close review → proof v2 → verify → run again → practice results | PASS | `tests/browser/final_walk.py` steps 1–6: new run with 61 alerts, 100 % complete; refused decision (status error, then the reason / name / action errors next to the fields, nothing written); "Saved as version 1"; close review with "60 alerts are still not decided" (D-058) → `evidence_v2`; proof folder shows version 2, 100 %; "Every file matches its fingerprint"; "Run it again" → "61 of 61" identical; practice "11 of 11" and "23 of 82" |
| 8.4a | `run_app.bat` opens the new app with one double-click on a PC without Node | PASS | `run_app.bat` only calls `.venv\Scripts\python.exe` (`-m api.open_browser`, `-m uvicorn api.main:app`), no node/npm. `web/dist` is committed. `setup.bat` uses npm only if it exists, otherwise it prints "Node.js is not installed - that is fine". `run_app.bat` itself starts on port 8501, which QA must not use, so its uvicorn command was started from a `git archive` copy without `node_modules` on a free port: `/api/health` 200 `{"ok":true,...}`, `/` and the deep link `/decide` 200 with the React root; stopped by PID |
| 8.4b | `run_app_classic.bat` still opens Streamlit | PASS | The .bat command `python -m streamlit run app\Home.py` was started from the same archive copy, headless, on a free port: `/_stcore/health` 200 `ok`, `/` 200; stopped by PID. Classic pages: `tests/test_ui.py` (AppTest, part of the suite) |
| 8.5 | No business behaviour changed | PASS | `git diff master -- aegis/` → 0 lines |

## 2. FR-UI requirements (SRS §4) in the React interface

| ID | Requirement (short) | Screen | Result | Evidence |
|---|---|---|---|---|
| FR-UI-01 | Choose dataset (+ your own file, D-060) and settings version, start, live 6-step progress, result summary | `/` | PASS | b1 (start from the browser); final walk steps 1 and 7; `tests/test_api_b2.py`, `tests/test_api_imports.py` |
| FR-UI-02 | Alerts dashboard: KPIs, ranked table, combined filters | `/alerts` | PASS | b3_smoke (filters, counts = API, CSV of the filtered list = API count) |
| FR-UI-03 | Alert detail: summary, reason, score vs limit, factors, supporting values, chart with band, peers (AN06), both series (AN07) | `/alerts/:id` | PASS | b3_smoke; `tests/test_api_b3.py` |
| FR-UI-04 | Review form: status → required fields, clear messages, history | `/decide/:id` | PASS | b4_smoke (every status, API messages next to the fields, history v1/v2, append-only); final walk step 3 |
| FR-UI-05 | Runs list: search / filter by ID, date, dataset, status, evidence status, completion %; open | `/checks` | PASS | b6_smoke; final walk step 8 ("Proof folder" and "At least … % complete" filters give the API counts, D-13); `tests/test_api_b6.py::test_FR_UI_05_D13_evidence_status_and_min_completion_filters` |
| FR-UI-06 | Evidence: completion, blockers, missing, manifest, verify, replay, downloads | `/proof` | PASS | b5_smoke; final walk step 5; file search (D-16) |
| FR-UI-07 | Evaluation: sealed until frozen; found/missed, precision, recall, unmatched | `/practice` | PASS | b6_smoke (lock flow; QA never clicks compare; the success path is stubbed in `tests/test_api_b6.py`); final walk step 6; not offered for an imported check (step 7) |
| FR-UI-08 | Reviewer-time test: A/B, 10–20 alerts, timer, results, real vs rehearsal | `/timing-test` | PASS | b6_smoke (full 10-alert session); final walk step 8 (own choice of 10 alerts → session with `selection.method = manual` and exactly those alerts, D-15) |
| FR-UI-09 | Monitoring: alerts per run / method, thresholds, found/missed per run | `/trends` | PASS | b6_smoke; `tests/test_api_b6.py::test_FR_UI_09_monitoring_numbers_equal_run_summaries` |
| FR-UI-10 | Governance: versions, change requests (who, why, old → new, approval), non-regression, active version | `/settings` | PASS | b6_smoke (read-only for other roles, refusals shown word for word, change + roll back on an archive copy); final walk step 8 (29 settings offered incl. the 16 of D-14, "Approved by (control owner)" field) |
| FR-UI-11 | Role selector; decisions only for the Reviewer; settings changes only for the Control owner | top bar | PASS | b4_smoke (Auditor read-only), b6_smoke; `tests/test_api_b6.py` (403 for 7 roles) |
| FR-UI-12 | Plain English, "alert = possible issue" line on alert pages (D-057), colours High red / Medium orange / Low grey | all | PASS | final walk steps 2–3 ("Each alert is a possible issue, not a proven mistake – you decide." on /alerts and /decide); b3/b4 smokes; `tests/test_web_static.py` |

## 3. Screens (§6) and later decisions

| Screen / decision | Checks | Result | Evidence |
|---|---|---|---|
| `/` Start a check | 3 move cards, two data cards + "Your own file", name, 6-step progress, "Your check is ready" | PASS | b1, final walk step 1 |
| Import panel (D-060/D-061) | template and example downloads; upload; refused `.txt` with the API message; summary (rows, countries, quarters, saved name, fingerprint); check on the file; rows note "Your file has 5 rows; AEGIS expected 1,188 (6 countries × 3 series × 66 quarters)." + the LD-04 text; practice lock not offered; original file name on the run | PASS | final walk step 7 (`final_7a_import_refused.png`, `final_7b_import_summary.png`, `final_7c_import_result.png`); `tests/test_api_imports.py` (28 tests: same 61 alert IDs for a renamed copy, edited values → new alert, 13 pre-check refusals, LD-04/DQ-01 texts, byte-identical copy + sha256 in the meta, never overwritten, nothing in the real data/, git-ignored, freeze/evaluate 409, download of the reference file only, D-18 step texts, 5-row file, `import_file_name` / `import_saved_name` only on imported runs) |
| `/alerts` Things to check | progress, counts, filters, table, panel, chart, CSV of the filtered list, possible-issue line | PASS | b3_smoke, final walk step 2 |
| `/decide/:id` You decide | choice cards, required fields, API errors next to fields, history, next, close review any time with the undecided count (D-058) | PASS | b4_smoke, final walk steps 3–4 |
| `/proof` Proof folder | ring, what's inside, verify, run again, report, zips, versions, auditors, file search | PASS | b5_smoke, final walk step 5 |
| `/practice` Practice results | locked / unlocked states, 11 of 11 and 23 of 82, whole-percent precision, table by kind, unmatched note, report as a plain download (D-17) | PASS | b6_smoke, final walk step 6 |
| `/checks` All past checks | search, filters (+ evidence status, minimum completion, D-13), open | PASS | b6_smoke, final walk step 8 |
| `/timing-test` | set-up (automatic or own choice, D-15), A then B with timer, results, rehearsal label, Markdown downloads | PASS | b6_smoke, final walk step 8 |
| `/trends` | charts, numbers table, thresholds, practice results per run | PASS | b6_smoke |
| `/settings` | read-only for others, Control owner change + safety test + roll back, change log, controls + search (D-16) | PASS | b6_smoke, final walk step 8 |
| Narrow screens | no page-level sideways scroll at 1280/390/360 px on every route; no table cut or scrolling inside the page at 390/360 px (D-08, D-12) | PASS | final walk step 9 (12 routes × 3 widths, strict check), b1 (768 px) |
| Accessibility basics | targets ≥ 44 px, skip link first on Tab, labels, no console error, no failed request except the expected refusals | PASS | b1_smoke; final walk (exactly the 3 expected 422 refusals: 2 incomplete decisions + 1 `.txt` upload) |
| Sealed register (D-008, D-059 guard) | no reference to data/sealed or the register file names in aegis/pipeline, aegis/detection, api/, web/ | PASS | `tests/test_sealing.py`, `tests/test_sealing_web.py` |
| Parity with the classic app (D-053, API.md §9) | every classic action has a React path | PASS | D-13 … D-17 Verified (section 4) |

## 4. Defects (snapshot at the final run)

| ID | Severity | Owner | Status at final run |
|---|---|---|---|
| D-12 | Minor | ui-ux-designer | Verified (final walk step 9) |
| D-13 | Minor | ui-ux-designer + pipeline-engineer | Verified (API: `tests/test_api_b6.py`; UI: final walk step 8) |
| D-14 | Minor | ui-ux-designer | Verified (final walk step 8: 29 settings incl. the 16 missing ones, "Approved by") |
| D-15 | Minor | ui-ux-designer | Verified (final walk step 8: own choice → manual session with the ticked alerts) |
| D-16 | Minor | ui-ux-designer | Verified (final walk step 8: file search, control search) |
| D-17 | Minor | ui-ux-designer | Verified (final walk step 6: download link, no new tab) |
| D-18 | Major | pipeline-engineer | Verified (`tests/test_api_imports.py::test_D060_D18_warning_messages_shown_in_run_steps`, `test_D060_LoadNote_short_file_5_rows`) |

D-01 … D-18: all Verified, none Open. Full list: `qa/DEFECTS.md`.

## 5. Verdict

**GATE PASSED** for commit `a7d31f2` (code of `04b82bc`): every row above is PASS and no Blocker, Major or Minor defect is Open.

Not covered by this report: the online "public mode" work in progress (D-063/D-064). It was not committed or handed to QA when this report was written: the untracked file `config/deploy_settings_v1.0.yaml` and uncommitted changes to `api/main.py`, `api/__main__.py`, `web/src` and `web/dist`. Those working-tree changes were present during the pytest run above, and all 558 tests still passed. The browser walks served the committed code only.
