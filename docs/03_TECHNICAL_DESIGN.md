# AEGIS MVP – Technical design

Version 1.0 · 14 December 2026 · implements `docs/02_SRS.md`

## 1. Stack (pin exact versions in requirements.txt at scaffold time)

Python 3.11+ · pandas · numpy · scipy · scikit-learn · ruptures · pyyaml · pydantic (v2) · jinja2 (HTML report) · streamlit · plotly · pytest · (optional) weasyprint or reportlab for PDF.
No database: files only (CSV, JSON, JSONL, YAML). No network calls at run time.

## 2. Architecture

```
            config/ (profile, control catalogue, checklist, matching rule)
                               │
data/reference|test ──► [1 LOAD] ─► [2 QUALITY] ─► [3 DETECT] ─► [4 EXPLAIN] ─► [5 REVIEW] ─► [6 EVIDENCE]
                          │            │              │              │              │              │
                          └────────────┴──────── runs/<run_id>/ (each stage writes its output) ────┘
                                                        ▲
                     Streamlit UI (app/)  and  CLI (python -m aegis)  both call aegis.pipeline
```

- `aegis.pipeline.runner.run(request) -> RunResult` orchestrates stages 1–4 and 6 (v1 evidence). Stage 5 happens later in the UI; closing the review regenerates evidence v2.
- Each stage is a pure function: `stage_x(input: StageXInput, ctx: RunContext) -> StageXOutput`, and writes its own JSON file through `ctx.writer`.
- `RunContext` holds run_id, paths, loaded profile, catalogue, logger, clock, seed.

## 3. Repository layout (create exactly this)

```
Datathon/
├─ CLAUDE.md                      # rules for Claude Code (provided)
├─ START_PROMPT.md                # the launch prompt (provided)
├─ README.md                      # setup, run, replay, demo (to write)
├─ requirements.txt               # pinned
├─ setup.bat / run_app.bat        # Windows one-click
├─ pyproject.toml
├─ .claude/agents/*.md            # agent team (provided)
├─ config/
│  ├─ profile_bis_credit_v1.0.yaml        (provided)
│  ├─ control_catalogue_v1.0.yaml         (provided)
│  ├─ evidence_checklist_v1.0.yaml        (to write, from §6)
│  └─ matching_rule_v1.0.yaml             (to write, from SRS FR-EVAL-02)
├─ data/
│  ├─ raw/        (provided: 2 BIS zips + SOURCE_RECORD.md – never modify)
│  ├─ reference/  reference_v1.csv + reference_v1.meta.json
│  ├─ test/       test_v1.csv + test_v1.meta.json
│  └─ sealed/     error_register_v1.json + REGISTER_HASH.txt   (NEVER read by pipeline/detection)
├─ scripts/  build_reference.py · make_test_set.py · demo_prepare.py
├─ aegis/
│  ├─ __init__.py · __main__.py (CLI) · version.py
│  ├─ config.py        # load + validate YAML (pydantic models)
│  ├─ models.py        # all data contracts (§5)
│  ├─ context.py       # RunContext, run_id, writer, logger
│  ├─ io_utils.py      # sha256, json write (sorted keys, UTF-8), append-only guard
│  ├─ pipeline/  runner.py · load.py · quality.py · explain.py · review.py
│  ├─ detection/ base.py · rules.py (M1) · robust_z.py (M2) · changepoint.py (M3) · peers.py (M4) · iforest.py (M5 opt.) · ranking.py
│  ├─ evidence/  pack.py · manifest.py · checklist.py · report.py · templates/report.html.j2 · replay.py · verify.py
│  ├─ evaluation/ freeze.py · evaluate.py · reviewer_time.py      # ONLY place allowed to read data/sealed
│  └─ governance/ change.py
├─ app/
│  ├─ Home.py                       # Run page
│  ├─ pages/1_Alerts.py · 2_Review.py · 3_Evidence.py · 4_Runs.py · 5_Evaluation.py · 6_Reviewer_time_test.py · 7_Monitoring.py · 8_Governance.py
│  └─ ui/ components.py · charts.py · theme.py · state.py
├─ runs/        # one folder per run (git-ignored except demo runs)
├─ tests/       # pytest
└─ docs/        # 01_ANALYSIS, 02_SRS, 03_TECHNICAL_DESIGN, 04_AGENT_TEAM_PLAN + docs to produce
```

## 4. Identifiers

- `run_id` = `RUN-YYYYMMDD-HHMMSS-<dataset>-<4 hex>` e.g. `RUN-20261214-153012-test-a1f3`.
- `alert_id` = `<AN>-<CTY>-<SERIES>-<PERIODnodash>-<METHOD>` e.g. `AN03-DE-CREDIT-2024Q2-M2` (run-independent → replay compares IDs directly).
- `group_id` = `G-<CTY>-<SERIES>-<PERIODnodash>`.
- Method codes: `M0` data-quality rules, `M1` rule checks, `M2` robust z, `M3` change-point, `M4` peers, `M5` isolation forest, `EV` evidence.

## 5. Data contracts (pydantic models in aegis/models.py)

```python
class CheckResult(BaseModel):
    control_id: str; name: str; result: Literal["PASS","WARN","FAIL"]; detail: str
    affected: list[dict] = []          # e.g. [{"series_id":..,"period":..}]

class Observation(BaseModel):
    series_id: str; period: str; value: float | None

class Alert(BaseModel):
    alert_id: str; group_id: str; run_id: str
    series_id: str; country: str; series: str; period: str; observed_value: float | None
    method: str; method_version: str; control_id: str
    anomaly_code: str                    # AN01..AN08
    reason_code: str                     # MISSING_PERIOD, MISSING_VALUE, DUPLICATE, OUT_OF_LIMITS, POINT_SPIKE, POINT_DROP, PERSISTENT_SHIFT, STALE_SERIES, PEER_DIVERGENCE, CROSS_SERIES_INCONSISTENCY, EVIDENCE_GAP
    score: float | None; threshold: float | None; severity: Literal["High","Medium","Low"]
    rank: int | None = None
    expected_range: tuple[float, float] | None = None
    comparison_group: list[str] | None = None; reference_values: dict | None = None
    supporting_observations: list[Observation]
    triggering_factors: list[str]
    summary: str                         # ≤ 80 words
    explanation_status: Literal["COMPLETE","INCOMPLETE"] = "COMPLETE"
    review_status: Literal["New","Confirmed anomaly","Expected movement","False positive","Deferred"] = "New"

class ReviewDecision(BaseModel):
    alert_id: str; run_id: str; version: int; status: str
    reviewer_id: str; decided_at: str; reason: str
    proposed_action: str | None = None; why_valid: str | None = None
    feedback_label: str | None = None
    information_needed: str | None = None; follow_up_owner: str | None = None; target_review_date: str | None = None
```

Validation of required fields per status lives in `aegis/pipeline/review.py::validate_decision()` and is used by both UI and CLI.

## 6. Run folder and evidence pack

```
runs/<run_id>/
├─ run.json                    # identity: run_id, started_at, ended_at, run_by, dataset, status, retention_years
├─ input/<dataset file>        # exact copy of the input + .sha256
├─ config_snapshot/            # profile, catalogue, checklist, matching rule used (copies)
├─ stage1_load.json
├─ stage2_quality.json · stage2_clean.csv
├─ stage3_detect.json          # raw method outputs, skipped methods, parameters
├─ stage4_alerts.json · stage4_alerts.csv
├─ model_evidence.json         # per method: name, version, parameters, training/history window, seed
├─ execution_log.jsonl         # step logs: stage, start, end, row counts, warnings, failures
├─ reviews.jsonl               # append-only decisions (stage 5)
├─ frozen.json                 # (test runs) hash of alerts at freeze time
├─ evaluation.json/.md         # (test runs, after freeze)
├─ replay_<run_id>.json        # replay comparisons
└─ evidence_v1/ (and v2 after review, v3…)
   ├─ manifest.json            # every file of the run used by this version: path, format, sha256, created_at, status
   ├─ completeness.json        # numerator, denominator, pct, exclusions[], missing[], blockers[], status COMPLETE|INCOMPLETE
   ├─ environment.json         # python, pip freeze, git commit, versions, seeds
   ├─ summary_metrics.json     # counts per check, alerts per severity/method/status (zeros written)
   ├─ alerts_dataset.csv       # output evidence
   ├─ report.html (+ report.pdf if available)
   └─ reproduce.md             # exact commands to replay this run
```

Brief Appendix B mapping: Run identity → run.json · Input → input/, stage1_load.json · Configuration → config_snapshot/ · Model → model_evidence.json · Execution → execution_log.jsonl, stage2_quality.json · Alerts → stage4_alerts.json · Review → reviews.jsonl · Output → report, alerts_dataset.csv, summary_metrics.json · Reproducibility → environment.json, reproduce.md, replay_*.json · File index → manifest.json.

### 6.1 Evidence checklist (to write in config/evidence_checklist_v1.0.yaml)

Items are generated per record:
- run identity: run_id, started_at, ended_at, run_by (4 items)
- input: source_url, download_date, file_name, sha256, schema_version (5)
- configuration: catalogue_version, profile_version, thresholds, countries, series (5)
- model (per method): method, parameters, history_window, version, seed-or-exclusion (5 × methods)
- execution: step_log per stage, row counts, control results, warnings list, failures list (≥ 5)
- alert (per alert): score, threshold, rank, reason_code, supporting_observations, summary, severity (7 × alerts)
- review (per alert with status ≠ New): status, reviewer_id, decided_at, reason, status-specific fields (excluded with reason "alert still New" otherwise)
- output: report file, alerts dataset, summary metrics (3)
- reproducibility: environment file, reproduce.md, replay comparison (replay may be excluded with reason "not yet replayed" in v1)
- file index: manifest exists, every listed file exists and hash matches (2 + files)
Blockers (EV-02): input copy + hash, config snapshot, environment.json, manifest.json.

## 7. Detection details (parameters live in the profile)

- **Changes:** CREDIT uses log-change ×100 (≈ % change); RATIO and GAP use first difference (percentage points).
- **M2 robust z:** history = previous `window` (20) changes, min 12; spread = 1.4826 × MAD; if spread == 0 use the mean absolute deviation, else skip. Score = |change − median| ÷ spread. Expected value range = previous value transformed by median ± threshold × spread.
- **M3 change-point:** standardise changes by MAD; `ruptures.Pelt(model="l2", min_size=3).fit(x).predict(pen=penalty)`; for each breakpoint b compare mean level over [b−4, b) and [b, b+4); relative shift = |after − before| ÷ |before|; alert if ≥ `min_relative_shift` (0.10) and the new level holds ≥ 4 quarters (mean of each of the 4 quarters stays beyond half the shift). Score = relative shift ÷ min_relative_shift × threshold for ranking. Return before/after values.
- **M4 peers:** for each quarter q and series s: d_c = change_c − median(change_others); spread from the previous 20 quarters of d_c values (MAD); score = |d_c| ÷ spread; alert > 3.5.
- **M1 DT-03:** implied_gdp = credit ÷ ratio × 100; change % q/q; alert if |change| > 6.0. Supporting observations: credit, ratio, implied GDP for q−1 and q.
- **M1 DT-02:** run length of identical values (exact equality after rounding to the series' decimals); alert when length ≥ 3; one alert for the run, period = first repeated period, all repeated periods listed.
- **Grouping/rank:** see SRS FR-DET-08.

Calibration on the real reference data (14 Dec): implied-GDP change max 5.2% (p99 4.1%); robust-z > 3.5 gives 7/15/13 real alerts on CREDIT/RATIO/GAP; RATIO has 11 natural single repeats (hence min_identical = 3).

## 8. Explanation templates (examples, ≤ 80 words, no "error" claims)

- POINT_SPIKE: "{series_label} for {country_name} in {period} changed by {change:+.2f}{unit} versus the previous quarter. Over the last {window} quarters changes were usually around {median:+.2f}{unit} (typical spread {spread:.2f}). This change is {score:.1f} times the typical spread, above the alert limit of {threshold}. This may be a data issue or a genuine movement and needs review."
- PERSISTENT_SHIFT: "From {period}, {series_label} for {country_name} moved to a different level: average {after:.1f} over the next 4 quarters versus {before:.1f} over the previous 4 ({shift:+.0%}). The new level lasted at least 4 quarters, so this looks like a sustained change rather than a one-off value. Please check whether a break, revision or data issue explains it."
- Similar templates for MISSING_PERIOD, MISSING_VALUE, DUPLICATE, OUT_OF_LIMITS, STALE_SERIES, PEER_DIVERGENCE, CROSS_SERIES_INCONSISTENCY, EVIDENCE_GAP.

## 9. Interface design (owner: UI/UX agent)

Style: clean, calm, bank-like. Streamlit wide layout, custom theme in `.streamlit/config.toml` (primary #1F4E79, background white, secondary background #F4F6F9, font sans). Severity colours: High #C62828, Medium #EF6C00, Low #757575; status colours: New grey, Confirmed red, Expected green, False positive blue, Deferred amber.

Global: sidebar with role selector, current run selector, and a short "What is an alert?" note. Every page starts with one sentence saying what the page is for.

| Page | Content (top → bottom) |
|---|---|
| Home / Run | Title + 1-line purpose · dataset radio (Reference / Test) · profile version · Run button · 6-step progress tracker (Load, Quality, Detect, Explain, Review, Evidence) with ✓/✗ · result card (run_id, status, alerts by severity, completion %) · "Go to alerts" button |
| 1 Alerts | KPI cards row · filter bar (country, period range, severity, method, status) · ranked table (rank, severity chip, series, period, reason, score/threshold, methods, status) · right/expander detail: summary, factors, supporting table, Plotly chart with alert point + expected band (+ peers or 2-series view) |
| 2 Review | Alert picker (unresolved first) · explanation recap · status radio · dynamic required fields · Save (validation messages inline) · decision history · "Close review & regenerate evidence" |
| 3 Evidence | Completion gauge (≥95% green) · status badge COMPLETE/INCOMPLETE · blockers · missing items · manifest table with hash · Verify integrity · Replay run (shows identical IDs ✓, max score diff) · downloads |
| 4 Runs | Search box + filters · table of runs · open run |
| 5 Evaluation | Locked state "Error register sealed" until frozen · Freeze button · Compare button · per-error table found/missed + method · precision / recall cards · unmatched alerts list |
| 6 Reviewer-time test | Setup (pick 10–20 alerts, reviewer id, order A→B or B→A) · format A list · format B explained list · timer per decision · results (median per format, agreement %, unresolved) |
| 7 Monitoring | Alerts per period by method (stacked bars) · thresholds table · found/missed per run |
| 8 Governance | Active profile version · change request form · change log · non-regression status · control catalogue table |

Screens must be updated whenever a backend change affects what users see (new field, new status, new metric).
