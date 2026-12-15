# AEGIS – Live demo script (new interface)

Brief §6.4 · owner: tech-writer · 15 December 2026 (rewritten for the React app; the previous Streamlit script is in git history, branch `v0`)

**Time:** the brief (§6.4) gives each programme a **12-minute demonstration + 8 minutes of questions**. Section 1 runs **12 minutes**. Section 2 is a **5-minute short version**. Steps marked ✂ can be skipped if you are late. Confirm the slot length with the organisers.

**Must be shown (brief §6.4):** both datasets, a reviewer decision recorded live, the evidence generated, and a saved run reproduced. Slides alone are not enough.

**One message to repeat:** *an alert is a possible issue, never a confirmed error. AEGIS flags and records; a person decides.*

**Words.** The app shows simple words; the jury may know the official ones. Say both the first time, e.g. "the proof folder – the evidence pack". Full list: [GLOSSARY.md](GLOSSARY.md) §2.

## 0. Before the demo (30 minutes before)

| Check | How |
|---|---|
| Official checks present | `.venv\Scripts\python -m aegis list` shows `RUN-20261214-152919-reference-539c` (original data), `RUN-20261214-152922-test-592b` (practice data, already locked and compared), `RUN-20261214-152928-reference-7c3d` (its replay) |
| Nothing changed in them | `.venv\Scripts\python -m aegis verify RUN-20261214-152919-reference-539c` → intact |
| New app running | Double-click `run_app.bat`; the browser opens <http://localhost:8501>. Zoom 110–125%, other tabs closed, window at least 1280 px wide |
| Classic app ready (backup) | Double-click `run_app_classic.bat` too and leave it on <http://localhost:8502> in a second tab. Both can run together (different ports). Do not record decisions in it during the demo |
| Role | Top bar "You are:" = **Production analyst** at the start (you switch to Reviewer live) |
| Terminal ready (backup) | A window in the project folder with the commands of section 4 typed in advance |
| Offline files ready (backup) | `runs\RUN-20261214-152919-reference-539c\evidence_v1\report.html` and `runs\RUN-20261214-152922-test-592b\evaluation.md` open in browser tabs |
| Team roles | **Driver** (mouse), **Narrator** (talks), **Backup** (terminal, classic app, watches the time) |
| Own file ready (optional own-file step) | Only if you plan the optional "Check your own file" step. On Start a check click **Import new data** → **Download the original data as an example**. Open the downloaded `reference_v1.csv` in **Notepad** (not Excel: Excel may change number formats or the text encoding). Change 2–3 values that are not flagged on the original data, e.g. the line `DE.CREDIT,…,2015-Q2,…`: multiply its value by 3. Save it as `demo_my_file.csv` on the Desktop. Try it once before the demo |

Notes:
- Live checks get new IDs. Type `jury-demo` as the name so they are easy to find in "All past checks". Alert IDs do not depend on the check, so a live check shows the same alerts as the official one.
- **Proof folder version 2.** "Close the review and update the proof folder" can be used at any time; it says how many alerts are still undecided (D-058). In the demo you close the review after 1–2 decisions: version 2 holds those decisions, the other alerts stay "Not decided yet", and version 1 is kept.
- "Run it again" on the official original-data check adds a new check and a comparison file to its folder. Nothing is overwritten; "Check the files" then says these files "were added after this version (allowed)".

## 1. The 12-minute demo, minute by minute

Screenshots of each step, in the same order: `docs/screenshots/react/01_start_a_check.png`, `02_things_to_check.png`, `03_alert_detail.png`, `04_you_decide.png`, `05_refused_decision.png`, `06_proof_folder.png`, `07_run_again.png`, `08_practice_results.png`, `12_settings.png` (extra: `09_past_checks.png`, `10_timing_test.png`, `11_trends.png`).

| Time | Screen (official name) | Do | Say (short) |
|---|---|---|---|
| 0:00–0:45 | **Start a check** (Run) | Show the top bar (AEGIS and Société Générale logos), the 3 move cards, the menu "Your 3 moves". | "Production lines check data by hand and rebuild proof after the fact. AEGIS finds unusual numbers in public BIS credit data, explains each one in plain words, lets a person decide, and keeps a proof folder anyone can check later." |
| 0:45–2:00 | Start a check | In "Start a new check" click **Practice data** (Test dataset). Name: `jury-demo`. Click **Start the check →**. The 6 steps turn green live: Open the file · Check quality · Find unusual values · Explain · You decide · Save the proof (a few seconds). The card "Your check is ready" shows the counts. Click **Start deciding →** or the menu **Things to check**. | "Practice data is a copy of the real data with mistakes hidden on purpose. The list of hidden mistakes is sealed: AEGIS cannot see it. Step 5 is the person's part." |
| 2:00–4:00 | **Things to check** (Alerts) | Read the sentence: 82 alerts on 54 numbers; 22 "Check first", 60 "Check soon". Point at the grey line "Each alert is a possible issue, not a proven mistake – you decide." Filter **Country = France**, **How important = Check first**. Pick **France · Credit gap · 2020-Q2 · Sudden jump**. In the right panel: the explanation, "How far from normal" (score 11.9, limit 3.5), the chart with the grey usual range and the red point, "Found in 3 ways". Click the chip **Unlike other countries**: the chart compares the 6 countries. Then **Clear filters**. ✂ Show the free search ("2016") and "Download the whole list (CSV)". | "Every alert is a possible issue, never a confirmed error. Here the credit gap jumped 12.9 points in one quarter against a usual 0.1. Three different methods agree. All six countries moved, France more: GDP collapsed in the 2020 lockdown. A person decides that, not AEGIS." |
| 4:00–6:15 | **You decide** (Review) | From the selected alert click **Decide on this →**. The form is read-only: "You are looking as Production analyst". Switch the top bar to **Reviewer**. Choose **Normal movement** (Expected movement). Type your name in "Your name or ID" and a reason in "Why?", leave "Why is this movement normal?" empty, click **Save my decision** → refused, the message appears next to the empty field; the history still says "No decision yet". Fill it ("COVID lockdown: GDP fell, ratio and gap rose in all 6 countries"), **Save my decision** → "Saved as version 1"; the decision history shows it. ✂ **Next alert →** and decide a second one (e.g. **Decide later**: what information, who follows up, by when). Then **Close the review and update the proof folder** (type your name): it shows how many alerts are still undecided, then "The proof folder is updated … version 2 (version 1 is kept unchanged)". | "Only the Reviewer role can save. Each answer has required questions; an incomplete decision is refused and nothing is written. The date and time are added by the server. Decisions are added as new versions; nothing is erased. Closing the review writes them into a new version of the proof folder; the open alerts stay open." |
| 6:15–8:15 | **Proof folder** (Evidence pack) | Still on the `jury-demo` check, version **v2** (just made): the ring shows how complete it is, "What's inside" (10 parts) now includes "Your decisions". ✂ Switch the version picker to **v1** and back: v1 is unchanged. Card **Check nothing was changed** → **Check the files** → "✓ Every file matches its fingerprint". Then select **Original data · by lead-official** (the official reference check). Card **Run it again and compare**: type your name, **Run it again** → "✓ Same results: 61 of 61 alerts identical, biggest score difference 0 (limit 1e-9)". ✂ **Open the report**. | "Every file has a fingerprint, a SHA-256 hash. 'Check nothing was changed' recalculates them all. 'Run it again' reruns the original-data check from its own saved file and settings and compares alert by alert. If anything required were missing, the folder would say Incomplete whatever the percentage." |
| *(optional, +1 min)* ✂ | **Start a check → Import new data** (Your own file, imported dataset) | **Only if you are ahead of time at 8:15**; otherwise skip it (it is not required by the brief). Click **Import new data**, drag `demo_my_file.csv` (prepared in section 0) onto the box: the summary shows 1,188 rows, 6 countries, 3 series and the saved name. Type `jury-demo`, **Start the check →**. When it is ready, click **Start deciding →**. On **Things to check**, search the changed quarter (e.g. "2015-Q2", Country = Germany): the changed value now has an alert that the original data does not have. Screenshots: `14_import_data.png`, `15_import_result.png`. | "You can also check your own file in the same format. AEGIS saves it as a new copy on this PC, never overwrites it, and runs exactly the same checks. The values we changed are now flagged – as possible issues, for a person to decide. There is no answer card for your own file, so no practice results." |
| 8:15–10:30 | **Practice results** (Evaluation) | Select the `jury-demo` practice check. It shows the answers are not locked. **Lock the answers** (type your name) → "The alerts were locked…". **Open the answer card and compare** → **11 of 11** hidden mistakes found (recall 100%); **23 of 82 (28%)** alerts pointed at a hidden mistake (precision). Open "Mistake by mistake": every kind found. Scroll to "The 59 other alerts": most are in 2020 and 2021, with the saved note. Read the honest line: "With only 11 hidden mistakes, these results show the idea works. They do not prove how it would do on every dataset." | "The alerts are locked with a fingerprint before the answer card is opened, so nothing can be adjusted afterwards. All 11 were found. Precision is 28%, and we say why: the 59 other alerts are exactly the alerts of the untouched original data – COVID 2020, the 2021 rebound, inflation. They are possible genuine movements, explained in our reference notes, not hidden." |
| 10:30–11:30 | **Settings & changes** (Governance) | Switch the top bar to **Control owner**. Show "Key limits" (e.g. sudden jump limit 3.5), the form **Ask for a change** (do not submit), the card **Go back to an older settings version** (today: "only one settings version, so there is nothing to go back to"), the change log (empty), the control catalogue. ✂ Switch back to **Reviewer**: the forms become read-only. | "Every limit lives in a versioned settings file. A change never edits the current version: it makes a new one, runs a safety test on the original data, and writes who and why in the change log. The control owner can go back to an older version at any time; the switch is written down too." |
| 11:30–12:00 | Start a check | Back to the first page. | "One double-click starts it; the same checks run from the command line. For MPIT, a new use case is a new settings file and dataset, not new code. Our limits are written down: no login, the reviewer timing test has only a rehearsal so far, no time saving claimed." |

If you add the optional "Check your own file" step, keep **Settings & changes** short (key limits and the change log only) so you still end on time.

✂ **If you have 1–2 extra minutes:** **Trends over time** (Monitoring: alerts per check, proof completeness, decisions) and **Reviewer timing test** (set-up screen; say that only a labelled rehearsal exists).

## 2. Five-minute short version

| Time | Do |
|---|---|
| 0:00–1:00 | Start a check → **Practice data**, name `jury-demo`, **Start the check →**, watch the 6 steps. |
| 1:00–2:00 | Things to check → pick **France · Credit gap · 2020-Q2**: explanation, "How far from normal", chart with usual range, found in 3 ways. |
| 2:00–3:00 | **Decide on this →**, role **Reviewer**, **Normal movement**, leave "Why is this movement normal?" empty → refused; fill it → saved as version 1. **Close the review and update the proof folder** → version 2. |
| 3:00–4:00 | Proof folder (v2) → **Check the files** (all match). Select **Original data · by lead-official** → **Run it again** → 61 of 61 identical. |
| 4:00–5:00 | Practice results → **Lock the answers** → **Open the answer card and compare** → 11 of 11 found, 23 of 82 (28%), honest note. If short of time, open the official practice check (already compared) instead. |

## 3. If something goes wrong

> **Fallback = the classic app on <http://localhost:8502>** (`run_app_classic.bat`, already open in the second tab). Same data, same runs folder, same results. Its pages: Home (Run) → 1 Alerts → 2 Review → 3 Evidence → 5 Evaluation → 8 Governance.

| Problem | Do this |
|---|---|
| A live check fails or is slow | In "Check you are looking at", select the official check (Practice data or Original data · by lead-official) and continue. Same alerts. |
| The page says "AEGIS is not answering" | The black window of `run_app.bat` was closed. Start it again (10 seconds) and refresh, or switch to the classic tab. |
| A check stays "Running" after a restart | The app was stopped during the check (jobs are kept in memory). Use the official check; do not wait. |
| Lock / compare misbehaves | Select the official practice check `RUN-20261214-152922-test-592b` on Practice results (already locked and compared), or show `evaluation.md` in its browser tab. |
| "Run it again" misbehaves | Show the saved comparison: the Proof folder of the official original-data check says "Last time: same results"; or `runs\RUN-20261214-152919-reference-539c\replay_RUN-20261214-152928-reference-7c3d.json`. |
| Port 8501 busy | AEGIS is already open in another window: use <http://localhost:8501>, or close the other window and start again. |
| The new app does not start at all | Switch to the classic app (8502). If both fail, Backup runs the terminal commands of section 4 and shows `report.html` and `evaluation.md` from the open tabs (they work offline). |
| Laptop fails | Second laptop with the project set up (`setup.bat` done, `aegis list` checked). Last resort: screenshots `docs/screenshots/react/01_start_a_check.png` … `12_settings.png`, in demo order (taken during the build; their run IDs may differ from the official runs; say so). |
| The optional own-file step fails (file refused, check stops) | Skip it and go on to Practice results; it is optional. Say: "AEGIS refused the file and said why; that is the expected behaviour for a file that does not match." |
| A question we cannot answer | "We have not tested that; it is listed in LIMITATIONS.md" – only if true; otherwise say we will check. |

## 4. Backup commands (terminal, project folder)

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

## 5. Likely jury questions – short answers

| Question | Short answer |
|---|---|
| How do you know detection never saw the answers? | The answer card (error register) sits in `data/sealed/`. Only `aegis/evaluation/` may read it; an automated test scans the rest of the business code and the classic app for any path to it (`tests/test_sealing.py`). The scan also covers the web API (`api/`), which only calls the existing evaluation function ([API.md](API.md) §7). The alerts are locked with a fingerprint before comparison, and the comparison refuses an unlocked or changed check. |
| Did you tune limits on the hidden mistakes? | No. Limits were set on the untouched original data only (e.g. "same value repeated" needs 3 quarters, because the ratio naturally repeats twice). Recall was 11 of 11 at the first comparison, so nothing was changed afterwards (D-034). |
| Precision is only 28%. Why? | All 59 other alerts have exactly the same IDs as alerts on the untouched original data: COVID 2020, the 2021 rebound, inflation. They are possible genuine movements, explained in `REFERENCE_RUN_NOTES.md`. Every alert that is new in the practice data points at a hidden mistake. |
| Why these methods and not machine learning? | The brief asks for at least 3 methods including one rule. We have rules (M0, M1), a robust z-score (M2), a change-point method (M3) and a peer comparison (M4). Each is explainable with its own numbers. Isolation Forest was optional and not built. |
| What does "robust" mean? | It uses the median and the median absolute deviation instead of mean and standard deviation, so one extreme value does not distort the usual range. |
| What if a file in the proof folder is changed? | "Check nothing was changed" (`aegis verify`) recalculates every SHA-256 and names the changed or missing files. A missing essential item makes the folder Incomplete and raises an evidence-gap alert. Fingerprints detect changes; they do not prevent them. |
| What exactly does "Run it again" compare? | It reruns stages 1–4 from the file and settings saved inside the check, then compares alert IDs (must be identical) and each score (difference at most 1e-9). Result: 61 of 61 identical, difference 0. |
| Is the explanation written by an AI model? | No. Summaries come from fixed templates per reason, filled only with the method's own numbers. A control (EX-01) checks that the numbers quoted equal the alert's score and limit. No data leaves the PC; the app calls no external service. |
| Who can record a decision? | Only the Reviewer role; only the Control owner can change settings. The web API enforces both. There is no login in the MVP: anyone can choose a role, so this prevents mistakes, not misuse. Stated in LIMITATIONS.md §7.1. |
| Can I check my own data? | Yes, with **Import new data**: a CSV file in the same format (same 7 columns, countries, series, quarters). It is saved as a new copy in `data/imported/`, stays on this PC, is never pushed to git, and gets the same checks and proof folder. A file that differs gets the normal warnings (row count LD-04, rows set aside DQ-01); above 20% set aside, the check stops. Another kind of data needs a new settings profile (README §9). Limits: LIMITATIONS.md §7.2. |
| Did the new interface change the results? | No. The business code in `aegis/` is unchanged; the new app calls it through a thin local API. The same official checks show the same numbers in both apps, and all automated tests pass. |
| Why do you need the classic app? | It is the fallback until the new app has passed its final QA. Both share the same folder of checks and give the same results. |
| How long is the proof kept? | 5 years, an assumption set in the settings file and written in every check; to be confirmed with SG. AEGIS records it but deletes nothing. |
| Does the explained format save reviewer time? | Not measured yet. Only a labelled tool rehearsal ran; we claim no saving until real reviewers are timed with the Reviewer timing test. |
| How would MPIT add a new use case? | New dataset in the same tidy format, a new settings (profile) file, a new app-settings file. The code stays the same. Steps in README §9. |
| What happens if the data file is corrupted? | The load controls fail, the check stops at step 1 ("Stopped: the file could not be opened"), and the proof folder is still written, marked Incomplete with an evidence-gap alert. |
| Can limits be changed? | Yes, by the Control owner on "Settings & changes": a new version, reason and requester recorded, a safety test (non-regression), the change log. The old version is never edited and can be made active again. |
