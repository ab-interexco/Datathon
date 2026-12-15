# AEGIS MVP – Anomaly Explanation, Governance, Integrity & Surveillance

AEGIS is a small application that checks a saved, public BIS credit dataset (BIS = Bank for International Settlements).
It loads the data, checks its quality, and finds unusual values with several methods (rules and simple statistics).
It explains every alert in at most 80 plain words and lets a person record a review decision.
For every check it writes a **proof folder** (official name: evidence pack): all inputs, settings, results and decisions, each with a SHA-256 fingerprint, so the check can be verified and run again later.
**An alert is a possible issue that needs review, never a confirmed error.** AEGIS flags and records; a person decides.

Built by the MBA Big Data & AI team (SG GSC × MBA ESG datathon, December 2026). Requirements: [docs/02_SRS.md](docs/02_SRS.md). Design: [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md). New interface: [docs/05_UI_REDESIGN.md](docs/05_UI_REDESIGN.md).

---

## Start the app

**First time only:** install Python and double-click `setup.bat` (see [§3 Setup](#3-setup-on-windows-from-zero)).

**Every time:**

1. Double-click **`run_app.bat`** in the project folder.
2. A black window opens and says `Starting AEGIS ...`. Keep it open while you use AEGIS.
3. Your browser opens <http://localhost:8501> by itself (wait a few seconds). If it does not, type that address in the browser.
4. To stop AEGIS, press **Ctrl+C** in the black window, or close it.

You do **not** need Node.js (a tool for building web pages). The interface is already built and saved in `web/dist` ([docs/DECISIONS.md](docs/DECISIONS.md) D-040).

Other ways to start the same app:
- **VS Code:** press **Ctrl+Shift+B** (task "AEGIS: start the app"), or press **F5** and choose "AEGIS app (React + API)".
- **Terminal** (in the project folder): `.venv\Scripts\python -m api` (or `.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8501`).

**Classic app (fallback).** The first interface, built with Streamlit (a Python library for web pages), still works. Double-click **`run_app_classic.bat`**; it opens <http://localhost:8502>. In VS Code: task "AEGIS: start the classic app (Streamlit)". Both apps read and write the same `runs\` folder. If Streamlit asks for an email address in the window the first time, just press **Enter**; nothing is sent (its usage statistics are switched off in [.streamlit/config.toml](.streamlit/config.toml), D-032). Use one app at a time when you record decisions.

**If the port is busy** ("address already in use"): AEGIS is probably already running in another window. Open <http://localhost:8501> (or 8502 for the classic app), or close the other window first and start again.

**Only this PC can open the app.** It listens on `127.0.0.1` (this computer) only and refuses requests addressed to any other name ([docs/API.md](docs/API.md) §1, D-037, D-043). There is no login ([docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7 and §7.1). No data leaves the PC: the app calls no external service and no AI model, and its fonts are stored locally.

---

## 1. What you see

The app follows **3 moves**: AEGIS finds → you decide → AEGIS proves. The menu on the left shows them as 4 steps, then a "More" list. Each page shows a simple name first; the official name stays in small grey text and in all saved files. The full word list is in [docs/GLOSSARY.md](docs/GLOSSARY.md) §2. Things to check and You decide carry a short grey reminder: "Each alert is a possible issue, not a proven mistake – you decide." (D-057).

**Top bar.** The AEGIS and Société Générale logos, and "You are:" with a role selector. Your role decides what you can do: only a **Reviewer** can save decisions; only a **Control owner** can change settings. Other roles see those forms read-only.

| Menu item (official term) | Address | What you do there | Screenshot |
|---|---|---|---|
| 1 **Start a check** (Run) | `/` | Choose **Original data** (Reference dataset: the real BIS numbers, untouched) or **Practice data** (Test dataset: a copy with mistakes hidden on purpose), or **Your own file** (Imported dataset, §1.1). Type your name, click **Start the check →** and watch the 6 steps live: Open the file · Check quality · Find unusual values · Explain · You decide · Save the proof. The card "Your last check" shows the counts, then **Start deciding →** or **Open the proof folder**. | [01_start_a_check](docs/screenshots/react/01_start_a_check.png) |
| 2 **Things to check** (Alerts) | `/alerts` | The ranked list, most important first: **Check first / Check soon / For info** (High / Medium / Low). Filter by text, country, quarter, importance, "Found by" and your decision. Pick a row: the panel on the right shows AEGIS's explanation, "How far from normal" (score against the limit), a chart of the number over time with the usual range, and "Found in N ways". **Download the whole list (CSV)**. | [02_things_to_check](docs/screenshots/react/02_things_to_check.png), [03_alert_detail](docs/screenshots/react/03_alert_detail.png) |
| 3 **You decide** (Review) | `/decide/<alert ID>` | Choose one of 4 answers: **Real problem** (Confirmed anomaly), **Normal movement** (Expected movement), **False alarm** (False positive), **Decide later** (Deferred). The questions each answer needs appear; an incomplete decision is refused with a message next to each missing field. **Save my decision**, see the decision history, **Next alert →**. **Close the review and update the proof folder** at any time; it says how many alerts are still undecided, then builds proof folder version 2 (version 1 is kept; D-058). | [04_you_decide](docs/screenshots/react/04_you_decide.png), [05_refused_decision](docs/screenshots/react/05_refused_decision.png) |
| 4 **Proof folder** (Evidence pack) | `/proof` | How complete the folder is (Complete / Incomplete), what is missing, "What's inside" (10 parts). **Check nothing was changed** (Verify integrity) and **Run it again and compare** (Replay). **Open the report**, **Download the proof folder**, choose the version (v1, v2…), and "For auditors": controls, files and fingerprints. | [06_proof_folder](docs/screenshots/react/06_proof_folder.png), [07_run_again](docs/screenshots/react/07_run_again.png) |
| More · **Practice results** (Evaluation) | `/practice` | Only for practice-data checks. **Lock the answers** (Freeze), then **Open the answer card and compare**. Shows "Hidden mistakes found" (Recall) and "Alerts that pointed at a hidden mistake" (Precision), mistake by mistake, and the other alerts with an honest note. | [08_practice_results](docs/screenshots/react/08_practice_results.png) |
| More · **All past checks** (Runs) | `/checks` | Every check, newest first, with search and filters. Open one to work on it. | [09_past_checks](docs/screenshots/react/09_past_checks.png) |
| More · **Reviewer timing test** (Reviewer-time test) | `/timing-test` | Set up a timed test (10–20 alerts, one reviewer, order A→B or B→A, label "Real test" or "Rehearsal"), decide in format A (bare list) and format B (explained cards), read the results (typical time per format, same decision in both formats). See [docs/REVIEWER_TIME_TEST.md](docs/REVIEWER_TIME_TEST.md). | [10_timing_test](docs/screenshots/react/10_timing_test.png) |
| More · **Trends over time** (Monitoring) | `/trends` | Alerts per check by importance, proof folder completeness, decisions made, practice results, limits in use. | [11_trends](docs/screenshots/react/11_trends.png) |
| More · **Settings & changes** (Governance) | `/settings` | The settings in use, key limits, **Ask for a change** (safety test, then a new version), **Go back to an older settings version**, the change log and the control catalogue. Control owner only for changes. | [12_settings](docs/screenshots/react/12_settings.png) |

The selector "Check you are looking at" (on Things to check, Proof folder and Practice results) switches the check for the whole app. All screenshots are in [docs/screenshots/react/](docs/screenshots/react/). There are 15 numbered screenshots: 01 to 12 follow the menu; [13_narrow_390](docs/screenshots/react/13_narrow_390.png) shows a phone-size window; [14_import_data](docs/screenshots/react/14_import_data.png) and [15_import_result](docs/screenshots/react/15_import_result.png) show "Check your own file" (§1.1). Files starting with B1…B7 are working shots from the build batches. Screenshots of the classic app are in [docs/screenshots/](docs/screenshots/).

**Classic page → new page:** Home → Start a check · 1 Alerts → Things to check · 2 Review → You decide · 3 Evidence → Proof folder · 4 Runs → All past checks · 5 Evaluation → Practice results · 6 Reviewer time test → Reviewer timing test · 7 Monitoring → Trends over time · 8 Governance → Settings & changes. Every action of the classic app has an equivalent in the new app ([docs/API.md](docs/API.md) §9).

### 1.1 Check your own file ("Import new data")

You can also check a CSV file of your own (CSV = a plain text table, one row per line, values separated by commas). This was added at the user's request ([docs/DECISIONS.md](docs/DECISIONS.md) D-060, D-061, D-062). It works in the new app only.

**Where.** On **Start a check**, click the button **Import new data** (top right), or choose the third card **Your own file** (official term: imported dataset) in "Start a new check". The same button is on **All past checks**. Screenshot: [14_import_data](docs/screenshots/react/14_import_data.png).

**What the file must look like.** The same format as the original data:
- the 7 columns `series_id, country, series, source_dataset, unit, period, value` (meaning of each: [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) §4);
- one row per country, series and quarter (for example `2024-Q1`);
- the same countries (France, Germany, Italy, Spain, United Kingdom, United States), the same series (Credit, Credit ÷ GDP, Credit gap) and the same quarters (2010-Q1 to 2026-Q2) as the original data, so 1,188 rows;
- a `.csv` file, at most 10 MB, saved as UTF-8 text (UTF-8 = the usual way to store text; in Excel choose "CSV UTF-8"). These limits are in [config/import_settings_v1.0.yaml](config/import_settings_v1.0.yaml).

Two buttons help you: **Download a template** (the column names and 3 example rows) and **Download the original data as an example** (the public BIS file `reference_v1.csv`, unchanged). The practice data and the answer key can never be downloaded (D-062).

**Steps.** Drag your file onto the box or click **Choose a file**. AEGIS shows a summary: rows, countries, series, first and last quarter, the saved name and its SHA-256 fingerprint. Type your name, click **Start the check →**. The check then runs the same 6 steps as for the original data: the same checks and methods, the same kind of alerts and proof folder, the same "Run it again". Screenshot: [15_import_result](docs/screenshots/react/15_import_result.png). Proof: `tests/test_api_imports.py::test_D060_renamed_reference_copy_same_61_alerts_and_saved_bytes` (a renamed copy of the original data gives the same 61 alerts) and `test_D060_edited_values_give_new_alerts` (a changed value gives a new alert).

**Where the file goes.**
- AEGIS saves your file, byte for byte, as a **new copy** in `data\imported\<name>_<date-time>.csv`, with a small `.meta.json` file next to it (fingerprint, rows, columns, original name, who uploaded it, when). An existing file is **never overwritten**: two uploads with the same name get two copies.
- Like every check, a check of your file also keeps a copy of it in its own proof folder (`runs\<run_id>\input\`), so it can be run again later.
- The file **stays on this PC**. Nothing is sent anywhere.
- `data\imported\` is ignored by git (`.gitignore`), so your files are **not pushed** to the shared repository by accident (D-061). The same is true for run folders other than the three official ones.
- `data\raw\` and the answer-key folder are never touched.

**If the file is short or different.** AEGIS does not refuse a file just because it differs. It uses its normal checks and tells you:
- **Fewer or more rows than expected:** the load check LD-04 (row count) gives a warning, for example "5 rows received, 1188 expected". An amber note on Start a check says "Your file has 5 rows; AEGIS expected 1,188 (6 countries × 3 series × 66 quarters)" ([B7_import_rows_note](docs/screenshots/react/B7_import_rows_note.png)). Missing quarters can then show up as many alerts.
- **Rows for other countries, series or quarters:** the quality check DQ-01 sets these rows aside with a warning, and the check goes on with the rest.
- **More than 20% of the rows set aside:** the check stops with the status FAILED_QUALITY and AEGIS's own message (limit `stop_if_excluded_pct_above: 20` in the profile).
- **Wrong file type, empty file, file over 10 MB, not UTF-8, missing column:** the file is refused before any check, with a message next to the field ([B7_import_refused](docs/screenshots/react/B7_import_refused.png)).
- **Practice results** ("Lock the answers", "Compare") are not available for your own file: there is no answer card for it (D-061).

Limits of this feature: [docs/LIMITATIONS.md](docs/LIMITATIONS.md) §7.2. Web API: [docs/API.md](docs/API.md) §10.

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
- installs the exact library versions listed in [requirements.txt](requirements.txt) ("pinned" versions, so every PC gets the same software), including FastAPI and uvicorn for the new app (D-041);
- checks that the main libraries load and prints `AEGIS 1.0.0 is ready.`;
- only if Node.js is installed: installs the tools that rebuild the interface (optional, see §2).

Manual alternative (same result), in a terminal opened in the project folder:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

If `python` is not found, use `py -3.12 -m venv .venv` instead of the first line.

**Known Windows note (scikit-learn).** On some PCs, Windows security policies block one scikit-learn file. `setup.bat` then prints a note. This is not a problem: scikit-learn is only needed by the optional Isolation Forest method (M5), which is switched off and not built in this version ([docs/DECISIONS.md](docs/DECISIONS.md) D-014, [docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

Linux / macOS: `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`, then replace `.venv\Scripts\python` with `.venv/bin/python` in every command below, and start the app with `.venv/bin/python -m api`.

## 4. Command line (CLI)

Every command is run from the project folder and starts with `.venv\Scripts\python -m aegis`. The interface (new or classic) and the command line call the same code, so they give the same results. Add `--json` for machine-readable output and `--debug` for full technical details if something fails. `python -m aegis <command> --help` shows the options.

| Task | Command |
|---|---|
| Run the reference dataset | `.venv\Scripts\python -m aegis run --dataset reference --run-by your.name` |
| Run the test dataset | `.venv\Scripts\python -m aegis run --dataset test --run-by your.name` |
| Run with another profile file | `.venv\Scripts\python -m aegis run --dataset reference --profile config\<profile file>.yaml` |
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

### 4.3 Evaluate the test run (fair order) – "Practice results"

The test dataset contains 11 deliberate data problems. Their positions are in a **sealed error register** (`data/sealed/`), which detection never reads.

```bat
.venv\Scripts\python -m aegis run --dataset test --run-by your.name
.venv\Scripts\python -m aegis freeze <test_run_id>
.venv\Scripts\python -m aegis evaluate <test_run_id>
```

1. `freeze` saves the fingerprint of the alerts (`frozen.json`) **before** any comparison. The comparison refuses a run that is not frozen or whose alerts changed after freezing.
2. `evaluate` applies the matching rule fixed in advance ([config/matching_rule_v1.0.yaml](config/matching_rule_v1.0.yaml)) and writes `evaluation.json` and `evaluation.md` in the run folder: each deliberate change found or missed, **recall** (share of deliberate errors found) and **precision** (share of alerts that match a deliberate error). Alerts that match no deliberate change are listed separately: they may be genuine movements in the original data.

The **Practice results** page does the same in two parts: **Lock the answers** (freeze), then **Open the answer card and compare** (evaluate). It offers them only for checks on the practice data (D-053). Classic app: Evaluation page, "Freeze the alerts of this run" then "Open error register and compare".

Official results: see [Official runs](#11-official-runs) below.

### 4.4 Settings and environment variables

All thresholds, windows, countries, limits, seeds and the retention period live in YAML files in [config/](config) (YAML = a simple text format for settings). Nothing is hard-coded (SRS NFR-01).

| File | What it holds |
|---|---|
| `config/profile_bis_credit_v1.0.yaml` | The use-case profile: data sources, series, countries, periods, detection thresholds, review statuses, evidence rules, seed, retention (5 years) |
| `config/control_catalogue_v1.1.yaml` | Every control (LD, DQ, DT, EX, RV, EV) with owner, rule, threshold, severity, evidence, failure handling. v1.1 = v1.0 with YAML quoting fixed (D-010) |
| `config/evidence_checklist_v1.0.yaml` | The evidence checklist used to compute completion % |
| `config/matching_rule_v1.0.yaml` | How alerts are matched to the error register (fixed before the first comparison) |
| `config/app_settings_v1.0.yaml` | File paths only: datasets, default profile, runs folder |
| `config/reviewer_time_test_v1.0.yaml`, `config/governance_v1.0.yaml` | Reviewer-time test and governance settings |

Two optional environment variables point the app (new and classic) and the CLI elsewhere (useful for tests, rehearsals or a second use case):
- `AEGIS_APP_SETTINGS` – path of another app-settings YAML file.
- `AEGIS_RUNS_DIR` – another folder for runs (instead of `runs\`).

```bat
set AEGIS_RUNS_DIR=C:\Temp\aegis_rehearsal_runs
.venv\Scripts\python -m aegis run --dataset reference
```

## 5. Run the automated tests

```bat
.venv\Scripts\python -m pytest -q
```

Or in VS Code: task "AEGIS: run all tests". All tests must pass (the summary line ends with `passed` and shows no `failed`). They cover the business logic (`aegis/`), the web API (`tests/test_api*.py`), the built interface (`tests/test_web_static.py`) and the classic app (`tests/test_ui.py`). The tests use temporary folders; your real `runs\` folder is not changed. The test report is in [qa/TEST_REPORT.md](qa/TEST_REPORT.md); open defects in [qa/DEFECTS.md](qa/DEFECTS.md).

**Browser tests (optional, developers only).** [requirements-dev.txt](requirements-dev.txt) adds Playwright (a tool that drives a browser), which uses the Microsoft Edge already installed on Windows. The browser walks of the new interface are in `tests/browser/` and are not part of the normal run (they start their own server on a free port, on a copy of the official runs):

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python tests\browser\b1_smoke.py
```

(same for `b3_smoke.py`, `b4_smoke.py`, `b5_smoke.py`; add `--shots <folder>` to save screenshots). None of this is needed to run AEGIS.

## 6. Project structure

```
Datathon/
├─ README.md                 this file
├─ setup.bat               one-click setup (Windows)
├─ run_app.bat             start the app (http://localhost:8501)
├─ run_app_classic.bat     start the classic Streamlit app (http://localhost:8502)
├─ requirements.txt          pinned library versions
├─ config/                   all settings (profile, control catalogue, checklist, matching rule, app settings)
├─ data/
│  ├─ raw/                   the two BIS downloads, never modified (+ SOURCE_RECORD.md with URL, date, SHA-256)
│  ├─ reference/             reference_v1.csv (1,188 untouched values) + meta.json
│  ├─ test/                  test_v1.csv (copy with 11 deliberate problems) + meta.json
│  ├─ imported/              your own files from "Import new data" (new copy per upload; git-ignored, stays on this PC)
│  └─ sealed/                the error register (answer key) – never read by detection
├─ scripts/                  build_reference.py, make_test_set.py (how the datasets were made)
├─ aegis/                    the application code
│  ├─ pipeline/              stages 1 Load, 2 Quality, 4 Explain, 5 Review, the runner, run reading
│  ├─ detection/             stage 3: M1 rules, M2 robust z-score, M3 change-point, M4 peers, ranking
│  ├─ evidence/              stage 6: evidence pack, manifest, checklist, report, verify, replay
│  ├─ evaluation/            freeze, evaluate (only code allowed to read data/sealed), reviewer-time test
│  ├─ governance/            governed settings changes (new profile versions)
│  └─ __main__.py            the command line
├─ api/                      thin web layer (FastAPI): calls aegis, serves web/dist
├─ web/                      the interface (React): src/ = code, src/lib/words.ts = simple words, dist/ = built copy
├─ app/                      the classic Streamlit interface (Home.py + pages/ + ui/)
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
3. **Write a new profile** by copying `config/profile_bis_credit_v1.0.yaml` to, for example, `config/profile_<usecase>_v1.0.yaml`. Change `profile.id`, `sources`, `series` (unit, label, change type `log_pct` or `diff`, decimals, limits), `countries`, `periods`, `load.expected_rows`, and the detection thresholds. Keep every setting in the file; do not edit code.
   - The cross-series rule (DT-03) compares a level series with a ratio series of the same country (`rules.cross_series.credit_series` / `ratio_series`). If the new use case has no such pair, see [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
4. **Write a new app-settings file** (copy `config/app_settings_v1.0.yaml`) listing the new datasets and the new default profile, and point AEGIS to it:
   ```bat
   set AEGIS_APP_SETTINGS=config\app_settings_<usecase>_v1.0.yaml
   set AEGIS_RUNS_DIR=runs_<usecase>
   .venv\Scripts\python -m aegis run --dataset <your dataset name>
   ```
5. **Check the controls and checklist.** Review `config/control_catalogue_v1.1.yaml` (owners, severities) and `config/evidence_checklist_v1.0.yaml`. Any change is a new version file; old versions are kept.
6. **Calibrate on untouched data first.** Run the new reference data, read the alerts with the business owner, and explain them before using a test set.

**Changing a setting later (governance).** Never edit an active profile. Use the governed change workflow (SRS FR-GOV-03): the **Settings & changes** page, form "Ask for a change" (role Control owner), or

```bat
.venv\Scripts\python -m aegis change --param detection.peers.threshold --value 4.0 --requested-by control.owner --reason "Peer alerts too frequent in 2020"
```

This creates a new profile version (e.g. v1.1; v1.0 stays unchanged and a copy is archived in `governance\archive\`), runs a non-regression test (the reference run with the old and the new profile must both complete with complete evidence), writes `governance\change_log.jsonl`, and activates the new version only if the test passes. Rules: [config/governance_v1.0.yaml](config/governance_v1.0.yaml). To go back, a Control owner uses "Go back to an older settings version" on the same page (D-053); the switch is recorded, nothing is deleted.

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
| scikit-learn blocked by Windows | Ignore; only the optional method M5 needs it (D-014) |
| Load check LD-03 fails (hash mismatch) | The dataset file was changed or converted (e.g. line endings). Get a fresh copy; never edit `data\` files (see `.gitattributes`, D-033) |
| Load check LD-05 shows WARN (data age) | The BIS download is older than `load.max_data_age_days` (400 days) in the profile. The run continues; download new data and build a new dataset version |
| `evaluate` refused | Freeze the test run first (`aegis freeze <run_id>`, or "Lock the answers"); evaluation only works on frozen test runs |

## 11. Official runs

| Run | run_id | Result |
|---|---|---|
| Reference run | `RUN-20261214-152919-reference-539c` | COMPLETED; 1,188 rows; 11/11 load and quality checks PASS; 61 alerts in 44 groups (High 11, Medium 50); evidence v1 100% COMPLETE. Alerts explained in [docs/REFERENCE_RUN_NOTES.md](docs/REFERENCE_RUN_NOTES.md) |
| Replay of the reference run | `RUN-20261214-152928-reference-7c3d` | 61 of 61 alert IDs identical, largest score difference 0 (tolerance 1e-9): [replay file](runs/RUN-20261214-152919-reference-539c/replay_RUN-20261214-152928-reference-7c3d.json). Verify: 22/22 files intact |
| Test run | `RUN-20261214-152922-test-592b` | COMPLETED; 82 alerts (High 22, Medium 60); evidence v1 100% COMPLETE; frozen before evaluation |

**Evaluation of the test run** ([evaluation.md](runs/RUN-20261214-152922-test-592b/evaluation.md)):
- Deliberate changes found: **11 of 11** (recall 100%; target ≥ 9 of 11). Every error type found: spike/drop 3/3, level shift 2/2, repeated value 2/2, missing row 1/1, missing value 1/1, cross-series 1/1, duplicate 1/1.
- Precision: **23 of 82 alerts = 28.0%** (by alert group: 12 of 54 = 22.2%).
- Why precision is low, honestly: all 59 alerts that match no deliberate change have exactly the same alert ID as an alert on the untouched reference run. They are possible genuine movements of the original BIS data (COVID 2020, the 2021 rebound, inflation 2021–23), not assumed false positives. All 22 alerts that are new in the test set match a deliberate change.
- The register's fingerprint was checked and matches the recorded hash. No threshold was tuned after the evaluation ([docs/DECISIONS.md](docs/DECISIONS.md) D-034).

## 12. Documentation

| Document | Content |
|---|---|
| [docs/01_ANALYSIS.md](docs/01_ANALYSIS.md) | Context, data findings, test design, method choice, assumptions |
| [docs/02_SRS.md](docs/02_SRS.md) | Requirements with IDs; §6 = definition of done |
| [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md), [docs/INTERFACES.md](docs/INTERFACES.md) | Architecture and data contracts |
| [docs/05_UI_REDESIGN.md](docs/05_UI_REDESIGN.md), [docs/API.md](docs/API.md) | New interface: plan, screens, simple words; web API endpoints |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | Datasets, columns, codes, units, deliberate test changes (types only) |
| [docs/METHODS.md](docs/METHODS.md) | Detection methods, thresholds, calibration, limits |
| [docs/EVIDENCE_FIELDS.md](docs/EVIDENCE_FIELDS.md) | Every evidence file and field |
| [docs/GLOSSARY.md](docs/GLOSSARY.md) | Technical terms in plain words |
| [docs/LIMITATIONS.md](docs/LIMITATIONS.md) | Scope, assumptions, limitations, open decisions |
| [docs/TRACEABILITY.md](docs/TRACEABILITY.md) | Requirement → code → test → evidence |
| [docs/REFERENCE_RUN_NOTES.md](docs/REFERENCE_RUN_NOTES.md) | Possible genuine causes of the reference run alerts |
| [docs/REVIEWER_TIME_TEST.md](docs/REVIEWER_TIME_TEST.md) | Reviewer-time test protocol and results |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | Live demo, minute by minute, with backup plan |
| [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) | Every deliverable and acceptance threshold with its proof |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Decisions taken during the build |
| [qa/](qa) | Test report, defects, final QA report |
