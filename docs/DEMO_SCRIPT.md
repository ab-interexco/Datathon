# AEGIS – Live demo script (new interface, v1)

> **This is the v1 script** (branch `v1`, the datathon submission). It shows the Anthropic AI suggestion and the online passcode, which V2 removes. For the V2 presentation use [DEMO_SCRIPT_V2.md](DEMO_SCRIPT_V2.md).
>
> **Words changed in V2 (16 December 2026, D-088).** This script keeps the v1 words, because the v1 app shows them. In the V2 app: "Practice results" is **Detection validation** (`/validation`), "Practice data" is **Validation data (known issues)**, "Lock the answers" is **Lock the results**, "Open the answer card and compare" is **Compare with the sealed list**, "Hidden mistakes found" is **Known issues found**, "Alerts that pointed at a hidden mistake" is **Alerts that matched a known issue**, and "Mistake by mistake" is **Result by kind of issue**. In V2 the alert explanations are also shown in French on French screens (D-086). Numbers are unchanged.

Brief §6.4 · owner: tech-writer · 15 December 2026, updated for v1 (sign-in, French, M5, AI suggestion, RV-03, official runs of profile v1.1). The previous Streamlit script is in git history, branch `v0`.

**Time:** the brief (§6.4) gives each programme a **12-minute demonstration + 8 minutes of questions**. Section 1 runs **12 minutes**. Section 2 is a **5-minute short version**. Steps marked ✂ can be skipped if you are late. Confirm the slot length with the organisers.

**Must be shown (brief §6.4):** both datasets, a reviewer decision recorded live, the evidence generated, and a saved run reproduced. Slides alone are not enough.

**One message to repeat:** *an alert is a possible issue, never a confirmed error. AEGIS flags and records; a person decides.* The AI only suggests; a person decides too.

**Words.** The app shows simple words; the jury may know the official ones. Say both the first time, e.g. "the proof folder – the evidence pack". Full list: [GLOSSARY.md](GLOSSARY.md) §2.

## 0. Before the demo (30 minutes before)

| Check | How |
|---|---|
| Official checks present | `.venv\Scripts\python -m aegis list` shows `RUN-20261215-145947-reference-0bb2` (original data, profile v1.1), `RUN-20261215-145950-test-4bf3` (practice data, already locked and compared), `RUN-20261215-150002-reference-6b69` (its replay). The previous v1.0 runs of 14 December are also listed; do not use them in the demo |
| Nothing changed in them | `.venv\Scripts\python -m aegis verify RUN-20261215-145947-reference-0bb2` → intact (22 of 22) |
| Active settings = v1.1 | Settings & changes shows profile v1.1 in use (M5 on). New checks then give 85 alerts on the practice data and 65 on the original data |
| AI key and internet | `secrets.local.env` is in the project folder (README §1.3) and the PC is online. Open any alert on **You decide**: the button **Ask AI for a suggestion** must be active. Try it **once** on a practice check that is not used in the demo. If it says "not available", see section 3 |
| New app running | Double-click `run_app.bat`; the browser opens <http://localhost:8501>. Zoom 110–125%, other tabs closed, window at least 1280 px wide. Run the demo **on the team PC**, not on the online link (the AI is off online) |
| Signed out, English | Click your email in the top bar → **Sign out**, so the demo starts on the sign-in page. Language **EN** |
| Classic app ready (backup) | Double-click `run_app_classic.bat` too and leave it on <http://localhost:8502> in a second tab. Do not record decisions in it during the demo |
| Role | After sign-in, top bar "You are:" = **Production analyst** at the start (you switch to Reviewer live) |
| Terminal ready (backup) | A window in the project folder with the commands of section 4 typed in advance |
| Offline files ready (backup) | `runs\RUN-20261215-145947-reference-0bb2\evidence_v1\report.html` and `runs\RUN-20261215-145950-test-4bf3\evaluation.md` open in browser tabs |
| Team roles | **Driver** (mouse), **Narrator** (talks), **Backup** (terminal, classic app, watches the time) |
| Own file ready (optional own-file step) | Only if you plan the optional "Check your own file" step. On Start a check click **Import new data** → **Download the original data as an example**. Open the downloaded `reference_v1.csv` in **Notepad** (not Excel). Change 2–3 values that are not flagged on the original data, e.g. the line `DE.CREDIT,…,2015-Q2,…`: multiply its value by 3. Save it as `demo_my_file.csv` on the Desktop. Try it once before the demo |

Notes:
- Live checks get new IDs and are recorded with the email you sign in with. Use one clear address, e.g. `jury.demo@<your domain>`, so they are easy to find in "All past checks". Alert IDs do not depend on the check, so a live check shows the same alerts as the official one.
- **Proof folder version 2.** "Close the review and update the proof folder" can be used at any time; it says how many alerts are still undecided (D-058). Close it **after** the AI suggestion, so version 2 also lists the AI log (`ai_suggestions.jsonl`) with its fingerprint.
- "Run it again" on the official original-data check adds a new check and a comparison file to its folder. Nothing is overwritten; "Check the files" then says these files "were added after this version (allowed)".

## 1. The 12-minute demo, minute by minute

Screenshots of each step, in the same order: `docs/screenshots/react/01_start_a_check.png`, `02_things_to_check.png`, `03_alert_detail.png`, `04_you_decide.png`, `05_refused_decision.png`, `06_proof_folder.png`, `07_run_again.png`, `08_practice_results.png`, `12_settings.png` (extra: `09_past_checks.png`, `10_timing_test.png`, `11_trends.png`). The sign-in, French, M5 and AI screens are newer than these screenshots; QA shots of them are listed in [qa/UI_QA_REPORT.md](../qa/UI_QA_REPORT.md) §7.

| Time | Screen (official name) | Do | Say (short) |
|---|---|---|---|
| 0:00–0:45 | **Sign in** → **Start a check** (Run) | On the sign-in page type the demo email, **Continue**. Show the top bar: logos, **EN \| FR**, your email, "You are:". Show the 3 move cards. | "Production lines check data by hand and rebuild proof after the fact. AEGIS finds unusual numbers in public BIS credit data, explains each one in plain words, lets a person decide, and keeps a proof folder anyone can check later. You sign in once with your email; AEGIS writes it into every record. It names you; it is not a password." |
| 0:45–1:45 | Start a check | Click **Practice data** (Test dataset), then **Start the check →**. The 6 steps turn green live: Open the file · Check quality · Find unusual values · Explain · You decide · Save the proof. The card "Your check is ready" shows the counts. Click **Start deciding →**. | "Practice data is a copy of the real data with mistakes hidden on purpose. The list of hidden mistakes is sealed: AEGIS cannot see it. Step 5 is the person's part." |
| 1:45–3:30 | **Things to check** (Alerts) | Read the sentence: 85 alerts on 55 numbers; 22 "Check first", 60 "Check soon", 3 "For info". Point at the grey line "Each alert is a possible issue, not a proven mistake – you decide." Filter **Country = France**, **How important = Check first**. Pick **France · Credit gap · 2020-Q2 · Sudden jump**: the explanation, "How far from normal" (score 11.9, limit 3.5), the chart with the usual range, **"Found in 4 ways"**. Click the chip **Machine learning: unusual mix** (M5): the "For info" alert and the table **What moved this quarter** (four movements, each with its usual range; "Stands out most"). ✂ Click the chip **Unlike other countries** (peers chart). **Clear filters**. | "Here the credit gap jumped 12.9 points in one quarter against a usual 0.1. Four different methods agree. The fourth is new: an isolation forest, a small machine-learning method written in plain numpy. It looks at all of France's movements in the quarter together. Its alerts are only 'For info': extra evidence, never the main reason to act. GDP collapsed in the 2020 lockdown – a person decides that, not AEGIS." |
| 3:30–6:00 | **You decide** (Review) | **Decide on this →** (go back to the Sudden jump alert first if needed). The form is read-only as Production analyst; switch the top bar to **Reviewer**. Click **Ask AI for a suggestion** (10–30 s; talk meanwhile). The card **"AI suggestion – you decide"** shows a status, a draft reason, a confidence and what to check. Click **Use this suggestion**: status and reason are copied into the form. If the status-specific question (e.g. "Why is this movement normal?") is still empty, click **Save my decision** → **refused**, the message appears next to the empty field. Fill it ("COVID lockdown: GDP fell, ratio and gap rose in all 6 countries"), **Save my decision** → "Saved as version 1"; history shows your email. If the AI suggests another status, say "I disagree", choose **Normal movement** yourself and fill the fields. | "The AI – Claude, through the Anthropic API – only drafts. It sees the public numbers of this one alert, no names. Nothing is saved until a person clicks Save, and every required field is still checked: here the form refused an incomplete decision and wrote nothing. The time comes from the server and the reviewer from the sign-in. Every AI call is logged, with what was sent and what we did with it." |
| 6:00–6:30 | You decide, in French | Click **FR** in the top bar: the page is in French; the alert summary stays in English with the tag **"Texte d'origine (anglais)"**. Click **EN** again. | "The screens are in English and French. The alert texts stay in English because they are the fingerprinted official record; translating them would break the proof." |
| 6:30–8:30 | **Proof folder** (Evidence pack) | Back on You decide: **Close the review and update the proof folder** → it shows how many alerts are still undecided, then "version 2 (version 1 is kept unchanged)". On **Proof folder** (v2): the ring, "What's inside" now includes your decision; card **AI suggestions in this check** (RV-03): 1 suggestion, accepted without change or changed, against the limit of 80%. **Check the files** → "✓ Every file matches its fingerprint". Then select **Original data · 15 Dec … · by aegis-lead** (the official reference check). **Run it again** → "✓ Same results: 65 of 65 alerts identical, biggest score difference 0 (limit 1e-9)". ✂ **Open the report**. | "Closing the review writes the decisions and the AI log into a new version of the proof folder; the open alerts stay open. RV-03 watches for rubber-stamping: if people accept AI suggestions unchanged 80% of the time or more, it raises an alert and a second review is advised. Every file has a SHA-256 fingerprint. 'Run it again' reruns the original-data check from its own saved file and settings – including the random forest, which has a fixed seed – and compares alert by alert." |
| *(optional, +1 min)* ✂ | **Start a check → Import new data** (Your own file) | **Only if you are ahead of time at 8:30.** Drag `demo_my_file.csv` onto the box: 1,188 rows, 6 countries, 3 series. **Start the check →**, **Start deciding →**, search the changed quarter (e.g. "2015-Q2", Country = Germany): the changed value now has an alert that the original data does not have. | "You can also check your own file in the same format. AEGIS saves it as a new copy on this PC and runs exactly the same checks. The values we changed are now flagged – as possible issues, for a person to decide." |
| 8:30–10:30 | **Practice results** (Evaluation) | Select your live practice check. **Lock the answers** → "The alerts were locked…". **Open the answer card and compare** → **11 of 11** hidden mistakes found; **25 of 85 (29%)** alerts pointed at a hidden mistake. Open "Mistake by mistake": every kind found. Scroll to "The 60 other alerts": most are in 2020 and 2021. Read the honest line: "With only 11 hidden mistakes, these results show the idea works. They do not prove how it would do on every dataset." | "The alerts are locked with a fingerprint before the answer card is opened, so nothing can be adjusted afterwards. All 11 were found. Precision is 29%, and we say why: 59 of the 60 other alerts are exactly the alerts of the untouched original data – COVID 2020, the 2021 rebound, inflation. They are possible genuine movements, explained in our reference notes. The limits, including the forest's 0.70, were set on the original data only." |
| 10:30–11:30 | **Settings & changes** (Governance) | Switch the top bar to **Control owner**. Show "Key limits" (sudden jump 3.5; "Machine learning: score limit" 0.70), the form **Ask for a change** (do not submit), the change log (a test version v1.2, then v1.1 made active with its reason) and **Go back to an older settings version**. | "Every limit lives in a versioned settings file. A change never edits the current version: it makes a new one, runs a safety test on the original data, and writes who and why in the change log. Switching on the forest was such a step: v1.1, recorded with its reason." |
| 11:30–12:00 | Start a check | Back to the first page. | "One double-click starts it; the same checks run from the command line. For MPIT, a new use case is a new settings file and dataset, not new code. Our limits are written down: the sign-in names people but does not prove who they are, the AI uses an external service for this demo only – a local model is planned – and the reviewer timing test has no human session yet, so we claim no time saving." |

If you add the optional "Check your own file" step, keep **Settings & changes** short (key limits and the change log only) so you still end on time.

✂ **If you have 1–2 extra minutes:** **Trends over time** (Monitoring: alerts per check, proof completeness, decisions) and **Reviewer timing test** (set-up screen: the participant is the signed-in person; say that only a labelled rehearsal exists).

## 2. Five-minute short version

| Time | Do |
|---|---|
| 0:00–1:00 | Sign in → Start a check → **Practice data**, **Start the check →**, watch the 6 steps. |
| 1:00–2:00 | Things to check → **France · Credit gap · 2020-Q2**: explanation, "How far from normal", chart, found in 4 ways; click the **Machine learning: unusual mix** chip ("What moved this quarter"). |
| 2:00–3:15 | **Decide on this →**, role **Reviewer**, ✂ **Ask AI for a suggestion** → **Use this suggestion**; save with a required field empty → refused; fill it → saved as version 1. **Close the review and update the proof folder** → version 2. |
| 3:15–4:00 | Proof folder (v2) → RV-03 card, **Check the files** (all match). Select the official original-data check → **Run it again** → 65 of 65 identical. |
| 4:00–5:00 | Practice results → **Lock the answers** → **Open the answer card and compare** → 11 of 11 found, 25 of 85 (29%), honest note. If short of time, open the official practice check (already compared) instead. |

## 3. If something goes wrong

> **Fallback = the classic app on <http://localhost:8502>** (`run_app_classic.bat`, already open in the second tab). Same data, same runs folder, same results. It has no sign-in, no French and no AI suggestion; it asks for a typed name. Its pages: Home (Run) → 1 Alerts → 2 Review → 3 Evidence → 5 Evaluation → 8 Governance.

| Problem | Do this |
|---|---|
| A live check fails or is slow | In "Check you are looking at", select the official check (Practice data or Original data · by aegis-lead, 15 Dec) and continue. Same alerts. |
| The sign-in page refuses the email | Use a plain address (a–z, digits, `.` `_` `-` before the @; no accents). |
| You are sent back to the sign-in page | The app was restarted or 12 hours passed: sign in again (5 seconds). |
| **Ask AI** says "not available" or "could not be reached", or takes more than 30 s | Do not wait. Say: "The AI is optional; the person decides anyway." Choose **Normal movement** yourself and continue: the refused-then-saved decision is the part the brief requires. RV-03 then shows "No decision has been saved after an AI suggestion yet". |
| The AI suggests something odd | Good moment: click **Ignore** (or change the status) and say "this is why a person decides; RV-03 counts how often we keep suggestions unchanged". |
| The page says "AEGIS is not answering" | The black window of `run_app.bat` was closed. Start it again (10 seconds), sign in again and refresh, or switch to the classic tab. |
| A check stays "Running" after a restart | The app was stopped during the check (jobs are kept in memory). Use the official check; do not wait. |
| Lock / compare misbehaves | Select the official practice check `RUN-20261215-145950-test-4bf3` on Practice results (already locked and compared), or show `evaluation.md` in its browser tab. |
| "Run it again" misbehaves | Show the saved comparison: the Proof folder of the official original-data check says "Last time: same results"; or `runs\RUN-20261215-145947-reference-0bb2\replay_RUN-20261215-150002-reference-6b69.json`. |
| French switch misbehaves | Skip it; say the screens are translated and the engine texts stay in English. |
| Port 8501 busy | AEGIS is already open in another window: use <http://localhost:8501>, or close the other window and start again. |
| The new app does not start at all | Switch to the classic app (8502). If both fail, Backup runs the terminal commands of section 4 and shows `report.html` and `evaluation.md` from the open tabs (they work offline). |
| Laptop fails | Second laptop with the project set up (`setup.bat` done, `aegis list` checked; the AI key file is optional there). Last resort: the online link if it is running (no AI, editing needs the team passcode), or the screenshots `docs/screenshots/react/01_start_a_check.png` … `12_settings.png` (taken during the build; their run IDs and counts may differ from the official runs; say so). |
| The optional own-file step fails | Skip it and go on to Practice results; it is optional. Say: "AEGIS refused the file and said why; that is the expected behaviour for a file that does not match." |
| A question we cannot answer | "We have not tested that; it is listed in LIMITATIONS.md" – only if true; otherwise say we will check. |

## 4. Backup commands (terminal, project folder)

```bat
.venv\Scripts\python -m aegis list
.venv\Scripts\python -m aegis run --dataset reference --run-by jury-demo
.venv\Scripts\python -m aegis verify RUN-20261215-145947-reference-0bb2
.venv\Scripts\python -m aegis replay RUN-20261215-145947-reference-0bb2
.venv\Scripts\python -m aegis run --dataset test --run-by jury-demo
.venv\Scripts\python -m aegis freeze <new test run_id>
.venv\Scripts\python -m aegis evaluate <new test run_id>
.venv\Scripts\python -m aegis reviewer-time
```

## 5. Likely jury questions – short answers

| Question | Short answer |
|---|---|
| How do you know detection never saw the answers? | The answer card (error register) sits in `data/sealed/`. Only `aegis/evaluation/` may read it; an automated test scans the rest of the code, the classic app and the web API for any path to it (`tests/test_sealing.py`). The alerts are locked with a fingerprint before comparison, and the comparison refuses an unlocked or changed check. |
| Did you tune limits on the hidden mistakes? | No. Limits were set on the untouched original data only, including the forest's 0.70. Recall was 11 of 11 at the first comparison with profile v1.0 and again with v1.1; nothing was changed afterwards (D-034, D-067). |
| Precision is only 29%. Why? | 59 of the 60 other alerts have exactly the same IDs as alerts on the untouched original data: COVID 2020, the 2021 rebound, inflation. They are possible genuine movements, explained in `REFERENCE_RUN_NOTES.md`. The 60th is a "For info" forest alert. |
| Why these methods? Is there machine learning? | The brief asks for at least 3 methods including one rule. We have rules (M0, M1), a robust z-score (M2), a change-point method (M3), a peer comparison (M4) and, since profile v1.1, an isolation forest (M5). M5 is written in numpy (scikit-learn is blocked on our PC), seeded, so replay is bit-identical. |
| Why 0.70 for the forest? | A score of 0.70 means the quarter was isolated about twice as fast as an ordinary one. On the original data that gives 4 alerts out of 390 quarters, the same 4 with three different seeds, and they make economic sense. It is a reasoned choice, not a statistical guarantee; it is a setting, changed only through a new profile version (METHODS.md §5b). |
| What did the forest add? | On the original data 4 "For info" alerts; one is new: Spain, credit −4.5% in 2012-Q4, a quarter the other methods cannot score because they need 12 quarters of history. On the practice data it confirmed 1 of the 2 level shifts that the other methods also found. |
| Does the AI decide? | No. It drafts a status and reason, labelled "AI suggestion – you decide". A person saves every decision, with every required field. Detection, explanations, scores and replay never use it. |
| Does data leave the PC? | Only when a reviewer clicks "Ask AI": the public BIS numbers of that one alert go to the Anthropic API, no names. The user allowed this for the demo only; a local model is planned for v2 (ROADMAP_V2.md). Everything else runs on the PC. |
| What is RV-03? | A control on the AI: the share of suggestions accepted without any change. At 80% or more it shows an alert: people may be rubber-stamping, and a second review is advised. |
| Is the AI answer reproducible? | Not exactly; that is why it is not part of the alert record. Every call is logged in `ai_suggestions.jsonl` (what was sent, the full answer, the model, what the person did), and the log goes into the next proof folder version with its fingerprint. |
| Is the sign-in secure? | It is identification, not authentication: no password, anyone can type any email. It gives every record a name and removes the "type your name" fields. Real sign-on would be needed for production (LIMITATIONS.md §7.3). |
| Why are alert texts in English in French mode? | They are the official, fingerprinted record. Translating them would change the files and break the replay and integrity check. The screens around them are translated, and the tag "Texte d'origine (anglais)" says so. |
| What if a file in the proof folder is changed? | "Check nothing was changed" (`aegis verify`) recalculates every SHA-256 and names the changed or missing files. Logs that only grow (decisions, AI log) may get new lines; any change to an earlier line is reported. A missing essential item makes the folder Incomplete and raises an evidence-gap alert. |
| What exactly does "Run it again" compare? | It reruns stages 1–4 from the file and settings saved inside the check, then compares alert IDs (must be identical) and each score (difference at most 1e-9). Result: 65 of 65 identical, difference 0. |
| Is the explanation written by an AI model? | No. Summaries come from fixed templates per reason, filled only with the method's own numbers. A control (EX-01) checks that the numbers quoted equal the alert's score and limit. |
| Who can record a decision? | Only the Reviewer role, signed in; only the Control owner can change settings. The web API enforces both. Anyone can choose a role, so this prevents mistakes, not misuse. |
| Can I check my own data? | Yes, with **Import new data**: a CSV file in the same format. It is saved as a new copy in `data/imported/`, stays on this PC and gets the same checks and proof folder. Another kind of data needs a new settings profile (README §9). |
| Can the jury try it? | Yes, on the online link: anyone can look; changes need the team passcode and a sign-in; the AI and settings changes are off there; the answer key is not on that server. |
| How long is the proof kept? | 5 years, an assumption set in the settings file and written in every check; to be confirmed with SG. AEGIS records it but deletes nothing. |
| Does the explained format save reviewer time? | Not measured yet. Only a labelled tool rehearsal ran; we claim no saving until real reviewers are timed with the Reviewer timing test. |
| How would MPIT add a new use case? | New dataset in the same tidy format, a new settings (profile) file, a new app-settings file. The code stays the same. Steps in README §9. |
| What happens if the data file is corrupted? | The load controls fail, the check stops at step 1, and the proof folder is still written, marked Incomplete with an evidence-gap alert. |
| What comes next? | v2: a local AI model instead of the external API, a control classifier from the team's model pack (kept outside the repository), and HR, finance and regulatory controls (ROADMAP_V2.md). |
