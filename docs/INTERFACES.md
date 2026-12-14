# AEGIS – Interfaces between components (Lead, binding for Phase 1–2)

Implements `docs/03_TECHNICAL_DESIGN.md` §2–6. Where this file is more precise, it wins. Changes only through the Lead (logged in `docs/DECISIONS.md`).

## 1. Dataset files and meta (data-engineer → pipeline LD-01..05)

`data/<reference|test>/<name>_v1.csv`: columns exactly `series_id,country,series,source_dataset,unit,period,value` (SRS §7.1), UTF-8, `,` separator, `.` decimal, empty cell = missing value, sorted by series_id then period.

`<name>_v1.meta.json` (no error information, ever):
```json
{"dataset_name": "reference|test", "version": "v1", "schema_version": "1.0",
 "file_name": "reference_v1.csv", "sha256": "<hash of the csv>", "row_count": 1188,
 "columns": [...], "created_at": "<ISO, Europe/Paris>", "download_date": "2026-12-14",
 "sources": [{"dataset": "WS_TC", "file": "data/raw/WS_TC_csv_flat.zip", "member": "...", "url": "...", "sha256": "...", "download_date": "2026-12-14"}],
 "filters": {...}, "countries": {...}, "periods": {"first": "2010-Q1", "last": "2026-Q2"}, "units": {...},
 "generator": {"script": "scripts/build_reference.py", "version": "1.0"}, "derived_from": null}
```
Test meta: same keys, `derived_from` = `{"file": "data/reference/reference_v1.csv", "sha256": "..."}`. LD-05 data age uses `download_date`.

## 2. Raw alert dict (stage 2 and stage 3 output, input of ranking and stage 4)

Every alert produced by quality (M0) or detection (M1–M5) is a dict with **all** these keys:
`series_id, country, series, period, observed_value, method, method_version, control_id, anomaly_code, reason_code, score, threshold, severity, expected_range, comparison_group, reference_values, supporting_observations, triggering_factors`.
- `method` is the code: `M0` (data quality), `M1` (rules DT-02/DT-03), `M2`, `M3`, `M4`, `M5`. `method_version` from the profile (e.g. `M2_ROBUST_Z v1.0`); for M0/M1 use `"<control_id> v<catalogue control version>"` (e.g. `DQ-01 v1.0`, `DT-03 v1.0`).
- `alert_id = models.make_alert_id(anomaly_code, country, series, period, method)`; `group_id = models.make_group_id(country, series, period)`. Ranking adds them if absent.
- `score`/`threshold`: M2/M4 robust z and its threshold; M3 relative shift ÷ min_relative_shift × robust_z.threshold (technical design §7) with threshold = robust_z.threshold; DT-03 score = |implied GDP change %| and threshold = max_implied_gdp_change_pct; DT-02 score = run length, threshold = min_identical; M0: `null`/`null` (normalised score treated as 1.0 for ranking).
- `reference_values` (dict, all numbers the explanation template needs, JSON-safe):
  - M2: `change, median, spread, window_used, change_kind (log_pct|diff), unit_label, previous_value`
  - M3: `change_period, before_mean, after_mean, relative_shift, before_periods, after_periods, duration_quarters`
  - M4: `change, peer_median, peer_values {country: change}, deviation, spread, window_used`
  - DT-03: `credit_prev, credit_curr, ratio_prev, ratio_curr, implied_gdp_prev, implied_gdp_curr, implied_gdp_change_pct, other_series_id`
  - DT-02: `run_length, repeated_periods, repeated_value, min_identical`
  - M0: `expected_periods_count, available_periods_count` / `duplicate_count, duplicate_rows` / `limits {min,max}` as relevant
- `supporting_observations`: list of `{series_id, period, value}` per FR-EXP-04 (4 previous + 1 next quarters of the series; + peer values for M4; + both series and implied GDP for DT-03 — implied GDP as series_id `<CTY>.IMPLIED_GDP`). Never empty.
- `triggering_factors`: list of short plain-English strings (e.g. "Change of +4.21% vs typical +0.80%").

## 3. Stage functions

| Stage | Function (owner) | Writes |
|---|---|---|
| 1 Load | `aegis.pipeline.load.stage_load(ctx, dataset_file, meta_file) -> LoadOutput(df, checks, ok, sha256, rows)` (pipeline) | `stage1_load.json` with `source_urls, download_date, file_name, sha256, recorded_sha256, schema_version, load_timestamp, row_count, checks[]`; `input/<file>` + `.sha256` |
| 2 Quality | `aegis.pipeline.quality.stage_quality(ctx, df) -> QualityOutput(clean_df, checks, alerts, counts)` (pipeline) | `stage2_quality.json` (checks, affected rows, counts rows_in/excluded/passed), `stage2_clean.csv` |
| 3 Detect | `aegis.detection.run_detection(clean_df, profile, catalogue) -> dict` **pure, no file I/O** (detection) → `{"alerts": [raw], "skipped": [{method, series_id, reason}], "model_evidence": [{method, name, version, parameters, history_window, seed}], "methods_run": [...]}`; runner writes | `stage3_detect.json`, `model_evidence.json` |
| rank | `aegis.detection.ranking.rank_and_group(raw_alerts, profile) -> (alerts, groups)` (detection); input = M0 + M1–M5 alerts; adds `alert_id, group_id, rank`; groups = list of `AlertGroup` dicts; ranks 1..n_groups, no gaps | – |
| 4 Explain | `aegis.pipeline.explain.stage_explain(ctx, alerts, groups) -> list[Alert]` (pipeline, Phase 2) | `stage4_alerts.json` = `{"run_id", "alerts": [Alert...], "groups": [AlertGroup...], "ex01": {...}}`, `stage4_alerts.csv` |
| 5 Review | `aegis.pipeline.review.validate_decision(decision: dict, profile) -> list[str]` (empty = valid), `record_decision(run_dir, decision, profile) -> ReviewDecision`, `current_status(run_dir) -> {alert_id: status}` (pipeline, Phase 2) | `reviews.jsonl` |
| 6 Evidence | `aegis.evidence.pack.build_evidence(run_dir, *, profile=None, catalogue=None, trigger="run") -> dict` (evidence) → `{version, dir, completion_pct, status, numerator, denominator, missing, blockers, an08_alert}`; reads only files in `run_dir` and `config_snapshot/` | `evidence_v<k>/…` (technical design §6) |
| runner | `aegis.pipeline.runner.run(request: RunRequest) -> RunResult` (pipeline) | `run.json`, `execution_log.jsonl` |

A stage failure stops the run with `FAILED_<STAGE>` and the runner still calls `build_evidence` (FR-LOAD-04, FR-EVD-12).

## 4. Reading runs (for UI, CLI, evidence)

`aegis.pipeline.runs` (pipeline, Phase 1): `list_runs(runs_root=None) -> list[dict]` (run_id, started_at, dataset, status, completion_pct, evidence_status, alerts_total), `load_run(run_dir) -> dict` with keys `identity, stage1, stage2, stage3, alerts, groups, reviews, current_status, evidence_versions [{version, completeness, manifest}], frozen, evaluation, replays`. Missing files → `None`, never an exception. The UI reads runs **only** through this module (Phase 1: against `app/fixtures/sample_run/`).

## 5. Run folder

Exactly technical design §6. Evidence versions `evidence_v1`, `evidence_v2`, … never overwritten. `reviews.jsonl` append-only.
