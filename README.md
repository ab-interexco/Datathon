# AEGIS MVP – Anomaly Explanation, Governance, Integrity & Surveillance

AEGIS is a small application that checks a saved, public BIS credit dataset (BIS = Bank for International Settlements).
It loads the data, checks its quality, and finds unusual values with several methods (rules and simple statistics).
It explains every alert in at most 80 plain words and lets a person record a review decision.
For every run it writes an **evidence pack**: all inputs, settings, results and decisions, each with a SHA-256 fingerprint, so the run can be checked and replayed later.
**An alert is a possible issue that needs review, never a confirmed error.** The application flags and records; a person decides.

Built by the MBA Big Data & AI team (SG GSC × MBA ESG datathon, December 2026). Requirements: [docs/02_SRS.md](docs/02_SRS.md). Design: [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md).

---

## Quick start (Windows)

1. Install Python 3.11 or newer (tested with 3.12). Tick **"Add python.exe to PATH"**.
2. Double-click **`setup.bat`** (once, a few minutes).
3. Double-click **`run_app.bat`**. The app opens at <http://localhost:8501>. If the terminal asks for an email, just press **Enter**.

---

## 1. Setup on Windows from zero

**Step 1 – Python.** Download Python 3.11 or newer from <https://www.python.org/downloads/windows/>. The tested version is Python 3.12.10 on Windows 11 ([docs/DECISIONS.md](docs/DECISIONS.md) D-003). During installation tick **"Add python.exe to PATH"**.

**Step 2 – Get the project folder.** Copy or clone the project, for example to `C:\Users\PC\Desktop\Datathon`. Keep the folder structure as it is.

**Step 3 – Install the libraries.** Double-click `setup.bat`. (From a terminal, run it from the project folder, e.g. `cd C:\Users\PC\Desktop\Datathon` then `setup.bat`, or call it by its full path.) It:
- creates a **virtual environment** in `.venv` (a private Python folder for this project, so nothing else on the PC changes);
- installs the exact library versions listed in [requirements.txt](requirements.txt) ("pinned" versions, so every PC gets the same software);
- checks that the main libraries load and prints `AEGIS 1.0.0 is ready.`

Manual alternative (same result), in a terminal opened in the project folder:

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

If `python` is not found, use `py -3.12 -m venv .venv` instead of the first line.

**Known Windows note (scikit-learn).** On some PCs, Windows security policies block one scikit-learn file. `setup.bat` then prints a note. This is not a problem: scikit-learn is only needed by the optional Isolation Forest method (M5), which is switched off and not built in this version ([docs/DECISIONS.md](docs/DECISIONS.md) D-014, [docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

Linux / macOS: `python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`, then replace `.venv\Scripts\python` with `.venv/bin/python` in every command below.

## 2. Start the application (web interface)

Choose one:
- Double-click **`run_app.bat`**.
- In VS Code: press **Ctrl+Shift+B** (task "AEGIS: start the app"), or press **F5** and choose "AEGIS app (Streamlit)". F5 needs the Python extension (with its debugger, "debugpy").
- In a terminal: `.venv\Scripts\python -m streamlit run app\Home.py`

Then open <http://localhost:8501> (the browser usually opens by itself).

- **First launch:** Streamlit (the web framework used for the interface) may ask for an email address in the terminal. Just press **Enter**; nothing is sent.
- **No data leaves the PC.** Streamlit usage statistics are switched off in [.streamlit/config.toml](.streamlit/config.toml) (`gatherUsageStats = false`, D-032). The app makes no calls to external services or AI models.
- **Only this PC can open the app.** It listens on `localhost` only (`server.address = "localhost"` in [.streamlit/config.toml](.streamlit/config.toml)), so colleagues on the same network cannot open it. This is deliberate: there is no login ([docs/LIMITATIONS.md](docs/LIMITATIONS.md)).
- **Stop the app:** press **Ctrl+C** in the terminal window, or close it.

### The pages

| Page | What it is for | Main role | Screenshot |
|---|---|---|---|
| Home (Run) | Choose the dataset (Reference or Test) and the profile, click **Run AEGIS**, watch the 6 stages, then **Go to the alerts** | Production analyst | [00_home](docs/screenshots/00_home.png) |
| 1 Alerts | Cards (Rows loaded, Checks passed, Alerts, Evidence completion, Still to decide); ranked table with filters (country, period, severity, method, review status); **tick a row** to see its explanation, supporting values and charts | All | [01_alerts](docs/screenshots/01_alerts.png), [01b_alert_detail](docs/screenshots/01b_alert_detail.png) |
| 2 Review | Record a decision with one of the 5 statuses (box "What each decision needs"; missing fields show "Required – please fill in."); **Next alert to decide**; **Close review & regenerate evidence** | Business reviewer | [02_review](docs/screenshots/02_review.png), [02b_review_form](docs/screenshots/02b_review_form.png) |
| 3 Evidence | Completion, status, blockers, replay result; evidence controls EV-01…EV-04; **Check the evidence** (**Verify integrity**, **Replay the run**); downloads; file index | Internal reviewer / auditor | [03_evidence](docs/screenshots/03_evidence.png), [03b_evidence_checked](docs/screenshots/03b_evidence_checked.png) |
| 4 Runs | Searchable list of all saved runs; tick a row, then open its alerts or evidence | All | [04_runs](docs/screenshots/04_runs.png) |
| 5 Evaluation | Step 1 – Freeze the alerts of a test run; Step 2 – Compare with the answer key (found / missed, precision, recall) | Model / data specialist | [05_evaluation](docs/screenshots/05_evaluation.png), [05b_evaluation_frozen](docs/screenshots/05b_evaluation_frozen.png) |
| 6 Reviewer time test | Timed comparison of two alert formats (see [docs/REVIEWER_TIME_TEST.md](docs/REVIEWER_TIME_TEST.md)) | Business reviewer | [06](docs/screenshots/06_reviewer_time_test.png), [06b](docs/screenshots/06b_reviewer_time_format_b.png) |
| 7 Monitoring | Alerts over time and by method, thresholds in use | Model / data specialist | [07_monitoring](docs/screenshots/07_monitoring.png) |
| 8 Governance | Profile versions, change requests, change log, control catalogue | Control owner | [08_governance](docs/screenshots/08_governance.png) |

The screenshots were taken on scratch runs during development, so the run IDs and numbers they show may differ from the official runs. A "Next step" strip at the bottom of each page leads through the journey Run → Alerts → Review → Evidence → Evaluation / Monitoring. When **Verify integrity** lists `replay_*.json` files as "added after this evidence version", this is normal: replays are added after the evidence version was built.

Choose your **role** in the left sidebar. Only the **Business reviewer** role can record decisions (SRS FR-UI-11). There is no login: the reviewer ID is typed by hand (see [docs/LIMITATIONS.md](docs/LIMITATIONS.md)).

## 3. Command line (CLI)

Every command is run from the project folder and starts with `.venv\Scripts\python -m aegis`. The interface and the command line call the same code, so they give the same results. Add `--json` for machine-readable output and `--debug` for full technical details if something fails. `python -m aegis <command> --help` shows the options.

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

### 3.1 Replay a run (reproduce it)

```bat
.venv\Scripts\python -m aegis replay RUN-20261214-153012-reference-a1f3
```

A **replay** reruns stages 1–4 (load, quality, detect, explain) from the input file and settings saved *inside* the original run folder, then compares the results. It passes only if the alert IDs are identical and every score differs by at most 1e-9 (0.000000001, set in the profile as `evidence.replay_score_tolerance`). The comparison is saved as `replay_<new_run_id>.json` in both run folders. The same check exists on the Evidence page ("Check the evidence" → "Replay the run"). Each run also contains `evidence_v1/reproduce.md` with the exact commands and file hashes.

### 3.2 Verify integrity

```bat
.venv\Scripts\python -m aegis verify RUN-20261214-153012-reference-a1f3
```

**Verify** recomputes the SHA-256 fingerprint of every file listed in the evidence file index (`manifest.json`) and lists any changed or missing file. Nothing is written. A **SHA-256 hash** is a 64-character code computed from a file's bytes; if one byte changes, the code changes. It detects changes; it does not prevent them.

### 3.3 Evaluate the test run (fair order)

The test dataset contains 11 deliberate data problems. Their positions are in a **sealed error register** (`data/sealed/`), which detection never reads.

```bat
.venv\Scripts\python -m aegis run --dataset test --run-by your.name
.venv\Scripts\python -m aegis freeze <test_run_id>
.venv\Scripts\python -m aegis evaluate <test_run_id>
```

1. `freeze` saves the fingerprint of the alerts (`frozen.json`) **before** any comparison. The comparison refuses a run that is not frozen or whose alerts changed after freezing.
2. `evaluate` applies the matching rule fixed in advance ([config/matching_rule_v1.0.yaml](config/matching_rule_v1.0.yaml)) and writes `evaluation.json` and `evaluation.md` in the run folder: each deliberate change found or missed, **recall** (share of deliberate errors found) and **precision** (share of alerts that match a deliberate error). Alerts that match no deliberate change are listed separately: they may be genuine movements in the original data.

The Evaluation page does the same in two steps: "Step 1 – Freeze the alerts" (button "Freeze the alerts of this run"), then "Step 2 – Compare with the answer key" (button "Open error register and compare").

Official results: see [Official runs](#10-official-runs) below.

### 3.4 Settings and environment variables

All thresholds, windows, countries, limits, seeds and the retention period live in YAML files in [config/](config) (YAML = a simple text format for settings). Nothing is hard-coded (SRS NFR-01).

| File | What it holds |
|---|---|
| `config/profile_bis_credit_v1.0.yaml` | The use-case profile: data sources, series, countries, periods, detection thresholds, review statuses, evidence rules, seed, retention (5 years) |
| `config/control_catalogue_v1.1.yaml` | Every control (LD, DQ, DT, EX, RV, EV) with owner, rule, threshold, severity, evidence, failure handling. v1.1 = v1.0 with YAML quoting fixed (D-010) |
| `config/evidence_checklist_v1.0.yaml` | The evidence checklist used to compute completion % |
| `config/matching_rule_v1.0.yaml` | How alerts are matched to the error register (fixed before the first comparison) |
| `config/app_settings_v1.0.yaml` | File paths only: datasets, default profile, runs folder |
| `config/reviewer_time_test_v1.0.yaml`, `config/governance_v1.0.yaml` | Reviewer-time test and governance settings |

Two optional environment variables point the app and the CLI elsewhere (useful for tests, rehearsals or a second use case):
- `AEGIS_APP_SETTINGS` – path of another app-settings YAML file.
- `AEGIS_RUNS_DIR` – another folder for runs (instead of `runs\`).

```bat
set AEGIS_RUNS_DIR=C:\Temp\aegis_rehearsal_runs
.venv\Scripts\python -m aegis run --dataset reference
```

## 4. Run the automated tests

```bat
.venv\Scripts\python -m pytest -q
```

Or in VS Code: task "AEGIS: run all tests". The tests use temporary folders; your real `runs\` folder is not changed. The test report is in [qa/TEST_REPORT.md](qa/TEST_REPORT.md); open defects in [qa/DEFECTS.md](qa/DEFECTS.md).

Developers only: [requirements-dev.txt](requirements-dev.txt) adds Playwright, used to re-take the screenshots in `docs/screenshots/` with the Microsoft Edge already installed on Windows. It is not needed to run AEGIS.

## 5. Project structure

```
Datathon/
├─ README.md                 this file
├─ setup.bat / run_app.bat   one-click setup and start (Windows)
├─ requirements.txt          pinned library versions
├─ config/                   all settings (profile, control catalogue, checklist, matching rule, app settings)
├─ data/
│  ├─ raw/                   the two BIS downloads, never modified (+ SOURCE_RECORD.md with URL, date, SHA-256)
│  ├─ reference/             reference_v1.csv (1,188 untouched values) + meta.json
│  ├─ test/                  test_v1.csv (copy with 11 deliberate problems) + meta.json
│  └─ sealed/                the error register (answer key) – never read by detection
├─ scripts/                  build_reference.py, make_test_set.py (how the datasets were made)
├─ aegis/                    the application code
│  ├─ pipeline/              stages 1 Load, 2 Quality, 4 Explain, 5 Review, the runner, run reading
│  ├─ detection/             stage 3: M1 rules, M2 robust z-score, M3 change-point, M4 peers, ranking
│  ├─ evidence/              stage 6: evidence pack, manifest, checklist, report, verify, replay
│  ├─ evaluation/            freeze, evaluate (only code allowed to read data/sealed), reviewer-time test
│  ├─ governance/            governed settings changes (new profile versions)
│  └─ __main__.py            the command line
├─ app/                      the Streamlit interface (Home.py + pages/ + ui/)
├─ runs/                     one folder per run (evidence)
├─ governance/               change log, active profile record, archived profiles
├─ reviewer_time/            reviewer-time test sessions (created at first use)
├─ tests/                    automated tests (pytest)
├─ qa/                       test report, defect list, final QA report
└─ docs/                     analysis, requirements, design, methods, evidence fields, glossary, limitations, …
```

The six stages are separate modules with defined inputs and outputs ([docs/INTERFACES.md](docs/INTERFACES.md)). Detection or the dashboard can be replaced without changing the evidence formats (SRS NFR-02).

## 6. Where the evidence lives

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

`evidence_v1` is written at the end of the run. After review, **Close review & regenerate evidence** creates `evidence_v2` (v1 is kept), and so on. Open `report.html` in any browser; it works offline. Every field is explained in [docs/EVIDENCE_FIELDS.md](docs/EVIDENCE_FIELDS.md).

## 7. Schedule a run (Windows Task Scheduler)

A **production analyst** can schedule a run instead of starting it by hand (SRS §4.11, assumption A4). Example: run the reference dataset every day at 07:00. Type this in one line in a terminal (adapt the folder):

```bat
schtasks /Create /TN "AEGIS reference run" /SC DAILY /ST 07:00 /TR "cmd /c cd /d C:\Users\PC\Desktop\Datathon && .venv\Scripts\python -m aegis run --dataset reference --run-by scheduler >> scheduled_runs.log 2>&1"
```

Remove it with `schtasks /Delete /TN "AEGIS reference run" /F`. On Linux, the same command line can go in a cron entry. Scheduled runs appear on the Runs page with `run_by = scheduler`.

## 8. Add a new use case (for the MPIT team)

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

**Changing a setting later (governance).** Never edit an active profile. Use the governed change workflow (SRS FR-GOV-03): the Governance page form, or

```bat
.venv\Scripts\python -m aegis change --param detection.peers.threshold --value 4.0 --requested-by control.owner --reason "Peer alerts too frequent in 2020"
```

This creates a new profile version (e.g. v1.1; v1.0 stays unchanged and a copy is archived in `governance\archive\`), runs a non-regression test (the reference run with the old and the new profile must both complete with complete evidence), writes `governance\change_log.jsonl`, and activates the new version only if the test passes. Rules: [config/governance_v1.0.yaml](config/governance_v1.0.yaml).

## 9. Troubleshooting

| Problem | What to do |
|---|---|
| `python` is not recognised | Reinstall Python with "Add python.exe to PATH", or use `py -3.12` |
| `The virtual environment is missing. Run setup.bat first.` | Run `setup.bat` |
| Port 8501 already in use | Another AEGIS window is open; close it, or open the URL it shows (8502, …) |
| scikit-learn blocked by Windows | Ignore; only the optional method M5 needs it (D-014) |
| Load check LD-03 fails (hash mismatch) | The dataset file was changed or converted (e.g. line endings). Get a fresh copy; never edit `data\` files (see `.gitattributes`, D-033) |
| Load check LD-05 shows WARN (data age) | The BIS download is older than `load.max_data_age_days` (400 days) in the profile. The run continues; download new data and build a new dataset version |
| `evaluate` refused | Freeze the test run first (`aegis freeze <run_id>`); evaluation only works on frozen test runs |

## 10. Official runs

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

## 11. Documentation

| Document | Content |
|---|---|
| [docs/01_ANALYSIS.md](docs/01_ANALYSIS.md) | Context, data findings, test design, method choice, assumptions |
| [docs/02_SRS.md](docs/02_SRS.md) | Requirements with IDs; §6 = definition of done |
| [docs/03_TECHNICAL_DESIGN.md](docs/03_TECHNICAL_DESIGN.md), [docs/INTERFACES.md](docs/INTERFACES.md) | Architecture and data contracts |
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
