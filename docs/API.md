# AEGIS – Web API (for the React interface)

Version 1.5 · batches B1–B5 (+ D-043…D-051, defect D-07) · 14 December 2026 · owner: pipeline-engineer · source: `api/main.py`, `api/views.py`, `api/jobs.py`, `api/alerts_view.py`, `api/review_view.py`, `api/evidence_view.py`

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

## 7. Planned endpoints (B6) – real `aegis` functions they will call

| Batch | Endpoint | Calls (existing, unchanged) | Notes |
|---|---|---|---|
| B6 | `POST /api/runs/{run_id}/freeze` `{frozen_by}` | `aegis.evaluation.freeze.freeze(run_id, frozen_by)`; `FreezeRefused` → 409 | planned (B6). |
| B6 | `POST /api/runs/{run_id}/evaluate` | `aegis.evaluation.evaluate.evaluate(run_id)`; `EvaluationRefused` → 409 | planned (B6). Only after freeze; the API never reads `data/sealed` itself. |
| B6 | `GET /api/runs/{run_id}/evaluation` | `load_run()["evaluation"]` (saved `evaluation.json`) | planned (B6). |
| B6 | `GET /api/reviewer-time/sessions`, `POST /api/reviewer-time/sessions`, `GET /api/reviewer-time/sessions/{id}/alerts?format=A\|B`, `POST /api/reviewer-time/sessions/{id}/decisions`, `GET /api/reviewer-time/summary?session=&label=` | `aegis.evaluation.reviewer_time.list_sessions`, `create_session`, `session_alerts`, `record_decision`, `summarize` | planned (B6). `label` real / rehearsal always returned. |
| B6 | `GET /api/catalogue` | `aegis.config.load_catalogue()` (path from `load_app_settings().catalogue_path`) | planned (B6). |
| B6 | `GET /api/changes`, `POST /api/changes` `{param, value, requested_by, reason, approved_by?}` | `aegis.governance.change.read_change_log()`, `request_change()`; `ChangeRefused` → 422 | planned (B6). |
| B6 | `GET /api/monitoring` | `aegis.pipeline.runs.list_runs()` + `load_run()` per run (counts per run, by method/severity/status) | planned (B6). Counting only, same as the classic Monitoring page. |

Refusals raised by `aegis` (`ReviewValidationError`, `ReplayRefused`, `FreezeRefused`, `EvaluationRefused`, `ChangeRefused`, `ReviewerTimeError`, `ConfigError`) will be returned with their own plain message (409 or 422), never as 500.
