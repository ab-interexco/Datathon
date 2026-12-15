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
| Verdict | **GATE PASSED** (section 5); online public mode **GATE PASSED** (section 6, D-19 since Verified); sign-in / French / M5 **GATE FAILED**: 2 Major open, D-20 and D-21 (section 7) |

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

The online public mode (D-063/D-064) is covered in section 6. A re-run on `36ca52b`, which adds the online UI and API, gives the same results: the final walk passes in local mode and the suite gives 576 passed, 1 xfailed (D-19).

## 6. Online public mode (D-063 / D-064, docs/API.md §11)

Tested on commit `36ca52b` (public mode commits `89863bd` API + Docker/Render files and `f858e71` UI), 15 December 2026, on a QA scratch copy: `git archive HEAD -- . ':(exclude)data/sealed'`, `AEGIS_PUBLIC_MODE=1`, a random QA test passcode and session secret, free port. The live instance (`C:\Users\PC\aegis_online`, port 8000) and ports 8501/8502 were never touched. Before anything runs, the tests check that the app under test is the scratch copy (`api.main.__file__` and `aegis.config.PROJECT_ROOT` are inside it). Sentinel files were planted outside the run folders of the copy (project root, `config/`, `data/raw/`, `api/`) to detect any file leak.

| # | Check | Result | Evidence |
|---|---|---|---|
| P1 | Every write endpoint gives 401 without the cookie. All routes are listed from `app.routes`: 14 POST routes + POST/PUT/PATCH/DELETE of `/api/{rest}` = 18. Only `/api/unlock`, `/api/lock` and `/api/runs/{id}/verify` are open, and settings changes give 403. Encoded, dotted, trailing-slash and upper-case path forms never reach a write | PASS | `tests/test_public_mode.py::test_D064_every_write_route_enumerated_and_401_without_cookie`; `online_smoke.py` (raw HTTP POSTs) |
| P2 | Writes are allowed after unlocking: each route gives its own answer (422 / 403 role / 404 / 409), never the lock message; a complete decision is saved (201); in the browser, a locked Save opens the dialog, and after unlocking the decision is saved and a practice check is started and locked | PASS | `test_D064_writes_allowed_after_unlock_settings_still_403_evaluate_409`; `tests/browser/online_smoke.py` |
| P3 | Tampered, expired or wrong cookies give 401: changed signature, later expiry with the same signature, expired, signed with another secret, empty, malformed, huge or negative expiry. The good cookie passes; after "lock" it is deleted and writes give 401 again | PASS | `test_D064_tampered_expired_foreign_cookies_401`, `test_D064_cookie_unit`, `test_D064_cookie_flags` |
| P4 | Cookie flags: `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=28800`. Edge stores it as httpOnly + secure + Strict, and `document.cookie` cannot read it | PASS | `test_D064_cookie_flags`; `online_smoke.py` |
| P5 | Brute-force brake: one client gives 401 ×4, then 429 on the 5th wrong passcode (`Retry-After` ≥ 59 s, documented message); the right passcode while blocked also gets 429; another client is not affected; `X-Forwarded-For` is counted when `CF-Connecting-IP` is missing; 20 wrong passcodes from 20 forged addresses block everyone (429 for a new client with the right passcode), including on the real uvicorn server | PASS | `test_D064_brute_force_brake_per_client_and_global`; `online_smoke.py` |
| P6 | Constant-time compare: `passcode_ok` compares two fixed-length SHA-256 digests with `hmac.compare_digest` (spy: 3 calls, 32-byte inputs), has no `==` on the passcode, and the same holds in `api/main.py`; the cookie signature is also checked with `compare_digest` | PASS | `test_D064_constant_time_passcode_compare` |
| P7 | Settings change and activate give 403 "Settings can only be changed on the team PC." even when unlocked (empty and full bodies, trailing slash); the UI shows the note on /settings for the Control owner | PASS | `test_D064_writes_allowed_after_unlock_settings_still_403_evaluate_409`; `online_smoke.py` |
| P8 | Evaluate without the answer card gives 409 "The answer card is not on this server. Compare on the team PC." (official practice check, and a new practice check locked online); /practice shows the note and the official result "11 of 11" | PASS | same test; `online_smoke.py` |
| P9 | Start-up is refused when `data/sealed` exists. In the scratch copy an EMPTY folder was created: importing `api.main` fails with "Public mode refused to start: these folders must not be on the server: data/sealed …". The same copy in local mode still starts. If the folder appears while the server runs, every answer is 503; once it is removed, answers are 200 again | PASS | `test_D064_startup_refused_when_answer_key_folder_present`, `test_D064_runtime_answer_key_folder_503` |
| P10 | Host allow-list: `*.trycloudflare.com`, `*.onrender.com`, `localhost`, `127.0.0.1` give 200; `evil.com`, `trycloudflare.com.evil.com`, `x.trycloudflare.com.evil.io`, `onrender.com.evil.com`, `LOCALHOST.evil.com` and an empty Host give 400 with the documented message | **FAIL (Minor, D-19)** | `test_D064_host_allow_list` passes, but `Host: evil.com#.trycloudflare.com` gives 200 (`test_D064_D19_host_with_invalid_characters_refused`, strict xfail). Low risk: a browser cannot send such a Host, and the suffix belongs to Cloudflare |
| P11 | Security headers and CSP on every answer: API, pages, assets, run files, CSV, ZIP, 404, 401 refusal and the 400 Host refusal all carry `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options: DENY` and the CSP (no `unsafe-eval`, `frame-ancestors 'none'`) | PASS | `test_D064_security_headers_on_every_answer`; `online_smoke.py` (real uvicorn answers) |
| P12 | The built app works under the CSP: 13 pages + /practice in Edge give no `securitypolicyviolation` event and no console error or warning; the banner is shown; "Unlock editing" is in the top bar; a wrong passcode shows "This passcode is not right." in the dialog; the right one shows "Editing unlocked" | PASS | `online_smoke.py` |
| P13 | No endpoint serves a file outside the run folders or the reference CSV: 28 traversal URLs through TestClient (encoded `..`, `%5c`, absolute paths, bad run IDs, dataset keys, evidence versions, session IDs, SPA paths) and 16 raw HTTP URLs with literal `../` all give 404/400/405; no answer contains the sentinel; `/api/datasets/{test,raw,sealed}/file.csv` give 404 | PASS | `test_D064_no_file_outside_run_folders_or_reference_csv`; `online_smoke.py` |
| P14 | No answer contains the passcode or the session secret: more than 150 answers (bodies and headers) were scanned, plus the server log | PASS | `test_D064_no_response_contains_passcode_or_secret`; `online_smoke.py` |
| P15 | GET endpoints never write: every GET route was called with both official runs, together with pages, ZIP and CSV downloads and every run file, and the scratch copy is byte-identical afterwards (public and local mode) | PASS | `test_D064_get_endpoints_never_write`, `test_D064_local_mode_unaffected` |
| P16 | Local mode is unaffected: `public_mode: false`, no CSP or frame headers, no passcode needed (an empty decision gets the normal 422), only localhost hosts are accepted, unlock answers "always open"; the full suite and the final walk pass in local mode | PASS | `test_D064_local_mode_unaffected`; full suite 576 passed; `final_walk.py` PASS on `36ca52b` |
| P17 | Image contents (static check): the `Dockerfile` copies a whitelist only (no `COPY .`, nothing under `data/` except reference, test and the imported README; no `data/sealed` or `data/raw`) and contains no passcode or secret; `.dockerignore` lists `data/sealed/`, `data/raw/` and `.git/` with no `!` exception for sealed; `render.yaml` marks `AEGIS_EDITOR_PASSCODE` `sync: false` (typed in the dashboard); the deploy settings hold only the names of the environment variables | PASS | `test_D064_dockerfile_and_dockerignore_exclude_answer_key`, `test_D064_deploy_settings_hold_no_secret_values` |

Risks noted, not defects (behaviour as documented in D-064):
- The global brake (20 wrong passcodes from all clients → everybody waits 60 s) lets anyone keep the editors locked out by sending wrong passcodes. This is acceptable for a demo but worth knowing.
- Behind Render (no Cloudflare), `CF-Connecting-IP` comes from the client, so the per-client brake can be bypassed with forged addresses; the global brake still caps guesses at 20 per minute. The team passcode should therefore be long (for example 16+ random characters).
- `/api/docs` and `/api/openapi.json` are readable online (read-only API description, no data).

**Online public mode verdict: GATE PASSED.** There is no Blocker or Major defect; one Minor is open (D-19, pipeline-engineer).

## 7. Sign-in, French, M5 (D-065 … D-069)

Tested on commit `2936d7b` (sign-in API and M5 `6892d04`, sign-in screens and French `d15cb3d`, M5 screens `2936d7b`), 15 December 2026. Servers ran from `git archive` copies without data/sealed, on free ports (never 8000/8501/8502/8610/8611), stopped by PID. Runs went to scratch folders only. `runs/`, `C:\Users\PC\aegis_online` and data/sealed were never touched, and evaluate was never run.

| # | Check | Result | Evidence |
|---|---|---|---|
| S1 | Sign-in gate: any page before sign-in goes to `/sign-in?next=<page>`; the app menu is not shown; an invalid address shows the message next to the field; after sign-in the person returns to the page asked for, query string included; the email is shown in the top bar | PASS | `tests/browser/signin_fr_smoke.py` step 1; `online_smoke.py` (public mode: `/alerts` → sign-in → `/alerts`) |
| S2 | Sign out: the top-bar menu → "Sign out" → sign-in page; `GET /api/identity` → `{"signed_in": false}`; pages are gated again; the API deletes the cookie | PASS | `signin_fr_smoke.py`; `tests/test_identity_security.py::test_D065_identity_cookie_tampering` (sign-out part) |
| S3 | After sign-in no screen asks who you are: 168 visible fields scanned on every page, each of the 4 decision choices, the Control owner settings form, the own-file import, the practice lock form and the timing-test own choice. None asks for a name, ID, email, "approved by" or "requested by"; "Who will follow up?" (`#f-follow_up_owner`, Decide later) stays (D-068); the API records the email and ignores person fields sent by the client | PASS | `signin_fr_smoke.py` step 3; b1/b4/b5/b6/final_walk (no `#run-by`, `#f-reviewer_id`, `#closed-by`, `#replay-by`, `#lock-by`, `#rt-who`, `#chg-by`, `#chg-approved`, `#rb-by`; run_by / reviewer_id / frozen_by / requested_by = approved_by / timing participant = the email); `test_identity_security.py::test_D065_unusual_addresses_recorded_as_signed_in_email` ("spoofed-name" ignored) |
| S4 | All browser smokes updated to sign in (`tests/browser/signin_helper.py`, plus `api_cookie` for direct API calls) and passing on `2936d7b`: b1, b3, b4, b5, b6, final_walk, online_smoke, signin_fr_smoke | PASS | runs on `2936d7b` (b6 / final_walk: the settings change now creates the next free version after v1.1; "Approved by" is now expected to be gone) |
| S5 | English is the default and unchanged: every English text checked by the smokes (headings, buttons, messages, 11 of 11, 23 of 82, "possible issue" line) is still found word for word. Low alerts are now labelled "For info" everywhere, an intended change of the M5 delivery | PASS | b1 … final_walk, online_smoke |
| S6 | French on every page (13 routes + alert detail + decide) at 1280 px: `<html lang="fr">`; no English sentence left in the interface outside engine texts (`lang="en"`, tagged "Texte d'origine (anglais)"), codes, emails and the official terms listed in `words.ts`; "erreur" is used only for the hidden mistakes of the practice data, never for an alert ("pas une erreur prouvée") | PASS | `signin_fr_smoke.py` step 4 (text-node scan; the official terms seen in French are "Run identity", "Alerts", "M1 Rule checks", "EV Evidence checks", "Missing row", "Missing value") |
| S7 | French layout at 390 px: no sideways page scroll on any route | PASS | `signin_fr_smoke.py` step 4 (`sfr_4_fr390_*.png`) |
| S8 | M5 screens, EN and FR, 1280 and 390 px, on a new v1.1 check started from the API: 4 M5 alerts; label "Unusual mix of movements" / "Combinaison inhabituelle de mouvements"; "For info" / "Pour info" badge; "What moved this quarter" / "Ce qui a bougé ce trimestre" table with 4 rows; nothing cut and no sideways scroll | PASS | `signin_fr_smoke.py` step 5 (`sfr_5_m5_{en,fr}_{1280,390}.png`) |
| S9 | Classic Streamlit app: Alerts page filtered on Method = M5 and Review page opened on an M5 alert (AppTest, v1.1 scratch run): no exception, no error, "What moved this quarter" table with 4 rows and the columns Movement / This quarter / Usual range / Outside?, "stands out most" marked | PASS | `tests/test_ui_m5_classic.py` (2 tests) |
| S10 | Online public mode: sign-in AND unlock are both needed. Without either → "Editing is locked…"; unlocked but not signed in → "Please sign in with your email first."; signed in but not unlocked → locked. The identity cookie is HttpOnly + Secure + SameSite=Strict online (not Secure on the team PC); another visitor sees `q***@example.com` while the author sees the full address | PASS | `online_smoke.py`; `test_identity_security.py::test_D065_lock_before_sign_in_public`, `test_D065_local_mode_sign_in_required_cookie_not_secure`, `test_D065_own_address_in_full_others_masked` |
| S11 | Identity cookie tampering, public and local: another email with the same signature, later expiry, changed signature, expired, signed with another secret, the editing cookie in the identity slot (and the reverse), empty, 2 or 4 parts, bad base64 → not signed in, and writes get 401 "Please sign in with your email first." | PASS | `test_identity_security.py::test_D065_identity_cookie_tampering` |
| S12 | Open redirect via `?next=`: `//evil`, `https://evil`, `/\evil`, `/\\evil`, `javascript:`, `/%09/evil`, `%2F%2Fevil`, `/sign-in?next=//evil`, `http:evil` never leave the site | PASS, with D-22 (Minor) | `signin_fr_smoke.py` step 1. **D-22**: `/\evil` and `/<tab>/evil` throw a `SecurityError` on the sign-in page instead of falling back to `/` (no redirect happens) |
| S13 | Email injection: `<img/src=x/onerror=…>qa@x.io` is accepted as an address. It shows as plain text in the top bar (no element, no dialog) and is HTML-escaped in the evidence `report.html` (Jinja autoescape); no script runs | PASS | `signin_fr_smoke.py` step 2; `test_identity_security.py::test_D065_email_injection_escaped_in_evidence` |
| S14 | Masking cannot be bypassed (all /api answers and downloads, ZIP included) | **FAIL (D-20, D-21: Major)** | Ordinary addresses are masked in JSON, CSV, run files, report.html, completeness.json and every evidence ZIP member (`test_D065_masking_ordinary_addresses_public`). **D-20**: `Range` requests on run files return 206 with unmasked fragments (10 of 10 ranges leaked a local part). **D-21**: addresses that sign-in accepts but the masking pattern cannot find are shown in full (IDN or `_` domains) or partly (`zoë.***@`, `o'b***@`, `a&b***@`). Strict xfails `test_D065_D20_…`, `test_D065_D21_…` |
| S15 | Brute-force brake on `/api/identity` (public): 5 invalid addresses from one client → 429 on the 5th, and a valid address is refused while blocked; another client is not affected; the counter is separate from the passcode brake; 20 invalid addresses from forged addresses → everybody waits | PASS | `test_identity_security.py::test_D065_identity_brake_public` |
| S16 | Incident clean in the real project: `config/` holds only `profile_bis_credit_v1.0.yaml` and `v1.1.yaml` (both tracked in git), no v1.2+; `governance/` is empty; the official runs are byte-identical | PASS | `ls config governance`, `git ls-files config`; `tests/test_m5_qa.py` fixture (official runs + config/ snapshot unchanged) |
| S17 | M5 backend through the real CLI (scratch `AEGIS_RUNS_DIR`), both datasets: v1.1 runs COMPLETED, evidence COMPLETE 100 %, verify intact; two runs give bit-identical alert IDs, scores and model evidence; replay identical (scores ≤ 1e-9, M5 alerts kept); v1.0 gives exactly the official alerts, and v1.1 keeps every M0–M4 alert identical (4 M5 alerts added on the reference data); every M5 alert has reason UNUSUAL_COMBINATION / AN03 / DT-01, supporting observations and a summary of ≤ 80 words with no forbidden word; scikit-learn is never imported (checked in `sys.modules` after each CLI run); `aegis/detection` has no sealed or register reference and uses `default_rng` only | PASS | `tests/test_m5_qa.py` (10 tests), plus the detection-scientist's `tests/test_iforest.py` |
| S18 | Governance test robust to v1.1: the archive-copy change creates the next free version (v1.2, then v1.3) | PASS | `tests/test_api_b6.py::test_FR_GOV_03_change_success_on_archive_copy` |

Not a defect, but to fix in the docs: D-068 says "Who will follow up?" is shown for "Real problem". The review rules (`aegis/pipeline/review.py`, `config/evidence_checklist_v1.0.yaml`) require `follow_up_owner` for **Deferred** ("Decide later"), and that is where the screen shows it.

**Verdict for this gate: GATE FAILED**: 2 Major defects are open (D-20, D-21, pipeline-engineer: the masking of other people's addresses online can be bypassed), plus 1 Minor (D-22, ui-ux-designer). Everything else is PASS.

