# AEGIS MVP – Anomaly Explanation, Governance, Integrity & Surveillance

AEGIS is a small application that checks a saved, public BIS credit dataset (BIS = Bank for International Settlements).
It loads the data, checks its quality, and finds unusual values with several methods (rules, simple statistics and, since profile v1.1, a small machine-learning method called an isolation forest).
It explains every alert in at most 80 plain words and lets a person record a review decision. (v1 only: an optional AI assistant can suggest a decision; removed in V2.) The person always decides.
For every check it writes a **proof folder** (official name: evidence pack): all inputs, settings, results and decisions, each with a SHA-256 fingerprint, so the check can be verified and run again later.
**An alert is a possible issue that needs review, never a confirmed error.** AEGIS flags and records; a person decides.

## AEGIS V2 (branch `v2`, 15–16 December 2026)

V2 builds on v1 (the datathon submission, branch `v1`). Everything below this section describes v1 unless it says otherwise. Decisions: [docs/DECISIONS.md](docs/DECISIONS.md) D-074 to D-089.

- **Experimental model opinion – for information only.** On an alert, **Ask the models** asks the team's own model service, which runs on the team's OVH server and is used as an API (a web service that programs call). One XGBoost model (a decision-tree method) says whether the movement is **Plausible / Doubtful / Implausible**. A language model, XLM-RoBERTa, sorts the alert text over 31 controls; under 50 % it says "the model is unsure". On **Start a check**, a second XGBoost model says whether the amount of data is **Stable / Drifting / Broken**. The models are called only on a click, never by the browser. Every call is logged in `model_opinions.jsonl` (append-only) in the proof folder. The opinion **changes no score, importance, alert ID or evaluation**. It stays experimental because the models' training data is not yet documented. Measured on 15 December: plausibility 77 ms, volume 15 ms, controls 185 ms. Tested live on the #1 alert of the official validation run (`AN07-FR-CREDIT-2016Q1-M1`): Implausible 99.6 %; control sorter DT-01 27.8 %, so "the model is unsure" (on another alert it was 19 %). Details: [docs/API.md](docs/API.md) §14.
- **Language model opinion (Ministral) – experimental, for information only.** On an alert, a third opinion comes from the team's own fine-tuned language model (`aegis-ministral:v2`, a Ministral 8B model on the team's GPU server). It says which control applies and what the reviewer should do. It runs only on a click, in the background (D-084). Since settings v1.3 it also answers on the validation data (known issues); its answer is never read by the comparison with the sealed list (D-085). **It answers in the screen's language (D-087):** the app sends the screen language with each question. The model was trained in French and English, with a system prompt (instructions) in each language. In French the server uses the French one built into the model; in English the app sends the English one with the question, exactly as used in training (settings [config/model_service_settings_v1.4.yaml](config/model_service_settings_v1.4.yaml)). Measured on the team's GPU server: about 48 s in French and about 62 s in English (slower when called from Render). The language asked is logged in `model_opinions.jsonl`. The name of the control it chose is shown in the screen's language. Its answer names a control and gives that control's standard definition, an illustrative example and a standard action; it is not specific to the alert. How it was trained (synthetic bilingual examples, small benchmark): [docs/METHODS.md](docs/METHODS.md) §11.1; the training notebooks are in [models/training/](models/training/) (saved without outputs; results not re-run here). Details: [docs/API.md](docs/API.md) §14.
- **Detection validation** (French: "Validation de la détection", address `/validation`; the old address `/practice` still works). This page was called "Practice results". It shows how well AEGIS finds known issues (D-088). AEGIS is tested on a copy of the data that contains 11 known, recorded issues. Their list is sealed (the **sealed list of known issues**, official name: sealed error register): AEGIS searches without seeing it. Once the results are locked, the list is opened and compared: issues found, missed, precision and recall. The page opens on the **Validation result** panel. Official result, unchanged: **Known issues found 11 of 11, recall 100 %, precision 29 %** (25 of 85 alerts matched a known issue; [evaluation.md](runs/RUN-20261215-145950-test-4bf3/evaluation.md)). The data set is now called **Validation data (known issues)**; in files and on the command line it keeps the key `test`, and `aegis freeze` / `aegis evaluate` are unchanged (§4.3).
- **French alert explanations and control names (D-086).** In French, the screens show a French version of each alert explanation and the French names of the controls (the team's list, the same one Ministral uses: for example DT-01 "Variation inhabituelle", DT-03 "Cohérence entre séries"). The French text is built when the screen asks for it, from the saved alert values (settings [config/french_texts_v1.0.yaml](config/french_texts_v1.0.yaml), module [aegis/pipeline/explain_fr.py](aegis/pipeline/explain_fr.py)). It is never saved. The official English text stays unchanged in the proof folder and can be opened under the French text ("Voir le texte officiel (anglais)…"). Old checks get French too.
- **Import the BIS downloads directly (D-089).** **Import new data** also accepts the files downloaded from the BIS data portal: `WS_TC` (credit) and `WS_CREDIT_GAP` (credit gap), as `.zip` or `.csv`, several in one import. AEGIS converts them to its own 7-column format with the active profile's rules (series, countries, quarters) and saves the result as a new imported file, with the names and fingerprints of the source files (§1.1).
- **No external AI provider.** The Anthropic AI assistant of v1 is removed (D-075). RV-03 is "Not active" again. Ministral and the other models run on the team's own servers.
- **Accounts and roles.** The superadmin is `admin@societe-generale.fr`. An admin adds `@societe-generale.fr` people with roles (viewer, reviewer, analyst, approver, admin) in **Settings → Access management** ("Gestion d'accès" in French), and can deactivate or delete them (D-081); the record of who did what is kept for audit. People sign in by typing their email; there is no password. Settings changes need **four eyes**: the person who asks cannot approve. **Known risk:** this is identification, not proof of identity. Anyone who types an allowed email, the superadmin's included, is signed in as that person ([docs/LIMITATIONS.md](docs/LIMITATIONS.md) §0, [docs/API.md](docs/API.md) §15).
- **Online, at no cost.** Live at <https://aegis-v2-vys8.onrender.com>, on the Render free plan, with its data in a Neon free database (both in Frankfurt, D-082, D-083), so the app runs without a laptop. The free plan sleeps after 15 minutes without visits; the first visit then takes about 1 minute. The models stay on the team's own server and are called as an API. Setup: [render.yaml](render.yaml). Another option, never run: Docker + Caddy on the team's VPS ([docs/DEPLOY_V2.md](docs/DEPLOY_V2.md)).
- **Scaling up: cost and risks.** What AEGIS would cost for 20 or 200 production lines, and the risk register, updated for V2: [docs/SCALABILITY_FINANCE_RISKS.md](docs/SCALABILITY_FINANCE_RISKS.md) (by Ann Yebe Ollomo; settings `config/scalability_cost_model_v1.1.yaml`).
- **Presentation:** [docs/DEMO_SCRIPT_V2.md](docs/DEMO_SCRIPT_V2.md) (about 10 minutes). Screenshots: [docs/screenshots/react/v2/](docs/screenshots/react/v2/). What is done and what is next: [docs/ROADMAP_V2.md](docs/ROADMAP_V2.md).

On the team PC, V2 starts the same way as v1 (`run_app.bat`). Sign in as `admin@societe-generale.fr` the first time, then add people in Access management. The model opinion needs the line `AEGIS_MODEL_API_KEY=…` in the git-ignored file `secrets.local.env`.

Built by the MBA Big Data & AI team (SG GSC × MBA ESG datathon, December 2026). Requirements: [docs/02_SRS.md](docs/02_SRS.md). Design: [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md). New interface: [docs/05_UI_REDESIGN.md](docs/05_UI_REDESIGN.md). What comes next: [docs/ROADMAP_V2.md](docs/ROADMAP_V2.md).

**What is new in v1 (15 December 2026):**
- **M5 isolation forest** – a fifth detection method that flags a quarter whose movements, taken together, are unusual for that country. Its alerts are "For info" (Low). On in profile v1.1, the active settings ([docs/METHODS.md](docs/METHODS.md) §5b, D-067).
- **Sign in with your email** – the app asks once who you are and records that email in every decision ([§1.2](#12-sign-in-with-your-email), D-065, D-069).
- **French** – an EN | FR switch in the top bar ([§1.4](#14-french), D-066).
- **AI reviewer assistant** (v1 only, removed in V2) – "Ask AI for a suggestion" on You decide; needs your own API key file ([§1.3](#13-ai-suggestion-for-reviewers-optional), D-070, D-071).
- **Online demo** (v1; in V2 accounts replace the passcode) – a public, passcode-protected copy of the app ([§1.5](#15-online-demo), D-063, D-064).
- **New official runs** with profile v1.1 ([§11](#11-official-runs)).

---

## Start the app

**First time only:** install Python and double-click `setup.bat` (see [§3 Setup](#3-setup-on-windows-from-zero)).

**Every time:**

1. Double-click **`run_app.bat`** in the project folder.
2. A black window opens and says `Starting AEGIS ...`. Keep it open while you use AEGIS.
3. Your browser opens <http://localhost:8501> by itself (wait a few seconds). If it does not, type that address in the browser.
4. **Sign in:** type your work email and click **Continue** ([§1.2](#12-sign-in-with-your-email)). No password. AEGIS then shows the first page.
5. To stop AEGIS, press **Ctrl+C** in the black window, or close it.

You do **not** need Node.js (a tool for building web pages). The interface is already built and saved in `web/dist` ([docs/DECISIONS.md](docs/DECISIONS.md) D-040).

Other ways to start the same app:
- **VS Code:** press **Ctrl+Shift+B** (task "AEGIS: start the app"), or press **F5** and choose "AEGIS app (React + API)".
- **Terminal** (in the project folder): `.venv\Scripts\python -m api` (or `.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8501`).

**Classic app (fallback).** The first interface, built with Streamlit (a Python library for web pages), still works. Double-click **`run_app_classic.bat`**; it opens <http://localhost:8502>. In VS Code: task "AEGIS: start the classic app (Streamlit)". Both apps read and write the same `runs\` folder. If Streamlit asks for an email address in the window the first time, just press **Enter**; nothing is sent (its usage statistics are switched off in [.streamlit/config.toml](.streamlit/config.toml), D-032). Use one app at a time when you record decisions.

**If the port is busy** ("address already in use"): AEGIS is probably already running in another window. Open <http://localhost:8501> (or 8502 for the classic app), or close the other window first and start again.

**Only this PC can open the app.** It listens on `127.0.0.1` (this computer) only and refuses requests addressed to any other name ([docs/API.md](docs/API.md) §1, D-037, D-043). The email sign-in names you in the records; it does not check who you are (no password; [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.1 and §7.3). **What leaves the PC (V2):** nothing, except when a signed-in reviewer, analyst or admin clicks **Ask the models**. Then AEGIS's server sends public BIS-derived numbers and the AEGIS alert text to the team's own model service. **v1:** nothing, except when a reviewer clicks **Ask AI for a suggestion**. Then the public BIS numbers of that one alert and its earlier decisions (no names, no emails) are sent to the Anthropic API ([§1.3](#13-ai-suggestion-for-reviewers-optional)). Detection, explanations, scores and the proof folder never use an AI model. The fonts are stored locally.

---

## 1. What you see

The app follows **3 moves**: AEGIS finds → you decide → AEGIS proves. The menu on the left shows them as 4 steps, then a "More" list. Each page shows a simple name first; the official name stays in small grey text and in all saved files. The full word list is in [docs/GLOSSARY.md](docs/GLOSSARY.md) §2. Things to check and You decide carry a short grey reminder: "Each alert is a possible issue, not a proven mistake – you decide." (D-057).

**Top bar.** (V2: there is no role selector; your roles come from your account, given by an admin.) The AEGIS and Société Générale logos, the **EN | FR** language switch, the email you signed in with (click it for **Sign out**), and "You are:" with a role selector. Your role decides what you can do: only a **Reviewer** can save decisions; only a **Control owner** can change settings. Other roles see those forms read-only. The role is a separate choice from the sign-in: your email says who you are, the role says which job you are doing now.

| Menu item (official term) | Address | What you do there | Screenshot |
|---|---|---|---|
| 1 **Start a check** (Run) | `/` | Choose **Original data** (Reference dataset: the real BIS numbers, untouched) or **Validation data (known issues)** (Test dataset: a copy of the original data with a sealed list of known issues, to measure how well AEGIS finds them), or **Your own file** (Imported dataset, §1.1). Click **Start the check →** (your sign-in email is recorded as "run by") and watch the 6 steps live: Open the file · Check quality · Find unusual values · Explain · You decide · Save the proof. The card "Your last check" shows the counts, then **Start deciding →** or **Open the proof folder**. | [01_start_a_check](docs/screenshots/react/01_start_a_check.png) |
| 2 **Things to check** (Alerts) | `/alerts` | The ranked list, most important first: **Check first / Check soon / For info** (High / Medium / Low). Filter by text, country, quarter, importance, "Found by" (including **Machine learning: unusual mix**, method M5) and your decision. Pick a row: the panel on the right shows AEGIS's explanation, "How far from normal" (score against the limit), a chart of the number over time with the usual range, and "Found in N ways". For an M5 alert it also shows the table **What moved this quarter** (the four movements, each with its usual range, and the one that stands out most). **Download the whole list (CSV)**. | [02_things_to_check](docs/screenshots/react/02_things_to_check.png), [03_alert_detail](docs/screenshots/react/03_alert_detail.png) |
| 3 **You decide** (Review) | `/decide/<alert ID>` | Choose one of 4 answers: **Real problem** (Confirmed anomaly), **Normal movement** (Expected movement), **False alarm** (False positive), **Decide later** (Deferred). The questions each answer needs appear; an incomplete decision is refused with a message next to each missing field. Optional (v1 only): **Ask AI for a suggestion** (§1.3). V2: **Ask the models** in the alert panel gives an experimental opinion, for information only. **Save my decision** (your sign-in email is recorded as the reviewer), see the decision history, **Next alert →**. **Close the review and update the proof folder** at any time; it says how many alerts are still undecided, then builds proof folder version 2 (version 1 is kept; D-058). | [04_you_decide](docs/screenshots/react/04_you_decide.png), [05_refused_decision](docs/screenshots/react/05_refused_decision.png) |
| 4 **Proof folder** (Evidence pack) | `/proof` | How complete the folder is (Complete / Incomplete), what is missing, "What's inside" (10 parts). **Check nothing was changed** (Verify integrity) and **Run it again and compare** (Replay). **Open the report**, **Download the proof folder**, choose the version (v1, v2…), and "For auditors": controls, files and fingerprints. The card **AI suggestions in this check** shows control RV-03 (§1.3). | [06_proof_folder](docs/screenshots/react/06_proof_folder.png), [07_run_again](docs/screenshots/react/07_run_again.png) |
| More · **Detection validation** (Evaluation; FR "Validation de la détection") | `/validation` (old address `/practice` still works) | Only for checks on the validation data. Opens on the **Validation result** panel: **Known issues found** (e.g. 11 of 11), **Recall**, **Precision**. Then **Lock the results** (Freeze) and **Compare with the sealed list** (Evaluate), **Result by kind of issue**, and the other alerts with an honest note. | [validation_en_1280](docs/screenshots/react/validation_en_1280.png), French [validation_fr_1280](docs/screenshots/react/validation_fr_1280.png) (old: [08_practice_results](docs/screenshots/react/08_practice_results.png), before the renaming) |
| More · **All past checks** (Runs) | `/checks` | Every check, newest first, with search and filters. Open one to work on it. | [09_past_checks](docs/screenshots/react/09_past_checks.png) |
| More · **Reviewer timing test** (Reviewer-time test) | `/timing-test` | Set up a timed test (10–20 alerts, one reviewer = the signed-in person, order A→B or B→A, label "Real test" or "Rehearsal"), decide in format A (bare list) and format B (explained cards), read the results (typical time per format, same decision in both formats). See [docs/REVIEWER_TIME_TEST.md](docs/REVIEWER_TIME_TEST.md). | [10_timing_test](docs/screenshots/react/10_timing_test.png) |
| More · **Trends over time** (Monitoring) | `/trends` | Alerts per check by importance, proof folder completeness, decisions made, detection validation results, limits in use. In the chart legend, (O) = original data and (V) = validation data. | [11_trends](docs/screenshots/react/11_trends.png) |
| More · **Settings & changes** (Governance) | `/settings` | The settings in use, key limits, **Ask for a change** (safety test, then a new version), **Go back to an older settings version**, the change log and the control catalogue. Control owner only for changes. | [12_settings](docs/screenshots/react/12_settings.png) |

The selector "Check you are looking at" (on Things to check, Proof folder and Detection validation) switches the check for the whole app. All screenshots are in [docs/screenshots/react/](docs/screenshots/react/). There are 15 numbered screenshots: 01 to 12 follow the menu; [13_narrow_390](docs/screenshots/react/13_narrow_390.png) shows a phone-size window; [14_import_data](docs/screenshots/react/14_import_data.png) and [15_import_result](docs/screenshots/react/15_import_result.png) show "Check your own file" (§1.1). Files starting with B1…B7 are working shots from the build batches. Screenshots of the classic app are in [docs/screenshots/](docs/screenshots/).

**Classic page → new page:** Home → Start a check · 1 Alerts → Things to check · 2 Review → You decide · 3 Evidence → Proof folder · 4 Runs → All past checks · 5 Evaluation → Detection validation · 6 Reviewer time test → Reviewer timing test · 7 Monitoring → Trends over time · 8 Governance → Settings & changes. Every action of the classic app has an equivalent in the new app ([docs/API.md](docs/API.md) §9).

### 1.1 Check your own file ("Import new data")

You can also check a CSV file of your own (CSV = a plain text table, one row per line, values separated by commas). This was added at the user's request ([docs/DECISIONS.md](docs/DECISIONS.md) D-060, D-061, D-062). It works in the new app only.

**Where.** On **Start a check**, click the button **Import new data** (top right), or choose the third card **Your own file** (official term: imported dataset) in "Start a new check". The same button is on **All past checks**. Screenshot: [14_import_data](docs/screenshots/react/14_import_data.png).

**What the file must look like.** The same format as the original data:
- the 7 columns `series_id, country, series, source_dataset, unit, period, value` (meaning of each: [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) §4);
- one row per country, series and quarter (for example `2024-Q1`);
- the same countries (France, Germany, Italy, Spain, United Kingdom, United States), the same series (Credit, Credit ÷ GDP, Credit gap) and the same quarters (2010-Q1 to 2026-Q2) as the original data, so 1,188 rows;
- a `.csv` file, at most 10 MB, saved as UTF-8 text (UTF-8 = the usual way to store text; in Excel choose "CSV UTF-8"). These limits are in [config/import_settings_v1.1.yaml](config/import_settings_v1.1.yaml) (V2 default; v1.0 is kept).

**Files downloaded from the BIS data portal (V2, D-089).** You can also import the BIS files exactly as you downloaded them: `WS_TC` (credit to the non-financial sector) and `WS_CREDIT_GAP` (credit-to-GDP gap), as `.zip` or `.csv`, up to **4 files in one import**. AEGIS converts them to the 7-column format above with the rules of the active profile: the same series filters, countries and quarter window as the original data. These rules live in one place, [aegis/data/bis_flat.py](aegis/data/bis_flat.py) (converter v1.0), which `scripts/build_reference.py` also uses. Proof: importing the two original BIS zips with profile v1.0 gives a file **byte-identical** to `reference_v1.csv` (1,188 rows kept of 214,284 read; `tests/test_import_bis.py::test_both_zips_give_exactly_the_reference_file`). AEGIS reads the files line by line: the 75 MB `WS_TC` file takes about 1.9 s and about 2 MB of memory at most.
- **Limits** ([config/import_settings_v1.1.yaml](config/import_settings_v1.1.yaml), the default; v1.0 is kept): 20 MB per zip, 150 MB once unzipped, 100 MB per BIS csv, 10 files inside a zip; an AEGIS-format csv stays at 10 MB and must be imported on its own.
- **What is kept.** The uploaded BIS files themselves are **not kept**. AEGIS saves only the converted file, as a new import, and its `.meta.json`: the original file names, their SHA-256 fingerprints, rows read and kept, and the converter and profile versions.
- **Only `WS_TC`?** The check still runs, with a note: "Only credit and ratio series were found; the credit gap (WS_CREDIT_GAP) was not included."
- **Refused with a plain message:** a file in neither format ("This file is neither the AEGIS format nor a BIS download. Use the template, or the CSV/ZIP file downloaded from the BIS data portal (WS_TC or WS_CREDIT_GAP).") and a file with semicolons (`;`) between values, as French Excel saves it ("This file uses ';' as separator. Save it as 'CSV UTF-8 (comma delimited)' or use the template."). Such a file may use commas for decimals, so reading it anyway could silently change values.

Details: [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) §2.1, [docs/API.md](docs/API.md) §10.

Two buttons help you: **Download a template** (the column names and 3 example rows) and **Download the original data as an example** (the public BIS file `reference_v1.csv`, unchanged). The validation data and the sealed list of known issues can never be downloaded (D-062).

**Steps.** Drag your file onto the box or click **Choose a file**. AEGIS shows a summary: rows, countries, series, first and last quarter, the saved name and its SHA-256 fingerprint. Click **Start the check →** (your sign-in email is recorded as the uploader). The check then runs the same 6 steps as for the original data: the same checks and methods, the same kind of alerts and proof folder, the same "Run it again". Screenshot: [15_import_result](docs/screenshots/react/15_import_result.png). Proof: `tests/test_api_imports.py::test_D060_renamed_reference_copy_same_61_alerts_and_saved_bytes` (a renamed copy of the original data gives the same alerts as the original data, 61 with profile v1.0) and `test_D060_edited_values_give_new_alerts` (a changed value gives a new alert).

**Where the file goes.**
- AEGIS saves your file, byte for byte, as a **new copy** in `data\imported\<name>_<date-time>.csv`, with a small `.meta.json` file next to it (fingerprint, rows, columns, original name, who uploaded it, when). An existing file is **never overwritten**: two uploads with the same name get two copies.
- Like every check, a check of your file also keeps a copy of it in its own proof folder (`runs\<run_id>\input\`), so it can be run again later.
- The file **stays on this PC**. Nothing is sent anywhere.
- `data\imported\` is ignored by git (`.gitignore`), so your files are **not pushed** to the shared repository by accident (D-061). The same is true for run folders other than the six committed official runs (three made with profile v1.1 on 15 December and the three previous ones made with v1.0, §11).
- `data\raw\` and the folder of the sealed list of known issues (`data\sealed\`) are never touched.

**If the file is short or different.** AEGIS does not refuse a file just because it differs. It uses its normal checks and tells you:
- **Fewer or more rows than expected:** the load check LD-04 (row count) gives a warning, for example "5 rows received, 1188 expected". An amber note on Start a check says "Your file has 5 rows; AEGIS expected 1,188 (6 countries × 3 series × 66 quarters)" ([B7_import_rows_note](docs/screenshots/react/B7_import_rows_note.png)). Missing quarters can then show up as many alerts.
- **Rows for other countries, series or quarters:** the quality check DQ-01 sets these rows aside with a warning, and the check goes on with the rest.
- **More than 20% of the rows set aside:** the check stops with the status FAILED_QUALITY and AEGIS's own message (limit `stop_if_excluded_pct_above: 20` in the profile).
- **Wrong file type, empty file, file over 10 MB, not UTF-8, missing column:** the file is refused before any check, with a message next to the field ([B7_import_refused](docs/screenshots/react/B7_import_refused.png)).
- **Detection validation** ("Lock the results", "Compare with the sealed list") is not available for your own file: there is no sealed list of known issues for it (D-061).

Limits of this feature: [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.2. Web API: [docs/API.md](docs/API.md) §10.

### 1.2 Sign in with your email

The first time you open the app, the **Sign in** page asks for your **work email** (for example `name@company.com`). Click **Continue**. Every page then knows who you are: you are never asked for your name again. The email is written as "run by", "reviewer", "frozen by", "uploaded by", timing-test participant and settings requester in the saved records ([docs/DECISIONS.md](docs/DECISIONS.md) D-065, D-069).

- **It names you; it does not prove who you are.** There is no password and no email is sent. Anyone could type any address. This is *identification*, not *authentication* (proof of identity). See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.3.
- **Plain work emails only:** letters a–z, digits and `. _ % + -` before the @, a normal domain after it. Accents and other special characters are refused with a message (defect D-21).
- **How long it lasts:** 12 hours ([config/identity_settings_v1.0.yaml](config/identity_settings_v1.0.yaml)). On this PC you also sign in again after restarting `run_app.bat`, unless the environment variable `AEGIS_SESSION_SECRET` is set.
- **Sign out:** click your email in the top bar → **Sign out**. Use it when another person takes over the PC (for example in the reviewer timing test).
- **Online** (§1.5), other people's emails are masked, e.g. `a***@interexco.fr`; you see your own in full.
- The classic Streamlit app has no sign-in: it still asks for a typed name or ID.

### 1.3 AI suggestion for reviewers (optional) – v1 only

> **Removed in V2 (D-075).** V2 calls no external AI provider and RV-03 is "Not active". The experimental model opinion does not replace it: it proposes no decision. This section describes v1 only.

On **You decide**, a reviewer can click **Ask AI for a suggestion**. AEGIS sends the public BIS numbers of that one alert (and its earlier decisions, without names or emails) to **Claude Opus 5.5** through the Anthropic API (API = a web service that programs call). The answer appears in a card labelled **"AI suggestion – you decide"**: a suggested status, a draft reason (at most 60 words), a confidence (low, medium, high) and up to 3 things to check. Then:

- **Use this suggestion** copies the status and reason into the form. You can still change them. Nothing is saved until **you** click **Save my decision** (every required field is still checked).
- **Ignore** closes the card and records that the suggestion was rejected.

**The AI only suggests; a person decides.** Detection, alerts, scores, explanations and replay never use the AI. Every call is written to `runs\<run_id>\ai_suggestions.jsonl` (an append-only log: lines are only added, never changed): the exact text sent, the full answer, the model, and whether the person accepted it unchanged, edited it or rejected it ([docs/EVIDENCE_FIELDS.md](docs/EVIDENCE_FIELDS.md) §2, D-070, D-071). **Close the review** adds this log, with its fingerprint, to the next proof folder version.

**RV-03 – watch for rubber-stamping.** On **Proof folder**, the card **AI suggestions in this check** counts the suggestions that were accepted without any change. If that share reaches **80%** or more (setting in `config/ai_assist_settings_v1.0.yaml`, v1 only), control RV-03 shows **ALERT**: people may be approving suggestions without checking, and a second review is advised.

**Why this is allowed.** CLAUDE.md rule 1 says "no LLM calls on data" (LLM = large language model, an AI that writes text). The user relaxed that rule **for this feature only**, for the demo (D-070). The data sent is public BIS data. A later version is planned to use a local model instead ([docs/ROADMAP_V2.md](docs/ROADMAP_V2.md)).

**Set it up (once per PC):**
1. Get an API key from your Anthropic account (Anthropic Console → API keys). It is a long text starting with `sk-ant-`. Treat it like a password.
2. Open **Notepad**. Type exactly one line, with your key after the `=` and no spaces or quotes:
   ```
   ANTHROPIC_API_KEY=sk-ant-...your key...
   ```
3. **File → Save as.** Go to the project folder (e.g. `C:\Users\PC\Desktop\Datathon`). Set **Save as type** to **All files (\*.\*)**, type the file name **`secrets.local.env`**, encoding **UTF-8**, and click **Save**. (With "Text documents" Notepad would add `.txt` and AEGIS would not find the file.)
4. Restart `run_app.bat`. On **You decide** the button **Ask AI for a suggestion** is now active. Without the file it says "AI suggestions are not available on this server."

Instead of the file you can set the environment variable `ANTHROPIC_API_KEY`; the variable wins over the file. **Never commit, email or paste the key anywhere.** `secrets.local.env` is listed in `.gitignore` and `.dockerignore`, so git and the online image leave it out; leave it out of any zip you submit too. Each suggestion costs roughly 1 US cent of API credit (team estimate; it depends on Anthropic's prices). The assistant is **switched off on the online demo**. Messages if something goes wrong: [docs/API.md](docs/API.md) §13.

### 1.4 French

Click **FR** in the top bar (or on the sign-in page) to see the app in French; **EN** goes back. The choice is kept by your browser. Screens, buttons, help texts and fixed messages are translated (about 760 texts). **The files of the proof folder stay in English**: they are the official, fingerprinted record written by the engine, and translating them would break the fingerprints and the replay (D-066).

**V2: French alert explanations and control names (D-086).** In French, each alert explanation is shown in French, with French numbers and quarters (for example "T1 2016", "+28,13 %"), and every control has its French name, the team's own list, the same one the Ministral model uses (for example DT-01 "Variation inhabituelle", DT-03 "Cohérence entre séries"). This French text is a **display translation**: AEGIS builds it each time a screen asks for it, from the values saved with the alert, using fixed sentence templates in [config/french_texts_v1.0.yaml](config/french_texts_v1.0.yaml) ([aegis/pipeline/explain_fr.py](aegis/pipeline/explain_fr.py)). It is never written to a file. The official English explanation stays unchanged in the proof folder; under the French text, **"Voir le texte officiel (anglais), tel qu'enregistré dans le dossier de preuves"** opens it. Checks made before this change get French too. If the French settings file is missing, the screen shows the English text. Tests: `tests/test_explain_fr.py`. The classic Streamlit app is English only.

### 1.5 Online demo

> **V2:** the team passcode and "anyone can look" are replaced by accounts and roles. Every page needs a sign-in. The model opinion works online for people with the permission to ask, and settings changes are allowed online with four-eyes approval (D-080; they are reset at the next rebuild of the server). "Compare with the sealed list" stays off online (the sealed list is never on the server). The live server is Render free + Neon free (D-082, D-083); Docker on the team's VPS is a prepared option, never run ([docs/DEPLOY_V2.md](docs/DEPLOY_V2.md)). The rest of this section describes v1.

A copy of the app can be put online so the jury can open it with a link ([docs/API.md](docs/API.md) §11, D-063, D-064). It runs in **public mode** (environment variable `AEGIS_PUBLIC_MODE=1`, only on that server):
- anyone with the link can **look** at everything; every change (start a check, save a decision, close the review…) needs the **team passcode**, typed once in **Unlock editing**, and a sign-in;
- settings changes, the AI assistant and "Compare" (detection validation) are switched off online; the stored validation results still show;
- the sealed list of known issues `data/sealed/` is never copied to the server: the app refuses to start if it is there;
- a banner says "Online demo – changes are temporary": new checks and decisions disappear when the server restarts.

Two ways to run it: (1) **now, free:** a Cloudflare quick tunnel from this PC, serving a separate copy of the project made without `data/sealed/` (the link changes at each restart and works only while this PC runs it); (2) **permanent:** Render, with the ready `Dockerfile` and `render.yaml` (the team creates the Render account and sets `AEGIS_EDITOR_PASSCODE` in its dashboard). Exact commands: [docs/API.md](docs/API.md) §11 "Starting a public instance".

## 2. How it is built

Three layers, from the inside out:

1. **`aegis/`** – the business logic: the six stages (load, quality, detect, explain, review, evidence), freeze, evaluation, governance. It is **unchanged** by the new interface. The command line and the classic Streamlit app call it directly.
2. **`api/`** – a thin web layer built with FastAPI (a Python library for web services). Each address (endpoint) calls an existing `aegis` function and returns its result as JSON (a text format for data). No business rule lives here, except the role check (only a Reviewer saves decisions, only a Control owner changes settings; D-051, D-055), because `aegis` has no roles. It also serves the built interface. Every endpoint is listed in [docs/API.md](docs/API.md).
3. **`web/`** – the interface, written in React (a JavaScript library for web pages) with TypeScript, Tailwind CSS and Recharts. Its built copy is `web/dist`, committed in the project, so the demo PC needs no Node.js. All simple words live in one file, [web/src/lib/words.ts](web/src/lib/words.ts).

Long actions (start a check, run it again, a settings change) run in the background; the page asks for progress every moment and shows the steps live.

**Rebuild the interface (developers only).** Needed only if you change files in `web/src/`. Install Node.js (LTS version), then in a terminal:

```bat
cd web
npm ci
npm run build
```

This rewrites `web/dist`. `setup.bat` already runs `npm ci` when Node.js is present; without Node.js it says that is fine and skips it.

## 3. Setup on Windows from zero

**Step 1 – Python.** Download Python 3.11 or newer from <https://www.python.org/downloads/windows/>. The tested version is Python 3.12.10 on Windows 11 ([docs/DECISIONS.md](docs/DECISIONS.md) D-003). During installation tick **"Add python.exe to PATH"**.

**Step 2 – Get the project folder.** Copy or clone the project, for example to `C:\Users\PC\Desktop\Datathon`. Keep the folder structure as it is.

**Step 3 – Install the libraries.** Double-click `setup.bat`. (From a terminal, run it from the project folder, e.g. `cd C:\Users\PC\Desktop\Datathon` then `setup.bat`.) It:
- creates a **virtual environment** in `.venv` (a private Python folder for this project, so nothing else on the PC changes);
- installs the exact library versions listed in [requirements.txt](requirements.txt) ("pinned" versions, so every PC gets the same software), including FastAPI and uvicorn for the new app (D-041) and (v1 only) the `anthropic` library for the optional AI assistant, which V2 no longer installs;
- checks that the main libraries load and prints `AEGIS 1.0.0 is ready.`;
- only if Node.js is installed: installs the tools that rebuild the interface (optional, see §2).

Manual alternative (same result), in a terminal opened in the project folder:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

If `python` is not found, use `py -3.12 -m venv .venv` instead of the first line.

**Step 4 (optional) – AI key file.** Only if you want the AI suggestion: create `secrets.local.env` with Notepad as described in [§1.3](#13-ai-suggestion-for-reviewers-optional). Everything else works without it.

**Known Windows note (scikit-learn).** On some PCs, Windows security policies block one scikit-learn file. `setup.bat` then prints a note. This is not a problem: AEGIS never imports scikit-learn. The isolation forest (M5) is written with numpy only for this reason ([docs/DECISIONS.md](docs/DECISIONS.md) D-014, D-067).

Linux / macOS: `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`, then replace `.venv\Scripts\python` with `.venv/bin/python` in every command below, and start the app with `.venv/bin/python -m api`.

## 4. Command line (CLI)

Every command is run from the project folder and starts with `.venv\Scripts\python -m aegis`. A check uses the **active settings version** (profile v1.1 since 15 December 2026, recorded in `governance\active_profile.jsonl`), unless you name another profile file. The interface (new or classic) and the command line call the same code, so they give the same results. Add `--json` for machine-readable output and `--debug` for full technical details if something fails. `python -m aegis <command> --help` shows the options.

| Task | Command |
|---|---|
| Run the reference dataset | `.venv\Scripts\python -m aegis run --dataset reference --run-by your.name` |
| Run the test dataset | `.venv\Scripts\python -m aegis run --dataset test --run-by your.name` |
| Run with another profile file (e.g. v1.0, without M5) | `.venv\Scripts\python -m aegis run --dataset reference --profile config\profile_bis_credit_v1.0.yaml` |
| List saved runs | `.venv\Scripts\python -m aegis list` (filters: `--dataset test`, `--status COMPLETED`) |
| Verify integrity (recompute every hash) | `.venv\Scripts\python -m aegis verify <run_id>` |
| Replay a run and compare | `.venv\Scripts\python -m aegis replay <run_id>` |
| Freeze the alerts of a test run | `.venv\Scripts\python -m aegis freeze <run_id>` |
| Compare a frozen test run with the error register | `.venv\Scripts\python -m aegis evaluate <run_id>` |
| Request a settings change (new profile version) | `.venv\Scripts\python -m aegis change --param detection.robust_z.threshold --value 4.0 --requested-by owner.id --reason "Too many alerts on COVID quarters"` |
| Summarise reviewer-time test results | `.venv\Scripts\python -m aegis reviewer-time` (one session: `--session <session_id>`) |

A **run ID** looks like `RUN-20261214-153012-test-a1f3` (date, time, dataset, 4 random characters). `aegis run` and `aegis list` print it.

### 4.1 Replay a run (reproduce it) – "Run it again and compare"

```bat
.venv\Scripts\python -m aegis replay RUN-20261214-153012-reference-a1f3
```

A **replay** reruns stages 1–4 (load, quality, detect, explain) from the input file and settings saved *inside* the original run folder, then compares the results. It passes only if the alert IDs are identical and every score differs by at most 1e-9 (0.000000001, set in the profile as `evidence.replay_score_tolerance`). The comparison is saved as `replay_<new_run_id>.json` in both run folders. The same check is on the **Proof folder** page: **Run it again and compare** (classic app: Evidence page, "Replay the run"). Each run also contains `evidence_v1/reproduce.md` with the exact commands and file hashes.

### 4.2 Verify integrity – "Check nothing was changed"

```bat
.venv\Scripts\python -m aegis verify RUN-20261214-153012-reference-a1f3
```

**Verify** recomputes the SHA-256 fingerprint of every file listed in the evidence file index (`manifest.json`) and lists any changed or missing file. Nothing is written. A **SHA-256 hash** is a 64-character code computed from a file's bytes; if one byte changes, the code changes. It detects changes; it does not prevent them. In the app: **Proof folder** → **Check nothing was changed**.

### 4.3 Evaluate the test run (fair order) – "Detection validation"

The test dataset contains 11 deliberate data problems. Their positions are in a **sealed error register** (`data/sealed/`), which detection never reads.

```bat
.venv\Scripts\python -m aegis run --dataset test --run-by your.name
.venv\Scripts\python -m aegis freeze <test_run_id>
.venv\Scripts\python -m aegis evaluate <test_run_id>
```

1. `freeze` saves the fingerprint of the alerts (`frozen.json`) **before** any comparison. The comparison refuses a run that is not frozen or whose alerts changed after freezing.
2. `evaluate` applies the matching rule fixed in advance ([config/matching_rule_v1.0.yaml](config/matching_rule_v1.0.yaml)) and writes `evaluation.json` and `evaluation.md` in the run folder: each deliberate change found or missed, **recall** (share of deliberate errors found) and **precision** (share of alerts that match a deliberate error). Alerts that match no deliberate change are listed separately: they may be genuine movements in the original data.

The **Detection validation** page does the same in two parts: **Lock the results** (freeze), then **Compare with the sealed list** (evaluate). It offers them only for checks on the validation data (dataset key `test`, D-053). Classic app: Evaluation page, "Freeze the alerts of this run" then "Open error register and compare".

Official results: see [Official runs](#11-official-runs) below.

### 4.4 Settings and environment variables

All thresholds, windows, countries, limits, seeds and the retention period live in YAML files in [config/](config) (YAML = a simple text format for settings). Nothing is hard-coded (SRS NFR-01).

| File | What it holds |
|---|---|
| `config/profile_bis_credit_v1.1.yaml` | The **active** use-case profile: data sources, series, countries, periods, detection thresholds, review statuses, evidence rules, seeds, retention (5 years). v1.1 = v1.0 + M5 isolation forest switched on (D-067) |
| `config/profile_bis_credit_v1.0.yaml` | The previous profile (no M5), kept unchanged; it is still the `default_profile` named in the app settings, used only if `governance\active_profile.jsonl` is missing. `profile_bis_credit_v1.2.yaml` is a test version made through "Ask for a change" and replaced by v1.1 (see the change log) |
| `config/control_catalogue_v1.1.yaml` | Every control (LD, DQ, DT, EX, RV, EV) with owner, rule, threshold, severity, evidence, failure handling. v1.1 = v1.0 with YAML quoting fixed (D-010) |
| `config/evidence_checklist_v1.1.yaml` | The evidence checklist used to compute completion % for new runs. v1.1 = v1.0 + the AI log as an append-only file (D-071); runs made before keep their v1.0 copy |
| `config/matching_rule_v1.0.yaml` | How alerts are matched to the error register (fixed before the first comparison) |
| `config/app_settings_v1.0.yaml` | File paths only: datasets, default profile, catalogue, checklist, runs folder |
| `config/reviewer_time_test_v1.0.yaml`, `config/governance_v1.0.yaml` | Reviewer-time test and governance settings |
| `config/identity_settings_v1.0.yaml` | Sign-in: email pattern, how long a sign-in lasts (12 h), masking online |
| `config/ai_assist_settings_v1.0.yaml` (v1 only; deleted in V2) | AI suggestion: provider (`anthropic`, `local` = placeholder for v2, `off`), model, prompt version, RV-03 limit (80%), off online. Never the key itself |
| `config/deploy_settings_v1.1.yaml` | Online public mode (names of the secret variables only; V2: extra host names from `AEGIS_ALLOWED_HOSTS`, settings changes allowed online with four-eyes, no passcode; v1.0 kept unchanged, D-080) |
| `config/import_settings_v1.1.yaml` (V2 default; v1.0 kept) | "Import new data": AEGIS-format csv limits (10 MB, UTF-8, required columns) and, new in v1.1 (D-089), the BIS download limits: 4 files per import, 20 MB per zip, 150 MB unzipped, 100 MB per BIS csv, 10 files per zip |
| `config/model_service_settings_v1.4.yaml` (V2 default; v1.0–v1.3 kept) | Experimental model opinions: service address and path prefix (each with an environment override), timeouts, models, "model is unsure" level (50 %), on in public mode; block `llm` for Ministral (D-084): address, key variable name `MINISTRAL_MODEL_API_KEY`, datasets allowed (validation data too since v1.3, D-085), screen texts, and since v1.4 the answer language with the English instructions (D-087). Never a key itself |
| `config/accounts_settings_v1.1.yaml`, `config/roles_v1.1.yaml` (V2 default; v1.0 kept) | Accounts: superadmin, allowed domain, users folder, session (30 days), trusted proxy, sign-in brake; roles, permissions and which address needs which permission. v1.1 = v1.0 with the new words ("validation check", "sealed list of known issues", D-088); permissions identical |
| `config/french_texts_v1.0.yaml` (V2, D-086) | French display texts: the 31 French control names, French country and series names, French number and quarter format, sentence templates, forbidden words, 80-word limit. Display only; never written to a run |
| `config/evidence_checklist_v1.2.yaml` (V2) | v1.1 + `model_opinions.jsonl` as an append-only file; named in the app settings for new runs |

Optional environment variables:
- `AEGIS_APP_SETTINGS` – path of another app-settings YAML file (app and CLI).
- `AEGIS_RUNS_DIR` – another folder for runs (instead of `runs\`), useful for tests, rehearsals or a second use case.
- `ANTHROPIC_API_KEY` – v1 only: the AI key (else read from `secrets.local.env`, §1.3). Not read in V2.
- `AEGIS_MODEL_API_KEY` (V2) – the model service key (else read from `secrets.local.env`). `MINISTRAL_MODEL_API_KEY` (V2, D-084) – the separate Ministral key (same rule). `AEGIS_FRENCH_TEXTS` (V2, optional) – another French texts file. `AEGIS_MODEL_SERVICE_URL`, `AEGIS_MODEL_SERVICE_PREFIX` – another address or path prefix of the model service (used on the server, [docs/DEPLOY_V2.md](docs/DEPLOY_V2.md)).
- `AEGIS_USERS_DIR` (V2) – another folder for the accounts. `AEGIS_TRUST_PROXY=1` (V2) – the app runs behind a trusted reverse proxy (server only). `AEGIS_ALLOWED_HOSTS` (V2, D-080) – the server's own domain, accepted by public mode (server only).
- `AEGIS_SESSION_SECRET` – keeps people signed in across restarts of the app.
- `AEGIS_PUBLIC_MODE`, `AEGIS_EDITOR_PASSCODE` – online demo only (§1.5); never set them on the team PC. `AEGIS_EDITOR_PASSCODE` is not used in V2.

```bat
set AEGIS_RUNS_DIR=C:\Temp\aegis_rehearsal_runs
.venv\Scripts\python -m aegis run --dataset reference
```

## 5. Run the automated tests

```bat
.venv\Scripts\python -m pytest -q
```

Or in VS Code: task "AEGIS: run all tests". All tests must pass (the summary line ends with `passed` and shows no `failed`). They cover the business logic (`aegis/`, including M5 in `tests/test_iforest.py` and `tests/test_m5_qa.py`), the web API (`tests/test_api*.py`), sign-in (`tests/test_identity*.py`), the AI suggestion with a fake (mocked) AI answer, so no key and no internet are needed (v1: `tests/test_ai_assist.py`; both: `tests/test_evidence_ai_log.py`), V2: the model opinion with a mocked service (`tests/test_model_service.py`) and accounts, roles and four-eyes (`tests/test_accounts.py`), the online mode (`tests/test_public_mode.py`), the built interface (`tests/test_web_static.py`) and the classic app (`tests/test_ui.py`, `tests/test_ui_m5_classic.py`). The tests use temporary folders; your real `runs\` folder is not changed. The test report is in [qa/TEST_REPORT.md](qa/TEST_REPORT.md); open defects in [qa/DEFECTS.md](qa/DEFECTS.md).

**Browser tests (optional, developers only).** [requirements-dev.txt](requirements-dev.txt) adds Playwright (a tool that drives a browser), which uses the Microsoft Edge already installed on Windows. The browser walks of the new interface are in `tests/browser/` and are not part of the normal run (they start their own server on a free port, on a copy of the official runs):

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python tests\browser\b1_smoke.py
```

(same for `b3_smoke.py` … `b6_smoke.py`, `final_walk.py`, `online_smoke.py` and `signin_fr_smoke.py` (sign-in and French); they sign in through `signin_helper.py`; add `--shots <folder>` to save screenshots). None of this is needed to run AEGIS.

## 6. Project structure

```
Datathon/
├─ README.md                 this file
├─ setup.bat               one-click setup (Windows)
├─ run_app.bat             start the app (http://localhost:8501)
├─ run_app_classic.bat     start the classic Streamlit app (http://localhost:8502)
├─ requirements.txt          pinned library versions
├─ secrets.local.env         YOUR AI key, if you created it (§1.3) – git-ignored, never submit it
├─ Dockerfile, render.yaml   online image (V2: built on the team's VPS, docs/DEPLOY_V2.md); render.yaml = v1 only (Render, §1.5)
├─ deploy/                   V2 option not used (D-082): Docker + Caddy on a VPS (docker-compose.aegis.yaml, Caddyfile.snippet, .env.example)
├─ config/                   all settings (profile, control catalogue, checklist, matching rule, app settings)
├─ data/
│  ├─ raw/                   the two BIS downloads, never modified (+ SOURCE_RECORD.md with URL, date, SHA-256)
│  ├─ reference/             reference_v1.csv (1,188 untouched values) + meta.json
│  ├─ test/                  test_v1.csv (copy with 11 deliberate problems) + meta.json
│  ├─ imported/              your own files from "Import new data" (new copy per upload; git-ignored, stays on this PC)
│  └─ sealed/                the error register (sealed list of known issues) – never read by detection
├─ scripts/                  build_reference.py, make_test_set.py (how the datasets were made)
├─ aegis/                    the application code
│  ├─ pipeline/              stages 1 Load, 2 Quality, 4 Explain, 5 Review, the runner, run reading
│  ├─ detection/             stage 3: M1 rules, M2 robust z-score, M3 change-point, M4 peers, M5 isolation forest (iforest.py, numpy only), ranking
│  ├─ evidence/              stage 6: evidence pack, manifest, checklist, report, verify, replay
│  ├─ evaluation/            freeze, evaluate (only code allowed to read data/sealed), reviewer-time test
│  ├─ governance/            governed settings changes (new profile versions)
│  └─ __main__.py            the command line
├─ api/                      thin web layer (FastAPI): calls aegis, serves web/dist; sign-in (identity.py), online mode (public_mode.py); V2: accounts (accounts.py, accounts_api.py), model opinion (model_service.py), Ministral opinion (llm_opinion.py), four-eyes (approval_api.py); v1 only: AI suggestion (assist.py, deleted in V2)
├─ web/                      the interface (React): src/ = code, src/lib/words.ts = simple words, words.fr.ts = French, dist/ = built copy
├─ app/                      the classic Streamlit interface (Home.py + pages/ + ui/)
├─ models/training/          V2: the team's two Colab notebooks that trained the Ministral model (saved without outputs; not run by AEGIS) + README.md
├─ runs/                     one folder per run (evidence)
├─ governance/               change log, active profile record, archived profiles
├─ reviewer_time/            reviewer-time test sessions (created at first use)
├─ tests/                    automated tests (pytest); tests/browser/ = optional browser walks
├─ qa/                       test report, defect list, final QA report
└─ docs/                     analysis, requirements, design, API, methods, evidence fields, glossary, limitations, …
   └─ screenshots/react/     screenshots of the new interface
```

The six stages are separate modules with defined inputs and outputs ([docs/INTERFACES.md](docs/INTERFACES.md)). Detection or the dashboard can be replaced without changing the evidence formats (SRS NFR-02): the new interface replaced the screens without changing `aegis/`.

## 7. Where the evidence lives (the proof folder)

Every run has its own folder `runs\<run_id>\`. Nothing in it is ever overwritten.

| Path | Content |
|---|---|
| `run.json` | Run identity: who, when, dataset, status, versions, retention |
| `input\` | Exact copy of the dataset used, its `.sha256` and meta file |
| `config_snapshot\` | Copies of the profile, catalogue, checklist and matching rule used |
| `stage1_load.json` … `stage4_alerts.json` | Output of each stage, written as the stage finishes |
| `model_evidence.json`, `execution_log.jsonl` | Methods, parameters, seeds; step log |
| `reviews.jsonl` | Review decisions (append-only; a new decision adds a new version) |
| `model_opinions.jsonl` (V2) | Only if someone clicked **Ask the models**: every call, the exact values sent, the raw answer, the model versions, who and when (append-only, D-074) |
| `ai_suggestions.jsonl` | v1 only. Only if someone asked the AI: every AI call and what the person did with it (append-only, D-070, D-071) |
| `evidence_v1\`, `evidence_v2\`, … | The evidence pack: `manifest.json` (file index with SHA-256), `completeness.json` (completion %), `environment.json` (software versions), `summary_metrics.json`, `alerts_dataset.csv`, `report.html` (readable report), `reproduce.md` |
| `frozen.json`, `evaluation.json`, `evaluation.md` | Test runs only, after freeze and evaluate |
| `replay_<run_id>.json` | Replay comparisons |

`evidence_v1` is written at the end of the run. After review, **Close the review and update the proof folder** (page You decide) creates `evidence_v2` (v1 is kept), and so on. Open `report.html` in any browser; it works offline. Every field is explained in [docs/EVIDENCE_FIELDS.md](docs/EVIDENCE_FIELDS.md).

## 8. Schedule a run (Windows Task Scheduler)

A **production analyst** can schedule a run instead of starting it by hand (SRS §4.11, assumption A4). Example: run the reference dataset every day at 07:00. Type this in one line in a terminal (adapt the folder):

```bat
schtasks /Create /TN "AEGIS reference run" /SC DAILY /ST 07:00 /TR "cmd /c cd /d C:\Users\PC\Desktop\Datathon && .venv\Scripts\python -m aegis run --dataset reference --run-by scheduler >> scheduled_runs.log 2>&1"
```

Remove it with `schtasks /Delete /TN "AEGIS reference run" /F`. On Linux, the same command line can go in a cron entry. Scheduled runs appear on **All past checks** with "by scheduler".

## 9. Add a new use case (for the MPIT team)

AEGIS separates the **reusable part** (the code: six stages, methods, evidence, interface) from the **use-case part** (a profile file and a dataset). A new use case should need new configuration, not new code, as long as the data fits the format below.

1. **Prepare the dataset** in the tidy format of [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) §4: columns `series_id, country, series, source_dataset, unit, period, value`; one row per series and quarter (`YYYY-Qn`); empty `value` = missing. Use public data only. Keep the raw download unchanged and record its URL, date and SHA-256.
2. **Write its meta file** (`<name>_v1.meta.json`) with the file's SHA-256, row count, sources, periods and units ([docs/INTERFACES.md](docs/INTERFACES.md) §1). The load stage checks the hash (control LD-03).
3. **Write a new profile** by copying `config/profile_bis_credit_v1.1.yaml` (the active one) to, for example, `config/profile_<usecase>_v1.0.yaml`. Change `profile.id`, `sources`, `series` (unit, label, change type `log_pct` or `diff`, decimals, limits), `countries`, `periods`, `load.expected_rows`, and the detection thresholds. Keep every setting in the file; do not edit code.
   - The cross-series rule (DT-03) compares a level series with a ratio series of the same country (`rules.cross_series.credit_series` / `ratio_series`). If the new use case has no such pair, see [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
4. **Write a new app-settings file** (copy `config/app_settings_v1.0.yaml`) listing the new datasets and the new default profile, and point AEGIS to it:
   ```bat
   set AEGIS_APP_SETTINGS=config\app_settings_<usecase>_v1.0.yaml
   set AEGIS_RUNS_DIR=runs_<usecase>
   .venv\Scripts\python -m aegis run --dataset <your dataset name>
   ```
5. **Check the controls and checklist.** Review `config/control_catalogue_v1.1.yaml` (owners, severities) and `config/evidence_checklist_v1.1.yaml`. Any change is a new version file; old versions are kept.
6. **Calibrate on untouched data first.** Run the new reference data, read the alerts with the business owner, and explain them before using a test set.

**Changing a setting later (governance).** Never edit an active profile. Use the governed change workflow (SRS FR-GOV-03): the **Settings & changes** page, form "Ask for a change" (role Control owner), or

```bat
.venv\Scripts\python -m aegis change --param detection.peers.threshold --value 4.0 --requested-by control.owner --reason "Peer alerts too frequent in 2020"
```

In the app, the person asking is the signed-in Control owner, who is recorded both as requester and as approver: this is not a four-eyes check (D-069, [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.3). This creates a new profile version (the next free number, e.g. v1.3; the current one stays unchanged and a copy is archived in `governance\archive\`), runs a non-regression test (the reference run with the old and the new profile must both complete with complete evidence), writes `governance\change_log.jsonl`, and activates the new version only if the test passes. Rules: [config/governance_v1.0.yaml](config/governance_v1.0.yaml). To go back, a Control owner uses "Go back to an older settings version" on the same page (D-053); the switch is recorded, nothing is deleted.

## 10. Troubleshooting

| Problem | What to do |
|---|---|
| `python` is not recognised | Reinstall Python with "Add python.exe to PATH", or use `py -3.12` |
| `The virtual environment is missing. Run setup.bat first.` | Run `setup.bat` |
| Port 8501 (or 8502) already in use | AEGIS is already running in another window: open <http://localhost:8501> (classic: 8502), or close the other window first and start again |
| The page says "AEGIS is not answering" | The black window of `run_app.bat` was closed or stopped. Start `run_app.bat` again, then refresh the page |
| The page says "The interface is not built yet" | `web\dist` is missing (incomplete copy). Copy the project again, or rebuild it with Node.js (§2). Meanwhile use `run_app_classic.bat` |
| `Some libraries of the new interface are missing` | Run `setup.bat` again (it installs FastAPI and uvicorn) |
| A check shows "Running" for ever | The app was stopped during that check. Start a new check; see [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.1 |
| scikit-learn blocked by Windows | Ignore; AEGIS never imports it, M5 uses numpy only (D-014, D-067) |
| (v1 only) "AI suggestions are not available on this server." | The key file is missing or misnamed. Check that `secrets.local.env` (not `.txt`) is in the project folder with the line `ANTHROPIC_API_KEY=…`, then restart `run_app.bat` (§1.3). Other AI messages: [docs/API.md](docs/API.md) §13 |
| (v1 only) "The AI assistant key was not accepted." |
| (V2) "The model service is not set up on this computer (no access key)." | Add the line `AEGIS_MODEL_API_KEY=…` to `secrets.local.env`, then restart `run_app.bat`. Other messages: [docs/API.md](docs/API.md) §14 |
| (V2) "This email has no access to AEGIS. Ask your administrator." | Only people added in Settings → Access management can sign in. The first time, sign in as `admin@societe-generale.fr` | The key is wrong or revoked: make a new one in your Anthropic account and replace the line |
| "Please sign in with your email first." | Your sign-in expired (12 h) or the app was restarted: sign in again |
| Load check LD-03 fails (hash mismatch) | The dataset file was changed or converted (e.g. line endings). Get a fresh copy; never edit `data\` files (see `.gitattributes`, D-033) |
| Load check LD-05 shows WARN (data age) | The BIS download is older than `load.max_data_age_days` (400 days) in the profile. The run continues; download new data and build a new dataset version |
| `evaluate` refused | Freeze the test run first (`aegis freeze <run_id>`, or "Lock the results"); evaluation only works on frozen test runs |

## 11. Official runs

Official runs since 15 December 2026 (profile **v1.1**, with M5; catalogue v1.1; checklist v1.1):

| Run | run_id | Result |
|---|---|---|
| Reference run | `RUN-20261215-145947-reference-0bb2` | COMPLETED; 1,188 rows; load and quality checks all PASS; **65 alerts in 45 groups** (High 11, Medium 50, Low 4; M2 35, M4 22, M3 4, M5 4); evidence v1 **100% COMPLETE** (603 of 603 items); verify: 22 of 22 files unchanged. Alerts explained in [docs/REFERENCE_RUN_NOTES.md](docs/REFERENCE_RUN_NOTES.md) |
| Replay of the reference run | `RUN-20261215-150002-reference-6b69` | **65 of 65 alert IDs identical, largest score difference 0** (tolerance 1e-9): [replay file](runs/RUN-20261215-145947-reference-0bb2/replay_RUN-20261215-150002-reference-6b69.json) |
| Validation (test) run | `RUN-20261215-145950-test-4bf3` | COMPLETED; **85 alerts in 55 groups** (High 22, Medium 60, Low 3); evidence v1 100% COMPLETE (757 of 757 items); frozen (SHA-256 `afb7af73…`) before evaluation |

**Evaluation of the validation run** (Detection validation) ([evaluation.md](runs/RUN-20261215-145950-test-4bf3/evaluation.md), [evaluation.json](runs/RUN-20261215-145950-test-4bf3/evaluation.json)):
- Known issues found: **11 of 11** (recall 1.0; target ≥ 9 of 11). Every error type found: spike/drop 3/3, level shift 2/2, repeated value 2/2, missing row 1/1, missing value 1/1, cross-series 1/1, duplicate 1/1.
- Precision: **25 of 85 alerts = 0.2941** (by alert group: 13 of 55 = 0.2364).
- What M5 added: 3 alerts on the validation data, all "For info". M5 was one of the methods that found 1 of the 2 sustained level shifts (the other methods found them too). The M0–M4 alerts are exactly those of profile v1.0.
- Why precision is low, honestly: 59 of the 60 alerts that match no known issue have exactly the same alert ID as an alert on the untouched reference run. They are possible genuine movements of the original BIS data (COVID 2020, the 2021 rebound, inflation 2021–23), not assumed false positives. The 60th is an M5 alert that the reference run does not have ([docs/REFERENCE_RUN_NOTES.md](docs/REFERENCE_RUN_NOTES.md) §6).
- The register's fingerprint was checked and matches the recorded hash. No threshold was tuned on the known issues: the M5 limit (0.70) was set on the reference data only ([docs/METHODS.md](docs/METHODS.md) §5b, D-034, D-067).

**Previous official runs (profile v1.0, 14 December 2026)**, kept unchanged in `runs/` for comparison: reference `RUN-20261214-152919-reference-539c` (61 alerts in 44 groups), its replay `RUN-20261214-152928-reference-7c3d` (61 of 61 identical), validation `RUN-20261214-152922-test-592b` (82 alerts; 11 of 11 found; precision 23 of 82 = 0.2805; groups 12 of 54 = 0.2222). Profile v1.1 keeps all their alerts and adds the M5 ones.

## 12. Documentation

| Document | Content |
|---|---|
| [docs/01_ANALYSIS.md](docs/01_ANALYSIS.md) | Context, data findings, test design, method choice, assumptions |
| [docs/02_SRS.md](docs/02_SRS.md) | Requirements with IDs; §6 = definition of done |
| [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md), [docs/INTERFACES.md](docs/INTERFACES.md) | Architecture and data contracts |
| [docs/05_UI_REDESIGN.md](docs/05_UI_REDESIGN.md), [docs/API.md](docs/API.md) | New interface: plan, screens, simple words; web API endpoints, online mode (§11), sign-in (§12), AI suggestion (§13, v1 only), model opinion (§14, V2), accounts and roles (§15, V2) |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Datasets, columns, codes, units, deliberate test changes (types only) |
| [docs/METHODS.md](docs/METHODS.md) | Detection methods, thresholds, calibration, limits |
| [docs/EVIDENCE_FIELDS.md](docs/EVIDENCE_FIELDS.md) | Every evidence file and field |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | Technical terms in plain words |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Scope, assumptions, limitations, open decisions |
| [docs/TRACEABILITY.md](docs/TRACEABILITY.md) | Requirement → code → test → evidence |
| [docs/REFERENCE_RUN_NOTES.md](docs/REFERENCE_RUN_NOTES.md) | Possible genuine causes of the reference run alerts |
| [docs/REVIEWER_TIME_TEST.md](docs/REVIEWER_TIME_TEST.md) | Reviewer-time test protocol and results |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Live demo, minute by minute, with backup plan (v1) |
| [docs/DEMO_SCRIPT_V2.md](docs/DEMO_SCRIPT_V2.md) | V2 presentation (about 10 minutes), backup plan, jury questions |
| [docs/DEPLOY_V2.md](docs/DEPLOY_V2.md) | V2 option not used (the live app is on Render + Neon, D-082/D-083): Docker + Caddy on the team's VPS |
| [docs/SCALABILITY_FINANCE_RISKS.md](docs/SCALABILITY_FINANCE_RISKS.md) | Scaling up: cost model, pay-back, risk register (by Ann Yebe Ollomo; V2 update at the top) |
| [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) | Every deliverable and acceptance threshold with its proof |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decisions taken during the build |
| [docs/ROADMAP_V2.md](docs/ROADMAP_V2.md) | What V2 built and what comes next (control classifier, HR/FIN/REG controls, real sign-in) |
| [docs/CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx](docs/CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx) | For the jury: the 31 controls of the Executive MBA prototype v1.8 compared with AEGIS (Excel) |
| [qa/](qa) | Test report, defects, final QA report |
