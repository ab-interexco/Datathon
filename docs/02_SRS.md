# AEGIS MVP – Software Requirements Specification (SRS)

Version 1.0 · 14 December 2026
Read first: `docs/01_ANALYSIS.md` (context, data, decisions). Technical details: `docs/03_TECHNICAL_DESIGN.md`.

Priority: **M** = Must (needed to pass or graded heavily), **S** = Should, **C** = Could. Build all M first, then S, then C.
Every requirement has an ID. Code, tests and the traceability table (`docs/TRACEABILITY.md`, produced at the end) refer to these IDs.

---

## 1. Purpose and scope

AEGIS loads a saved BIS dataset, checks its quality, detects unusual observations with several methods, explains every alert, records human review decisions, and produces a complete, verifiable and replayable evidence pack for every run.

In scope: the 6 processing stages, a web interface (Streamlit), a command line, evidence generation, replay, evaluation against a sealed error register, the reviewer-time test, automated tests, documentation.
Out of scope: real authentication, a database server, SG internal data, cloud deployment, natural-language search, exchange-rate data.

## 2. Definitions

| Term | Meaning |
|---|---|
| Run | One execution of the 6 stages on one saved dataset with one profile version. Has a unique `run_id`. |
| Profile | The use-case settings file (`config/profile_bis_credit_v*.yaml`): data mapping, countries, series, thresholds, windows, severities, escalation, seed, retention. |
| Control catalogue | `config/control_catalogue_v*.yaml`: every check with its ID, owner, rule, threshold, severity, evidence, failure handling. |
| Alert | A potential issue found by a check or a method. Never a confirmed error. |
| Evidence pack | All files of a run, under `runs/<run_id>/`, listed in a manifest with SHA-256 hashes. |
| Manifest | The index of evidence files: path, format, SHA-256, created_at, status. |
| Reference dataset | The untouched selection of BIS data (not free of unusual movements). |
| Test dataset | A copy of the reference with deliberate errors. |
| Error register | The answer key listing every deliberate error. Sealed: detection never reads it. |
| MAD | Median absolute deviation: a measure of spread that ignores extreme values. |
| Robust z-score | `|x − median| ÷ (1.4826 × MAD)` over a past window. |
| PELT / CUSUM | Change-point methods: find where the level of a series changes durably. |

## 3. Users and roles

Production analyst, Business reviewer, Control owner, Internal reviewer/auditor, Model/data specialist (see `01_ANALYSIS.md` §3). The role is chosen in the sidebar. Only the Business reviewer can record a decision on an alert (S: FR-UI-11).

## 4. Functional requirements

### 4.1 Data preparation (DATA)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-DATA-01 | M | Keep the raw BIS zips unchanged in `data/raw/` with URL, date, size, SHA-256 (`SOURCE_RECORD.md`). | Hashes recomputed equal the record. Already done on 14 Dec. |
| FR-DATA-02 | M | `scripts/build_reference.py` builds `data/reference/reference_v1.csv` from the raw zips: 6 countries × 3 series (CREDIT, RATIO, GAP) × 2010-Q1…2026-Q2, original values. | 1,188 rows; columns of §7.1; meta JSON with source hashes, filters, periods, units, row count and the file's own SHA-256. |
| FR-DATA-03 | M | Keep only necessary fields (§7.1). | No extra column in the reference file. |
| FR-DATA-04 | M | `scripts/make_test_set.py` copies the reference and injects the 11 errors of `01_ANALYSIS.md` §7.1 at random positions (fixed seed, stored in the register). Saves `data/test/test_v1.csv`. | File exists, different hash from the reference; constraints of §7.1 respected. |
| FR-DATA-05 | M | Write the error register to `data/sealed/error_register_v1.json`: for each error its id, series_id, country, series, period(s), error_type, expected anomaly code, original value(s), new value or action (for a deleted row: its identifying fields), parameters (multiplier, %, spread used). Record its SHA-256 in `data/sealed/REGISTER_HASH.txt`. | Register valid JSON; hash file present. |
| FR-DATA-06 | M | Sealing: the folder `data/sealed/` is never read by anything under `aegis/pipeline/` or `aegis/detection/`. A test enforces it (static scan of imports and paths). | `tests/test_sealing.py` passes. |
| FR-DATA-07 | M | Data dictionary in `docs/DATA_DICTIONARY.md`. | Every column and code explained. |

### 4.2 Stage 1 – Load (LOAD)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-LOAD-01 | M | Load a saved dataset file (reference or test) named in the run request. | Works for both files. |
| FR-LOAD-02 | M | Run controls LD-01 required columns, LD-02 types and formats (period `YYYY-Qn`, numeric or empty value), LD-03 file hash equals the hash recorded in the dataset meta, LD-04 row count within ±2% of expected, LD-05 data age (file date vs run date ≤ configured max). | Each result PASS/WARN/FAIL with detail. |
| FR-LOAD-03 | M | Output `stage1_load.json`: source reference, file name, SHA-256, load timestamp, row count, check results. | File in evidence pack. |
| FR-LOAD-04 | M | If LD-01, LD-02 or LD-03 fails: stop the run, status `FAILED_LOAD`, log the reason, still write the evidence pack (marked incomplete). | Test with a corrupted file. |

### 4.3 Stage 2 – Data quality (DQ)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-DQ-01 | M | DQ-01 completeness: list expected vs available periods per series. Missing row → alert AN01 reason `MISSING_PERIOD`; row with empty value → AN01 reason `MISSING_VALUE`. Severity High if the latest required period is missing, else Medium. | Both cases give different reason codes and texts. |
| FR-DQ-02 | M | DQ-02 uniqueness: one row per series_id + period. Duplicate → AN02 `DUPLICATE`, High. | Duplicate detected; identifying fields shown. |
| FR-DQ-03 | M | DQ-03 validity: value within limits from the profile (CREDIT > 0; RATIO 0–1000; GAP −150…150). Breach → alert `OUT_OF_LIMITS`, High. | |
| FR-DQ-04 | M | DQ-04 timeliness: every series reaches the expected last period. | |
| FR-DQ-05 | M | DQ-05 reconciliation: rows in = rows excluded + rows passed. | Numbers saved. |
| FR-DQ-06 | M | Output `stage2_quality.json` (each check, result, affected rows) and the cleaned dataset `stage2_clean.csv` (duplicates removed keeping the first, empty values excluded) used by detection. Continue or stop by severity (stop only if > 20% rows excluded). | |

### 4.4 Stage 3 – Detection (DET)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-DET-01 | M | M1 rules – DT-02 stale series: 3 or more identical consecutive values (configurable `stale.min_identical`) → AN05 `STALE_SERIES`, Medium. | No stale alerts on the reference (RATIO rounding does not trigger). |
| FR-DET-02 | M | M1 rules – DT-03 cross-series: implied GDP = CREDIT ÷ RATIO × 100 for the same country and quarter; if its quarter-on-quarter change exceeds `cross_series.max_implied_gdp_change_pct` (default 6.0) → AN07 `CROSS_SERIES_INCONSISTENCY`, High. Alert names both series and the compared values. | |
| FR-DET-03 | M | M2 robust z-score (DT-01): on quarterly changes (log-change for CREDIT, difference for RATIO and GAP), past window of 20 quarters (minimum 12), score = robust z; alert AN03 `POINT_SPIKE` (or `POINT_DROP` by sign) when score > 3.5. Severity High if score ≥ 7, else Medium. Expected range = median ± 3.5 × spread, converted back to a value range. | |
| FR-DET-04 | M | M3 change-point (DT-01b): PELT (ruptures, model `l2`, penalty from profile) or CUSUM on each series' quarterly changes standardised by MAD. For each change point, compare mean level of the 4 quarters before and after; alert AN04 `PERSISTENT_SHIFT` if the relative shift ≥ profile threshold and it lasts ≥ 4 quarters; High. Report change date, values before and after. | |
| FR-DET-05 | M | M4 peer divergence (DT-04): for each series type and quarter, compare a country's quarterly change with the median of the 5 other countries, divided by a pooled robust spread of past peer differences (20 quarters). Score > 3.5 → AN06 `PEER_DIVERGENCE`, Medium. Records the comparison group, peer median and peer values. | |
| FR-DET-06 | S | Optional M5 Isolation Forest on [change_credit, change_ratio, change_gap, peer_dev] per country-quarter; seed from profile; flagged only as extra evidence (method `M5_IFOREST`). | Seed saved. |
| FR-DET-07 | M | Each method declares a version string (e.g. `M2_ROBUST_Z v1.0`) and its parameters; recorded in every alert and in `model_evidence.json`. | |
| FR-DET-08 | M | Ranking: one list across methods. Group alerts on the same series_id + period into one alert group (keep each method's evidence). Rank by severity (High 3, Medium 2, Low 1), then by max normalised score (score ÷ threshold), then by number of methods agreeing. | Ranks 1…n without gaps. |
| FR-DET-09 | S | Fallback: if a method cannot run on a series (fewer than 12 history points, solver error), record it in the step log and in `stage3_detect.json` as `method_skipped` with reason; rules still run. | |
| FR-DET-10 | M | Deterministic: same input + profile + versions → identical alerts and scores. | Replay test. |

### 4.5 Stage 4 – Explanation (EXP)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-EXP-01 | M | Every alert record contains: `alert_id`, `run_id`, `series_id`, `country`, `series`, `period`, `observed_value`, `method`, `method_version`, `anomaly_code`, `reason_code`, `score`, `threshold`, `severity`, `rank`, `expected_range` (if computed), `comparison_group` and `reference_values` (if used), `supporting_observations` (list of {series_id, period, value}), `triggering_factors`, `summary`, `review_status` = `New`. | 100% of alerts have all mandatory fields. |
| FR-EXP-02 | M | `alert_id` is deterministic and independent of the run: `<ANOMALY_CODE>-<COUNTRY>-<SERIES>-<PERIOD>-<METHOD>`, e.g. `AN03-DE-CREDIT-2024Q2-M2`. The group id is `G-<COUNTRY>-<SERIES>-<PERIOD>`. | Same IDs on replay. |
| FR-EXP-03 | M | Plain summary ≤ 80 words from a template per reason code, filled only with detection results (never from the register). Never says "error" as a fact; uses "may", "unusual", "needs review". | Word count test; forbidden-words test. |
| FR-EXP-04 | M | Supporting observations: the 4 previous and 1 next quarters of the series; for AN06 the peer values; for AN07 both series and the implied GDP. | |
| FR-EXP-05 | M | EX-01 check: each alert has all mandatory fields and the summary matches the method (the numbers quoted equal the alert's score and threshold). Otherwise `explanation_status = INCOMPLETE` and an evidence gap is counted. | |
| FR-EXP-06 | M | Output `stage4_alerts.json` (all alerts) and `stage4_alerts.csv`. | |

### 4.6 Stage 5 – Human review (REV)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-REV-01 | M | Statuses: New (automatic), Confirmed anomaly, Expected movement, False positive, Deferred. | |
| FR-REV-02 | M | Required fields per status (RV-01). All decisions: reviewer_id, decided_at (ISO timestamp, Europe/Paris), reason. Confirmed anomaly: + proposed_action. Expected movement: + why_valid. False positive: + feedback_label (one of `threshold_too_low`, `genuine_economic_event`, `data_revision`, `method_limitation`, `other`). Deferred: + information_needed, follow_up_owner, target_review_date. | Incomplete decision refused with a clear message; alert stays unresolved. |
| FR-REV-03 | M | Decisions are appended to `runs/<run_id>/reviews.jsonl`; a new decision on the same alert creates a new version (`version` n+1), earlier ones are kept. Current status = latest version. | |
| FR-REV-04 | M | After review, "Close review & regenerate evidence" creates evidence version v2 (v1 kept) including the reviews. | |
| FR-REV-05 | S | RV-02: Deferred alerts past target date shown as overdue (reminder), then flagged for escalation after `escalation_days`. | |
| FR-REV-06 | S | Feedback export `feedback.csv` (alert_id, method, status, feedback_label) for threshold tuning. | |
| FR-REV-07 | C | RV-03: if the app ever proposes a status, a share of accepted-unchanged proposals is flagged for second review. | |

### 4.7 Stage 6 – Evidence (EVD)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-EVD-01 | M | Evidence pack under `runs/<run_id>/evidence_v<k>/` with the 10 components of brief Appendix B (see `03_TECHNICAL_DESIGN.md` §6). Never overwritten. | |
| FR-EVD-02 | M | `manifest.json`: every evidence file with relative path, format, SHA-256, created_at, status. | Hashes recomputed equal. |
| FR-EVD-03 | M | Evidence checklist `config/evidence_checklist_v1.0.yaml`, defined before assessed runs, versioned. One item per field per record (each alert's fields and each decision's fields are separate items). | |
| FR-EVD-04 | M | Completion = 100 × complete applicable items ÷ applicable items. Exclusions only when inapplicable, with reason (e.g. no seed for a non-random method; review fields for alerts still New). Zero counts recorded as 0, never blank. Save numerator, denominator, exclusions, missing list in `completeness.json`. | |
| FR-EVD-05 | M | EV-01: completion ≥ 95%. EV-02 blockers: saved input, execution settings (profile + catalogue), software versions, manifest. Any blocker missing → pack `INCOMPLETE` whatever the %. Any missing required item → `INCOMPLETE` even if ≥ 95%. Raise AN08 `EVIDENCE_GAP` alert listing the missing items. | Test: delete a file → INCOMPLETE + AN08. |
| FR-EVD-06 | M | Machine-readable JSON for every record + readable report `report.html` (and `report.pdf` if possible) generated automatically. | |
| FR-EVD-07 | M | `environment.json`: Python version, all library versions (`pip freeze`), git commit (or "no-git"), profile version, catalogue version, checklist version, random seeds. | |
| FR-EVD-08 | M | Saved input: a copy of the exact input file inside the pack (`input/`), plus its hash. | |
| FR-EVD-09 | M | EV-04 replay: `aegis replay <run_id>` reruns stages 1–4 from the saved input, saved profile and catalogue, compares alert IDs (must be identical) and scores (|Δ| ≤ 1e-9), writes `replay_<new_run_id>.json` in the original run folder and in the new run. | |
| FR-EVD-10 | S | EV-03 integrity: `aegis verify <run_id>` recomputes all hashes against the manifest and lists changed or missing files. | |
| FR-EVD-11 | M | Retention period read from the profile (`evidence.retention_years`), written in run identity; never hard-coded. | |
| FR-EVD-12 | M | Each stage writes its output as it finishes (not only at the end); a crash leaves the partial pack plus `run_status = FAILED_<STAGE>`. | |

### 4.8 Interface (UI) – Streamlit

| ID | P | Requirement |
|---|---|---|
| FR-UI-01 | M | Home / Run page: choose dataset (reference or test), profile version; "Run AEGIS" button; live progress of the 6 stages; result summary. |
| FR-UI-02 | M | Alerts dashboard: KPI row (rows loaded, checks passed/failed, alerts by severity, evidence completion %, run status); ranked alert table; filters country, period range, severity, method, review status (combined). |
| FR-UI-03 | M | Alert detail: explanation summary, reason code, score vs threshold, triggering factors, supporting observations table, chart of the series with the alert point highlighted and expected range band, peers chart for AN06, both series for AN07. |
| FR-UI-04 | M | Review form: status selector; fields appear according to status; required fields enforced with clear messages; decision history of the alert. |
| FR-UI-05 | M | Runs list: searchable/filterable by run ID, date, dataset, status, completion %; open any run. |
| FR-UI-06 | M | Evidence page: completion %, blockers (red), missing items list, manifest table, buttons Verify integrity (EV-03), Replay run (EV-04) with comparison result, download report and JSON. |
| FR-UI-07 | M | Evaluation page (data specialist): shows "register sealed" until the test run's alerts are frozen; then "Open error register" compares and shows found/missed per error, precision, recall, unmatched alerts. |
| FR-UI-08 | M | Reviewer-time test page: format A (bare list: series, period, score) and format B (ranked explained alerts) for the same 10–20 alerts; timer per decision; records order of formats, reviewer, status, seconds; results: median per format, agreement %, unresolved. |
| FR-UI-09 | S | Monitoring page: alerts per period and per method over time; thresholds in use; found/missed per run. |
| FR-UI-10 | S | Governance page: profile versions, change requests (who, why, old → new value, approval), non-regression result, active version. |
| FR-UI-11 | S | Role selector in the sidebar; decision buttons enabled only for Business reviewer. |
| FR-UI-12 | M | Wording: plain English, no jargon without a tooltip; "alert = possible issue" banner on alert pages. Consistent colours: High red, Medium orange, Low grey. |

### 4.9 Evaluation (EVAL)

| ID | P | Requirement | Acceptance |
|---|---|---|---|
| FR-EVAL-01 | M | Freeze: `aegis freeze <run_id>` hashes `stage4_alerts.json` into `frozen.json` before any comparison. Compare refuses unfrozen runs. | |
| FR-EVAL-02 | M | Matching rule (fixed now): an alert matches an error when it is on the same series_id (for AN07 the other series of the same country also counts) and its period is between the first modified period and the period just after the last one (for a deleted row: the missing period). An error is found when ≥ 1 alert matches. | Rule stored in `config/matching_rule_v1.0.yaml` before first comparison. |
| FR-EVAL-03 | M | `aegis evaluate <run_id>` writes `evaluation.json` and `evaluation.md`: per error found/missed and by which method; counts; recall = errors found ÷ errors; precision = alerts matching an error ÷ alerts; unmatched alerts listed separately with a short note (may be genuine). | |
| FR-EVAL-04 | M | Reference run report `docs/REFERENCE_RUN_NOTES.md`: each alert on untouched data with a plain note on possible genuine economic causes (COVID 2020, inflation 2021–23, etc.). Never assume all are false positives. | |
| FR-EVAL-05 | M | Reviewer-time test results `docs/REVIEWER_TIME_TEST.md`: median time per format, agreement %, unresolved alerts, order effect and other limitations; claim time saving only if measured. | |

### 4.10 Governance (GOV)

| ID | P | Requirement |
|---|---|---|
| FR-GOV-01 | M | Control catalogue file with all fields of brief App. C.2 for LD-01…05, DQ-01…05, DT-01…04, EX-01, RV-01…03, EV-01…04 (provided: `config/control_catalogue_v1.0.yaml`). |
| FR-GOV-02 | M | Every run records profile, catalogue, checklist and method versions. |
| FR-GOV-03 | S | Threshold change workflow: `aegis change --param <path> --value <v> --requested-by <id> --reason <text>` creates profile v1.1 (v1.0 archived, never overwritten), runs non-regression tests, writes `governance/change_log.jsonl`. |

### 4.11 Command line (CLI)

`python -m aegis run --dataset {reference|test} [--profile path] [--run-by id]`, `replay <run_id>`, `verify <run_id>`, `freeze <run_id>`, `evaluate <run_id>`, `list`, `change ...` (S). Schedule example documented for Windows Task Scheduler (S).

## 5. Non-functional requirements

| ID | P | Requirement |
|---|---|---|
| NFR-01 | M | Settings never in code: thresholds, windows, countries, series, severities, limits, seed, retention all in YAML config. |
| NFR-02 | M | Separation: each stage is its own module with a typed input and output (see technical design); UI and CLI call the same pipeline. Detection or dashboard can be replaced without changing evidence formats. |
| NFR-03 | M | Reproducibility: pinned versions in `requirements.txt`; deterministic code; seeds saved. |
| NFR-04 | M | A full run on 1,188 rows completes in < 60 seconds on a laptop. |
| NFR-05 | M | Runs on Windows 10/11 and Linux with Python 3.11+. One-command setup and start (`setup.bat` / `run_app.bat`, plus `make`-free instructions). |
| NFR-06 | M | Append-only storage: no evidence or decision file is overwritten; corrections create new versions. |
| NFR-07 | M | Public data only; no external service receives data (no LLM calls on data). |
| NFR-08 | M | Automated tests (pytest) pass: reference run, each error type detected (non-regression), missing evidence → INCOMPLETE + AN08, replay identical, sealing, summary ≤ 80 words, required review fields. |
| NFR-09 | M | Plain-language UI and docs; technical terms defined at first use (`docs/GLOSSARY.md`). |

## 6. Acceptance criteria for the MVP (definition of done)

1. Both datasets run end-to-end from UI and CLI.
2. Test run: alerts frozen, then evaluation shows found/missed, precision, recall; target recall ≥ 9/11.
3. Reference run: alerts explained in `REFERENCE_RUN_NOTES.md`.
4. 100% of alerts have reason code + supporting observations; summaries ≤ 80 words.
5. Evidence completion ≥ 95% on both runs; packs marked COMPLETE only if no item missing.
6. Replay of one run: identical alert IDs, score differences ≤ 1e-9.
7. A review decision recorded in the UI with required fields enforced; evidence v2 generated.
8. Reviewer-time test tool works; results file filled (with real or rehearsal data, clearly labelled).
9. `pytest` green; README setup tested from a clean folder.
10. Docs complete: README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST.

## 7. Data requirements

### 7.1 Tidy dataset format (reference and test)

| Column | Type | Example |
|---|---|---|
| series_id | str | `FR.CREDIT` |
| country | str (ISO2) | `FR` |
| series | str | `CREDIT` / `RATIO` / `GAP` |
| source_dataset | str | `WS_TC` / `WS_CREDIT_GAP` |
| unit | str | `XDC_BN` / `PCT_GDP` / `PP_GDP` |
| period | str | `2024-Q2` |
| value | float or empty | `6238.628` |

### 7.2 Brief traceability (summary)

| Brief section | Requirements |
|---|---|
| §3.2 test design | FR-DATA-*, FR-EVAL-* |
| §4.1 design principles | NFR-01…03, FR-DATA-03, FR-EVD-05 |
| §4.2 six stages | FR-LOAD, FR-DQ, FR-DET, FR-EXP, FR-REV, FR-EVD |
| §5.1 detection | FR-DET-01…10 |
| §5.2 explanation | FR-EXP-01…06 |
| §5.3 review | FR-REV-01…07 |
| §5.4 + App. B evidence | FR-EVD-01…12 |
| §6.1–6.4 deliverables | FR-UI-*, §6 acceptance, docs |
| §7.2 thresholds | FR-EVD-04/05/09, FR-EXP-01 |
| §7.3 reviewer-time | FR-UI-08, FR-EVAL-05 |
| App. A anomaly catalogue | AN01–AN08 in FR-DQ/FR-DET/FR-EVD |
| App. C controls | FR-GOV-01, control catalogue |
| App. D.3 extensions | FR-DET-06, FR-GOV-03, FR-REV-07 |
