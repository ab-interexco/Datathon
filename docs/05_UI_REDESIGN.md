# AEGIS – UI/UX redesign in React (frontend only)

Version 1.0 · 14 December 2026 · Deadline unchanged: everything submitted before Wed 16 Dec 2026, 12:00 Paris.

## 1. Goal
Replace the Streamlit screens with an attractive, simple React interface that follows the approved design in `docs/design/` (live canvas: https://claude.ai/artifact/CKUSzN3Cfg8JQiGGP1kntb). The app must feel like a clean bank product: 3 clear moves (AEGIS finds → You decide → AEGIS proves), plain words everywhere, the AEGIS logo and the Société Générale logo in the top bar.

## 2. What must NOT change (business requirements frozen)
- Nothing in `aegis/` changes its behaviour: detection, thresholds, explanations (the alert summary text stays exactly as the backend generates it), statuses, review rules (RV-01 required fields), evidence, checklist, replay, freeze, evaluation, governance.
- All requirements of `docs/02_SRS.md` stay valid, including FR-UI-01…12 (now delivered in React). The official names (Confirmed anomaly, Expected movement, False positive, Deferred, High/Medium/Low, evidence, replay…) are still stored and exported exactly as today; the UI shows a simple label first and the official name in small grey text.
- The existing 229 tests must still pass. Official runs in `runs/` are not regenerated or modified.
- The Streamlit app stays available as a fallback (`run_app_classic.bat`) until the React app passes QA.

## 3. Architecture
- `api/` – a thin FastAPI layer that only calls existing `aegis` functions (no business logic in the API). JSON in/out, pydantic models reused from `aegis/models.py`. Serves the built React app as static files.
- `web/` – React 18 + Vite + TypeScript + Tailwind CSS + Recharts (charts) + React Router. Fonts: Space Grotesk (headings), Inter (text), loaded locally (`@fontsource`) so the app works offline.
- One command for the user: `run_app.bat` builds nothing at run time; it starts `uvicorn api.main:app` on http://localhost:8501 and opens the browser. The built frontend (`web/dist`) is committed so the demo PC does not need Node. `setup.bat` installs Python deps (and Node deps only if Node is present, for development).
- Endpoints (inspect the real function names in `aegis/` first; adapt names, never behaviour):
  `GET /api/runs` · `POST /api/runs` {dataset: reference|test, run_by, profile_version} · `GET /api/runs/{run_id}` (status, stages, counts, completion) · `GET /api/runs/{run_id}/alerts` (filters: country, period_from/to, severity, method, status, q) · `GET /api/runs/{run_id}/alerts/{alert_id}` (alert + group + series values for the chart) · `GET/POST /api/runs/{run_id}/reviews` (POST uses `validate_decision`; returns field errors) · `POST /api/runs/{run_id}/close-review` (evidence v2) · `GET /api/runs/{run_id}/evidence` (latest version: completeness, blockers, missing, manifest) · `POST /api/runs/{run_id}/verify` · `POST /api/runs/{run_id}/replay` · `POST /api/runs/{run_id}/freeze` · `POST /api/runs/{run_id}/evaluate` · `GET /api/runs/{run_id}/evaluation` · reviewer-time endpoints · `GET /api/profiles`, `GET /api/catalogue`, `POST /api/changes`, `GET /api/changes` · `GET /api/monitoring` · `GET /api/runs/{run_id}/files/{path}` (report.html and downloads; path must stay inside the run folder).
- Long actions (start a check, replay) return quickly with a job id and the UI polls progress, showing the 6 steps live.

## 4. Look and feel – CHOSEN VERSION: "A screens + B look" (files docs/design/D_*.dc.html)
The team chose the screens and layout of option A (side menu with the 3 moves, list + detail panel, 5 screens) with the visual style of option B (white, black and red, big bold headings). Build exactly the D_ files: D_Home, D_Alerts, D_Decide, D_Proof, D_Practice. Ignore options A, B and C except as extra reference.
- Colours: page #FAFAFA, cards #FFFFFF with border #EBEBEB and radius 16–20 px, text #111111, secondary text #5C5C5C / #4A4A4A, primary buttons black #111111 with white text, accent red #C8102E (step labels "STEP 1 OF 4", "Check first", badges, active step number, hover on links), links black underlined (hover red).
- Fonts: Manrope 800 for titles and big numbers (40 px page titles, slight negative letter spacing), Inter for text.
- Importance chips: Check first = text #C8102E on #FDECEC · Check soon = #B54708 on #FEF0E1 · For info = #475467 on #F2F2F2. Done/green = #067647 on #E7F6EE.
- Decision colours: Real problem red #B42318 · Normal movement green #067647 · False alarm blue #1D44B8 · Decide later orange #B54708 (kept different so the 4 choices are easy to tell apart).
- Top bar (white): AEGIS logo (shield black outside, red inside, white check; SVG in docs/design/D_Home.dc.html) + "AEGIS · Find it · Explain it · Prove it" + separator + Société Générale logo `web/public/logos/sg-logo.png` (official file already provided by the team; never redraw it). Right side: role pill "You are: Reviewer" (grey #F2F2F2, black text) + initials circle (black).
- Side menu (white, thin right border): "YOUR 3 MOVES" grey label; items 1 Start a check · 2 Things to check (red count badge) · 3 You decide · 4 Proof folder; active item = black pill with white text and a red number circle; then "MORE": Practice results · All past checks · Reviewer timing test · Trends over time · Settings & changes; at the bottom the reminder box (light grey, red left border): "An alert is something unusual to look at. It is never a proven mistake: a person decides."
- Every main page: red small label "STEP n OF 4", big title, one plain sentence saying what the page is for, then the content. Buttons ≥ 44 px high, labels on every field, keyboard usable, contrast ≥ 4.5:1. Works at 1280 px; menu stacks on narrow screens.
- No technical words in main text. Technical identifiers (run ID, alert ID, control IDs, hashes) appear only in small grey "for auditors" lines.

## 5. Simple words (UI label → official term kept in data)
Start a check → Run · Original data → Reference dataset · Practice data → Test dataset · Things to check → Alerts · Check first / Check soon / For info → High / Medium / Low · Real problem → Confirmed anomaly · Normal movement → Expected movement · False alarm → False positive · Decide later → Deferred · Proof folder → Evidence pack · Fingerprint → SHA-256 hash · Check nothing was changed → Verify integrity (EV-03) · Run it again and compare → Replay (EV-04) · Practice results → Evaluation · Lock the answers → Freeze · Hidden mistakes found → Recall · Alerts that pointed at a hidden mistake → Precision · Settings & changes → Governance · Trends over time → Monitoring · All past checks → Runs.
Reason codes: CROSS_SERIES_INCONSISTENCY → Credit and ratio don't match · POINT_SPIKE → Sudden jump · POINT_DROP → Sudden drop · PERSISTENT_SHIFT → Jumped and stayed · PEER_DIVERGENCE → Unlike other countries · STALE_SERIES → Same value repeated · MISSING_PERIOD → A quarter is missing · MISSING_VALUE → A value is empty · DUPLICATE → Same row twice · OUT_OF_LIMITS → Impossible value · EVIDENCE_GAP → Something missing in the proof.
Series: CREDIT → Credit · RATIO → Credit ÷ GDP · GAP → Credit gap. Countries by full name. Feedback labels for False alarm: Limit too strict · Real economic event · Data was revised · Method limit · Other.
Keep the mapping in ONE file (`web/src/lib/words.ts`) so it is easy to review.

## 6. Screens (requirements → screen)
- Design files per screen: `/` = D_Home · `/alerts` = D_Alerts · `/decide/:alertId` = D_Decide · `/proof` = D_Proof · `/practice` = D_Practice; other pages in the same style.
- `/` Start a check (FR-UI-01): 3 move cards; "Start a new check" with two big choice cards (Original data / Practice data), name field, "Start the check →"; live 6-step progress (Open the file · Check quality · Find unusual values · Explain · You decide · Save the proof); "Your last check" card with counts and buttons "Start deciding →" / "Open the proof folder".
- `/alerts` Things to check (FR-UI-02, 03, 12): decided progress bar; importance counts; filter bar (search, country, quarter, importance, found by, your decision); ranked table (#, importance, where + quarter, why it was flagged, ways, decision); right panel for the selected alert: backend summary text, "How far from normal" bar (score vs limit), chart of the series with the alert point and the usual range band (peers view for "Unlike other countries", both series for "Credit and ratio don't match"), "Found in N ways" chips, "Decide on this →", auditor line. Download CSV.
- `/decide/:alertId` You decide (FR-UI-04, FR-REV-01…03): alert recap left; 4 choice cards (simple name + one-line help + official status); the required fields of the chosen status appear (from RV-01: reason; + proposed action / why valid / feedback label (dropdown) / information needed + follow-up owner + target date); reviewer ID; "Save my decision"; errors shown next to each field from the API; decision history (versions) below; "Next alert →". Banner when all decided: "Close the review and update the proof folder" (evidence v2).
- `/proof` Proof folder (FR-UI-06): completion ring + status (Complete / Incomplete), blockers and missing items in red if any, "What's inside" 10 items with ✓/✗, "Check nothing was changed" and "Run it again and compare" with results, "Open the report", "Download the whole folder", version picker (v1, v2…), file list with fingerprints in an expandable "For auditors" section.
- `/practice` Practice results (FR-UI-07, FR-EVAL): locked/unlocked states ("Lock the answers" then "Open the answer card and compare"), the two big numbers, mistake-by-mistake table by kind, unmatched alerts explained, honest note on limits.
- `/checks` All past checks (FR-UI-05): search + filters + table; open a check.
- `/timing-test` Reviewer timing test (FR-UI-08): set up (10–20 alerts, reviewer, order A→B or B→A), format A bare list, format B explained cards, big timer per decision, results (median per format, agreement %, unresolved), label real vs rehearsal.
- `/trends` Trends over time (FR-UI-09) and `/settings` Settings & changes (FR-UI-10, FR-GOV-03): active settings version, change request form, change log, controls list.
- Role pill (FR-UI-11): only "Reviewer" can save decisions; other roles see the form read-only with a short explanation.

## 7. Delivery in short batches (each ends with something visible)
B1 API skeleton + React shell (top bar with both logos, side menu, routing, empty pages with titles) → visible: app opens at localhost:8501.
B2 Start a check (real runs, live progress).
B3 Things to check (table, filters, detail panel, chart).
B4 You decide (forms, validation errors from the API, history, close review → evidence v2).
B5 Proof folder (verify, replay, report, downloads).
B6 Practice results, All past checks, Reviewer timing test, Trends, Settings.
B7 Polish + QA + screenshots in `docs/screenshots/react/` + README, DEMO_SCRIPT and TRACEABILITY updated (FR-UI rows point to React pages).
After each batch: qa-tester checks it, defects go back to the owner, then the next batch.

## 8. Done when
- All screens above work with the real official runs and new runs; every FR-UI-01…12 requirement works in React.
- The 229 existing tests + new API tests + frontend tests pass; a browser test (Playwright if available) walks: start a check → open an alert → save a decision (and see a refused incomplete one) → close review → proof v2 → verify → run again → practice results.
- `run_app.bat` opens the new app with one double-click on a PC without Node; `run_app_classic.bat` still opens Streamlit.
- No business behaviour changed (git diff of `aegis/` shows no logic change; if any change was unavoidable it is listed in docs/DECISIONS.md with the reason and QA re-ran everything).
