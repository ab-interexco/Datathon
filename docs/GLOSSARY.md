# AEGIS – Glossary

Plain-English meaning of every technical term used in AEGIS, its interface and its documents (SRS NFR-09). Terms are in alphabetical order. Where a term has a precise definition elsewhere, the link points to it. The new interface shows simple words first; [§2](#2-simple-words-in-the-app--official-terms) maps each one to its official term.

## 1. Technical terms (A–Z)

| Term | Meaning |
|---|---|
| **Access management (Gestion d'accès)** | V2. The part of Settings where an administrator adds people (an `@societe-generale.fr` email and roles), changes their roles, deactivates or reactivates them, or deletes them (D-081). Deleting removes the account from the list; the record of who did what is kept for audit (a "deleted" entry in `users_log.jsonl`, and the email stays in past decisions and runs). Every change is written to `users_log.jsonl`. See [API.md](API.md) §15. |
| **Account (V2)** | A person an administrator added to AEGIS: an email, one or more roles, active or deactivated. Only an active account can sign in. An admin can also delete an account; its history stays in the users log. Kept in `users/users.json` on the server ([DATA_DICTIONARY.md](DATA_DICTIONARY.md)). |
| **Agreement (reviewer-time test)** | Share of alerts that received the same status in format A and in format B, for the same reviewer. Agreement does not prove the decision was correct. See [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md). |
| **AI suggestion** (v1 only, removed in V2) | On You decide, an optional draft from an AI model (Claude Opus 5.5, through the Anthropic API): a suggested status, a short reason, a confidence and up to 3 things to check. Labelled "AI suggestion – you decide". It is never a decision: a person saves every decision. Logged in `ai_suggestions.jsonl` (D-070). |
| **Alert** | A possible issue found by a check or a detection method. **Never a confirmed error.** A person decides what it means. |
| **Alert group** | All alerts on the same series and quarter (for example `G-FR-GAP-2020Q2`). Several methods may flag the same observation; the group keeps each method's evidence and gets one rank. |
| **Alert ID** | Fixed name of an alert, built from anomaly code, country, series, quarter and method, e.g. `AN03-DE-CREDIT-2024Q2-M2`. It does not depend on the run, so a replay can compare alerts by ID. |
| **AN01 … AN08** | Anomaly codes from the brief's Appendix A: AN01 missing period or value, AN02 duplicate, AN03 point spike or drop (also used for out-of-limits values), AN04 persistent shift, AN05 stale series, AN06 peer divergence, AN07 cross-series inconsistency, AN08 evidence gap. |
| **Anthropic API, API key** (v1 only) | The web service of the company Anthropic that runs the Claude AI models. An API key is a secret text (starting with `sk-ant-`) that lets a program use it and is billed to its owner. AEGIS reads it from the environment variable `ANTHROPIC_API_KEY` or the git-ignored file `secrets.local.env`; it is never stored in a run or shown. |
| **API (web API)** | Application programming interface: a list of web addresses (endpoints) that software calls to ask for data or start an action. AEGIS has a thin local API in `api/` that only calls existing `aegis` functions ([API.md](API.md)). |
| **Append-only** | A file that only grows: new lines are added, earlier lines are never changed (e.g. `reviews.jsonl`, `execution_log.jsonl`, `ai_suggestions.jsonl`). The manifest lists these files; "Check nothing was changed" accepts new lines at the end but reports any change to the earlier ones. |
| **BIS** | Bank for International Settlements, Basel. It publishes the public credit statistics used by AEGIS. |
| **Blocker (evidence)** | An evidence item without which a pack can never be complete, whatever the percentage: saved input with its hash, settings snapshot, software versions (`environment.json`), file index (`manifest.json`). Control EV-02. |
| **Business reviewer** | The role that decides each alert. Only this role can save a decision. Called "Reviewer" in the new app. |
| **Caddy** | A web server that sits in front of an app, handles HTTPS (the secure web address) and renews certificates by itself. On the team's server it forwards the AEGIS address to the AEGIS container ([DEPLOY_V2.md](DEPLOY_V2.md)). A server used this way is called a *reverse proxy*. |
| **Change-point method** | A method that finds the quarter from which a series moves to a new level and stays there (method M3). |
| **Checklist (evidence checklist)** | The list of every evidence item expected for a run, one item per field per record. New runs use [config/evidence_checklist_v1.1.yaml](../config/evidence_checklist_v1.1.yaml) (v1.0 + the AI log as an append-only file, D-071); runs made before 15 December 2026 keep their saved v1.0 copy. |
| **CLI** | Command-line interface: running AEGIS by typing commands such as `python -m aegis run --dataset test`. |
| **Comparison group (peers)** | The other countries used to judge whether one country moved unusually in a quarter (method M4). |
| **COMPLETE / INCOMPLETE (pack)** | A pack is COMPLETE only if completion ≥ 95%, no required item is missing and no blocker is missing. Otherwise INCOMPLETE, and an AN08 evidence-gap alert is raised. |
| **Completion %** | 100 × complete applicable checklist items ÷ applicable items. Target ≥ 95% (control EV-01). Saved in `completeness.json`. |
| **Confirmed anomaly** | Review status: the reviewer agrees the issue needs investigation or correction. It does not prove a data error. |
| **Control** | A defined check with an ID, owner, rule, threshold, severity, evidence and failure handling. Listed in the control catalogue. |
| **Control catalogue** | [config/control_catalogue_v1.1.yaml](../config/control_catalogue_v1.1.yaml): all controls LD-01…05 (load), DQ-01…05 (data quality), DT-01…04 (detection), EX-01 (explanation), RV-01…03 (review), EV-01…04 (evidence). |
| **Control owner** | The role that owns the settings and controls. In the new app only this role can ask for a settings change or go back to an older settings version (D-055). |
| **Control sorter (XLM-RoBERTa)** | V2. A language model of the team's model service that reads the AEGIS alert text and ranks the 31 controls it knows by how well they match (top 3 shown, each with a %). Below 50 % the screen says "The model is unsure". XLM-RoBERTa is a public language model that reads many languages. Information only. |
| **CREDIT** | Credit to the private non-financial sector, in billions of domestic currency. |
| **Credit-to-GDP gap (GAP)** | The credit-to-GDP ratio minus its long-term trend, in percentage points. Positive = credit above its trend. |
| **Credit-to-GDP ratio (RATIO)** | Credit to the private non-financial sector as a % of GDP. |
| **Cross-series inconsistency** | Two related series tell different stories. AEGIS computes implied GDP = CREDIT ÷ RATIO × 100; a quarterly jump of more than 6% is flagged (rule DT-03, anomaly AN07). |
| **CSV** | Comma-separated values: a plain text table. |
| **CUSUM** | Cumulative sum: a classic change-point method. Named in the SRS as an alternative to PELT; **not implemented** in this version. |
| **Deferred** | Review status: no decision yet; needs more information, a follow-up owner and a target date. The alert stays unresolved. |
| **Deterministic** | The same input and settings always give the same output. M0–M4 use no random numbers; M5 uses random numbers drawn from a fixed seed (42), so it is deterministic too. The AI suggestion is **not** deterministic, which is why it is kept out of alerts and replay. |
| **Docker, container, volume** | Docker runs an app inside a sealed box called a *container*, built from a recipe (the `Dockerfile`). A *volume* is storage that Docker keeps when the container is rebuilt; AEGIS keeps checks, decisions and accounts in volumes on the server ([DEPLOY_V2.md](DEPLOY_V2.md) §5). |
| **Duplicate** | Two rows for the same series and quarter (anomaly AN02). |
| **Endpoint** | One address of the web API, e.g. `GET /api/runs` (list the checks). |
| **Detection validation (Validation de la détection)** | V2 name of the page once called "Practice results" (address `/validation`; `/practice` still leads there; D-088). It measures how well AEGIS finds known issues: AEGIS checks the validation data without seeing the sealed list of known issues; the results are locked (freeze), then compared with the list (evaluate). It shows issues found and missed, recall and precision. Official term: Evaluation. Official result: 11 of 11 found, recall 100 %, precision 29 % (25 of 85 alerts) ([evaluation.md](../runs/RUN-20261215-145950-test-4bf3/evaluation.md)). |
| **Error register (sealed list of known issues)** | The list of every deliberate change made to the test dataset (the validation data). On screen it is called the **sealed list of known issues**. Sealed: detection never reads it. Only the evaluation step opens it, after freezing. |
| **Evidence pack** | All files of a run that prove what was done: input, settings, results, decisions, software versions, report, file index. Stored in `runs/<run_id>/evidence_v<k>/` plus the run folder files. |
| **Evidence version (v1, v2 …)** | A new pack is built after each change (e.g. after review). Older versions are kept unchanged. |
| **Exclusion (checklist)** | An item that does not apply, with a written reason (e.g. no seed for a method without randomness; review fields for an alert still New). Excluded items are not counted in the denominator. |
| **Explanation in French (display translation)** | V2 (D-086). The French text of an alert explanation shown on French screens. AEGIS builds it from the values saved with the alert, with fixed sentence templates ([config/french_texts_v1.0.yaml](../config/french_texts_v1.0.yaml), [aegis/pipeline/explain_fr.py](../aegis/pipeline/explain_fr.py)). It is never saved: the official explanation is the English one in the proof folder. |
| **Expected movement** | Review status: the value is unusual but valid and explained (e.g. COVID). No correction needed. |
| **Expected range** | The band of values a method considered normal for that quarter. A value outside it raised the alert. |
| **Experimental model opinion** | V2. The answer of the team's own models on one alert (plausibility, matching controls) or on a check's amount of data (volume stability), shown as "Experimental model opinion – for information only". Asked only on a click; logged in `model_opinions.jsonl`. It **changes no score, importance, alert ID or evaluation**, because the models' training data is not yet documented (D-074). It is not a decision and not a proposed status. |
| **False positive** | Review status: the alert does not point to an issue needing action. Needs a feedback label (e.g. `threshold_too_low`). Use "Expected movement" instead for a genuine but unusual movement. |
| **FastAPI / uvicorn** | FastAPI: the Python library used to write the web API. uvicorn: the small web server that runs it on this PC (port 8501). |
| **Feedback label** | Reason category for a false positive: `threshold_too_low`, `genuine_economic_event`, `data_revision`, `method_limitation`, `other`. Exported to `feedback.csv` for future tuning. |
| **Four-eyes rule** | Two different people for one change: one asks for it, another approves it. In V2, AEGIS refuses an approval of a settings change by the person who asked for it (D-076). In v1 the requester and the approver were the same person. |
| **Freeze** | Saving the fingerprint of the test run's alerts (`frozen.json`) before comparing them with the error register, so they cannot be changed afterwards unnoticed. |
| **GDP** | Gross domestic product: the value of everything a country produces. |
| **Governance change** | A controlled change of a setting: new profile version, reason, requester, non-regression test, change log entry. |
| **Hash (SHA-256)** | A 64-character fingerprint computed from a file's bytes. If one byte changes, the hash changes. It detects changes; it does not prevent them. |
| **HP trend** | Hodrick–Prescott trend: a smooth long-term line computed by the BIS; the GAP is the ratio's distance from it. |
| **Identification vs authentication** | Identification = saying who you are (AEGIS: typing your email at sign-in). Authentication = proving it (a password or company sign-on). AEGIS v1 does identification only. V2 does identification too: only people an admin added can sign in, but anyone who types an allowed email is signed in as that person (known risk, D-078). |
| **Implied GDP** | CREDIT ÷ RATIO × 100. Used to check that credit and ratio move consistently. |
| **Imported dataset (your own file)** | A CSV file the user uploads with **Import new data** (D-060), checked like the original data. Dataset name `imported` in run IDs and saved files. Saved as a new copy in `data/imported/` with a meta file; never overwritten, stays on this PC, ignored by git. Must use the same format as the original data, or be BIS portal downloads (`WS_TC`, `WS_CREDIT_GAP`; .zip or .csv) that AEGIS converts with the profile's rules (V2, D-089). No sealed list of known issues, so no detection validation. Limits: [LIMITATIONS.md](LIMITATIONS.md) §7.2. |
| **Known issues** | The 11 deliberate, recorded changes in the validation data (e.g. a spike, a duplicate row, a missing quarter). Their list is sealed. They are known to the team, not to AEGIS while it searches. An alert that matches none of them is still a possible issue to review. |
| **Isolation forest (M5)** | A machine-learning method that builds many random "trees", each cutting the data at random places. A quarter that is cut off from the others in few cuts is unusual. Its score is between 0 and 1 (about 0.5 = ordinary); AEGIS raises a "For info" alert above 0.70 ("isolated about twice as fast as an ordinary quarter"). It looks at four movements of a country in a quarter together. On in profile v1.1, written with numpy only ([METHODS.md](METHODS.md) §5b, D-067). |
| **Job (background job)** | A long action (start a check, run it again, a settings change) that the web API runs in the background while the page shows progress. Jobs are kept in memory only ([LIMITATIONS.md](LIMITATIONS.md) §7.1). |
| **JSON / JSONL** | Text formats that software reads easily. JSONL = one JSON record per line. |
| **LLM (large language model)** | An AI model that reads and writes text, such as Claude. v1 used one (Claude) only for the optional AI suggestion, never for detection or explanations. V2 calls no external AI provider; its control sorter (XLM-RoBERTa) and the Ministral model run on the team's own servers and only give an experimental opinion. |
| **Ministral (language model opinion)** | V2. The team's own fine-tuned language model (`aegis-ministral:v2`, Ministral 8B, on the team's GPU server). On a click it says which of 31 controls applies to one alert and what the reviewer should do (D-084). It answers in the screen's language (D-087): with the French or English instructions (system prompt) it was trained with. How it was trained: [METHODS.md](METHODS.md) §11.1. About 48 s in French, 62 s in English (measured on the team's server). Information only; logged in `model_opinions.jsonl` with the language asked. |
| **Log change** | 100 × ln(value ÷ previous value): close to the % change; used for CREDIT. |
| **M0 … M5** | Method codes: M0 data-quality rules, M1 rule checks (stale, cross-series), M2 robust z-score, M3 change-point, M4 peer divergence, M5 isolation forest (profile v1.1). EV = evidence check. |
| **MAD** | Median absolute deviation: the middle distance of values from their median. A measure of spread that ignores extreme values. |
| **Manifest** | The file index of an evidence version: every file with path, format, SHA-256, creation time and status. |
| **Masking (online)** | On the online demo, other people's emails are shown as first letter + `***` + domain (e.g. `a***@interexco.fr`). You see your own in full. A masked download no longer matches its stored fingerprint. |
| **Matching rule** | The rule, fixed before the first comparison, deciding when an alert "matches" a deliberate error ([config/matching_rule_v1.0.yaml](../config/matching_rule_v1.0.yaml)). |
| **Median** | The middle value of a sorted list (or the average of the two middle values). |
| **Missing period / missing value** | A quarter with no row at all (MISSING_PERIOD) versus a row with an empty value (MISSING_VALUE). Both are AN01, with different reason codes. |
| **Model service** | V2. The team's own web service, on their OVH server, that runs their trained models and answers AEGIS's questions through an API. AEGIS's server calls it with an access key; the browser never does. Settings: `config/model_service_settings_v1.1.yaml`. |
| **New** | Review status given automatically to every alert before a person decides. |
| **Non-regression test** | A check that a settings change does not break a run that worked before. |
| **Normalised score** | Score ÷ threshold. Above 1 means the alert limit was passed. Used for ranking across methods. |
| **Passcode (team passcode)** (v1 only; V2 uses accounts) | The secret the team types once in "Unlock editing" on the online demo before making any change. Not needed on the team PC. |
| **Peer divergence** | A country's quarterly change differs from the median of the other 5 countries much more than usual (method M4, AN06). |
| **PELT** | Pruned Exact Linear Time: a fast change-point algorithm (library `ruptures`) used by M3. |
| **Percentage point (pp)** | The difference between two percentages (from 150% to 155% = +5 pp). |
| **Permission** | V2. One thing a person may do in AEGIS, such as `reviews.decide` (save a decision), `model_opinion.ask` (ask the models), `settings.approve` or `users.manage`. Roles bundle permissions. The server checks the permission of every action, so a hidden button is not the only protection ([config/roles_v1.1.yaml](../config/roles_v1.1.yaml), the default; v1.0 kept, same permissions). |
| **Persistent shift** | A series moves to a new level and stays there for at least 4 quarters (AN04). |
| **Pinned versions** | Exact library versions written in `requirements.txt`, so every installation is the same. |
| **Plausibility (model)** | V2. An XGBoost model of the team's model service that says whether a country's movement in a quarter looks **Plausible**, **Doubtful** or **Implausible**, with a probability for each. Information only. |
| **Port** | The number after `localhost:` in the address. 8501 = the new app, 8502 = the classic app. |
| **Precision** | Share of alerts that match a known issue (a deliberate error) in the validation run. On screen: "Alerts that matched a known issue". Alerts that match none may still be genuine unusual movements. |
| **Profile** | The use-case settings file: data mapping, countries, series, thresholds, windows, severities, statuses, seeds, retention. Active version: [config/profile_bis_credit_v1.1.yaml](../config/profile_bis_credit_v1.1.yaml) (v1.0 + M5 on); [v1.0](../config/profile_bis_credit_v1.0.yaml) is kept. |
| **Public mode (online demo)** | The way the app runs on the online server (`AEGIS_PUBLIC_MODE=1`): anyone can look, changes need the passcode and a sign-in, settings changes, AI and "Compare" are off, the sealed list of known issues is never there. V2: every page needs a signed-in account, there is no passcode, the model opinion works for people with the permission to ask, settings changes are allowed with four-eyes approval (D-080). |
| **Rank** | Position of an alert group in the review list: by severity, then normalised score, then number of methods agreeing. |
| **React** | The JavaScript library used to build the new interface (`web/`). Its built copy is `web/dist`; Node.js is needed only to rebuild it. |
| **Reason code** | Short code naming the type of issue, e.g. `POINT_SPIKE`, `MISSING_PERIOD`, `STALE_SERIES`. |
| **Recall** | Share of known issues (deliberate errors) found by at least one matching alert. On screen: "Known issues found". |
| **Reference dataset** | The untouched selection of BIS data (6 countries × 3 series × 66 quarters = 1,188 values). Untouched does not mean free of unusual movements. |
| **Rehearsal (label)** | A reviewer-time session done to test the tool, not a real measurement. Results labelled "rehearsal" must never be presented as real. |
| **Replay** | Rerunning a saved run from its saved input and settings and comparing alert IDs and scores (control EV-04). |
| **Retention period** | How long evidence must be kept. Assumed 5 years, set in the profile (`evidence.retention_years`), to be confirmed with SG. |
| **Reviewer-time test** | A timed test comparing two alert formats (A: bare list; B: ranked with explanations). See [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md). |
| **Robust spread** | 1.4826 × MAD. Comparable to a standard deviation but not pulled by extreme values. |
| **Robust z-score** | \|value − median\| ÷ robust spread: how many typical spreads a change is from normal (method M2). Alert above 3.5. |
| **Role selector** (v1 only; V2 uses roles given by an admin) | "You are:" in the top bar of the new app (sidebar in the classic app). Your role decides what you can do. It is separate from the sign-in and it is not a login: anyone can choose any role. |
| **Role (V2)** | A named set of permissions an administrator gives a person: **viewer** (looks only), **reviewer** (decides on alerts, closes the review, asks the models), **analyst** (starts checks, imports, replays, locks and compares validation checks (detection validation), asks the models, requests settings changes), **approver** (approves or rejects someone else's settings change), **admin** (everything, including Access management). A person can hold several roles. In v1 the role was picked in a selector. |
| **Run** | One execution of the stages on one saved dataset with one profile version. Has a unique run ID. |
| **Run ID** | `RUN-YYYYMMDD-HHMMSS-<dataset>-<4 hex characters>`, e.g. `RUN-20261214-153012-test-a1f3`. |
| **RV-03 (accepted-proposal check)** (V2: Not active) | Control that watches the AI suggestions: the share of suggestions a person accepted without any change. At 80% or more it shows ALERT, because people may be approving suggestions without checking ("rubber-stamping"); a second review is advised. Shown on the Proof folder page. |
| **Score** | The number a method computed for an observation (e.g. a robust z-score of 5.8). Not a percentage or a probability. |
| **Sealed** | Kept out of reach of detection. `data/sealed/` is never read by the pipeline or detection code; a test checks this. |
| **Sealed list (of known issues)** | Screen name of the sealed error register (see **Error register**). "Compare with the sealed list" = evaluate. |
| **Secrets file (`secrets.local.env`)** | A small text file you create in the project folder with one line per key: `AEGIS_MODEL_API_KEY=…` in V2 (the model service key), `ANTHROPIC_API_KEY=…` in v1. git ignores it; never commit or share it. On the server the key is set in `deploy/.env` instead. |
| **Seed (random seed)** | The number that makes a random process repeatable. Recorded in the evidence. |
| **Severity** | High, Medium or Low, set per control in the profile and catalogue. Colours: High red, Medium orange, Low grey. M5 alerts are always Low ("For info"). |
| **Sign-in** | The first page of the new app: you type your work email, and AEGIS records it as you in every decision, check and change. No password; it lasts 12 hours. V2: only active accounts an admin added can sign in; a sign-in lasts 30 days and is renewed while you use AEGIS. See "Identification vs authentication". |
| **Stage** | One of the six steps of a run: 1 Load, 2 Quality, 3 Detect, 4 Explain, 5 Review, 6 Evidence. |
| **Stale series** | The same value repeated 3 or more quarters in a row (AN05), suggesting the value was not refreshed. |
| **Streamlit** | The Python library used to build the first ("classic") web interface, still available with `run_app_classic.bat` on port 8502. |
| **Summary** | The plain-English explanation of an alert, at most 80 words, built from the method's own numbers. |
| **Superadmin** | V2. The one account `admin@societe-generale.fr`, created by AEGIS on first start. It always keeps the admin role, cannot be deactivated or deleted, and is the only one who can give or remove the admin role or delete an administrator. Like every account it signs in by email only: anyone who types it is the superadmin (known risk, [LIMITATIONS.md](LIMITATIONS.md) §0). |
| **Supporting observations** | The values shown with an alert so the reviewer can check it: 4 previous and 1 next quarter, plus peer values (AN06) or both series and implied GDP (AN07). |
| **Test dataset** | A copy of the reference with 11 deliberate changes, used to measure detection. |
| **Texte d'origine (anglais)** | "Original text (English)": a small tag shown in the French version next to texts written by the engine (alert summaries, reasons), which stay in English because they are the fingerprinted record. |
| **Threshold** | The alert limit a score must pass (e.g. 3.5). |
| **Tidy format** | One row per observation: one series, one country, one quarter, one value. |
| **Tolerance (replay)** | Largest accepted score difference in a replay: 1e-9 (0.000000001). |
| **Triggering factors** | Short sentences listing what made the alert fire (e.g. "Change of +4.21% vs typical +0.80%"). |
| **Unresolved** | Alerts still New or Deferred (review) — or, in the reviewer-time test, alerts without a decision or marked Deferred. |
| **Unusual combination (UNUSUAL_COMBINATION)** | The reason code of M5 alerts: the country's movements in that quarter, taken together, are unlike its usual quarters. Filed under anomaly code AN03 and control DT-01. |
| **UTF-8** | The usual way to store text in a file. Imported CSV files must use it (in Excel: save as "CSV UTF-8"). |
| **Validation data (known issues)** | Screen name of the test dataset (before 16 December: "practice data"): a copy of the original data with a sealed list of 11 known issues, to measure how well AEGIS finds them. In files, run IDs and the command line it keeps the key `test`. |
| **Virtual environment (.venv)** | A private Python folder for this project, so its libraries do not affect the rest of the PC. |
| **Volume stability (model)** | V2. An XGBoost model of the team's model service that says whether the amount of data received in a check is **Stable**, **Drifting** or **Broken**, from four numbers (rows received vs expected, missing values, duplicates, change in rows over 4 quarters). Information only. |
| **VPS (virtual private server)** | A rented server that the team runs itself. AEGIS V2 and the model service run on the team's OVH VPS ([DEPLOY_V2.md](DEPLOY_V2.md)). |
| **WS_TC, WS_CREDIT_GAP (BIS downloads)** | The names of the two BIS data-portal datasets AEGIS uses: credit to the non-financial sector (`WS_TC`, gives Credit and Credit ÷ GDP) and the credit-to-GDP gap (`WS_CREDIT_GAP`). V2: **Import new data** accepts these downloads (.zip or .csv) and converts them to the AEGIS format with the profile's rules (D-089). |
| **XGBoost** | A widely used machine-learning method that combines many small decision trees. The team's plausibility and volume-stability models use it. |
| **YAML** | A simple text format for settings files. |

## 2. Simple words in the app ↔ official terms

The new app shows the simple word first and the official term in small grey text. Saved files, exports, the command line and the classic app keep the official term. Source of truth: [web/src/lib/words.ts](../web/src/lib/words.ts) (one file, checked by `tests/test_web_static.py`) and [05_UI_REDESIGN.md](05_UI_REDESIGN.md) §5.

**Pages and actions**

| Simple word in the app | Official term |
|---|---|
| Start a check · Check | Run |
| All past checks | Runs |
| Things to check · Thing to check | Alerts · Alert |
| You decide | Review |
| Proof folder | Evidence pack |
| Fingerprint | SHA-256 hash |
| Check nothing was changed | Verify integrity (EV-03) |
| Run it again and compare | Replay (EV-04) |
| Detection validation (Validation de la détection; before 16 Dec: Practice results) | Evaluation |
| Validation result | Evaluation summary (found, recall, precision) |
| Lock the results (before: Lock the answers) | Freeze |
| Compare with the sealed list (before: Open the answer card and compare) | Evaluate (opens the sealed error register) |
| Sealed list of known issues (before: answer card) | Error register (sealed) |
| Known issues found (before: Hidden mistakes found) | Recall |
| Alerts that matched a known issue (before: Alerts that pointed at a hidden mistake) | Precision |
| Result by kind of issue (before: Mistake by mistake) | Evaluation by error type (`by_error_type`) |
| Validation check | A run on the test dataset |
| Reviewer timing test | Reviewer-time test |
| Trends over time | Monitoring |
| Settings & changes | Governance |
| Ask for a change · safety test | Governed change request · non-regression test |
| Go back to an older settings version | Activate an earlier profile version (roll back) |
| Import new data · Download a template | Upload a CSV file (`POST /api/imports`) · CSV header + 3 example rows (`GET /api/imports/template.csv`) |
| Sign in · Recorded as … · Sign out | Identity by email (`POST /api/identity`, D-065) |
| Ask AI for a suggestion · AI suggestion – you decide · Use this suggestion · Ignore (v1 only) | AI suggestion (`POST …/suggest`), outcome accepted unchanged / edited / rejected (D-070) |
| AI suggestions in this check (v1 only) | RV-03 accepted-proposal check |
| Ask the models · Experimental model opinion – for information only · What was sent · The model is unsure (V2) | Model opinion (`GET …/model-opinion`, D-074); request log `model_opinions.jsonl` |
| Language model opinion (experimental) – for information only (V2) | Ministral opinion (`POST …/model-opinion/llm` with `lang`, D-084, D-087) |
| Voir le texte officiel (anglais)… (V2, French screens) | The official English `summary` saved in the proof folder (D-086) |
| Access management / Gestion d'accès · Add a person · Deactivate · Delete (V2) | Accounts and roles (`/api/admin/users`, D-076, D-078) |
| Approve · Reject · Waiting for approval (V2) | Four-eyes approval of a settings change (`POST /api/changes/{id}/approve`) |
| Unlock editing (v1 only) · Online demo – changes are temporary | Team passcode · public mode (D-064) |
| EN \| FR | Language switch (D-066) |

**Data, importance and decisions**

| Simple word in the app | Official term |
|---|---|
| Original data | Reference dataset |
| Validation data (known issues) (before: Practice data) | Test dataset (dataset key `test` in files and run IDs) |
| (O) · (V) in the Trends legend | Reference run · test run |
| Your own file | Imported dataset (dataset `imported`) |
| Check first / Check soon / For info | High / Medium / Low (severity) |
| Not decided yet | New |
| Real problem | Confirmed anomaly |
| Normal movement | Expected movement |
| False alarm | False positive |
| Decide later | Deferred |
| Complete / Incomplete | COMPLETE / INCOMPLETE |
| Finished · Running · Stopped: … | COMPLETED · RUNNING · FAILED_<STAGE> |
| Found by · Found in N ways | Detection method (M0–M5) · methods that flagged the same number |
| What moved this quarter · Stands out most | M5 features with their usual ranges (`reference_values.features`) · the feature with the largest distance |
| How far from normal | Score compared with the threshold |
| Usual range | Expected range |

**Why it was flagged (reason codes)**

| Simple word | Official reason code |
|---|---|
| Credit and ratio don't match | CROSS_SERIES_INCONSISTENCY |
| Sudden jump | POINT_SPIKE |
| Sudden drop | POINT_DROP |
| Jumped and stayed | PERSISTENT_SHIFT |
| Unlike other countries | PEER_DIVERGENCE |
| Same value repeated | STALE_SERIES |
| A quarter is missing | MISSING_PERIOD |
| A value is empty | MISSING_VALUE |
| Same row twice | DUPLICATE |
| Unusual mix of movements | UNUSUAL_COMBINATION |
| Impossible value | OUT_OF_LIMITS |
| Something missing in the proof | EVIDENCE_GAP |

**Series, methods and feedback**

| Simple word | Official term |
|---|---|
| Credit | CREDIT |
| Credit ÷ GDP | RATIO |
| Credit gap | GAP |
| France, Germany, Italy, Spain, United Kingdom, United States | FR, DE, IT, ES, GB, US |
| Quality rules · Rule checks | M0 Data-quality rules · M1 Rule checks |
| Sudden jump or drop (method) | M2 Robust z-score |
| Jumped and stayed (method) | M3 Change-point (PELT) |
| Unlike other countries (method) | M4 Peer divergence |
| Machine learning: unusual mix | M5 Isolation forest |
| Limit too strict | threshold_too_low |
| Real economic event | genuine_economic_event |
| Data was revised | data_revision |
| Method limit | method_limitation |
| Other | other |
| Format A – bare list / Format B – explained cards | Format A / Format B (reviewer-time test) |
| Real test / Rehearsal | real / rehearsal |

The six steps shown live on "Start a check": Open the file (load) · Check quality (quality) · Find unusual values (detect) · Explain (explain) · You decide (review) · Save the proof (evidence).

In French, the app shows the French word for each simple word above; the official terms do not change. V2: the alert explanations and control names are shown in French too (D-086), e.g. DT-01 "Variation inhabituelle", DT-03 "Cohérence entre séries", DT-04 "Divergence par rapport aux pairs"; the saved files keep the English.

The review error messages are shown word for word as AEGIS writes them, so they may use the official status name (e.g. "Why the movement is valid is required when the status is 'Expected movement'.", D-052).
