# AEGIS – Web API (for the React interface)

Version 1.3 · batches B1–B3 (+ D-044…D-046, defect D-07) · 14 December 2026 · owner: pipeline-engineer · source: `api/main.py`, `api/views.py`, `api/jobs.py`, `api/alerts_view.py`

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
Body: `{"dataset": "reference" | "test", "run_by": "<name or ID>", "profile_version": "1.0"?}`.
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
One item per dataset of `config/app_settings_v1.0.yaml`, from its meta file (never any error information) and the active profile:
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

## 5. Planned endpoints (B4–B6) – real `aegis` functions they will call

| Batch | Endpoint | Calls (existing, unchanged) | Notes |
|---|---|---|---|
| B4 | `GET /api/runs/{run_id}/reviews` | `aegis.pipeline.review.read_reviews()`, `current_status()`, `review_reminders()` | planned (B4). |
| B4 | `POST /api/runs/{run_id}/reviews` `{alert_id, status, reviewer_id, reason, …RV-01 fields}` | `aegis.pipeline.review.validate_decision(decision, run_profile(run_dir))` then `record_decision(run_dir, decision)` | planned (B4). Incomplete → 422 `{"detail", "errors": [<plain messages from validate_decision>], "fields": {field: message}}` (field mapping by the field names in the messages). |
| B4 | `POST /api/runs/{run_id}/close-review` | `aegis.pipeline.review.close_review(run_dir)` → new `evidence_v<k+1>` (FR-REV-04) | planned (B4). |
| B4 | `GET /api/runs/{run_id}/feedback.csv` | `aegis.pipeline.review.feedback_csv_text()` | planned (B4). |
| B5 | `GET /api/runs/{run_id}/evidence?version=` | `load_run()` `evidence_versions` (completeness, manifest) | planned (B5). Completeness, blockers, missing, 10 sections, manifest. |
| B5 | `POST /api/runs/{run_id}/verify` `{version?}` | `aegis.evidence.verify.verify(run_id, version)` (EV-03) | planned (B5). Read-only. |
| B5 | `POST /api/runs/{run_id}/replay` → `{job_id}` | `aegis.evidence.replay.replay(run_id, run_by)` (EV-04); `ReplayRefused` → 409 | planned (B5). Background job polled with `GET /api/jobs/{job_id}` (kind `replay`). |
| B5 | `GET /api/runs/{run_id}/files/{path}` | file inside the run folder only (`report.html`, CSVs, JSON); whole evidence folder as zip | planned (B5). Path traversal refused (404). |
| B6 | `POST /api/runs/{run_id}/freeze` `{frozen_by}` | `aegis.evaluation.freeze.freeze(run_id, frozen_by)`; `FreezeRefused` → 409 | planned (B6). |
| B6 | `POST /api/runs/{run_id}/evaluate` | `aegis.evaluation.evaluate.evaluate(run_id)`; `EvaluationRefused` → 409 | planned (B6). Only after freeze; the API never reads `data/sealed` itself. |
| B6 | `GET /api/runs/{run_id}/evaluation` | `load_run()["evaluation"]` (saved `evaluation.json`) | planned (B6). |
| B6 | `GET /api/reviewer-time/sessions`, `POST /api/reviewer-time/sessions`, `GET /api/reviewer-time/sessions/{id}/alerts?format=A\|B`, `POST /api/reviewer-time/sessions/{id}/decisions`, `GET /api/reviewer-time/summary?session=&label=` | `aegis.evaluation.reviewer_time.list_sessions`, `create_session`, `session_alerts`, `record_decision`, `summarize` | planned (B6). `label` real / rehearsal always returned. |
| B6 | `GET /api/catalogue` | `aegis.config.load_catalogue()` (path from `load_app_settings().catalogue_path`) | planned (B6). |
| B6 | `GET /api/changes`, `POST /api/changes` `{param, value, requested_by, reason, approved_by?}` | `aegis.governance.change.read_change_log()`, `request_change()`; `ChangeRefused` → 422 | planned (B6). |
| B6 | `GET /api/monitoring` | `aegis.pipeline.runs.list_runs()` + `load_run()` per run (counts per run, by method/severity/status) | planned (B6). Counting only, same as the classic Monitoring page. |

Refusals raised by `aegis` (`ReviewValidationError`, `ReplayRefused`, `FreezeRefused`, `EvaluationRefused`, `ChangeRefused`, `ReviewerTimeError`, `ConfigError`) will be returned with their own plain message (409 or 422), never as 500.
