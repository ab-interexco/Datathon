# AEGIS – Live demo script

Brief §6.4 · owner: tech-writer · 14 December 2026

**Time:** the brief (§6.4) gives each programme a **12-minute demonstration + 8 minutes of questions**; the team plan allows 15–20 minutes. This script runs **17 minutes**. A **12-minute cut** is marked ✂ (skip those steps if the slot is 12 minutes; confirm the slot length with the organisers).

**Must be shown (brief §6.4):** both datasets, a reviewer decision recorded live, the evidence generated, and a saved run reproduced. Slides alone are not enough.

**One message to repeat:** *an alert is a possible issue, never a confirmed error. AEGIS flags and records; a person decides.*

## 0. Before the demo (30 minutes before)

| Check | How |
|---|---|
| Official runs present | `.venv\Scripts\python -m aegis list` shows `RUN-20261214-152919-reference-539c`, `RUN-20261214-152922-test-592b`, `RUN-20261214-152928-reference-7c3d` |
| Integrity of official runs | `.venv\Scripts\python -m aegis verify RUN-20261214-152919-reference-539c` → intact |
| App running | `run_app.bat`, browser at <http://localhost:8501>, zoom 125%, other tabs closed |
| Terminal ready (backup) | A second window in the project folder with the commands of section 3 typed in advance |
| Offline files ready (backup) | `runs\RUN-20261214-152919-reference-539c\evidence_v1\report.html` and `runs\RUN-20261214-152922-test-592b\evaluation.md` open in browser tabs |
| Sidebar | Role = Production analyst at start |
| Roles in the team | **Driver** (mouse), **Narrator** (talks), **Backup** (terminal, watches time) |

Live runs made during the demo get new run IDs. Type `jury-demo` in "Run by" so they are easy to recognise. Alert IDs do not depend on the run, so a live run shows the same alerts as the official one.

## 1. Minute by minute

| Time | Screen | Do | Say (short) |
|---|---|---|---|
| 0:00–1:00 | Home | Show the title and the 6-step tracker | "Production lines at SG check data by hand and rebuild evidence after the fact. AEGIS loads a saved public BIS dataset, checks it, flags unusual values with 4 methods, explains each alert in under 80 words, records the reviewer's decision and writes a verifiable evidence pack for every run." |
| 1:00–2:30 | Home | Dataset **Reference**, Run by `jury-demo`, click **Run AEGIS**. Watch the 6 steps turn green (about 3 s). Result card, then **Go to the alerts** (or the "Next step" strip at the bottom of every page: Run → Alerts → Review → Evidence → Evaluation/Monitoring). | "Reference = untouched BIS data: 6 countries, 3 series, 66 quarters, 1,188 values. 61 alerts in 44 groups, evidence 100% complete. Untouched does not mean clean: 2020 was COVID." |
| 2:30–4:30 | 1 Alerts | KPI cards: Rows loaded, Checks passed (incl. EX-01), Alerts, Evidence completion, Still to decide. Table columns: Rank, Severity, Status, Series, Period, Reason, Methods, Alerts, Score/threshold. Filter severity High. **Tick the row** of **rank 1: France, credit-to-GDP gap, 2020-Q2** to open its detail. Show the summary, the score vs limit (11.94 vs 3.5), the chart with the expected band, the 3 method tabs (M2 spike, M3 lasting shift, M4 peers), the supporting values. Point at the banner "possible issue". | "Three independent methods agree, so it ranks first. The gap rose 12.9 points in one quarter against a usual 0.1. The peer view shows all six countries jumped, France more. Likely cause: GDP collapsed in the lockdown quarter. That is for a reviewer to decide." |
| 4:30–5:00 ✂ | 1 Alerts | Clear filters; filter country GB; tick rank 19, UK credit 2025-Q1 | "Not every alert has an obvious story: UK credit fell 2.3% in one quarter. That stays an open question for a business reviewer." |
| 5:00–7:00 | Home → 1 Alerts | Dataset **Test**, Run AEGIS. Result card: 82 alerts. On Alerts, the "Checks passed" card shows that not all checks passed (DQ-01 WARN, DQ-02 FAIL); then filter method **M0** and **M1**: show a **missing period** (ES credit 2019-Q4) and a **missing value** (GB gap 2024-Q4) – two different reason codes; the **duplicate** (GB ratio 2023-Q2); a **stale series** (FR gap from 2023-Q3, values repeated); the **cross-series** alert (IT credit 2017-Q2, two-series chart with implied GDP). | "The test set is a copy with 11 deliberate changes. Their positions are in a sealed register that detection never reads. AEGIS separates an absent quarter from an empty value, shows the repeated quarters, and for credit versus ratio it shows both series and the implied GDP that broke the 6% tolerance." |
| 7:00–9:30 | 2 Review | Switch the sidebar role to **Business reviewer** (other roles see the form disabled). Open the run from 1:00 (reference). Point at the box **"What each decision needs"**. In the alert picker choose **"Rank 1 · High · FR.GAP 2020-Q2 · Unusual rise (M2) · New"**. Choose **Expected movement**, type the reviewer ID, click **Save decision** with an empty reason → red **"Required – please fill in."**, nothing saved. Fill reason "COVID lockdown: GDP fell sharply, ratio and gap rose in all 6 countries" and "why valid". Save → decision history v1. ✂ Optionally: **Next alert to decide**, or pick rank 19 (UK 2025-Q1) → **Deferred**: information needed, follow-up owner, target date. Click **Close review & regenerate evidence**. | "Five statuses. Each has required fields; an incomplete decision is refused and the alert stays unresolved. Decisions are appended, never overwritten. Closing the review builds evidence version 2; version 1 stays." |
| 9:30–11:30 | 3 Evidence | Select evidence **v2**: top cards Completion 100%, Status COMPLETE, Blockers none, Replay; then **Evidence controls** EV-01…EV-04. In **"Check the evidence"** click **Verify integrity** → all files intact (any `replay_*.json` is listed as "added after this evidence version": normal, replays are added later). Select the **official reference run**; click **Replay the run** → 61 of 61 alert IDs identical, max score difference 0 (tolerance 1e-9). **Downloads**: open `report.html`. Scroll to the **File index** (manifest with SHA-256). | "Every file has a fingerprint. Verify recomputes them all. Replay reruns the run from its own saved input and settings and compares alert by alert. If input, settings, software versions or the file index were missing, the pack would be INCOMPLETE whatever the percentage, with an evidence-gap alert." |
| 11:30–14:00 | 5 Evaluation | Open the **fresh test run from 5:00** (not the official one, which is already frozen and evaluated): page shows the register sealed. **Step 1 – Freeze the alerts**: click **Freeze the alerts of this run**. **Step 2 – Compare with the answer key**: click **Open error register and compare**. Show 11 of 11 found, recall 100%, precision 28%, the per-change table with methods, the unmatched list. (Backup: official test run `RUN-20261214-152922-test-592b`.) | "Alerts are frozen and fingerprinted before the answer key is opened. All 11 changes were found. Precision is 28%, and that is honest: the 59 other alerts are exactly the alerts of the untouched reference run – COVID and inflation. They are explained in our reference run notes, not hidden." |
| 14:00–15:00 ✂ | 6 Reviewer time test | Show the setup (12 alerts, order A then B, label REAL/REHEARSAL), one alert in format A and in format B. | "Same alerts, two formats, timed per decision, order recorded. So far only an automated tool rehearsal ran; we claim no time saving until real reviewers are measured." |
| 15:00–16:00 ✂ | 8 Governance (+ 7 Monitoring) | Control catalogue table; change request form (do not submit); change log. Monitoring: alerts by quarter and method. | "Every threshold lives in a versioned profile. A change creates a new version, runs a non-regression test and is logged; the old version is never edited." |
| 16:00–17:00 | Home / README | Show `README.md` quick start and "Add a new use case". | "Setup is one double-click; the same pipeline runs from the command line. For MPIT, a new use case is a new profile and dataset, not new code. Limits are written down: no login, HTML report only, CUSUM and Isolation Forest not built." |

**12-minute cut:** skip the ✂ rows and keep 0:00–2:30, 2:30–4:30, 5:00–7:00 (show 3 of the 5 test alerts), 7:00–9:00 (Expected movement only), 9:30–11:00, 11:00–12:00 freeze and compare the fresh test run live (Step 1, Step 2); the official test run is the backup.

## 2. Backup plan

| Problem | Do this |
|---|---|
| A live run fails or is slow | In the sidebar, select the official run (`RUN-20261214-152919-reference-539c` or `RUN-20261214-152922-test-592b`) and continue. Same alerts. |
| Live freeze/compare misbehaves | Open the official test run on the Evaluation page (already frozen and evaluated), or `evaluation.md` in the browser tab. |
| App does not start / browser problem | Backup switches to the terminal: commands of section 3. Show `report.html` and `evaluation.md` from the open browser tabs (they work offline). |
| Port 8501 busy | Use the URL Streamlit prints (8502), or close the old window. |
| Laptop fails | Second laptop with the project already set up (`setup.bat` done, `aegis list` checked). Last resort: the screenshots in `docs/screenshots/` (one per page, 00_home … 08_governance; taken on scratch runs during development, so their run IDs and numbers may differ from the official runs; say so). |
| A question we cannot answer | "We have not tested that; it is listed in LIMITATIONS.md" – only if true; otherwise say we will check. |

## 3. Backup commands (terminal, project folder)

```bat
.venv\Scripts\python -m aegis list
.venv\Scripts\python -m aegis run --dataset reference --run-by jury-demo
.venv\Scripts\python -m aegis verify RUN-20261214-152919-reference-539c
.venv\Scripts\python -m aegis replay RUN-20261214-152919-reference-539c
.venv\Scripts\python -m aegis run --dataset test --run-by jury-demo
.venv\Scripts\python -m aegis freeze <new test run_id>
.venv\Scripts\python -m aegis evaluate <new test run_id>
.venv\Scripts\python -m aegis reviewer-time
```

## 4. Likely jury questions – short answers

| Question | Short answer |
|---|---|
| How do you know detection never saw the answers? | The register sits in `data/sealed/`. Only `aegis/evaluation/` may read it; an automated test scans all other code for any path to it (`tests/test_sealing.py`). Alerts are frozen and fingerprinted before comparison, and evaluation refuses an unfrozen or changed run. |
| Did you tune thresholds on the test errors? | No. Thresholds were calibrated on the untouched reference data only (e.g. stale = 3 repeats because RATIO naturally repeats twice). Recall was 11/11 on the first evaluation, so nothing was changed afterwards (D-034). |
| Precision is only 28%. Why? | All 59 unmatched alerts are the same alert IDs as on the untouched reference data: COVID 2020, the 2021 rebound, inflation. They are real unusual movements, explained in `REFERENCE_RUN_NOTES.md`. Every alert that is new in the test set matches a deliberate change. |
| Why these methods and not machine learning? | The brief asks for ≥ 3 methods incl. one rule; we have rules (M0, M1), a robust z-score (M2), a change-point method (M3) and a peer comparison (M4). They cover single outliers, context and lasting changes, and each is explainable with its own numbers. Isolation Forest was optional and not built. |
| What does "robust" mean? | It uses the median and the median absolute deviation instead of mean and standard deviation, so one extreme value does not distort the "normal" range. |
| What if a file in the evidence is changed? | `aegis verify` recomputes every SHA-256 and lists changed or missing files. A missing blocker makes the pack INCOMPLETE and raises an AN08 evidence-gap alert. Fingerprints detect changes; they do not prevent them. |
| What exactly does replay compare? | It reruns stages 1–4 from the input and settings saved inside the run, then compares alert IDs (must be identical) and each score (difference ≤ 1e-9). Result: 61/61 identical, difference 0. |
| Is the explanation generated by an AI model? | No. Summaries come from fixed templates per reason code, filled only with the method's own numbers. A check (EX-01) verifies that the numbers quoted equal the alert's score and threshold. No data leaves the PC. |
| Who can record a decision? | The Business reviewer role. There is no login in the MVP: the reviewer ID is typed. This is a stated limitation. |
| How long is evidence kept? | 5 years, an assumption set in the profile and written in every run; to be confirmed with SG. AEGIS records it but does not delete anything. |
| Does the explained format save reviewer time? | Not measured yet. Only an automated tool rehearsal ran; we claim no saving until real reviewers are timed. |
| How would MPIT add a new use case? | New dataset in the same tidy format, a new profile file, a new app-settings file. The code stays the same. Steps in README §8. |
| What happens if the data file is corrupted? | Load control LD-01/02/03 fails, the run stops as FAILED_LOAD, and the evidence pack is still written, marked INCOMPLETE with an evidence-gap alert. |
| Can thresholds be changed? | Yes, through the governed workflow: new profile version, reason and requester recorded, non-regression run, change log. The old version is never edited. |
