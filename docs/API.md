# AEGIS – Web API (for the React interface)

Version 2.4 · batches B1–B6 + Import new data + public mode + sign-in + AI suggestion (D-043…D-070, defects D-07, D-11, D-13, D-19, D-20, D-21) · 15 December 2026 · owner: pipeline-engineer · source: `api/main.py`, `api/views.py`, `api/jobs.py`, `api/alerts_view.py`, `api/review_view.py`, `api/evidence_view.py`, `api/practice_view.py`, `api/more_view.py`, `api/imports_view.py`, `api/public_mode.py`, `api/identity.py`, `api/assist.py`

A thin local API over the existing `aegis` package (docs/05_UI_REDESIGN.md §3). **No business logic lives in the API:** every endpoint calls an existing `aegis` function and returns its result as JSON. Official names (statuses, severities, review statuses, control results) are returned exactly as stored; the interface turns them into simple words (`web/src/lib/words.ts`).

## 1. Start and general rules

| Item | Value |
|---|---|
| Start | `run_app.bat` (double-click) or `.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8501` or `.venv\Scripts\python -m api` |
| Address | http://localhost:8501 (D-040). Classic Streamlit fallback: `run_app_classic.bat` → http://localhost:8502 |
| Network | bound to 127.0.0.1 only; requests whose `Host` is not `localhost` / `127.0.0.1` (or `testserver` for TestClient) get **400** in JSON `{"detail": "This application only answers on this computer: open it at http://localhost:8501."}` (local-only app without login, D-037, NFR-07; defect D-07 fixed) |
| Format | JSON in and out, UTF-8. NaN/inf are returned as `null`. API answers carry `Cache-Control: no-store` |
| Errors | always `{"detail": "<plain English message>"}` (validation errors add `"fields": [{"field", "message"}]`). Unknown `/api/...` address → 404; known address with a wrong method → 405; unexpected problem → 500 with a generic message; the traceback is only written to the server window, never returned |
| Runs folder | the one from `config/app_settings_v1.0.yaml`, or `AEGIS_RUNS_DIR` if set (use a scratch folder for tests that write) |
| Developer docs | http://localhost:8501/api/docs (OpenAPI at `/api/openapi.json`) |

### Static interface (React build)
- `web/dist` exists → `GET /` and every non-`/api` page address (e.g. `/alerts`, `/decide/<alert_id>`) return `web/dist/index.html` (single-page app; React Router decides).
- Real files are served as they are: `/assets/*` (cached 1 year, file names are hashed by Vite), `/logos/*`, other files at the root of `web/dist`.
- A missing file under `/assets/` or `/logos/`, or any missing address with a file extension (`.js`, `.css`, `.png`, `.ico`, …) → 404 JSON (never the HTML page). Paths cannot leave `web/dist`.
- `web/dist` missing → `GET /` (and any page) returns a small HTML page: "The interface is not built yet – run npm run build in web/".
- Put alert IDs in page addresses with `encodeURIComponent` (good practice). Current IDs contain no `/`: the run-level evidence alert is `AN08-RUN-EVIDENCE-V<k>-EV` (its `period` field is `N/A`, but the ID uses `V<k>`). The API accepts `/` in alert IDs anyway (`{alert_id:path}`).

## 2. Endpoints delivered (B1)

### GET /api/health
`{"ok": true, "aegis_version": "1.0.0", "api_version": "1.0"}`

### GET /api/runs
All saved runs, **newest first** (`aegis.pipeline.runs.list_runs()`; FR-UI-05). JSON array; one item per run:
```json
{
  "run_id": "RUN-20261214-152922-test-592b",
  "started_at": "2026-12-14T15:29:22+01:00",
  "ended_at": "2026-12-14T15:29:23+01:00",
  "dataset": "test",                      // "reference" | "test"
  "run_by": "lead-official",
  "status": "COMPLETED",                  // RUNNING | COMPLETED | FAILED_LOAD | FAILED_QUALITY | FAILED_DETECT | FAILED_EXPLAIN | FAILED_EVIDENCE | UNKNOWN
  "recorded_status": "COMPLETED",         // as written in run.json (status may say FAILED_EVIDENCE when the pack crashed afterwards)
  "profile_version": "1.0",
  "catalogue_version": "1.1",
  "replay_of": null,                      // run_id of the original run when this run is a replay
  "evidence_version": 1,                  // latest evidence_v<k>, null if none
  "completion_pct": 100.0,                // null if no evidence
  "evidence_status": "COMPLETE",          // COMPLETE | INCOMPLETE | null
  "alerts_total": 82,                     // null if stage 4 never wrote alerts
  "alerts_by_severity": {"High": 22, "Medium": 60, "Low": 0},   // null if no alerts file
  "frozen": true,                         // frozen.json present (FR-EVAL-01)
  "evaluated": true                       // evaluation.json present (FR-EVAL-03)
}
```
Same keys as `list_runs()` (`LIST_RUN_KEYS`) minus `run_dir` (local folder path, not sent), plus `frozen` and `evaluated`. Missing values are `null`, never an error.

### GET /api/runs/{run_id}
Summary of one run (`load_run` + `run_summary`; FR-UI-01, FR-UI-06). Unknown or invalid ID → `404 {"detail": "No check found with the ID <run_id>."}`.
```json
{
  "run_id": "RUN-20261214-152922-test-592b",
  "status": "COMPLETED", "recorded_status": "COMPLETED",
  "dataset": "test", "run_by": "lead-official",
  "started_at": "2026-12-14T15:29:22+01:00", "ended_at": "2026-12-14T15:29:23+01:00",
  "profile_id": "BIS-CREDIT", "profile_version": "1.0", "catalogue_version": "1.1",
  "checklist_version": "1.0", "aegis_version": "1.0.0",
  "replay_of": null, "retention_until": "2031-12-14",
  "failure_message": null,                // first 'failure' message of the execution log (failed runs)
  "input": {"file_name": "test_v1.csv", "dataset_version": "v1", "sha256": "b9c8…", "row_count": 1188,
            "download_date": "2026-12-14", "data_age_days": 0},
  "stages": [                             // always 6 items, in this order
    {"key": "load", "status": "done", "started_at": "…", "ended_at": "…", "duration_s": 0.033,
     "rows_in": 1188, "rows_out": 1188, "warnings": 0, "message": "Stage load finished"},
    {"key": "quality", "status": "done", "rows_in": 1188, "rows_out": 1186, "warnings": 2, "…": "…"},
    {"key": "detect",  "status": "done", "…": "…"},
    {"key": "explain", "status": "done", "…": "…"},
    {"key": "review",  "status": "waiting", "…": null},
    {"key": "evidence","status": "done", "…": "…"}
  ],
  "counts": {
    "rows_loaded": 1188, "rows_excluded": 2, "rows_clean": 1186,
    "alerts_total": 82, "groups_total": 54,
    "alerts_by_severity": {"High": 22, "Medium": 60, "Low": 0},
    "alerts_by_method": {"M0": 3, "M1": 6, "M2": 41, "M3": 6, "M4": 26},
    "review_status": {"New": 82, "Confirmed anomaly": 0, "Expected movement": 0, "False positive": 0, "Deferred": 0},
    "alerts_decided": 0, "alerts_open": 82, "decisions_recorded": 0
  },
  "evidence": {
    "version": 1, "versions": [1], "status": "COMPLETE", "completion_pct": 100.0, "threshold_pct": 95.0,
    "missing_count": 0, "blockers": [],
    "status_reason": "All required evidence is present: 728 of 728 applicable items complete (100.00%), no blocker missing.",
    "controls": {"EV-01": "PASS", "EV-02": "PASS", "EV-03": "NOT_RUN", "EV-04": "NOT_RUN"}
  },
  "frozen": true, "frozen_at": "2026-12-14T15:29:31+01:00",
  "evaluated": true, "evaluated_at": "2026-12-14T15:29:35+01:00",
  "replays": {"count": 0, "last": null}
}
```
- `stages[].key`: `load` (Open the file) · `quality` (Check quality) · `detect` (Find unusual values) · `explain` (Explain) · `review` (You decide) · `evidence` (Save the proof).
- `stages[].status`: `done` · `failed` · `running` (run still in progress) · `not_run` · for `review` only: `waiting` (some alerts still `New`) or `not_needed` (0 alerts). Read from `execution_log.jsonl` (FR-EVD-12); `review` from the current statuses (FR-REV-03); `evidence` = an `evidence_v<k>` folder exists (or `failed` if the log records an evidence failure).
- `counts.review_status`: current status per alert = latest decision version (FR-REV-03), alerts without decision are `New`. `decisions_recorded` counts every version in `reviews.jsonl` (append-only).
- `evidence` is the **latest** version; `controls` are EV-01…EV-04 results as recorded in its `completeness.json` (`PASS` · `FAIL` · `NOT_RUN`).
- `replays.last` (when present): `{original_run_id, replay_run_id, identical, max_score_diff, tolerance, replayed_at, message}` from the latest `replay_*.json` in the run folder. The comparison file is stored in both the original and the replay run.
- Any part that is missing in the run folder is `null` (partial and failed runs are always shown).

## 3. Endpoints delivered (B2 – Start a check, live progress)

### POST /api/runs
Body: `{"dataset": "reference" | "test", "run_by": "<name or ID>", "profile_version": "1.0"?}`, or for your own file (D-060) `{"dataset": "imported", "import_id": "<from POST /api/imports>", "run_by", "profile_version"?}` → `RunRequest(dataset="imported", input_path=<saved csv>, meta_path=<its .meta.json>, …)`; run IDs look like `RUN-20261215-102338-imported-309b`. Extra 422 `import_id` messages: "Please choose or import the file to check." / "No imported file with the ID X."
Starts `aegis.pipeline.runner.run(RunRequest(dataset, run_by, profile_path))` in a background thread (same call as the CLI and the classic app; NFR-02). Without `profile_version` the runner uses the **active** profile (governance, D-030); with it, the valid profile file of that version from `profile_versions()`.

| Answer | Body |
|---|---|
| **202** started | `{"job_id": "JOB-2c08497d77ce", "run_id": null, "status": "RUNNING"}` (`run_id` is usually still `null`: poll the job) |
| **422** not valid | `{"detail": "Some values are missing or not valid.", "fields": [{"field": "run_by", "message": "Please type your name or ID."}]}` – other messages: `dataset` → "Please choose the data to check: reference or test." / "The data file for this choice was not found: …"; `profile_version` → "There is no valid settings version X."; wrong JSON → `{"field": null, "message": "The request is not valid JSON."}` |
| **409** busy | `{"detail": "A check is already running. Please wait until it has finished."}` (one check at a time) |

### GET /api/jobs/{job_id}
Poll every 0.5–1 s; cheap (reads only the run's `execution_log.jsonl` and folder names) and never fails between the start and the end of the run. Unknown id → 404 (`"This job is not known. …"`, e.g. after a server restart; the run itself stays in the list of past checks).
```json
{
  "job_id": "JOB-2c08497d77ce", "kind": "run",
  "status": "RUNNING",                    // RUNNING | COMPLETED | FAILED_LOAD | FAILED_QUALITY | FAILED_DETECT | FAILED_EXPLAIN | FAILED_EVIDENCE | FAILED_START
  "dataset": "test", "run_by": "b2-check",
  "run_id": "RUN-20261214-175408-test-755c",   // null until the run folder exists (well under a second)
  "created_at": "2026-12-14T17:54:07+01:00", "ended_at": null,
  "stages": [                              // always 6, same item shape as GET /api/runs/{id} stages
    {"key": "load", "status": "done", "started_at": "…", "ended_at": "…", "duration_s": 0.056,
     "rows_in": 1188, "rows_out": 1188, "warnings": 0, "message": "Stage load finished"},
    {"key": "quality", "status": "running", "…": "…"},
    {"key": "detect", "status": "not_run", "…": "…"},
    {"key": "explain", "status": "not_run", "…": "…"},
    {"key": "review", "status": "not_run", "…": "…"},
    {"key": "evidence", "status": "not_run", "…": "…"}
  ],
  "result": null,                          // RunResult when finished (below)
  "message": "The check has started."
}
```
Typical sequence of `stages[].status` while running (observed): `running,·,·,·,·,·` → `done,running,…` → `done,done,running,…` → `done,done,done,running,…` → `done,done,done,done,waiting,running` → job `COMPLETED` with `…,waiting,done`. While the job runs, exactly one of load/quality/detect/explain/evidence is `running` (no flash of "nothing started"); `evidence` is `done` only once the job has ended. On a failure the failed step is `failed` with the plain reason in `message` and the later steps stay `not_run`, but `evidence` still becomes `done` (FR-EVD-12: an evidence pack is built for failed runs, normally INCOMPLETE).

`result` (when the job has ended; `aegis.models.RunResult` without the local `run_dir`):
```json
{"run_id": "RUN-20261214-175516-test-e745", "status": "COMPLETED", "rows_loaded": 1188,
 "checks_passed": 9, "checks_warned": 1, "checks_failed": 1, "alerts_total": 82,
 "alerts_by_severity": {"High": 22, "Medium": 60, "Low": 0}, "evidence_version": 1,
 "completion_pct": 100.0, "evidence_status": "COMPLETE",
 "message": "Run completed: 82 possible issue(s) to review."}
```
`message` (job) = the runner's message when finished (e.g. "Run stopped at stage load: LD-01: …" for a failed run). `FAILED_START` = the runner refused before creating a run folder (settings problem); `run_id` is then `null` and `message` says why.

### GET /api/jobs
All jobs since the server started, newest first (same shape as above) – lets the interface find a running check again after a page reload.

### GET /api/datasets
One item per dataset of `config/app_settings_v1.0.yaml`, from its meta file (never any error information) and the active profile, **then (D-060) one last item `key: "imported"`, `kind: "import"`** describing the "your own file" option: the same keys (profile countries/series/periods, `file_name`/`rows`/`version` null, `file_found` = at least one import) plus `imports_count`, `latest_import` (an import item, see §10, or null), `required_columns`, `allowed_extensions`, `max_bytes`, `description`. It is left out if the import settings file is missing.
```json
[{"key": "reference", "file_name": "reference_v1.csv", "file_found": true, "version": "v1", "rows": 1188,
  "countries": ["FR", "DE", "IT", "ES", "GB", "US"],
  "country_names": {"FR": "France", "DE": "Germany", "IT": "Italy", "ES": "Spain", "GB": "United Kingdom", "US": "United States"},
  "series": [{"key": "CREDIT", "unit": "XDC_BN", "label": "Credit to the private non-financial sector (domestic currency, billions)"},
             {"key": "RATIO", "unit": "PCT_GDP", "label": "Credit to the private non-financial sector (% of GDP)"},
             {"key": "GAP", "unit": "PP_GDP", "label": "Credit-to-GDP gap (actual minus HP trend, percentage points)"}],
  "first_period": "2010-Q1", "last_period": "2026-Q2", "download_date": "2026-12-14",
  "sha256": "b70be208…", "derived_from_reference": false,
  "sources": [{"dataset": "WS_TC", "url": "https://data.bis.org/static/bulk/WS_TC_csv_flat.zip"},
              {"dataset": "WS_CREDIT_GAP", "url": "https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip"}]},
 {"key": "test", "…": "same keys; derived_from_reference: true"}]
```

### GET /api/profiles
`aegis.governance.change.active_profile()` + `profile_versions()`:
```json
{"active": {"path": "config/profile_bis_credit_v1.0.yaml", "version": "1.0", "set_at": null, "set_by": null,
            "change_id": null, "source": "app_settings default"},
 "versions": [{"path": "config/profile_bis_credit_v1.0.yaml", "file": "profile_bis_credit_v1.0.yaml", "id": "BIS-CREDIT",
               "version": "1.0", "effective_date": "2026-12-14", "previous_version": null, "valid": true,
               "active": true, "sha256": "f0fde5e1…"}]}
```
(`source` is `active_profile.jsonl` once a settings change has been activated; invalid files have `valid: false` and `problem`.)

## 4. Endpoints delivered (B3 – Things to check)

Read-only. Everything comes from the run's files as written (`stage4_alerts.json` via `aegis.pipeline.runs.load_run`, `reviews.jsonl`, `stage2_clean.csv`, `model_evidence.json`, latest `evidence_v<k>/an08_alert.json`). No detection statistic is recomputed. The `summary` is the exact text the backend wrote.

### GET /api/runs/{run_id}/alerts
Query (all optional; comma-separated lists allowed; case-insensitive codes): `country=FR,DE` · `period_from=2016-Q1` · `period_to=2020-Q4` · `severity=High,Medium` · `method=M2` (matches **any way** the quarter was flagged, i.e. the alert's `methods` list shown as "ways" chips: its own method, the methods of its group and `also_flagged`; D-045) · `status=New,Deferred` (official review statuses) · `reason=POINT_SPIKE` · `series=CREDIT` · `q=<free text>` (searches alert ID, country code and name, series, period, reason code, summary, status, severity) · `sort=` one of `rank` `severity` `score` `period` `country` `series` `status`, prefix `-` for the reverse order (e.g. `-score` = highest first). Items without a value (e.g. no score) always come last.
**Default order = the run's own ranking** (as stored: rank 1 first; the run-level AN08 alert, without a rank, is listed first). Filters only filter.
A bad value → 422 `{"detail": "Some values are missing or not valid.", "fields": [{"field": "severity"|"status"|"period_from"|"period_to"|"sort", "message": "…"}]}`. Unknown run → 404.
```json
{
  "run_id": "RUN-20261214-152922-test-592b",
  "total": 82,                 // alerts in the run
  "filtered": 82,              // alerts returned after the filters
  "counts": {                  // over the WHOLE run (progress bar, importance counts)
    "by_severity": {"High": 22, "Medium": 60, "Low": 0},
    "by_status": {"New": 82, "Confirmed anomaly": 0, "Expected movement": 0, "False positive": 0, "Deferred": 0},
    "decided": 0, "open": 82
  },
  "facets": {                  // values present in the run, for the filter dropdowns
    "countries": [{"code": "DE", "name": "Germany"}, "…"],
    "periods": ["2014-Q4", "2015-Q4", "…"],
    "methods": ["M0", "M1", "M2", "M3", "M4"],
    "reasons": ["CROSS_SERIES_INCONSISTENCY", "DUPLICATE", "…"],
    "series": ["CREDIT", "GAP", "RATIO"],
    "severities": ["High", "Medium"],
    "statuses": ["New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred"]
  },
  "alerts": [{
    "alert_id": "AN07-FR-CREDIT-2016Q1-M1", "rank": 1, "severity": "High",
    "country": "FR", "country_name": "France", "series": "CREDIT", "series_id": "FR.CREDIT", "period": "2016-Q1",
    "reason_code": "CROSS_SERIES_INCONSISTENCY", "anomaly_code": "AN07", "control_id": "DT-03",
    "method": "M1",
    "methods": ["M1", "M2", "M3", "M4"],   // all ways: methods of the alert's group + also_flagged ("Found in N ways")
    "also_flagged": [],                      // follow-on checks folded into this alert: [{method, reason_code, anomaly_code, series_id, period, score, threshold}]
    "score": 28.13, "threshold": 6.0,        // null for data-quality alerts (M0)
    "value": 5463.815,                       // observed value (null for a missing quarter/value)
    "expected_low": 4008.42, "expected_high": 4520.14,   // stored expected_range at the alert quarter, or null
    "summary": "For France in 2016-Q1, FR.CREDIT moved from 4288.51 to 5463.81 and … This needs review.",
    "explanation_status": "COMPLETE",
    "group_id": "G-FR-CREDIT-2016Q1", "group_size": 4,
    "review_status": "New",                  // latest decision version, else New
    "moved_back_next_quarter": null          // or the stored dict, e.g. {"period": "2017-Q3", "change"|"deviation"|"implied_gdp_change_pct": …, "score"?: …}
  }]
}
```
Several alerts can share a `rank` (rank is per group = same series and quarter; FR-DET-08).

### GET /api/runs/{run_id}/alerts/{alert_id}
404 `{"detail": "No alert with the ID X in this check."}` if unknown.
```json
{
  "run_id": "…",
  "alert": { "…every stored field…": "alert_id, anomaly_code, comparison_group, control_id, country, expected_range, explanation_status, group_id, method, method_version, observed_value, period, rank, reason_code, reference_values, review_status (current), run_id, score, series, series_id, severity, summary, supporting_observations [{series_id, period, value}], threshold, triggering_factors [text]",
             "country_name": "France", "methods": ["M1", "M2", "M3", "M4"] },
  "item": { "…": "the same row as in the list above" },
  "group": {"group_id": "G-FR-CREDIT-2016Q1", "rank": 1, "severity": "High", "methods": ["M1","M2","M3","M4"],
            "alert_ids": ["…"], "max_norm_score": 14.17, "other_alerts": [ "…list rows of the other alerts of the group…" ]},   // null for AN08
  "model_evidence": [{"method": "M2", "name": "…", "version": "…", "parameters": {"…": "…"}, "history_window": "…", "seed": null}],   // stored entries of the alert's ways
  "review": {"current_status": "New", "latest": null, "history": []},   // history = every decision version, oldest first (aegis.pipeline.review.decision_history)
  "chart": {
    "country": "FR", "country_name": "France", "series": "CREDIT", "series_id": "FR.CREDIT",
    "source": "clean_dataset",            // or "supporting_observations" if the run has no stage2_clean.csv
    "points": [{"period": "2010-Q1", "value": 3644.8}, "…"],   // the series from the run's cleaned dataset (rows set aside by quality checks are not in it)
    "alert_point": {"period": "2016-Q1", "value": 5463.815},
    "usual_range": [{"period": "2016-Q1", "low": 4008.42, "high": 4520.14}],   // see "Usual range" below; null if none
    "usual_range_source": "stored_point",  // "rebuilt_series" | "stored_point" | null (D-044)
    "levels": null,                        // PERSISTENT_SHIFT: {"before": {periods, mean}, "after": {periods, mean}, "expected_after": {periods, mean}} (stored)
    "repeated_periods": null,              // STALE_SERIES: ["2023-Q3", …] (stored)
    "peers": null,                         // PEER_DIVERGENCE: [{country, country_name, series_id, points}] for the comparison group
    "peer_changes": "only for PEER_DIVERGENCE: {values: {DE: 1.54, …}, median, own_change, unit_label} (stored)",
    "other_series": null                   // CROSS_SERIES_INCONSISTENCY: {series: "RATIO", series_id: "FR.RATIO", points}
  }                                        // chart is null for the run-level AN08 alert
}
```
**Usual range (D-044):**
- `usual_range_source = "rebuilt_series"` (M2 robust z alerts): `usual_range` holds one item per scorable quarter of the series, `low/high` = previous value moved by median ± threshold × spread of the previous `window` changes. It is rebuilt with the existing M2 code used **read-only** (`aegis.detection.base.build_panel` + `aegis.detection.robust_z.RobustZ.score_series` + `change_to_value`) on the run's `stage2_clean.csv` with the **profile saved with the run** (`config_snapshot/`, i.e. the window, minimum history and threshold that produced the alert). It is returned only if, at the alert quarter, it equals the stored `expected_range` within 1e-9. On the official runs all 76 M2 alerts (41 test + 35 reference) pass this check.
- `"stored_point"`: the stored `expected_range` at the alert quarter only (M1 cross-series, M4 peers, or an M2 alert whose rebuilt band did not match).
- `null`: no stored range (M0 data quality, M3 lasting shift – see `levels` –, DT-02 stale series, AN08).

### GET /api/runs/{run_id}/alerts.csv
The run's own alerts file as written by stage 4 (`stage4_alerts.csv`; if it is missing, `alerts_dataset.csv` of the latest evidence version), every stored cell unchanged, **plus one last column `current_decision`** = latest review status of the alert (`New` if none; D-046). Its `review_status` column keeps the value stored when the run was written. The stored file is never modified. `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="<run_id>_alerts.csv"`. 404 if the run has neither file.

**Filtered download (parity with the classic "Download the filtered alerts"):** the same query parameters as `GET /api/runs/{run_id}/alerts` (`country`, `period_from`, `period_to`, `severity`, `method`, `status`, `reason`, `series`, `q`) keep only the matching rows, stored order unchanged, file name `<run_id>_alerts_filtered.csv`. A filter value that is not valid → 422 with `fields`, as for the list. No parameter → the whole file (unchanged behaviour).

## 5. Endpoints delivered (B4 – You decide)

Thin layer over `aegis.pipeline.review` (FR-REV-01…04, RV-01, RV-02). The API adds no review rule; its only own check is the **role** (FR-UI-11), because aegis has no role concept: `role` must be `reviewer` / `Reviewer` / `Business reviewer` (case-insensitive), otherwise **403**.

### GET /api/review-rules[?run_id=…]
Rules as stored: statuses and feedback labels from the profile (`review.*`), required fields from the aegis validator (`COMMON_REQUIRED`, `STATUS_REQUIRED`, `FIELD_LABELS`), RV-01/RV-02 from the catalogue. With `run_id` = the profile saved with that run (the one its decisions are checked against); without = the active profile.
```json
{"profile_version": "1.0",
 "statuses": ["New", "Confirmed anomaly", "Expected movement", "False positive", "Deferred"],
 "automatic_status": "New",
 "choosable_statuses": ["Confirmed anomaly", "Expected movement", "False positive", "Deferred"],
 "common_required": ["reviewer_id", "reason"],
 "required_by_status": {"Confirmed anomaly": ["reviewer_id", "reason", "proposed_action"],
                        "Expected movement": ["reviewer_id", "reason", "why_valid"],
                        "False positive": ["reviewer_id", "reason", "feedback_label"],
                        "Deferred": ["reviewer_id", "reason", "information_needed", "follow_up_owner", "target_review_date"]},
 "extra_by_status": {"Confirmed anomaly": ["proposed_action"], "…": "…"},
 "field_labels": {"reviewer_id": "Reviewer ID", "reason": "Reason", "proposed_action": "Proposed action", "why_valid": "Why the movement is valid",
                  "feedback_label": "Feedback label", "information_needed": "Information needed", "follow_up_owner": "Follow-up owner",
                  "target_review_date": "Target review date", "…": "…"},
 "feedback_labels": ["threshold_too_low", "genuine_economic_event", "data_revision", "method_limitation", "other"],
 "date_fields": ["target_review_date"], "date_format": "YYYY-MM-DD",
 "max_lengths": null,                      // aegis sets no maximum length
 "deferred_escalation_days": 14, "timezone": "Europe/Paris", "deciding_role": "Reviewer",
 "controls": [{"id": "RV-01", "name": "Review completeness", "objective": "…", "on_failure": "Refuse the decision; alert stays unresolved", "version": "1.0"},
              {"id": "RV-02", "…": "…"}]}
```
Feedback labels are stored as these codes; the screen shows the simple words (Limit too strict · Real economic event · Data was revised · Method limit · Other).

### GET /api/runs/{run_id}/reviews
```json
{"run_id": "…",
 "decisions": [ {"alert_id", "run_id", "version", "status", "reviewer_id", "decided_at", "reason", "proposed_action", "why_valid",
                 "feedback_label", "information_needed", "follow_up_owner", "target_review_date"} ],   // every version, in the order made
 "latest": {"<alert_id>": { "…latest decision…" }},
 "current_status": {"<alert_id>": "New" | "Confirmed anomaly" | "…"},   // every alert of the run (incl. AN08 if any)
 "counts": {"by_severity": {…}, "by_status": {…}, "decided": 2, "open": 59, "total": 61, "decisions_recorded": 3},
 "reminders": [{"alert_id", "target_review_date", "days_overdue", "follow_up_owner", "escalate"}],   // RV-02 overdue Deferred
 "evidence_versions": [1, 2]}
```

### GET /api/runs/{run_id}/alerts/{alert_id}/reviews
`{"run_id", "alert_id", "current_status", "latest": decision|null, "history": [every version, oldest first]}` · unknown alert → 404.

### POST /api/runs/{run_id}/reviews
Body (field names = `reviews.jsonl`): `{"alert_id", "status", "reviewer_id", "reason", "proposed_action"?, "why_valid"?, "feedback_label"?, "information_needed"?, "follow_up_owner"?, "target_review_date"? ("YYYY-MM-DD"; `target_date` accepted as another name), "role"}`. Empty strings and nulls count as "not given". `decided_at` is always the server time set by aegis when saving: a `decided_at` sent by the client is **ignored** (D-050). Calls `aegis.pipeline.review.record_decision` (runs `validate_decision`, checks the alert belongs to the run, appends **version n+1** – earlier versions are kept, FR-REV-03). Writes are serialised (one at a time).

| Answer | Body |
|---|---|
| **201** saved | `{"decision": {…saved decision, "version": n…}, "progress": {"total": 61, "decided": 2, "open": 59, "all_decided": false}}` |
| **422** refused (nothing written) | `{"detail": "The decision was not saved. Please complete or correct the fields shown.", "errors": ["Reviewer ID is required.", …], "fields": [{"field": "reviewer_id", "message": "Reviewer ID is required."}, …]}` – every aegis message **verbatim**; `field` = the field whose label the message starts with (D-043), `status` for "'New' is set automatically…" / "Unknown status…", `alert_id` for "Alert X is not part of this run.", `null` for "Unknown field(s): …" |
| **403** | `{"detail": "Only a reviewer can save a decision."}` |

### POST /api/runs/{run_id}/close-review
Body `{"closed_by": "<name or ID>", "role": "reviewer"}`. Calls `aegis.pipeline.review.close_review` → a **new** evidence version (trigger `review`) that includes the decisions; earlier versions untouched. Synchronous (about 0.6 s on the reference run). Allowed at any time (aegis does not require every alert to be decided; `progress.all_decided` tells the screen whether to show the banner).

| Answer | Body |
|---|---|
| **200** | `{"run_id", "previous_version": 1, "evidence_version": 2, "status": "COMPLETE", "status_reason": "…", "completion_pct": 100.0, "numerator": 591, "denominator": 591, "missing_count": 0, "blockers": [], "an08_alert_id": null, "closed_by": "r1", "progress": {…}}` |
| **403** | `{"detail": "Only a reviewer can close the review."}` |
| **422** | `closed_by` empty → `fields: [{"field": "closed_by", "message": "Please type your name or ID."}]` |
| **409** | aegis refused/failed: `{"detail": "The proof folder could not be updated: <aegis message>"}` |

### GET /api/runs/{run_id}/feedback.csv
FR-REV-06 export from `aegis.pipeline.review.feedback_csv_text`: columns `alert_id,method,status,feedback_label` (latest decision per decided alert). Attachment `<run_id>_feedback.csv`.

`closed_by` (close-review) is written to the server log only: `close_review` has no parameter for it, so it is **not** stored in the evidence (the decisions themselves carry their `reviewer_id`).

## 6. Endpoints delivered (B5 – Proof folder)

Read-only views of what `aegis.evidence` wrote, plus the existing EV-03 verify and EV-04 replay. No evidence rule is computed by the API.

### GET /api/runs/{run_id}/evidence[?version=k]
Latest version by default. 404 `"This check has no proof folder yet."` / `"There is no proof folder version k for this check."`.
```json
{"run_id": "…", "version": 1, "versions": [1, 2], "latest_version": 2,
 "status": "COMPLETE", "status_reason": "All required evidence is present: 566 of 566 applicable items complete (100.00%), no blocker missing.",
 "completion_pct": 100.0, "threshold": 95.0, "numerator": 566, "denominator": 566, "excluded_count": 97, "missing_count": 0,
 "missing": [{"item": "Input file SHA-256", "reason": "stage1_load.json not found", "item_id": "input.run.sha256", "section": "input", "record": "run", "required": true}],
 "blockers": [],
 "controls": {"EV-01": {"result": "PASS", "plain": "Passed", "detail": "100.00% complete (threshold 95%), 0 required item(s) missing"},
              "EV-02": {"result": "PASS", "plain": "Passed", "detail": "All 4 blockers present"},
              "EV-03": {"result": "NOT_RUN", "plain": "Not run yet", "detail": "No earlier evidence version to re-check."},
              "EV-04": {"result": "NOT_RUN", "plain": "Not run yet", "detail": "Not yet replayed."}},
 "items": [                                   // the 10 "what's inside" components (brief Appendix B), checklist order
   {"id": "run_identity", "label": "Run identity", "present": true, "applicable": true, "numerator": 6, "denominator": 6, "excluded": 0, "missing": 0, "pct": 100.0},
   "… input, configuration, model, execution, alerts, review, output, reproducibility, file_index …"],
 "an08_alert_id": null, "created_at": "2026-12-14T15:29:20+01:00", "trigger": "run",   // "run" | "review" (close review)
 "run_status": "COMPLETED", "checklist_version": "1.0",
 "manifest": {"file_count": 22, "hash_algorithm": "sha256", "append_only_files": ["execution_log.jsonl", "reviews.jsonl"], "note": "…",
              "files": [{"path": "config_snapshot/control_catalogue_v1.1.yaml", "sha256": "ccfa…", "bytes": 14351, "component": "Configuration", "format": "yaml", "status": "OK", "created_at": "…"}]},
 "folder_files": ["evidence_v1/alerts_dataset.csv", "evidence_v1/completeness.json", "evidence_v1/environment.json", "evidence_v1/manifest.json", "evidence_v1/report.html", "evidence_v1/reproduce.md", "evidence_v1/summary_metrics.json"],
 "report_path": "evidence_v1/report.html",    // open with GET /api/runs/{run_id}/files/{report_path}
 "download_path": "evidence/1/download"}      // relative to /api/runs/{run_id}/
```
`items[].present` = no required item of that component is missing; `applicable: false` = nothing applies yet (e.g. **Review** while every alert is still New – all its items are excluded with a reason). Counts come from `completeness.json` `sections`.

### POST /api/runs/{run_id}/verify
Body optional: `{"version": k}` (default latest version with a manifest). Calls `aegis.evidence.verify.verify` (EV-03): recomputes the SHA-256 of every file listed in the manifest. **Read-only – verify writes nothing** (existing aegis behaviour). 404 if the run has no evidence or version k does not exist.
```json
{"run_id": "…", "version": 1, "versions_available": [1], "verified_at": "2026-12-14T18:14:25+01:00",
 "intact": true, "checked": 22, "ok": 22,
 "changed": [], "missing": [],                // files whose hash differs / that are gone -> intact false
 "appended": [],                              // append-only logs that only grew (allowed)
 "expected_missing": [],
 "extra": ["replay_RUN-…json"],               // files added to the run after this version was built (allowed)
 "files": [{"path": "…", "result": "OK" | "CHANGED" | "MISSING" | "APPENDED" | "…", "…": "…"}],
 "manifest_path": "evidence_v1/manifest.json",
 "message": "Integrity confirmed: 22 of 22 files unchanged since evidence version 1 was built."}
```
Tampered example: `"intact": false, "changed": ["stage4_alerts.csv"], "message": "Integrity problem in evidence version 1: 1 file(s) changed, 0 file(s) missing. Never edit evidence: create a new version."`

### POST /api/runs/{run_id}/replay
Body `{"run_by": "<name or ID>"}` → **202** `{"job_id", "kind": "replay", "replay_of": "<run_id>", "run_id": null, "status": "RUNNING"}`. Runs `aegis.evidence.replay.replay(run_dir, run_by)` (EV-04) in a background job. **Writes (aegis behaviour):** a new run folder (the replay, with its own evidence v1, `replay_of` = original) next to the original, and the comparison file `replay_<replay_run_id>.json` in **both** folders. 422 empty `run_by` ("Please type your name or ID."); 409 if a job is running or the run itself is still running.
Poll `GET /api/jobs/{job_id}`: same shape as a run job plus `"replay_of"`; `run_id` = the replay run as soon as its folder exists; the 6 `stages` are those of the replay run. Final `status`: `COMPLETED` (comparison made – look at `result.identical`), `REFUSED` (aegis `ReplayRefused`, its message verbatim in `message`, e.g. no saved input), or `FAILED`. `result`:
```json
{"original_run_id": "RUN-…-539c", "replay_run_id": "RUN-…-aa95", "identical": true, "ids_identical": true, "ok": true,
 "replay_status": "COMPLETED", "alerts_compared": 61, "alerts_original": 61, "alerts_replay": 61,
 "max_score_diff": 0.0, "tolerance": 1e-09, "only_in_original": [], "only_in_replay": [], "scores_over_tolerance": [],
 "same_input": true, "replayed_at": "…", "file": "replay_RUN-…-aa95.json",
 "message": "Replay identical: 61 alert IDs identical, largest score difference 0 (tolerance 1e-09)."}
```
After a replay, `GET /api/runs/{run_id}` → `replays.last` shows the same comparison, and the next evidence version (close review) records EV-04.

### GET /api/runs/{run_id}/files/{path}
A file of the run folder, `path` relative to it (e.g. `evidence_v1/report.html`, `stage4_alerts.csv`). `.html` → shown in the browser (`text/html`, `Content-Disposition: inline`); every other file → download (`attachment; filename=…`). Anything that resolves outside the run folder (`../`, encoded `%2e%2e`, `%2F`, backslashes, absolute paths), a folder or a missing file → 404 `{"detail": "File not found in this check."}`.

### GET /api/runs/{run_id}/evidence/{version}/download[?include=manifest]
Zip built in memory (nothing written to disk). Default: the folder `evidence_v<k>` (entries `<run_id>_evidence_v<k>/evidence_v<k>/…`), file `<run_id>_evidence_v<k>.zip`. `?include=manifest`: also every run file listed in its manifest (input copy, config snapshot, stage files, logs…) = the complete pack, file `<run_id>_evidence_v<k>_full.zip`. 404 if the version does not exist.

## 7. Endpoints delivered (B6 – Practice results, All past checks, Timing test, Trends, Settings)

### All past checks – filters on GET /api/runs (FR-UI-05)
Optional query: `dataset=reference,test` · `status=COMPLETED,FAILED_LOAD` · `q=<text>` (run ID, dataset, started by, status, evidence status, replay_of) · `replay_of=<run_id>` · `replays=exclude|only` · `date_from=YYYY-MM-DD` · `date_to=YYYY-MM-DD` (on `started_at`). Same items as before, newest first. Bad date / `replays` value → 422 with `fields`.
Since D-13 (classic Runs page parity): `evidence_status=COMPLETE|INCOMPLETE` (comma list, any case; `evidence=` is accepted as the same) and `min_completion=<0–100>` (keeps runs whose `completion_pct` ≥ the value; a run with no completion value is left out, as in the classic page; empty = no filter). Other values → 422 `fields`: `evidence_status` "Use COMPLETE or INCOMPLETE.", `min_completion` "Please give a number from 0 to 100."

### Practice results (FR-UI-07, FR-EVAL-01…03)
**Sealed rule (CLAUDE.md §5.3, D-008): the API never opens `data/sealed`.** It reads the run's `frozen.json` / `evaluation.json` and only the `matching_rule` section of the matching-rule file (dataset, version – never the register path). Only `aegis.evaluation.evaluate.evaluate` reads the register, and it refuses an unfrozen run before touching it (checked in its code: `read_frozen` is its first test).

`GET /api/runs/{run_id}/evaluation`
```json
{"run_id": "…", "dataset": "test",
 "state": {"frozen": true, "evaluated": true, "can_freeze": false, "can_evaluate": false,
           "alerts_unchanged_since_freeze": true, "practice_dataset": "test", "is_practice_dataset": true},
 "matching_rule": {"id": "AEGIS-MATCHING-RULE", "version": "1.0", "applies_to_dataset": "test", "text": "…", "file": "matching_rule_v1.0.yaml"},
 "frozen": {"run_id", "dataset", "frozen_at", "frozen_by", "file", "sha256", "alert_count", "alert_ids_sha256", "note"},   // frozen.json as stored, or null
 "evaluation": {"run_id", "evaluated_at", "frozen", "matching_rule", "register", "counts": {"errors_total": 11, "errors_found": 11, "errors_missed": 0, "alerts_total": 82, "alerts_matching": 23, "alerts_unmatched": 59, "groups_total": 54, "groups_matching": 12},
                "recall": 1.0, "precision": 0.2805, "group_precision": …, "by_error_type": {…}, "errors": […], "unmatched_alerts": […]}   // evaluation.json as stored, or null
}
```
`can_freeze` / `can_evaluate` repeat the conditions aegis checks (COMPLETED run with alerts, not yet frozen / frozen, not evaluated, alerts unchanged since freezing, dataset = `practice_dataset`) so the screen can grey the buttons; aegis still decides.

`POST /api/runs/{run_id}/freeze` body `{"by": "<name or ID>", "role"?}` → `aegis.evaluation.freeze.freeze(run, frozen_by=by)`: 200 = the frozen record + `already_frozen` (true → nothing written), `ok`, `message` (e.g. "82 alerts frozen; the run can now be evaluated."). Refusal (`FreezeRefused`: run not COMPLETED, no alerts) → 409 verbatim. Empty `by` → 422. aegis allows freezing any dataset; only the practice dataset can then be evaluated. Exception (D-060): a run on an imported file is refused by `freeze` **and** `evaluate` with 409 and the wording aegis' evaluate uses for another dataset: "Run RUN-… is on the 'imported' dataset; the error register describes the 'test' dataset." (nothing written; `can_freeze` false).

`POST /api/runs/{run_id}/evaluate` body `{"by": "<name or ID>"}` → `aegis.evaluation.evaluate.evaluate(run)`: 200 = the evaluation result (same content as `evaluation.json` + `ok`, `message`, `already_evaluated` when it was already saved – then nothing is recomputed). Refusals (`EvaluationRefused`: not frozen, alerts changed since freezing, wrong dataset; missing register/matching rule) → 409 with the aegis message verbatim, e.g. "Run … is not frozen. Freeze it first (…); the register stays sealed until then." `by` is written to the server log only.

### Reviewer timing test (FR-UI-08) – over `aegis.evaluation.reviewer_time` (its storage `reviewer_time/` and its checks, D-030/D-035, QA D-04)
| Endpoint | Calls | Answer |
|---|---|---|
| `GET /api/reviewer-time/settings` | `load_settings()` | `{version, min_alerts: 10, max_alerts: 20, default_alerts: 12, one_alert_per_group, formats: {A, B}, orders: ["AB","BA"], labels: ["real","rehearsal"], max_seconds_per_decision}` |
| `GET /api/reviewer-time/sessions[?run_id=]` | `list_sessions()` | `[{session_id, run_id, reviewer_id, format_order, label, n_alerts, created_at, decided_A, decided_B, complete}]` oldest first (includes the 2 rehearsal sessions) |
| `POST /api/reviewer-time/sessions` `{run_id, reviewer_id, format_order: "AB"\|"BA", n_alerts?: 10–20, alert_ids?: [...], label: "real"\|"rehearsal"}` | `create_session()` (seeded selection, one alert per group) | 201 session `{session_id, run_id, dataset, reviewer_id, format_order, label, alert_ids, n_alerts, selection, created_at, timezone, settings_version, formats}` |
| `GET /api/reviewer-time/sessions/{id}` | `load_session`, `decisions`, `latest_decisions` | `{session, decisions: [every version], latest: [...], progress: {A: n, B: n}, n_alerts}` |
| `GET /api/reviewer-time/sessions/{id}/alerts?format=A\|B` | `session_alerts()` | A: `[{alert_id, series_id, period, score}]` (bare list); B: full stored alerts in rank order |
| `POST /api/reviewer-time/sessions/{id}/decisions` `{format, alert_id, status, seconds, started_at?, ended_at?}` | `record_decision()` (append-only, version n+1) | 201 `{session_id, run_id, reviewer_id, label, format_order, format, position, alert_id, status, seconds, started_at, ended_at, version}` |
| `GET /api/reviewer-time/sessions/{id}/results` | `summarize(id)` | `{label, label_note, sessions, reviewers, decisions, per_format, median_seconds_A, median_seconds_B, time_difference_pct, time_saving_note, agreement_pct, pairs_compared, disagreements, unresolved, unresolved_no_decision, unresolved_deferred, order_effect, per_session}` |
| `GET /api/reviewer-time/summary[?label=real\|rehearsal]` | `summarize(None, label)` | same shape, over all sessions |

Refusals (`ReviewerTimeError`) → 422 `{"detail": "<aegis message>", "fields": [{"field", "message"}]}` (e.g. "A reviewer ID is required." → `reviewer_id`; "Choose between 10 and 20 alerts (30 given)." → `n_alerts`; "Format must be A or B." → `format`; "Seconds must be between 0 and 3600." → `seconds`). Missing `run_id` → 422 "Please choose the check to use."; unknown run or session → 404. Every session and result carries `label` (real / rehearsal) so rehearsal data is never shown as a real measurement.

**Markdown exports (parity with the classic "Download the results (Markdown)")**: `GET /api/reviewer-time/sessions/{id}/results.md` (one session; 404 "No reviewer-time session with ID X.") and `GET /api/reviewer-time/summary.md[?label=real|rehearsal]` (all sessions; other label → 422) return `aegis.evaluation.reviewer_time.results_markdown(summarize(...))` as `text/markdown; charset=utf-8`, attachment `<session_id>_results.md` / `reviewer_time_results[_<label>].md`. Read only.

### Trends over time (FR-UI-09) – GET /api/monitoring[?dataset=&replays=exclude|only]
aegis has **no monitoring function** (the classic page assembles it from the run reader), so the API does the same from the stored run summaries only – no new statistic. Replays are excluded by default.
```json
{"source": "run summaries (aegis has no monitoring function)",
 "runs": [{"run_id", "started_at", "dataset", "status", "replay_of", "profile_version", "alerts_total", "alerts_by_severity", "alerts_by_method",
           "groups_total", "rows_excluded", "evidence_version", "evidence_status", "completion_pct", "review_status", "alerts_decided", "alerts_open"}],   // oldest first
 "evaluations": [{"run_id", "started_at", "errors_total", "errors_found", "errors_missed", "recall", "precision", "evaluated_at"}],   // from stored evaluation.json
 "thresholds": [{"method": "M2", "control_id": "DT-01", "param": "detection.robust_z.threshold", "setting": "Robust z-score alert limit", "value": 3.5}, "… 13 rows, same list as the classic Monitoring page"]}
```

### Settings & changes (FR-UI-10, FR-GOV-03)
- `GET /api/profiles` (B2): active profile + all versions.
- `GET /api/settings` → `{active: {path, version, set_at, set_by, change_id, source}, profile_id, version, content: <the whole active profile, read-only>, thresholds: [same rows as /api/monitoring]}`.
- `GET /api/catalogue` → `{file: "control_catalogue_v1.1.yaml", version, effective_date, owner_role, severity_levels, controls: [{id, name, objective, type, stage, data, fields, rule, parameters, threshold, severity_on_fail, frequency, owner, reviewer_role, output, evidence, on_failure, resolution, version, effective_date}]}` (22 controls).
- `GET /api/changes` → change log (`governance/change_log.jsonl`), newest first: `[{change_id, at, requested_by, approved_by, reason, param, old_value, new_value, profile_id, old_version, new_version, old_file, new_file, new_file_sha256, archived_copy, non_regression: {result, message, baseline, candidate, alerts_added, alerts_removed, …}, activated}]` (empty today).
- `POST /api/changes` body `{param: "detection.robust_z.threshold", value: 4.0 | "4", requested_by, reason, approved_by?}` → **202** `{job_id, kind: "change", status: "RUNNING"}`. Runs `aegis.governance.change.request_change` in a background job: it creates the new profile version (old one kept, archived), runs the **non-regression check (two reference runs, a few seconds)**, appends the change log and activates the new version only if non-regression passes. Poll `GET /api/jobs/{job_id}` (`stages` is null for this kind): `COMPLETED` → `result` = the change-log record + `ok`, `message`; `REFUSED` → `message` = aegis' `ChangeRefused` text verbatim and `result: {"fields": [{"field": "requested_by"|"reason"|"param"|"value"|null, "message"}]}` (e.g. "'requested by' is required.", "'profile.version' is managed by the workflow and cannot be changed directly.", "Setting 'x' does not exist in the profile …", "'…' already has the value 3.5: nothing to change.", "New value … does not have the same type …"); `FAILED` otherwise. Empty `param` / `value` → 422 at once; another job running → 409. Since D-054 the body also takes `role` (required: `Control owner` / `control_owner`, the classic Governance page rule; any other role → **403** `{"detail": "Only the control owner can request or activate a settings change."}`) and `activate` (bool, default `true`, the classic checkbox "Make the new version active if the non-regression test passes"; `false` → the new version is created and checked but not made active).
- `POST /api/profiles/activate` (D-053, roll back) body `{version: "1.0" | path: "config/profile_bis_credit_v1.0.yaml", by, reason, role}` → **200** the record appended by `aegis.governance.change.activate_profile` to `governance/active_profile.jsonl` (`{path, version, set_at, set_by, change_id: null, reason}`) + `message: "Version 1.0 is now active."`. Nothing is edited; the previous active record stays. Only files listed as valid by `GET /api/profiles` can be chosen (`path` = their `path` or `file`; `version` = their `version`, the active one first if two files share it). Wrong role → 403 (same message as above). 422 `{detail: "Some values are missing or not valid.", fields}` with `version` "Please choose the settings version to make active." / "There is no valid settings version X.", `path` "There is no valid settings file X.", `by` "Please type your name or ID.", `reason` "A reason is required.". A refusal raised by aegis while loading the profile → 409 with its message verbatim.
- Governance storage: `GET /api/profiles`, `GET /api/settings` (since D-11), `GET|POST /api/changes` and `POST /api/profiles/activate` use the governance settings file named in the app settings (`governance_settings`), so a scratch `AEGIS_APP_SETTINGS` copy also redirects the change log and active-profile record. Not redirected (aegis level, D-030, unchanged in this redesign): the runner's default settings version (`aegis.context.default_profile_path`, used by `POST /api/runs` without `profile_version`) and the thresholds of `GET /api/monitoring` read the default governance file `config/governance_v1.0.yaml`. In a normal install it is the same file, so nothing differs.


## 8. Endpoint index
B1 `GET /api/health` · `GET /api/runs` · `GET /api/runs/{id}` — B2 `POST /api/runs` · `GET /api/jobs` · `GET /api/jobs/{job_id}` · `GET /api/datasets` · `GET /api/profiles` — B3 `GET /api/runs/{id}/alerts` · `GET /api/runs/{id}/alerts.csv` · `GET /api/runs/{id}/alerts/{alert_id}` — B4 `GET /api/review-rules` · `GET|POST /api/runs/{id}/reviews` · `GET /api/runs/{id}/alerts/{alert_id}/reviews` · `POST /api/runs/{id}/close-review` · `GET /api/runs/{id}/feedback.csv` — B5 `GET /api/runs/{id}/evidence` · `POST /api/runs/{id}/verify` · `POST /api/runs/{id}/replay` · `GET /api/runs/{id}/files/{path}` · `GET /api/runs/{id}/evidence/{k}/download` — B6 `GET /api/runs/{id}/evaluation` · `POST /api/runs/{id}/freeze` · `POST /api/runs/{id}/evaluate` · `GET /api/reviewer-time/settings` · `GET|POST /api/reviewer-time/sessions` · `GET /api/reviewer-time/sessions/{id}` · `GET /api/reviewer-time/sessions/{id}/alerts` · `POST /api/reviewer-time/sessions/{id}/decisions` · `GET /api/reviewer-time/sessions/{id}/results` · `GET /api/reviewer-time/summary` · `GET /api/reviewer-time/sessions/{id}/results.md` · `GET /api/reviewer-time/summary.md` · `GET /api/monitoring` · `GET /api/settings` · `GET /api/catalogue` · `GET|POST /api/changes` — D-053 `POST /api/profiles/activate` — D-060 `POST /api/imports` · `GET /api/imports` · `GET /api/imports/template.csv` · `GET /api/datasets/{key}/file.csv` — D-064 `GET /api/session` · `POST /api/unlock` · `POST /api/lock` — D-065 `GET|POST /api/identity` · `POST /api/identity/sign-out` — D-070 (v1 only, removed in v2 by D-075) — D-074 `GET /api/model-service/status[?check=true]` · `GET /api/runs/{id}/alerts/{alert_id}/model-opinion` · `GET /api/runs/{id}/quality/model-opinion`.

## 9. Parity with the classic Streamlit pages (D-053 check)

| Classic page | Action | Endpoint |
|---|---|---|
| Home | Run AEGIS (dataset, settings version, your name) | `POST /api/runs` + `GET /api/jobs/{id}` |
| Home / Runs | Last check, list of runs, filters (search, dataset, status, dates, evidence status, minimum completion %) | `GET /api/runs[?…&evidence_status=&min_completion=]`, `GET /api/runs/{id}` |
| 1 Alerts | List, filters, detail, chart | `GET /api/runs/{id}/alerts`, `GET /api/runs/{id}/alerts/{alert_id}` |
| 1 Alerts | Download the filtered alerts (CSV) | `GET /api/runs/{id}/alerts.csv?<same filters>` |
| 2 Review | Check and save a decision (Business reviewer) | `GET /api/review-rules`, `POST /api/runs/{id}/reviews` |
| 2 Review | Decision history, current status, progress, reminders | `GET /api/runs/{id}/reviews`, `GET /api/runs/{id}/alerts/{alert_id}/reviews` |
| 2 Review | Next alert to decide | interface only (from `GET /api/runs/{id}/alerts?status=New`) |
| 2 Review | Download feedback (CSV) | `GET /api/runs/{id}/feedback.csv` |
| 2 Review | Close review & regenerate evidence | `POST /api/runs/{id}/close-review` |
| 3 Evidence | Version choice, checklist, completeness | `GET /api/runs/{id}/evidence[?version=k]` |
| 3 Evidence | Verify integrity / Replay the run | `POST /api/runs/{id}/verify`, `POST /api/runs/{id}/replay` |
| 3 Evidence | Report (HTML), Manifest, Completeness, Alerts (JSON) | `GET /api/runs/{id}/files/{path}` |
| 3 Evidence | Whole pack (ZIP) | `GET /api/runs/{id}/evidence/{k}/download` |
| 5 Evaluation | Results, freeze, open register and compare | `GET /api/runs/{id}/evaluation`, `POST …/freeze`, `POST …/evaluate` |
| 5 Evaluation | Evaluation report (MD) / (JSON) | `GET /api/runs/{id}/files/evaluation.md`, `…/files/evaluation.json` |
| 6 Timing test | Start, items, record, results, sessions, summary | `/api/reviewer-time/*` (B6) |
| 6 Timing test | Download the results (Markdown), one session / all | `GET /api/reviewer-time/sessions/{id}/results.md`, `GET /api/reviewer-time/summary.md` |
| 7 Monitoring | Trends | `GET /api/monitoring` |
| 8 Governance | Profile versions, active version, settings, catalogue | `GET /api/profiles`, `GET /api/settings`, `GET /api/catalogue` |
| 8 Governance | Request a threshold change (+ activate checkbox, control owner) | `POST /api/changes` |
| 8 Governance | Change log | `GET /api/changes` |
| 8 Governance | Roll back: activate another version | `POST /api/profiles/activate` |

## 10. Import new data (D-060) – your own CSV file

Settings: `config/import_settings_v1.0.yaml` (since V2 the default is v1.1, see "V2: raw BIS downloads" below; folder `data/imported`, allowed extensions `[.csv]`, `max_bytes` 10 MB, encoding UTF-8 with a byte order mark tolerated, `required_columns` = the 7 columns of the AEGIS data files, listed in the config so the pre-check does not depend on a data file; same list as `data/reference/reference_v1.meta.json` `columns` and the profile `load.required_columns`). Tests can redirect them with `AEGIS_IMPORT_SETTINGS` (settings file) and `AEGIS_IMPORTS_DIR` (folder). `data/imported/` is git-ignored except its README.md, so user files are not pushed by accident.

**The API only does quick pre-checks the load stage cannot make before it starts** (empty file, file type, size, text encoding, missing columns). All other rules are the normal pipeline's: load checks LD-01…05 (e.g. LD-04 compares the row count with the profile's 1188 ± 2%: another size gives a WARN), quality checks DQ-01…05 (rows outside the profile's countries, series or periods are set aside with a warning; above 20% set aside the run stops with FAILED_QUALITY). Their messages are shown verbatim in the run's steps, as for any run.

### POST /api/imports (multipart/form-data)
Fields: `file` (the CSV), `uploaded_by` (name or ID), `label` (optional free text). The bytes are saved **unchanged** as `data/imported/<safe-name>_<YYYYMMDD-HHMMSS>.csv` (name reduced to letters, digits, `-`, `_`, at most 40 characters; never overwritten: exclusive create, `-2` suffix if the same second is taken) plus `<same>.meta.json` in the shape of the reference meta: `dataset_name: "imported"`, `version` (timestamp), `schema_version`, `file_name`, `sha256` (of the saved bytes, so LD-03 passes), `row_count`, `columns`, `created_at`, `download_date` (= upload date, for LD-05), `sources: [{dataset: "user upload", file: <original name>, uploaded_by}]`, plus `import_id`, `label`, `uploaded_by`, `countries`, `series`, `periods {first, last}`, `generator`.

**201**:
```json
{"import_id": "my_credit_data_copy_20261215-102337", "file_name": "my_credit_data_copy_20261215-102337.csv",
 "original_name": "my credit data (copy).csv", "uploaded_by": "pe-imp", "uploaded_at": "2026-12-15T10:23:37+01:00",
 "label": "copy test", "rows": 1188, "columns": ["series_id", "country", "series", "source_dataset", "unit", "period", "value"],
 "countries": ["DE", "ES", "FR", "GB", "IT", "US"], "series": ["CREDIT", "GAP", "RATIO"],
 "first_period": "2010-Q1", "last_period": "2026-Q2", "sha256": "b70be208…"}
```
**422** `{"detail": "Some values are missing or not valid.", "fields": [...]}` for `uploaded_by` "Please type your name or ID." / `file` "Please choose a file to import."; **422** `{"detail": "The file cannot be imported.", "fields": [...]}` for the pre-checks: `file` "The file name is not allowed: please use a plain file name, without folders." (`/`, `\`, `..`, `:`), "Only these file types can be imported: .csv, .zip.", "The file is empty.", "The file is too big: the limit is 10 MB.", "The file could not be read as UTF-8 text. Save it as CSV UTF-8 and try again.", "The file has column names but no data rows."; `columns` "Missing column(s): source_dataset. The file needs these columns: … (see the template)."

### V2: raw BIS downloads, .zip, several files (settings v1.1)
**Settings** `config/import_settings_v1.1.yaml` is now the default (`api/imports_view.py` `DEFAULT_SETTINGS`; v1.0 kept unchanged and still readable: without its `bis` section only one AEGIS-format `.csv` is accepted, exactly as before). `allowed_extensions [.csv, .zip]`; `max_bytes` 10 MB still applies to an AEGIS-format CSV; section `bis`: `max_files` 4 per import, `max_zip_bytes` 20 MB per `.zip`, `max_csv_bytes` 100 MB per BIS `.csv`, `max_unzipped_bytes` 150 MB (declared size of the CSV members of one zip: zip bomb guard, checked before anything is inflated), `max_zip_members` 10, `max_header_bytes` 64 KB (first line read to recognise the format), `series_words` (plain words used in the notes).

**Request:** the same multipart field `file`, repeated for several files (`files=[("file", …), ("file", …)]`); one file works as before. The route passes the upload's temporary file (Starlette keeps uploads above 1 MB on disk) to `imports_view.save_upload` in a worker thread; nothing is read whole into memory.

**What happens to each file** (`aegis/data/bis_flat.py`, converter version 1.0): a `.zip` is opened in memory, its `.csv` members are read as streams (folders, `__MACOSX/` and non-CSV members ignored, password-protected refused). The first line of each CSV decides the format: **BIS flat** (header has `TIME_PERIOD` and `OBS_VALUE`) → converted row by row with the **active profile** (series filters, countries, periods; the dataset is read from `STRUCTURE_ID`, e.g. `BIS:WS_TC(2.0)` → `WS_TC`) and the 7-column result is saved as `data/imported/bis_<datasets>_<YYYYMMDD-HHMMSS>.csv` (same format as `reference_v1.csv`; WS_TC + WS_CREDIT_GAP with profile v1.0 give a file byte-identical to it). **AEGIS** (at least one of the 7 columns) → the v1.0 pre-checks, bytes saved unchanged (for a zip, the CSV member's bytes). Measured on the real `WS_TC_csv_flat.zip` (75 MB CSV inside): about 2 s, peak traced memory about 2 MB for the whole import. **The uploaded originals are not kept**; their names, sizes and SHA-256 are in the meta.

**Meta of a BIS import** (in addition to the usual keys): `source: "BIS download"`, `sources: [{dataset: "BIS download", bis_dataset, file, member, size_bytes, sha256, rows_read, rows_kept, uploaded_by}]` (one per converted CSV), `converted_from`, `notes`, `originals_kept: false`, `converter {module, version}`, `profile {id, version, file, sha256}`, `import_settings {file, version}`. `download_date` = upload date (as for any import).

**201 – new keys in every import item** (POST and `GET /api/imports`; older metas give the defaults):
- `source`: `"BIS download"` or `"AEGIS file"`;
- `original_names`: every uploaded file name, in upload order (`original_name` = the first, unchanged);
- `converted_from`: `[{name, member, format: "bis_flat" | "aegis", dataset, rows_read, rows_kept, sha256}]` – `name` = uploaded file, `member` = CSV inside the zip or null, `dataset` = `WS_TC` / `WS_CREDIT_GAP` (null for AEGIS), `sha256` = of the uploaded file;
- `notes`: plain sentences to show as they are, e.g. `"Converted from the BIS downloads: 1188 rows kept out of 214284 rows read (profile BIS-CREDIT version 1.0: 6 countries, periods 2010-Q1 to 2026-Q2)."`, `"Only credit and ratio series were found; the credit gap (WS_CREDIT_GAP) was not included."`, `"No rows were found for GB.GAP; the load and quality checks will report it."`, `"N row(s) whose period is not a quarter (like 2010-Q1) were left out."`, `"The CSV file mine.csv inside mine.zip was imported."` (`[]` for a plain AEGIS file).

```json
{"import_id": "bis_WS_TC_WS_CREDIT_GAP_20261216-004956", "file_name": "bis_WS_TC_WS_CREDIT_GAP_20261216-004956.csv",
 "original_name": "WS_TC_csv_flat.zip", "original_names": ["WS_TC_csv_flat.zip", "WS_CREDIT_GAP_csv_flat.zip"],
 "rows": 1188, "series": ["CREDIT", "GAP", "RATIO"], "source": "BIS download", "…": "…",
 "converted_from": [
   {"name": "WS_TC_csv_flat.zip", "member": "WS_TC_csv_flat.csv", "format": "bis_flat", "dataset": "WS_TC", "rows_read": 189532, "rows_kept": 792, "sha256": "b63b150d…"},
   {"name": "WS_CREDIT_GAP_csv_flat.zip", "member": "WS_CREDIT_GAP_csv_flat.csv", "format": "bis_flat", "dataset": "WS_CREDIT_GAP", "rows_read": 24752, "rows_kept": 396, "sha256": "3c46cd65…"}],
 "notes": ["Converted from the BIS downloads: 1188 rows kept out of 214284 rows read (profile BIS-CREDIT version 1.0: 6 countries, periods 2010-Q1 to 2026-Q2)."]}
```

**New 422 messages** (`{"detail": "The file cannot be imported.", "fields": [{"field": "file", "message": …}]}`; with several files, per-file messages start with `<file name>: `; a zip member is named `<zip> (<member>)`):
- "This file is neither the AEGIS format nor a BIS download. Use the template, or the CSV/ZIP file downloaded from the BIS data portal (WS_TC or WS_CREDIT_GAP)."
- "This file uses ';' as separator. Save it as 'CSV UTF-8 (comma delimited)' or use the template." (refused, not converted: French Excel also writes decimals with a comma, so reading it silently could change values)
- "You can import at most 4 files at once." · "Please import one file at a time." (v1.0 settings) · "The same file was chosen twice: a.zip and b.zip."
- "A file in the AEGIS format must be imported on its own. Several files can be imported together only when they are all BIS downloads."
- "Two files are the same BIS dataset (WS_TC): X and Y. Please choose only one of them."
- "The file is too big: the limit is 20 MB." (zip) / "… 100 MB." (BIS csv) / "… 10 MB." (AEGIS csv)
- "X is not a valid ZIP file." · "X contains no CSV file." · "X contains too many files (11); the limit is 10." · "X is too big once unzipped (160 MB); the limit is 150 MB." · "X is protected by a password; please use the file as downloaded." · "X could not be read from its ZIP file."
- "X is the BIS dataset WS_OTHER, which AEGIS does not use here. Use the BIS download(s) WS_TC and WS_CREDIT_GAP." · "AEGIS could not tell which BIS dataset X is. …" · "X looks like a BIS download but has no BORROWERS_CTY column." · "X has no column UNIT_TYPE, needed for the series CREDIT."
- "No row of the file matches the active profile (countries FR, DE, IT, ES, GB, US; series CREDIT, RATIO, GAP; periods 2010-Q1 to 2026-Q2). Nothing was imported."

### GET /api/imports
The imports, newest first (same items as the 201 answer), read from the meta files of the folder.

### GET /api/imports/template.csv
`aegis_import_template.csv`: the header + the first 3 data rows of the reference file, copied as they are (`template_rows`, `template_dataset` in the settings).

### Then
`POST /api/runs {"dataset": "imported", "import_id", "run_by"}` (§3) → the normal job; everything downstream works as for any run (checked on a scratch copy): run detail, alerts, alert detail, decide, alerts.csv, close-review → evidence v2 COMPLETE, verify v1/v2 intact, replay (uses the saved input copy and its meta in `input/`) identical, ZIP. Freeze/evaluate are refused (§7). Runs can be filtered with `GET /api/runs?dataset=imported`.

### Additions for the designer (D-060 follow-up)
- **Run items of `GET /api/runs` and `GET /api/runs/{id}`**: for runs on an imported file only (dataset `imported`), two extra keys `import_file_name` (the original file name, from `sources[0].file` of the run's `stage1_load.json`) and `import_saved_name` (the saved name, `file_name` of the same file). Read-only. Other runs keep exactly their keys.
- **`GET /api/runs/{id}` → `input`** now also has (for every run): `expected_rows` (profile value used by LD-04), `load_checks: [{control_id, name, result: PASS|WARN|FAIL, detail}]` (LD-01…05 as written by stage 1) and `warnings: [<text>]` (every warning of the load and quality steps from the execution log, verbatim, e.g. `"LD-04 Row count: 1254 rows received, 1188 expected; difference 5.56% (tolerance 2%)."`). **Step rows (D-18):** every item of `stages[]` (in `GET /api/runs/{id}` and `GET /api/jobs/{id}`, also while the job runs) now has `warning_messages: [{control_id, message}]` – the warnings of that step, verbatim from `execution_log.jsonl`, in log order (`[]` for review/evidence and for steps without warnings), next to the existing count `warnings`. Example load step: `{"control_id": "LD-04", "message": "LD-04 Row count: 1254 rows received, 1188 expected; difference 5.56% (tolerance 2%)."}`; quality step: `DQ-01 Completeness: … 66 row(s) outside the countries, series or periods of the profile were set aside.`
- **`GET /api/datasets`**: every item has `download_path` – `"/api/datasets/reference/file.csv"` for the reference data, `null` for the practice data and for `imported`. Which datasets may be downloaded is set in `config/import_settings_v1.0.yaml` `downloadable_datasets: [reference]`.
- **`GET /api/datasets/{key}/file.csv`**: the original public BIS file (`reference_v1.csv`, unchanged bytes) as an attachment, `text/csv; charset=utf-8`. Any other key (test, imported, unknown, path tricks) or a file under data/raw or the answer-key folder → 404 `{"detail": "This data file cannot be downloaded."}`.

## 11. Online demo – public mode (D-063, D-064)

> **V2 (D-076, D-080):** the team passcode, `POST /api/unlock` / `POST /api/lock` (now 410) and "anyone can view" are replaced by accounts and roles – see §15. V2 uses `config/deploy_settings_v1.1.yaml` (the default; v1.0 kept unchanged), which changes two rows of the table below:
> - **Host names:** besides `allowed_hosts`, the names in the environment variable `AEGIS_ALLOWED_HOSTS` (comma-separated; a full URL is accepted, its scheme, path and port are dropped) are accepted – the server's own domain (setting `allowed_hosts_env`).
> - **Settings changes are allowed online** (`settings_changes_enabled_online: true`): `POST /api/changes` needs `settings.request`, and the change becomes active only when a **different** person with `settings.approve` approves it (four-eyes, §15). `POST /api/profiles/activate` (roll back) needs `settings.approve`. The 403 "Settings can only be changed on the team PC." now appears only with settings v1.0. On the team's Docker server, these changes reset at the next rebuild (`config/` and `governance/` are not volumes; [DEPLOY_V2.md](DEPLOY_V2.md) §7).
>
> The other public-mode rules below stay. The rows about the passcode, Render and "Unlock editing" describe v1 only.

**Off by default.** Public mode is ON only when the environment variable `AEGIS_PUBLIC_MODE=1` is set on the server. Without it the app behaves exactly as on the team PC (local host check, no passcode, no extra headers). Settings: `config/deploy_settings_v1.0.yaml` (names of the environment variables only – secrets are never in git). Module: `api/public_mode.py`.

| Rule | Public mode behaviour |
|---|---|
| Host names | The `Host` must first be a plain host name (labels of `a-z`, `0-9`, `-` separated by dots, optional `:port`; D-19), then match `allowed_hosts`: `*.trycloudflare.com`, `*.onrender.com`, `localhost`, `127.0.0.1` (shell-style patterns). Any other `Host` (e.g. `evil.com#.trycloudflare.com`) → 400 `{"detail": "This address is not allowed for this application."}` |
| API documentation | `/api/docs`, `/api/docs/oauth2-redirect`, `/api/redoc`, `/api/openapi.json` → 404 `{"detail": "There is no API address /api/docs."}` (`hidden_paths`); on the team PC they stay available |
| Viewing | Every GET works for anyone (runs, alerts, evidence, files, ZIP, practice results as stored, trends, settings). `POST /api/runs/{id}/verify` (writes nothing) is also open (`read_only_posts`). |
| Writing | Every other POST/PUT/PATCH/DELETE under `/api/` (start a check, import, decisions, close review, replay, freeze, evaluate, timing-test POSTs) without a valid editing cookie → **401** `{"detail": "Editing is locked on the online demo. Click 'Unlock editing' and type the team passcode."}` |
| Settings changes | `POST /api/changes` and `POST /api/profiles/activate` → **403** `{"detail": "Settings can only be changed on the team PC."}` (even when unlocked; `settings_changes_enabled_online: false`) |
| Compare (evaluate) | If the answer-key file named in the matching-rule settings is absent (checked by path only, never opened) → **409** `{"detail": "The sealed list of known issues is not on this server. Compare on the team PC."}`. Stored results (`GET …/evaluation`) still show. |
| Answer key on the server | If a folder of `forbidden_folders` exists in the deployed copy, the app **refuses to start** ("Public mode refused to start: these folders must not be on the server: … Deploy from a copy without them."); checked again on every request (503). |
| Security headers (every answer) | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'` (the built app loads everything from its own site; inline style attributes are allowed for chart sizes) |
| One job at a time | as everywhere (409) |

### GET /api/session
`{"public_mode": true, "can_edit": false, "banner": "Online demo – changes are temporary. Anyone can look; editing needs the team passcode.", "settings_changes_enabled": false, "compare_available": false, "passcode_set": true}`. On the team PC: `{"public_mode": false, "can_edit": true, "banner": null, "settings_changes_enabled": true, "compare_available": true, "passcode_set": null}`.

### POST /api/unlock `{"passcode": "…"}`
Constant-time comparison with the value of `AEGIS_EDITOR_PASSCODE`. Right → 200 `{"can_edit": true, "message": "Editing is unlocked.", "valid_hours": 8}` + cookie `aegis_editor` (signed with `AEGIS_SESSION_SECRET`, or a random secret per start; `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=28800`). The browser sends it automatically (same site), so the interface needs nothing else. Wrong → 401 `{"detail": "This passcode is not right.", "fields": [{"field": "passcode", …}]}`; empty → 422; no passcode set on the server → 503 "Editing is not available on this server: no team passcode was set.". **Brake:** 5 wrong tries from one client → 429 `{"detail": "Too many wrong passcodes. Please wait 60 seconds and try again."}` + `Retry-After`; 20 wrong tries from all clients together → everybody waits 60 s (forged addresses cannot avoid the brake). The client address is `CF-Connecting-IP` (Cloudflare tunnel), else the first `X-Forwarded-For`, else the socket. On the team PC: 200 `{"can_edit": true, "message": "Editing is always open on this computer."}`.

### POST /api/lock
Deletes the cookie → `{"can_edit": false, "message": "Editing is locked."}`.

### Starting a public instance
- **This PC + Cloudflare quick tunnel (now):** from a separate folder made by `git archive HEAD` **without data/sealed**: `set AEGIS_PUBLIC_MODE=1`, `set AEGIS_EDITOR_PASSCODE=<team passcode>`, optional `set AEGIS_SESSION_SECRET=<long random text>` (keeps people unlocked across restarts), optional `set PORT=8000`, then `.venv\Scripts\python -m api` (binds `bind_host` = 127.0.0.1 from the settings, override `AEGIS_BIND_HOST`; trusts forwarded headers) and `cloudflared tunnel --url http://localhost:8000`. Runs and imports are written inside that folder (or `AEGIS_RUNS_DIR` / `AEGIS_IMPORTS_DIR`).
- **Render (permanent option):** `Dockerfile` + `render.yaml` (branch v1, free plan, health check `/api/health`). Environment variables on Render: `AEGIS_PUBLIC_MODE=1` (set by the blueprint and the image), **`AEGIS_EDITOR_PASSCODE` (you type it in the Render dashboard)**, `AEGIS_SESSION_SECRET` (generated by the blueprint). `PORT` is given by Render.

## 12. Sign-in by email – the person's identity (D-065)

> **V2 (D-076, D-078):** `POST /api/identity` now works exactly like `POST /api/auth/login` of §15: only an email an administrator added (and left active) signs in; any other address gets 403. Still true: every person field is filled by the server from the signed-in account, and the masking rules below.

**Identification, not proof of identity.** The person types an email address; there is **no password and no email is sent**. Anyone can type any address. The address is used as the person's name in every record they make. On the online demo, the team passcode (§11) still protects writing. Settings: `config/identity_settings_v1.0.yaml` (email pattern, max length 254, cookie name `aegis_identity`, max age 12 h, masking rule). Module: `api/identity.py`.

### Endpoints
| Endpoint | Answer |
|---|---|
| `POST /api/identity {email}` | Trimmed + lower case, then checked: **plain ASCII work emails only** (defect D-21) – before the @ only `a-z 0-9 . _ % + -`, domain labels `a-z 0-9 -`, ending with a top-level domain of letters, ≤ 254 characters. Accents, IDN or underscore domains, `'`, `&`, `"`, `<` … get the 422 below. **200** `{"signed_in": true, "email": "anna@interexco.fr"}` + cookie `aegis_identity` (signed with the same secret mechanism as the editing cookie: `AEGIS_SESSION_SECRET`, else random per start – so on the team PC people sign in again after a restart; `HttpOnly; SameSite=Strict; Path=/; Max-Age=43200`, `Secure` in public mode). Not valid → **422** `{"detail": "Please type a valid email address, for example name@company.com.", "fields": [{"field": "email", "message": <same>}]}`. Public mode: needs **no passcode**; 5 invalid tries from one client → **429** `{"detail": "Too many attempts. Please wait 60 seconds and try again."}` (same brake as the passcode, separate counter). |
| `GET /api/identity` | `{"signed_in": true, "email": "…"}` or `{"signed_in": false, "email": null}` |
| `POST /api/identity/sign-out` | Deletes the cookie → `{"signed_in": false, "email": null}` |
| `GET /api/session` | now also has `email` (the signed-in address or null) |

### Every write takes the person from the sign-in
Without a valid sign-in cookie these answer **401** `{"detail": "Please sign in with your email first."}` (checked first; in public mode the passcode lock of §11 comes before it). Any person field sent by the client is **ignored** (same pattern as D-050) and no longer asked: the UI removes these fields.

| Endpoint | Ignored body field (now optional) | Filled by the server with the email into |
|---|---|---|
| `POST /api/runs` | `run_by` | run.json `run_by` (job `run_by`) |
| `POST /api/imports` (form) | `uploaded_by` | meta `uploaded_by`, `sources[0].uploaded_by` |
| `POST /api/runs/{id}/reviews` | `reviewer_id` | reviews.jsonl `reviewer_id` |
| `POST /api/runs/{id}/close-review` | `closed_by` | answer `closed_by` (server log) |
| `POST /api/runs/{id}/replay` | `run_by` (body now optional) | replay run `run_by` |
| `POST /api/runs/{id}/freeze` | `by` (body now optional) | frozen.json `frozen_by` |
| `POST /api/runs/{id}/evaluate` | `by` (body now optional) | server log |
| `POST /api/reviewer-time/sessions` | `reviewer_id` | session `reviewer_id` (the participant) |
| `POST /api/reviewer-time/sessions/{id}/decisions` | – | only the session's participant may record: another signed-in person → **403** `{"detail": "This timing session belongs to another person: only they can record its decisions."}` |
| `POST /api/changes` | `requested_by`, `approved_by` | change log `requested_by` **and** `approved_by` (only the control owner may submit, so the submitter approves) |
| `POST /api/profiles/activate` | `by` | active_profile.jsonl `set_by` |

Removed messages: "Please type your name or ID." (fields `run_by`, `closed_by`, `by`, `uploaded_by`), aegis' "A reviewer ID is required." / "Reviewer ID is required." and "'requested by' is required." can no longer occur through the API. Role checks (reviewer, control owner) are unchanged: the role stays a separate choice. aegis/ is unchanged; nothing already in runs/ is rewritten.

### Masking in public mode
In public mode every `/api/` answer and download (JSON, CSV, text, HTML, Markdown, YAML, JSON Lines, and every text member of a ZIP) has **other people's** email addresses masked: first character + `***` + `@domain`, e.g. `a***@interexco.fr` (`mask_keep_chars`, `mask_text`). Masking finds addresses with **the same pattern as sign-in** (`email_pattern`, case-insensitive), so every address that can be signed in with is always fully masked (defect D-21). Byte ranges are not served in public mode: `Range` / `If-Range` are ignored and the full masked body is returned with 200 and no `Accept-Ranges` header (defect D-20). The signed-in person sees their own address in full. Run lists, run pages, decision history, change log, timing tests, imports, alerts.csv, feedback.csv, run files and evidence ZIPs are all covered. A masked download differs from the stored file, so its fingerprints (SHA-256) no longer match the manifest: check integrity with **Verify** (server side, on the stored files) or on the team PC. On the team PC (local mode) addresses are shown in full.

## 13. AI suggestion for reviewers (D-070) – Removed in v2 (D-075)

> **Removed in v2 (D-075).** At the user's request the Anthropic AI reviewer assistant is gone from v2: `api/assist.py`, `config/ai_assist_settings_v1.0.yaml`, the `anthropic` package and the endpoints `GET /api/assist/status`, `POST /api/runs/{id}/alerts/{alert_id}/suggest`, `POST …/suggest/{suggestion_id}/outcome` and `GET /api/runs/{id}/assist/summary` no longer exist (404). `GET /api/runs/{id}/reviews` and `GET /api/runs/{id}/evidence` no longer carry `ai_assist`, and `POST /api/runs/{id}/reviews` no longer answers `ai_outcome`. No code reads `ANTHROPIC_API_KEY`. **RV-03 is "Not active" again**: AEGIS proposes no decision (the model opinion of §14 is information only, not a proposed status). Old evidence is protected: `ai_suggestions.jsonl` stays in `append_only_files` of checklists v1.1 and v1.2, so runs that already have an AI log still verify. The text below describes v1 only.

**The AI only suggests; the person decides.** For one alert the reviewer can ask for an "AI suggestion – you decide": a status, a short draft reason, a confidence and up to 3 things to check. Nothing is saved as a decision until the person saves it with `POST /api/runs/{id}/reviews` (all required fields still enforced). Detection, alert records, scores, alert IDs and replay never use the AI. Only the public BIS data of that one alert and its earlier decisions (no names or emails) are sent to the Anthropic API. Settings: `config/ai_assist_settings_v1.0.yaml` (provider `anthropic` | `local` | `off` – `local` is a placeholder for a later version –, model `claude-opus-5-5`, effort `low`, max_tokens 16000, timeout, versioned prompt `ai-assist-prompt v1.0`, RV-03 threshold 80 %, `enabled_in_public_mode: false`). Module: `api/assist.py`.

**API key.** Read from the environment variable `ANTHROPIC_API_KEY`, else from the git-ignored file `secrets.local.env` in the project folder (line `ANTHROPIC_API_KEY=…`). It is never logged, written to a run, or returned by any endpoint.

### Endpoints
| Endpoint | Answer |
|---|---|
| `GET /api/assist/status` | `{"available": true, "provider": "anthropic", "model": "claude-opus-5-5", "reason_if_not": null}`; when not available `available` is false and `reason_if_not` is one of the messages below. |
| `POST /api/runs/{id}/alerts/{alert_id}/suggest` (no body) | Needs sign-in (§12, 401). **200** `{"suggestion_id": "AI-20261215-101500-1a2b3c4d", "alert_id", "suggested_status": "Confirmed anomaly" \| "Expected movement" \| "False positive" \| "Deferred", "reason_draft" (≤ 60 words), "feedback_label" (one of the profile's feedback labels, only for False positive, else null), "confidence": "low" \| "medium" \| "high", "what_to_check": [≤ 3 short texts], "model", "prompt_version", "at", "label": "AI suggestion – you decide"}`. Errors below. |
| `POST /api/runs/{id}/alerts/{alert_id}/suggest/{suggestion_id}/outcome {outcome}` | Needs sign-in. `outcome` = `accepted_unchanged` \| `edited` \| `rejected` (use it for "rejected" when the person dismisses the suggestion). **201** the outcome record. Second outcome → **409**; unknown suggestion → **404**; other value → **422**. |
| `GET /api/runs/{id}/assist/summary` | RV-03 (below). |

**Outcome derived automatically.** When a decision is saved on an alert that has a suggestion without an outcome (the latest one), the server compares them: same status and same reason (spaces ignored) and, for False positive, same feedback label → `accepted_unchanged`; same status but other reason/label → `edited`; other status → `rejected`. The answer of `POST /api/runs/{id}/reviews` gains `"ai_outcome"` (the outcome record, or null). Only the first outcome of a suggestion counts.

**Rule for clients: never send `ai_suggestion_id` in the decision body.** `POST /api/runs/{id}/reviews` has no AI field (an extra field gives 422 "Unknown field(s): …"). The server links the saved decision to the latest suggestion without an outcome on that alert and derives the outcome itself, as above. The screen only copies the suggested status, reason and feedback label into the form when the person clicks "Use this suggestion"; the person can still change them before saving. "Ignore" is the only outcome the screen sends itself (`rejected` through the outcome endpoint).

### RV-03 – accepted-proposal check
`GET /api/runs/{id}/assist/summary` → `{"control_id": "RV-03", "suggestions" (successful), "failed_calls", "decided_after_suggestion", "accepted_unchanged", "edited", "rejected", "accepted_unchanged_pct" (1 decimal, null when nothing decided), "threshold_pct": 80.0, "status": "OK" | "ALERT", "log_file": "ai_suggestions.jsonl" | null, "in_latest_evidence": true | false | null}`. `ALERT` when `accepted_unchanged_pct ≥ threshold_pct` (decisions may be rubber-stamped: a second review is advised). The same object is included as `ai_assist` in `GET /api/runs/{id}/reviews` and `GET /api/runs/{id}/evidence` (null if the AI settings cannot be read).

### Evidence – `runs/<id>/ai_suggestions.jsonl` (append-only)
One line per call (`"type": "suggestion"`): `suggestion_id`, `alert_id`, `run_id`, `at` (server time, profile time zone), `by` (signed-in email), `provider`, `model`, `effort`, `prompt_version`, `settings_version`, `request` (exact `system` text, `messages` and `output_schema` sent, `betas`, `fallbacks`), `ok`, `stop_reason`, `raw_answer` (the full API answer), `suggestion` (the checked one), `problems` (why an answer was refused), `usage` (tokens), `request_id`, `model_served`, `error` (plain message). Outcomes are further lines (`"type": "outcome"`: `suggestion_id`, `alert_id`, `outcome`, `source`, `decision_version`, `decision_status`, `at`, `by`). Failed calls are logged too. The file joins the proof folder through the existing path: **Close review** (`POST /api/runs/{id}/close-review`) builds a new evidence version whose manifest lists `ai_suggestions.jsonl` with its fingerprint (`in_latest_evidence` tells the screen whether that is still to do).

### Messages (shown as `{"detail": …}`)
| When | Status | Message |
|---|---|---|
| no key (env variable and secrets file both missing) | 503 | The AI assistant is not set up on this computer. |
| public mode | 403 | The AI assistant is switched off on the online demo. |
| provider `off` | 503 | The AI assistant is switched off in the settings. |
| provider `local` | 503 | A local AI model is not available in this version. |
| SDK not installed | 503 | The AI assistant is not installed on this computer. |
| settings unreadable | 503 | The AI assistant settings could not be read. |
| the model declined (stop_reason refusal) | 502 | The AI did not make a suggestion for this alert. Please decide yourself. |
| answer cut off (max_tokens) | 502 | The AI answer was cut off before it was complete. Please try again or decide yourself. |
| answer not in the expected form (strict check) | 502 | The AI answer could not be used (it did not follow the expected form). Please try again or decide yourself. |
| key refused (401/403) | 503 | The AI assistant key was not accepted. Ask the team to check it. |
| model not found | 503 | The AI model named in the settings is not available. |
| rate limit | 503 | The AI assistant is busy. Please try again in a minute. |
| timeout | 504 | The AI assistant took too long to answer. Please try again. |
| no connection | 503 | The AI assistant could not be reached. Please check the internet connection. |
| other API error | 502 | The AI service had a problem. Please try again later. |
| unknown alert | 404 | No alert with the ID {alert_id} in this check. |

## 14. Experimental model opinion – the team's model service (D-074)

**Information only.** The AEGIS server (never the browser) asks the team's own model service (`https://ia.blueseatra.com` + prefix `/aegis`; on the VPS the internal Docker address, see *Deployment* below: XLM-R controls sorter, XGBoost plausibility and volume-stability models) for an opinion and shows it as **"Experimental model opinion – for information only"**. Because the models' training data is not yet documented, the opinion **never changes** alert scores, severity, alert IDs, runs, the evidence checklist rules or the evaluation; nothing in `aegis/` reads it. Only public BIS-derived numbers and AEGIS's own alert summary text are sent. Settings: `config/model_service_settings_v1.1.yaml` (active; = v1.0 + `enabled_in_public_mode: true` + the "model is unsure" level `controls.unsure_below_pct: 50` and text `controls.unsure_hint`; v1.0 kept unchanged). They hold the base URL and path prefix, each with an environment override, timeouts, retries, engine `xlmr`, `top_k` 3, allowed labels, how inputs are built, label and note texts. **Who may ask:** a signed-in account holding the permission `model_opinion.ask` (`config/roles_v1.0.yaml`: roles reviewer, analyst, admin), checked by the v2 accounts layer (D-076), locally and online. Module: `api/model_service.py`. The service is always mocked in tests (`tests/test_model_service.py`).

**Access key.** Header `X-Api-Key`. Read from the environment variable `AEGIS_MODEL_API_KEY`, else from the git-ignored `secrets.local.env` on the team PC (line `AEGIS_MODEL_API_KEY=…`; generic loader `api/secrets_env.py`). It is never logged, written to a run, or returned; should the service echo it, it is replaced by `[removed]` before anything is logged or returned.

### Endpoints
| Endpoint | Answer |
|---|---|
| `GET /api/model-service/status` | No sign-in, no network call. `{"available": true, "reason_if_not": null, "label": "Experimental model opinion – for information only", "note": "<plain text>", "engine": "xlmr", "top_k": 3, "service_host": "ia.blueseatra.com", "settings_version": "1.0"}`. When not available, `available` is false and `reason_if_not` is a message below. |
| `GET /api/model-service/status?check=true` | Needs sign-in (401). Same object + `"check": {"reachable": bool, "health": <the /health answer> \| null, "model_versions": {path: value} \| null, "latency_ms": float \| null, "error": <message> \| null}` (calls `/health` and `/models` now; not written to any run). `check` is null when not available. |
| `GET /api/runs/{id}/alerts/{alert_id}/model-opinion` | Needs sign-in. Calls the service (plausibility + controls sorter) **each time**: call it on a button click, not on page load. **200** shape below. Alert IDs with `/` are sent URL-encoded, as for the other alert routes. |
| `GET /api/runs/{id}/quality/model-opinion` | Needs sign-in. Volume stability of the run's data. **200** shape below. |

**Alert opinion (200):**
```json
{"opinion_id": "MO-20261215-101500-1a2b3c4d", "run_id": "RUN-…", "alert_id": "AN03-US-CREDIT-2020Q1-M2", "at": "2026-12-15T10:15:00+01:00",
 "label": "Experimental model opinion – for information only", "note": "…", "experimental": true, "changes_nothing": true,
 "plausibility": {"ok": true, "skipped": false, "label": "Plausible" | "Doubtful" | "Implausible" | null,
                  "probabilities": {"Plausible": 0.000584, "Doubtful": 0.002136, "Implausible": 0.997281} | null,
                  "confidence": 0.997281 | null, "confidence_pct": 99.73 | null, "service_latency_ms": 9.05 | null,
                  "model_version": "…" | null, "inputs": {"credit_chg_pct": 2.77, "ratio_chg_pct": 2.02, "implied_gdp_chg_pct": 0.73,
                  "credit_z": 6.55, "ratio_z": 3.91, "peer_dev_credit": 1.65, "peer_dev_ratio": 1.6},
                  "sources": {"credit_z": "M2 robust z of …", "…": "…"}, "not_computed": [{"feature": "ratio_z", "why": "…"}],
                  "error": null, "latency_ms": 123.4},
 "controls": {"ok": true, "skipped": false, "engine": "xlmr", "top_k": 3, "text_sent": "<the alert summary>",
              "unsure_below_pct": 50 | null,
              "engines": [{"engine": "xlmr", "top_control": "DT-04", "top_confidence_pct": 19.36,
                           "unsure": true, "hint": "The model is unsure: no control stands out for this alert." | null,
                           "top": [{"control_id": "DT-04", "name": "Peer divergence", "name_fr": "Divergence …",
                                    "score": 0.1936, "confidence_pct": 19.36, "in_aegis_catalogue": true}]}],
              "error": null, "latency_ms": 98.7},
 "model_versions": {"service": "aegis-models-api", "registry_created_at": "…", "models": {"controls_xlmr_gpu": {…}, …}} | null,
 "messages": ["ratio_z could not be computed: …"]}
```
- `plausibility.ok` / `controls.ok` false with `error` (plain message) when that part failed; `skipped` true when nothing was sent for that part (`error` says why). If **every** part that was asked failed, the endpoint answers with that error instead (status below). Nothing to ask at all (run-level alert without a summary) → **422** "… Nothing was sent to the model service.".
- `engines` has one entry per engine the service answered for (`xlmr`, `tfidf`, or `combined`); `top` is sorted by `score` (highest first) when scores are given, at most `top_k`. `name` / `name_fr` come from the prediction's `metadata.control_en` / `control_fr`, else the catalogue in `/models`, else (English only) the AEGIS catalogue of the run; `in_aegis_catalogue` tells whether the ID is one of AEGIS's own 22 controls (the service knows 31).
- `top_control` / `top_confidence_pct` = the service's own `top_control` and `confidence_pct` for that engine (else the first prediction). **`unsure`** is true when `top_confidence_pct` is below `unsure_below_pct` (settings); then `hint` holds the plain text to show next to the percentage. On a real AEGIS alert the sorter answered 19 %, so screens must always show the percentage. Without the setting (v1.0) `unsure` is false and `hint` null.
- `confidence` = the probability of the chosen label (0–1); `confidence_pct` = the service's `confidence_pct` (else `confidence` × 100); `service_latency_ms` = the time the service reports for its model, `latency_ms` = the full round trip seen by AEGIS.

**Quality opinion (200):** `{"opinion_id", "run_id", "at", "label", "note", "experimental": true, "changes_nothing": true, "volume_stability": {"ok": true, "skipped": false, "label": "Stable" | "Drifting" | "Broken", "probabilities", "confidence", "confidence_pct", "service_latency_ms", "model_version", "inputs": {"row_ratio_vs_baseline", "missing_rate_pct", "duplicate_rate_pct", "drift_4q_pct"}, "sources", "not_computed", "error": null, "latency_ms"}, "model_versions", "messages"}`.

### Field mapping – what AEGIS sends
Plausibility, for the alert's **country and quarter** (whatever series or method raised the alert), computed from the run's own `stage2_clean.csv` with its saved profile (`config_snapshot/`) and AEGIS's own detection code, so the numbers equal what detection used. Series names come from the profile (`detection.rules.cross_series`, default CREDIT / RATIO).

| Field sent | How AEGIS computes it | Setting |
|---|---|---|
| `credit_chg_pct` | 100 × (credit this quarter / previous quarter − 1). With `log_pct`: 100 × ln(ratio of the two), exactly the change M2 uses for CREDIT | `features.credit_change`: `simple_pct` (default) \| `log_pct` |
| `ratio_chg_pct` | 100 × (credit-to-GDP ratio this quarter / previous − 1), a relative change. With `pp`: the difference in percentage points (the change M2/M4 use for RATIO) | `features.ratio_change`: `relative_pct` (default) \| `pp` |
| `implied_gdp_chg_pct` | implied GDP = credit / ratio × 100 (rule DT-03, M1); 100 × (this quarter / previous − 1). Equals (1 + credit change) / (1 + relative ratio change) − 1 | – |
| `credit_z` | M2 robust z of the credit change (log %) against the previous `robust_z.window` changes (median, 1.4826 × MAD): (change − median) / spread. With `absolute`: the M2 score \|change − median\| / spread (equals `score` of an M2 CREDIT alert) | `features.z_kind`: `signed` (default) \| `absolute` |
| `ratio_z` | same on the ratio change (percentage points) | `features.z_kind` |
| `peer_dev_credit` | M4: credit change (log %) minus the median change of the other profile countries that quarter (equals `reference_values.deviation` of an M4 CREDIT alert) | – |
| `peer_dev_ratio` | M4: ratio change (pp) minus the peers' median ratio change | – |

Volume stability, for the whole run:

| Field sent | How AEGIS computes it | Source |
|---|---|---|
| `row_ratio_vs_baseline` | rows received / expected rows of the profile (1.0 = as expected) | `stage1_load.json` `row_count` / `expected_rows` (LD-04) |
| `missing_rate_pct` | 100 × (missing quarters + empty values) / (expected series × expected quarters) | `stage2_quality.json` `series_summary` (DQ-01) |
| `duplicate_rate_pct` | 100 × duplicate rows set aside / rows in | `stage2_quality.json` `counts` (DQ-02) |
| `drift_4q_pct` | 100 × (rows in the profile's last quarter / rows 4 quarters earlier − 1): change in the number of observations | `stage2_clean.csv`; quarters from `features.drift_quarters` |

**What cannot be computed is never invented.** A value AEGIS cannot compute (no previous quarter, fewer than `min_history` earlier changes for a z-score, no peer median, a run-level alert with no country/quarter, a missing file) is sent as `null` (`features.missing_feature_policy: send_null`, default) or the call is not made (`skip_call`). Each one is listed in `not_computed` with the reason and in `messages`. When no value at all can be computed, nothing is sent. The service's expected feature definitions in `/models` are not read automatically: if they differ (for example `ratio_chg_pct` in points), change the setting in a new settings version.

**Real answer shapes (one real call per endpoint, 2026-12-15).** Plausibility → `{"label": "Implausible", "class_index": 2, "confidence_pct": 99.73, "probabilities": {"Plausible": …, "Doubtful": …, "Implausible": …}, "latency_ms": 9.05}`; volume stability → same shape with Stable / Drifting / Broken; controls → `{"engine": "both", "xlmr": {"text", "top_control", "confidence_pct", "predictions": [{"control_id", "probability", "confidence_pct", "metadata": {"control_en", "control_fr", "stage_en", "stage_fr", "definition_en", "definition_fr", …}}]}, "tfidf": {same}}` (with engine `xlmr` only the `xlmr` part). The parsers read these exactly and stay tolerant of other shapes.

**Answer parsing (tolerant).** The exact answer shapes are not fixed. Label: the value of a key such as `label`, `prediction`, `class`, `verdict`, `result` matching an allowed label (any case), else any text equal to one, else the highest of the probabilities found (`probabilities`, `proba`, `scores`, … as `{label: p}` or `[{label, p}]`). Controls: the first list of items carrying a control ID (`XX-00` in `control_id`, `id`, `code`, …) with an optional score (`score`, `probability`, `similarity`, …), or `[id, score]` pairs, or `{id: score}`; an answer split by engine (`{"xlmr": …, "tfidf": …}`, also under `results`/`predictions`) gives one entry per engine. Model versions (logged in `model_opinions.jsonl` and shown as `model_versions`): from the real `/models` shape (`registry.models`) → `{"service", "runtime_device", "registry_created_at", "registry_gpu_device", "registry_random_seed", "models": {"plausibility_xgb_gpu": {"algorithm", "validation_macro_f1", "file"}, "volume_stability_xgb_gpu": {…}, "controls_xlmr_gpu": {"algorithm", "accuracy", "macro_f1", "top3", "dir"}, "controls_tfidf_baseline": {…}}}`; any other shape: every value whose key mentions version / trained / created / sha / hash (`path: value`). Control names come from `controls.metadata.<ID>.control_en`. The input names listed by `/models` (`plausibility.features`, `volume_stability.features`) are compared with what AEGIS sends: a difference is reported in `messages` and in the log (`feature_check`); the values are still sent as documented. `/models` is cached `models_cache_seconds` (600 s).

### Evidence – `runs/<id>/model_opinions.jsonl` (append-only)
One line per request (`"type": "model_opinion"`): `opinion_id`, `run_id`, `target` (`{"kind": "alert", alert_id, country, period, series_id, method}` or `{"kind": "quality"}`), `at`, `by` (signed-in email), `service` (`url` actually used, `settings_version`), `model_versions`, `feature_check` (only when `/models` lists other input names), `models_answer_sha256`, `calls` (per part: `part`, `endpoint`, `request` = exact values sent, `status_code`, `latency_ms`, `ok`, `answer` = raw answer, `parsed`, `error`), `plausibility_inputs` / `volume_inputs` (inputs, sources, not_computed), the parsed `plausibility` / `controls` / `volume_stability`, `ok`, `error`, `experimental: true`. Failed and skipped requests are logged too. Never the key, never headers. The file is append-only like `ai_suggestions.jsonl` (D-071 pattern): `config/evidence_checklist_v1.2.yaml` = v1.1 + `model_opinions.jsonl` in `append_only_files` (v1.1 unchanged; app settings now name v1.2 for new runs); a new evidence version of an older run adds it to the run's own list and records the source in `append_only_sources`. In the file index it belongs to component "Review". It joins the proof folder at the next **Close review**; growth afterwards is reported by Verify as "appended", an edited line as "changed".

### Messages (shown as `{"detail": …}`)
| When | Status | Message |
|---|---|---|
| no key | 503 | The model service is not set up on this computer (no access key). |
| public mode with `enabled_in_public_mode: false` (v1.0; also on `GET`, before sign-in) | 403 | The model service is switched off on the online demo. |
| signed in without the permission `model_opinion.ask` | 403 | refusal message of the accounts layer (D-076) |
| `enabled: false` | 503 | The model service is switched off in the settings. |
| settings unreadable or invalid | 503 | The model service settings could not be read. |
| cannot connect (after `max_retries` extra attempts) | 503 | The model service could not be reached. Please check the internet connection or try again later. |
| key refused (401/403 from the service) | 503 | The model service did not accept the access key. Ask the team to check it. |
| timeout | 504 | The model service took too long to answer. Please try again. |
| answer not JSON, or no allowed label / no control found | 502 | The model service answer could not be used (it was not in the expected form). |
| service refused the values (400/422) | 502 | The model service did not accept the values sent (HTTP 422). |
| other service error | 502 | The model service had a problem (HTTP 500). Please try again later. |
| no stage 2 results | 404 | This check has no data-quality results (stage 2), so no volume opinion can be asked. |
| unknown alert | 404 | No alert with the ID {alert_id} in this check. |

### Deployment (Docker on the same VPS as the model service)
| Set in the container | Why |
|---|---|
| `AEGIS_MODEL_API_KEY=<key>` | The access key (`secrets.local.env` is only for the team PC and is never copied into the image). |
| `AEGIS_MODEL_SERVICE_URL=http://aegis-api:8090` | Internal Docker address of the service (both containers on the same Docker network). |
| `AEGIS_ALLOWED_HOSTS=<your-domain>` | Public mode answers only to known host names (§11, D-080). Without the server's own domain every page answers 400 "This address is not allowed for this application." |
| `AEGIS_MODEL_SERVICE_PREFIX=` (empty) or `/aegis` | Path before `/health`, `/models`, `/predict/...`. The public address `https://ia.blueseatra.com/aegis` has the `/aegis` prefix, which is usually added by the reverse proxy: check inside the network with `curl -H "X-Api-Key: …" http://aegis-api:8090/health` (root) or `…/aegis/health`. Unset = the settings value `/aegis`. |
| public mode | The image sets `AEGIS_PUBLIC_MODE=1`. Settings v1.1 (active) have `enabled_in_public_mode: true`, so the opinion works online for accounts with `model_opinion.ask`. Nothing to set. |
| optional `AEGIS_MODEL_SERVICE_SETTINGS=<path>` | A whole other settings file (e.g. other timeouts). Timeouts: `connect_timeout_seconds` 5, `read_timeout_seconds` 30, `max_retries` 1. |

Accounts and sessions on the server (`AEGIS_USERS_DIR`, `AEGIS_SESSION_SECRET`, `AEGIS_TRUST_PROXY`): §15. Full step-by-step guide, compose file, Caddy block and `.env` example: [DEPLOY_V2.md](DEPLOY_V2.md), `deploy/`.

The image needs no new package: `httpx` (already pinned for the API) is the HTTP client; `anthropic` is no longer installed.

### Language model opinion (D-084) – the team's fine-tuned Ollama model
A third experimental opinion on ONE alert: the team's fine-tuned language model (`aegis-ministral:v2`, Ministral 8B Q4_K_M, Ollama on the team's GPU server) says which control applies and what the reviewer should do, in French. **On click only, as a background job** (one answer takes 34–49 s). Information only: no score, ranking, review or evidence rule reads it. **Also on practice-data (test) runs since settings v1.3 (D-085, user request)**; v1.2 refused them (D-084). The answer is shown only and never read by the evaluation. Settings: block `llm` of `config/model_service_settings_v1.3.yaml` (now the default; v1.2 and v1.1 unchanged): `enabled`, `model`, `base_url` (null = the model service host, **without** the `/aegis` prefix; env override `AEGIS_LLM_URL`), `chat_path` `/api/chat`, `tags_path` `/api/tags`, `read_timeout_seconds` 150, `allowed_datasets` [reference, imported, test], `practice_datasets` [] (v1.2: [reference, imported] and [test]), `max_explanation_words` 80, `required_keys`, the message template and all screen texts. **Its own key**: `llm.api_key_env` = `MINISTRAL_MODEL_API_KEY` (environment first, then `secrets.local.env`), sent in the same header `X-Api-Key`; **no fallback** to `AEGIS_MODEL_API_KEY` (the two may differ after a rotation). Missing key: unavailable with "The language model key is not set on this server." (503 on POST; `llm_available` false). The catalogue check (`/models`) still uses the model service key; without it `in_catalogue` is null (flag `control_not_checked`). On Render, `MINISTRAL_MODEL_API_KEY` is a dashboard-only variable (`sync: false`). Module: `api/llm_opinion.py`.

| Endpoint | Answer |
|---|---|
| `POST /api/runs/{id}/alerts/{alert_id}/model-opinion/llm` (optional body `{"lang": "en" \| "fr"}`, D-087) | Permission `model_opinion.ask`. **202** `{"job_id": "LLM-…"}`. **409** "The language model is already answering a question. Please wait." (one answer at a time per server). **403** on a dataset not in `allowed_datasets` ("The language model is not used on this kind of data."); with settings v1.2 also on a test-dataset run ("The language model is not used on the practice data, so the practice result stays independent."). Settings v1.3 allow test runs. 404 unknown alert; 503 key not set / switched off. |
| `GET /api/jobs/{job_id}` (the route the screen polls; alias `GET /api/model-opinion/llm/jobs/{job_id}`) | Signed in. `{"job_id", "kind": "llm", "status": "RUNNING" \| "DONE" \| "FAILED", "run_id", "alert_id", "asked_by", "created_at", "ended_at"}` + **DONE** `"llm": {…}` (below) and the same object in `"result": {"llm": {…}}`, or **FAILED** `"detail": "<plain message>"`. Jobs live in memory (404 after a server restart; the answer stays in the log). `GET /api/jobs` (list) still lists check jobs only. |
| `GET /api/runs/{id}/alerts/{alert_id}/model-opinion/llm` | Signed in, **no model call**: `{"llm_latest": {…} \| null, "llm_available": bool, "llm_unavailable_reason": text \| null, "llm_running_job_id": "LLM-…" \| null}`. The same four keys are added to `GET …/model-opinion` (when that call succeeds). |

`llm` object: `{"model": "aegis-ministral:v2", "digest": "sha256:…" | null, "control_id", "control_name", "stage", "nature", "explanation", "recommended_action", "explanation_words", "flags": [...], "in_catalogue": bool | null, "agrees_with_aegis": bool, "aegis_control_id": "DT-01", "latency_ms", "asked_by", "asked_at", "opinion_id", "job_id", "label", "note"}`. `flags` (codes, for the screen to word): `unknown_control` (the ID is not in the model service's 31-control catalogue from `/models`; shown anyway), `control_not_checked` (the catalogue could not be read; `in_catalogue` null), `over_80_words` (explanation longer than `max_explanation_words` = 80; never cut). `agrees_with_aegis` = `control_id` equals the alert's own AEGIS control.

**What is sent** (the exact text is logged): `POST {base}/api/chat` `{"model": "aegis-ministral:v2", "stream": false, "keep_alive": "30m", "messages": [{"role": "user", "content": TEXT}]}` (`llm.keep_alive`: Ollama keeps the model loaded between questions). **One automatic retry** (`llm.transport_retries` 1, after `llm.transport_retry_pause_seconds` 3 s) on a transport error only (cannot connect, connection dropped); never after a read timeout, a refused key or an HTTP error answer. The system prompt (31 controls) and temperature 0 are in the server's Modelfile. TEXT, from that alert only: country, series (label and ID), quarter, why AEGIS flagged it (reason code, method, triggering factors), the AEGIS plain-English explanation (≤ 80 words), score against the limit, then "Which control applies and what should the reviewer do?".

**Answer check.** `message.content` must be the JSON `{control_name, stage, nature, explanation, control_id, recommended_action}` (plain or inside ``` fences); every key present and a text. Otherwise the job FAILS with "The model's answer could not be read." and the raw text is logged (up to 20,000 characters). Other failures (plain messages from the settings): timeout "The language model took too long to answer. Please try again."; unreachable; key refused; model not on the server (Ollama 404); server error (HTTP n).

**Log.** Each answer or failure is one line of `runs/<id>/model_opinions.jsonl` with `"kind": "llm"`: `target` (alert), `at`, `by`, `model`, `model_served`, `digest` (from `/api/tags`), `input_text`, `raw_answer`, `parsed`, `problems`, `flags`, `latency_ms`, `retried` (true when the one automatic retry was used), `llm` (the object above), `ok`, `error`, `job_id`, `service` (url, settings_version). Never a key: both keys are scrubbed (an echoed key is replaced by `[removed]`).

**Answer language (D-087, settings v1.4 – now the default; v1.3 unchanged).** The POST takes an optional body `{"lang": "en" | "fr"}` (or `?lang=`; the body wins; any case). Missing → `llm.languages.default` (`fr`); another value → **422** `{"detail": "The answer language must be one of: fr, en."}` (nothing sent, nothing logged). No body still works (older screens). Block `llm.languages`: `allowed` [fr, en], `default` fr, per language `system_prompt` (text or null) and `user_suffix`. **fr** = exactly the v1.3 request: `messages` = `[user]`, no system message (the server's own French Modelfile prompt, as the team tuned it). **en** = `messages` = `[system, user]`: the English system prompt of the settings – exactly the one of the model's training data (744 bilingual examples, half with it): the 31 controls in English and the six JSON keys; it replaces the Modelfile prompt (asking for English in the user message alone does not work). `user_suffix` is empty for both languages, as in training (the system prompt alone selects the language). JSON keys check, word limit, catalogue check, busy lock and job flow are unchanged. The log line gains `"lang"` and `"system_prompt_sha256"` (null for fr); `input_text` is the exact user message sent (with the suffix if one is set). The `llm` object gains `"lang"` and, when the answer looks written in the other language (simple check on common words and French accents in explanation + recommended_action), the flag **`language_not_followed`** (shown with the answer, never hides it).

**Control named by the model, in both languages (D-086).** Every `llm` object served (`llm`/`result.llm` of the job, `llm_latest` – also old answers read back from the log) gets, for its `control_id`: `control_name_en` (active catalogue `name` for the 22 AEGIS controls; `controls_en_extra` of `config/french_texts_v1.0.yaml` for HR-01..03, FIN-01..03, REG-01..03 – the training names, e.g. "Trial balance zero-sum"), `control_name_fr` (the team's 31 French names), `stage_en` / `stage_fr` (catalogue `stage` written with the training labels "1. Load / 2. Quality / 3. Detection / 4. Explanation / 5. Review / 6. Evidence" and "1. Chargement / 2. Qualité / 3. Détection / 4. Explication / 5. Revue / 6. Preuves" from `stages` of the same file; null for the 9 non-AEGIS IDs), and `aegis_control_name_en` / `aegis_control_name_fr` (name of the alert's own AEGIS control, e.g. "Unusual change" / "Variation inhabituelle"). All null when unknown. Computed when served, never written to the log; the model's own `control_name`, `stage`… are unchanged.

**Status.** `GET /api/model-service/status` gains `"llm": {"available", "reason_if_not", "model", "label", "note", "allowed_datasets", "busy"}` (no call). With `?check=true`, `check.llm` = `{"reachable", "model", "model_present" (in `/api/tags`), "digest", "error"}` – the chat is never called by a check; it uses the language model key only, so it runs even when the model service key is missing (then `check.error` says so).

## 15. Accounts, roles and sign-in (V2, D-076, D-078 – sign-in by email, no passwords, no links)

**Final design (D-078, at the user's request):** an administrator adds a person (email + roles); the person signs in by **typing that email** on the sign-in page. Only an **active** account an administrator added gets in. No password, no link, no email is sent. The superadmin `admin@societe-generale.fr` exists automatically (created the first time the accounts are read, `created_by: "system (first start)"`).

> **Security note.** This is **identification, not proof of identity**: anyone who types an allowed address – the superadmin's too – is signed in as that person. Accepted by the user for the demo (docs/LIMITATIONS.md). Failed sign-ins are slowed down per connection. TODO (not implemented): `admin_requires_link: true` in the settings would make administrators sign in with a one-time link sent by email; it must stay `false` today (the accounts refuse to load with `true`).

Settings: `config/accounts_settings_v1.1.yaml` (default since D-088; v1.0 unchanged) (superadmin, allowed domains, store, users folder, session 30 days sliding, cookie, trusted proxy, sign-in brake, `sign_in_note`) and `config/roles_v1.1.yaml` (D-088: wording only – "validation check", "sealed list of known issues"; same roles, permissions and address map as v1.0) (roles with a plain description each, permissions, address → permission). Modules: `api/accounts.py` (rules, sessions, authorisation), `api/accounts_store.py` (storage interface: `FileStore` today; a Postgres store, e.g. Neon via `DATABASE_URL`, can be added later without touching the endpoints), `api/accounts_api.py` (endpoints), `api/approval_api.py` + `aegis/governance/approval.py` (four-eyes).

**Storage** – git-ignored folder `users/` (also in `.dockerignore`; the Docker image gets an empty one), path overridable with `AEGIS_USERS_DIR` (e.g. a Docker volume): `users.json` = current state, `users_log.jsonl` = every change, append-only (`at`, `action`, `email`, `by`, `details`; actions `user_added`, `roles_changed`, `deactivated`, `reactivated`, `deleted`, `signed_in`, `signed_out`), `session.key` = random cookie signing key (only when `AEGIS_SESSION_SECRET` is not set; never shown). An account can be **deactivated** (kept, can be reactivated) or **deleted** (D-081: removed from `users.json`; the change log keeps a `deleted` entry; runs and decisions keep the email they recorded; the same email can be added again later as a new account – a browser cookie of the deleted account never works for the new one).

**Every `/api` address needs a signed-in, active account** (reading too: `reads_require_sign_in: true`), except: `GET /api/health`, `GET /api/session`, `GET /api/identity`, `POST /api/identity`, `POST /api/identity/sign-out`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `POST /api/unlock` / `POST /api/lock` (410), and the API docs on the team PC. Not signed in → **401** `{"detail": "Please sign in first: type your email address on the sign-in page."}`. Signed in without the permission of the address → **403** `{"detail": "Your role does not allow you to <what>. Ask an administrator if you need it."}`. A write address not mapped to a permission is refused (403 "This action is not given to any role, so it is refused.") – fail closed. Deactivation and role changes apply **at once** (read from the store on every request; deactivation also ends every open session).

**Session** – cookie `aegis_session` = email + session version + expiry, signed (`AEGIS_SESSION_SECRET` if set, else the store key `users/session.key`). Valid **30 days** (`session_days`) and **sliding** (`session_sliding`): while the person uses AEGIS, the server sends a renewed cookie at most once per hour (`session_renew_after_minutes`). Flags: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age=2592000`; `Secure` in public mode, on a direct HTTPS request, or behind a **trusted** proxy that sends `X-Forwarded-Proto: https` (`trust_proxy_headers: true` or `AEGIS_TRUST_PROXY=1`; otherwise those headers are ignored). Signing out ends every session of the person (all browsers).

### Roles → permissions
| Role | Permissions | Description shown on screen (`roles[].description`) |
|---|---|---|
| viewer | – | Can look at every check, alert, decision and evidence pack, but cannot change anything. (`POST …/verify` allowed: it writes nothing) |
| reviewer | `reviews.decide`, `reviews.close`, `model_opinion.ask`, `timing.run` | Records a decision on each alert, closes the review of a check, can ask the experimental models for an opinion and take the reviewer timing test. |
| analyst | `runs.start`, `runs.replay`, `imports.upload`, `practice.freeze`, `practice.evaluate`, `model_opinion.ask`, `settings.request` | Starts checks, imports data files, replays checks, locks and scores practice checks, asks the experimental models for an opinion and requests settings changes. |
| approver | `settings.approve` | Approves or rejects settings changes requested by someone else (never their own request) and can roll back to an earlier settings version. |
| admin | `*` (every permission, incl. `users.manage`) | Adds people, gives them roles and deactivates accounts in Access management. Can do everything. Only the superadmin can make someone an administrator. |

A person can hold several roles (permissions add up). The superadmin always has `admin`, cannot be deactivated or deleted, and is the only one who can give or remove `admin` or deactivate or delete an administrator. Nobody (except the superadmin) can change their own roles or deactivate themselves; nobody deletes their own account.

### Address → permission (`endpoint_permissions` in config/roles_v1.0.yaml)
| Address | Permission |
|---|---|
| `POST /api/runs` | runs.start |
| `POST /api/runs/{run_id}/replay` | runs.replay |
| `POST /api/imports` | imports.upload |
| `POST /api/runs/{run_id}/freeze` | practice.freeze |
| `POST /api/runs/{run_id}/evaluate` | practice.evaluate |
| `POST /api/runs/{run_id}/reviews` | reviews.decide |
| `POST /api/runs/{run_id}/close-review` | reviews.close |
| `GET /api/runs/{run_id}/quality/model-opinion`, `GET …/alerts/{alert_id}/model-opinion`, `GET /api/model-service/status?check=true` (without `check=true` it is a plain read) | model_opinion.ask |
| `POST /api/reviewer-time/sessions`, `POST …/sessions/{session_id}/decisions` | timing.run |
| `POST /api/changes` | settings.request |
| `POST /api/changes/{change_id}/approve`, `…/reject`, `POST /api/profiles/activate` | settings.approve |
| `GET /api/admin/users`, `POST /api/admin/users`, `PATCH /api/admin/users/{email}`, `DELETE /api/admin/users/{email}` | users.manage |
| `POST /api/runs/{run_id}/verify` | any signed-in person |

The body field `role` (decisions, close review, changes, roll back) is **ignored**: the role comes from the account. Every person field is filled by the server from the signed-in account (§12). In public mode the model-opinion addresses follow `enabled_in_public_mode` of the model-service settings (§14), then this permission.

### Sign-in endpoints
| Endpoint | Answer |
|---|---|
| `POST /api/auth/login {email}` | email trimmed + lower case. Active account → 200 `{"signed_in": true, "email", "roles": [...], "permissions": [...], "is_superadmin", "can_manage_users"}` + session cookie. Unknown address, other domain, not an email, or deactivated → **403** `{"detail": "This email has no access to AEGIS. Ask your administrator.", "fields": [{"field": "email", …}]}` (same message in every case). Empty / not text → **422** "Please type your email address.". After `login_max_failures` (10) refused attempts from one connection, or `login_max_failures_all` (60) refused attempts of all connections together, within `login_window_minutes` (15) → **429** "Too many sign-in attempts from this connection. Please wait N minutes and try again." + `Retry-After` (also for a good address until the wait is over; people already signed in are not affected). Connection (D-25): the socket address by default – client-sent headers are **never** trusted unless switched on: `CF-Connecting-IP` only with `trust_cloudflare_header` / `AEGIS_TRUST_CLOUDFLARE=1` (Cloudflare in front); `X-Forwarded-For` only with `trust_proxy_headers` / `AEGIS_TRUST_PROXY=1`, and then the entry our own proxy appended (`trusted_proxy_hops` from the right, Caddy alone = 1), never the left-most entries the client can write. |
| `POST /api/identity {email}` | same as `POST /api/auth/login` (older address kept for the interface) |
| `POST /api/auth/logout`, `POST /api/identity/sign-out` | `{"signed_in": false, "email": null}`, cookie deleted, every session of the person ends |
| `GET /api/auth/me` | the same body as login; 401 when not signed in |
| `GET /api/session` | `{"public_mode", "can_edit" (signed in with ≥ 1 permission), "banner", "settings_changes_enabled", "compare_available", "passcode_set": null, "signed_in", "email", "roles", "permissions", "is_superadmin", "sign_in_note": "Type the email address your administrator added for you. There is no password."}` |
| `GET /api/identity` | `{"signed_in", "email"}` |
| `POST /api/unlock`, `POST /api/lock` | **410** (team passcode retired) |

There are **no** invite, accept-invite, link, my-link or reset-link addresses (404/405).

### Access management endpoints (Settings page, section "Access management")
| Endpoint | Answer |
|---|---|
| `GET /api/admin/users` | `{"users": [user…] (superadmin first, then by email), "roles": [{"name", "label", "description", "permissions"}] (order: viewer, reviewer, analyst, approver, admin), "permissions": {name: plain text}, "admin_role": "admin", "default_roles": ["viewer"], "allowed_domains": ["societe-generale.fr"], "superadmin_email", "can_grant_admin" (true only for the superadmin: show the admin checkbox), "you" (the signed-in email: lock your own row), "session_days": 30}`; user = `{"email", "roles", "permissions", "active", "is_superadmin", "created_at", "created_by", "updated_at", "updated_by", "last_sign_in_at"}`. Not masked in public mode. |
| `POST /api/admin/users {email, roles}` | 201 `{"user", "message": "<email> can now sign in to AEGIS by typing this email address."}`. Other domain → 422 "Only addresses ending in @societe-generale.fr can have an AEGIS account." (field `email`); not an email → 422 "Please type a valid email address, for example first.last@societe-generale.fr."; exists → 409 "<email> already has an account."; no role → 422 "Choose at least one role." (field `roles`); unknown role → 422 "Unknown role: …"; `admin` by a non-superadmin → 403 "Only the superadmin can give or remove the administrator role." |
| `PATCH /api/admin/users/{email} {roles?, active?}` | 200 `{"user", "message"}` – messages "Roles of <email> saved. They apply at once." / "<email> is deactivated and signed out everywhere." / "<email> is active again.". 403 "The superadmin account cannot be deactivated." / "The superadmin always keeps the administrator role." / "Only the superadmin can give or remove the administrator role." / "Only the superadmin can deactivate an administrator." / "You cannot change your own roles or deactivate your own account. Ask another administrator."; 404 "There is no account for <email>."; nothing sent → 422. |
| `DELETE /api/admin/users/{email}` (D-081) | 200 `{"deleted": "<email>", "message": "<email> is deleted. They can no longer sign in. The history of their actions is kept."}` – the account leaves the list at once, its sessions end (next request 401; signing in → 403 "This email has no access to AEGIS. Ask your administrator."). 403 "The superadmin account cannot be deleted." / "You cannot delete your own account. Ask another administrator." / "Only the superadmin can delete an administrator."; 404 "There is no account for <email>.". No body. |

### Command line (team PC or inside the container: `docker compose exec <service> python -m aegis users …`)
- `python -m aegis users list [--json]` – every account (superadmin first, `[deactivated]` marked).
- `python -m aegis users add <email> --roles reviewer,analyst` – adds a person (acting as the superadmin; default roles = `default_roles`).
- `python -m aegis users init-superadmin` – makes sure the superadmin exists (it is also created automatically).

### Settings changes – four-eyes (lifts the D-069 limitation)
`POST /api/changes` (settings.request) creates the new profile version and runs the non-regression check as before, but **never makes it active** (`activate` and `approved_by` in the body are ignored; the change-log record has `approved_by: null`, `activated: false`). The command line `python -m aegis change` does the same. Then a **different** person with settings.approve decides:
- `POST /api/changes/{change_id}/approve {reason?}` → 200 `{"change_id", "decision": "approved", "by", "at", "reason", "requested_by", "new_version", "new_file", "activated": true, "message": "Change approved: version 1.3 is now active."}`; `governance/active_profile.jsonl` gets the version with `change_id` and `set_by` = approver.
- `POST /api/changes/{change_id}/reject {reason}` → 200, same shape, `"decision": "rejected"`, `"activated": false`; reason required (422, field `reason`).
- Refusals: the requester → **403** "You requested this change, so another approver must decide on it (four-eyes rule)."; already decided → 409 "This change was already approved." (or rejected); non-regression not PASS → 409 "This change cannot be approved: its non-regression check did not pass (FAIL). Request the change again or reject it."; change recorded before V2 → 409; unknown → 404.
- Every decision is appended to `governance/change_approvals.jsonl`. `GET /api/changes` rows now have `"approval": {"status": "waiting"|"approved"|"rejected"|"before_four_eyes", "by", "at", "reason"}`.
- Roll back (`POST /api/profiles/activate`) needs settings.approve (one person; recorded with `set_by`). Online (public mode) settings changes stay refused (§11).

### Public mode (§11) and deployment in V2
Settings: `config/deploy_settings_v1.1.yaml` (D-080; v1.0 kept unchanged) = v1.0 + `allowed_hosts_env: AEGIS_ALLOWED_HOSTS` (extra host names, comma-separated, merged with `allowed_hosts`) + `settings_changes_enabled_online: true` (accounts + four-eyes protect changes) − the retired passcode keys + V2 banner. Kept: allowed hosts, hidden docs, security headers, no byte ranges, masking of other people's emails (§12; `/api/auth/*` and `/api/admin/*` are not masked), answer-key refusal, upload limits. Replaced: the team passcode → accounts and roles; anonymous visitors can no longer read. The model opinion works online for signed-in people with `model_opinion.ask` when the model-service settings say `enabled_in_public_mode: true`.

A deployment (e.g. Docker behind Caddy with HTTPS) must set: `AEGIS_ALLOWED_HOSTS` (its own domain, e.g. `aegis.example.org`; otherwise 400 'This address is not allowed'), `AEGIS_SESSION_SECRET` (long random value, or keep the users folder on a volume so `users/session.key` survives), `AEGIS_USERS_DIR` on a persistent volume (e.g. `/app/users`, writable by the app user), and `AEGIS_TRUST_PROXY=1` when a reverse proxy sends `X-Forwarded-Proto`/`X-Forwarded-For` (uvicorn `--proxy-headers` also makes the request HTTPS, so the cookie is `Secure`). No public base URL is needed (no links).

**Client address behind a proxy (D-25).** uvicorn trusts forwarded headers only from the addresses in `FORWARDED_ALLOW_IPS` (its own variable, default `127.0.0.1`); the Dockerfile and `python -m api` no longer pass `*` (with `*` the client could choose its address).
- **Docker behind Caddy (VPS):** Caddy appends the real client address to `X-Forwarded-For` and sends `X-Forwarded-Proto: https`. Set `AEGIS_TRUST_PROXY=1` (and keep `trusted_proxy_hops: 1` if Caddy is the only proxy). The app must be reachable only through Caddy (do not publish its port).
- **Cloudflare tunnel (`python -m api` on 127.0.0.1):** cloudflared connects from 127.0.0.1, so uvicorn takes the right-most untrusted `X-Forwarded-For` entry; for the Cloudflare address set `AEGIS_TRUST_CLOUDFLARE=1` (Cloudflare writes `CF-Connecting-IP` itself). Never set it on a server reachable without Cloudflare.
- Without these settings every client behind the proxy counts as one connection: the brake then slows everybody down together (safe, but stricter).

## 16. Storage database – keep files on a host with a temporary disk (V2, D-083)

**Off by default.** Only when the environment variable `DATABASE_URL` holds a Postgres connection string (e.g. Neon free plan: `postgresql://user:password@host/db?sslmode=require`) does AEGIS copy the files it writes into **one table** and put them back on disk when it starts. Without it nothing changes: files stay on the local disk only (the team PC). No endpoint stores anything differently: this layer only copies files. Settings: `config/persistence_settings_v1.0.yaml`. Module: `api/persist.py` (driver `pg8000`, pure Python; SSL is on unless `sslmode=disable`).

- **Table** (created if missing): `aegis_files(path TEXT PRIMARY KEY, content BYTEA, sha256 TEXT, size BIGINT, updated_at TIMESTAMPTZ)`. `path` is the logical path, e.g. `runs/RUN-…/reviews.jsonl`, `users/users.json`, `config/profile_bis_credit_v1.3.yaml`.
- **Kept:** `runs/` (or `AEGIS_RUNS_DIR`), `users/` (or `AEGIS_USERS_DIR`), `governance/`, `data/imported/`, `reviewer_time/`, and `config/profile_*.yaml` (settings versions created online). **Never kept:** `data/sealed`, secrets (`users/session.key`, `*secret*`, `*.env`), temporary files, files larger than `max_file_bytes` (20 MB; one log line). Rows are never deleted.
- **Start:** before serving, every stored file is written back where the disk copy is missing or differs (sha256). Nothing is uploaded until this restore has succeeded, so the image's older copies never overwrite stored data. If the database cannot be reached, the app still starts and tries again on the next sync.
- **Sync:** a background thread sends new or changed files every `sync_interval_seconds` (5 s; size + modification time, then sha256). It is also woken at once after every successful API write (decisions, close review, people added/changed/deleted, change requests and approvals, imports) and when a check, replay or settings change job ends. **Stop/sleep:** a final synchronous sync runs on app shutdown (the host sends SIGTERM).
- **Secrets:** the connection string never appears in a log, an answer or an error (masked as `postgres://***`). Set `AEGIS_SESSION_SECRET` on the host so sign-ins survive a restart (the cookie key file is not stored).

| Endpoint | Answer |
|---|---|
| `GET /api/persistence/status` (permission `storage.status`: administrators) | `{"enabled": bool, "restored": bool, "last_sync_at": "2026-12-15T21:04:05+00:00" or null, "files": rows stored, "bytes": total size stored, "restored_at_start": files written back at start, "uploaded_since_start": int, "last_error": plain message or null, e.g. "The storage database could not be reached (TimeoutError). Files are kept on disk and sent again later."}`. Off: `enabled: false`, zeros. |

Limits: the whole folder set is re-scanned every 5 s (fine for a few thousand files); a file written in the last seconds before a crash (not a normal stop) can be lost; when a NEW image brings changed official run files, the stored copies win.

## 17. French texts – alert explanations and control names (V2, D-086)

**Display only, the evidence is unchanged.** The official explanation of an alert stays the English `summary` saved in `stage4_alerts.json` (hashed in the proof folder, compared on replay). The API adds a French reading text computed **on demand** from the same saved alert fields (`reference_values`, country, series, period, score, threshold, reason code). It is never written to a run file, a proof folder, a manifest, a CSV, the ZIP, the readable report or the CLI output. Old runs get French too. Module: `aegis/pipeline/explain_fr.py` (one French template per reason code, same word limit as the English, French numbers `4 288,51`, `+28,13 %`, quarters `T1 2016`). Settings: `config/french_texts_v1.0.yaml` (country and series names, number and quarter format, French forbidden words, the 31 French control names); optional override `AEGIS_FRENCH_TEXTS=<file>`.

| Field | Where | Value |
|---|---|---|
| `summary_fr` | every alert of `GET /api/runs/{id}/alerts` (items), `GET /api/runs/{id}/alerts/{alert_id}` (`alert` and `item`), `GET /api/reviewer-time/sessions/{id}/alerts?format=B` | French text, or `null` when no French text can be made (then show `summary`) |
| `name_fr` | every control of `GET /api/catalogue`; `controls` of `GET /api/review-rules`; `controls.{id}` of `GET /api/runs/{id}/evidence`; `input.load_checks` of `GET /api/runs/{id}`; `controls.engines[].top[]` of the model opinion (team list first, the service's own French name otherwise) | French control name, or `null` |
| `control_name_en`, `control_name_fr`, `stage_en`, `stage_fr`, `aegis_control_name_en`, `aegis_control_name_fr` | the language model answer (`llm`, `llm_latest`) – see §14 | names and stage of the control the model chose in both languages / name of the alert's AEGIS control in both languages, or `null` |

The alert search `q` also looks in `summary_fr`. A missing or broken French settings file gives `null` everywhere (never a 500).
