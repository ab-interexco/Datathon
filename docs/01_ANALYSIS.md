# AEGIS MVP – Analysis phase

Version 1.0 · 14 December 2026 · MBA Big Data & AI datathon (SG GSC × MBA ESG)
Sources read: SG GSC brief "AEGIS Business Case Brief" (Dec 2026), kickoff deck v1.2, Executive MBA governance framework v17, Executive MBA RNCP report v1.0, Executive MBA prototype v1.8, and the BIS files downloaded on 14 Dec 2026.

---

## 1. Context in plain words

Societe Generale's End-User Factory builds quick "production lines" with spreadsheets, low-code tools and scripts. They are fast, but nobody can easily prove afterwards what was checked, on which data, with which settings, and who decided what. Evidence is put together by hand, after the fact.

AEGIS (Anomaly Explanation, Governance, Integrity & Surveillance) is an application that:
1. loads a saved dataset and checks it,
2. finds unusual values,
3. explains each alert in plain words,
4. lets a person decide what each alert means,
5. saves a complete, verifiable evidence pack for every run, so the run can be repeated.

Three datathons share the AEGIS case:
- Executive MBA (9–11 Dec, done): governance framework, control catalogue, prototype. **This is our input.**
- MBA Big Data & AI (14–16 Dec, us): **build the working MVP.**
- MPIT (17–19 Dec): roll out our MVP. **Our output is their input**, so it must be easy to install and reuse.

## 2. The business problem → required capability

| Today | AEGIS must provide |
|---|---|
| A fixed threshold misses unusual values (ignores history, seasonality, country differences) | Configurable methods: rules + history-based statistics + comparison with peer countries/series |
| A score alone does not say why something needs review | Reason code, triggering factors, supporting observations, ≤ 80-word plain summary |
| Screenshots and documents collected by hand | Automatic evidence pack with a file index (manifest) and everything needed to replay the run |
| Reviewer decisions are lost | Decisions recorded in a fixed format, reusable to tune thresholds later |

Two rules that apply everywhere: **an alert is a possible issue, never a proven error**, and **the application flags and records, a person decides.**

## 3. Stakeholders and users

| Role | What they do in AEGIS | Screens they use |
|---|---|---|
| Production analyst | Starts a run (or schedules it), looks at alerts, reruns after fixing data | Run, Alerts, Runs |
| Business reviewer | Decides each alert with one of 5 statuses and gives the reason | Alerts, Review |
| Control owner | Owns thresholds, severities, frequencies, escalation rules; approves changes | Governance, Evidence |
| Internal reviewer / auditor | Opens evidence, checks hashes, replays a run | Evidence, Runs |
| Model / data specialist | Checks detection quality, drift over time, errors found or missed | Evaluation, Monitoring |
| Jury (SG GSC + ESG) | Judges the live demo and the deliverables | all |
| MPIT cohort | Reuses the MVP on 17–19 Dec | README, docs |

## 4. Constraints

- **Public BIS data only.** No SG data, logs, credentials or system access.
- **Deadline:** all deliverables submitted before **Wed 16 Dec 2026, 12:00 (Paris)**. Nothing is accepted late.
- **Demo:** Wed afternoon, 30 min slot: 15–20 min live demo + 5–10 min questions. It must show both datasets, a reviewer decision recorded live, the evidence generated, and a saved run replayed. Slides alone are insufficient.
- **Minimum acceptance (brief §7.2):** ≥ 95% evidence checklist completion; 100% of alerts with reason code and supporting observations; missing saved input, settings, software versions or file index = rejected whatever the %; one run replayed with the same alert IDs and score differences within a documented tolerance.
- **Test fairness:** detection must never see the error register, error labels or original values.
- **Frugal by design:** AI/ML is optional. Simple, explainable methods are fine.

## 5. Grading (MBA Big Data & AI, brief Table 10)

| Criterion | Weight | What wins points |
|---|---|---|
| Detection performance | 25% | Errors found and missed, % alerts matching an error (precision), % errors detected (recall), honest discussion of other alerts |
| Explanation quality | 20% | Explanation matches the method result, shows supporting data, helps the reviewer |
| Auditability & reproducibility | 20% | Evidence completion %, hash verification, 1 run replayed and compared |
| Control & governance design | 15% | Clear control catalogue, recorded versions, owners, severity levels, checks that detect missing evidence |
| Engineering quality | 10% | Separated components, automated tests, reliable execution, setup instructions |
| User workflow & value | 10% | Prioritising and reviewing alerts, recording feedback, measured reviewer time |

## 6. Data analysis (BIS files downloaded 14 Dec 2026)

Raw files (never modified) are in `data/raw/`, with URL, date and SHA-256 in `data/raw/SOURCE_RECORD.md`.

| File | Rows | Content |
|---|---|---|
| `WS_TC_csv_flat.zip` → `WS_TC_csv_flat.csv` (75 MB) | 189,532 | Credit to the non-financial sector, quarterly, 40+ economies |
| `WS_CREDIT_GAP_csv_flat.zip` → `WS_CREDIT_GAP_csv_flat.csv` (6.6 MB) | 24,752 | Credit-to-GDP ratio, trend and gap, quarterly |

**Column format.** Headers look like `BORROWERS_CTY:Borrowers' country`; values look like `FR: France`. Keep the part before `:` for headers and before `: ` for values.

Useful columns:
- TC file: `FREQ, BORROWERS_CTY, TC_BORROWERS, TC_LENDERS, VALUATION, UNIT_TYPE, TC_ADJUST, TIME_PERIOD, OBS_VALUE, UNIT_MULT, OBS_STATUS`
- Gap file: `FREQ, BORROWERS_CTY, TC_BORROWERS, TC_LENDERS, CG_DTYPE, TIME_PERIOD, OBS_VALUE, UNIT_MEASURE, OBS_STATUS`

Note: the TC file starts with some header-only rows with an empty `TIME_PERIOD`. Drop rows where `TIME_PERIOD` is empty.

### 6.1 Selected series (decision)

| Series code | Source file | Filter | Unit |
|---|---|---|---|
| `CREDIT` | TC | TC_BORROWERS=P, TC_LENDERS=A, VALUATION=M, UNIT_TYPE=XDC, TC_ADJUST=A | Domestic currency, billions (UNIT_MULT=9) |
| `RATIO` | TC | TC_BORROWERS=P, TC_LENDERS=A, VALUATION=M, UNIT_TYPE=770, TC_ADJUST=A | % of GDP (1 decimal) |
| `GAP` | CREDIT_GAP | TC_BORROWERS=P, TC_LENDERS=A, CG_DTYPE=C | Percentage points of GDP (actual – HP trend) |

- **Countries (6):** FR France, DE Germany, IT Italy, ES Spain, GB United Kingdom, US United States. All have complete data to 2026-Q2 and decades of history.
- **Window:** 2010-Q1 to 2026-Q2 = **66 quarters per series**. This is above the 40-quarter minimum and leaves 20 quarters of history before any error is injected.
- **Size:** 6 countries × 3 series × 66 quarters = **1,188 observations**.
- `series_id` = `<COUNTRY>.<SERIES>`, e.g. `FR.CREDIT`.

### 6.2 What the real data looks like (measured, 2010-Q1 → 2026-Q2, no injected errors)

| Check | Result | Consequence for the design |
|---|---|---|
| Missing periods / values | None for the 6 countries | Any gap in the test set is a strong signal |
| Implied GDP = CREDIT ÷ RATIO × 100, quarterly change | Largest absolute change 5.2% (ES); 99th percentile 4.1% | Cross-series rule: flag when implied GDP moves more than **6%** in a quarter |
| Robust z-score (MAD, 20-quarter window) on quarterly changes, threshold 3.5 | CREDIT 7 alerts, RATIO 15, GAP 13 over the whole window (mostly 2020 COVID and the 2022 inflation period) | Threshold 3.5 is usable; real alerts exist and must be explained as possible genuine movements |
| Identical consecutive values | CREDIT 0, GAP 0, **RATIO 11** (ratio is rounded to 1 decimal) | Stale-series rule needs **3 identical values in a row** (2 repeats), not 2, or RATIO will raise false alerts |

**Reference ≠ clean.** The untouched reference set contains genuine unusual movements: the 2020 COVID shock (GDP collapse pushes ratios up), and the 2021–2023 inflation period (nominal GDP growth pushes ratios down). The reference run must explain them, not hide them.

## 7. Test design (brief §3.2)

1. **Save the source.** Done (raw zips + SOURCE_RECORD.md).
2. **Reference dataset.** Script extracts the 18 series above into `data/reference/reference_v1.csv` (tidy format, original values), and records its hash and selection in `data/reference/reference_v1.meta.json`.
3. **Test dataset + error register.** Script copies the reference, injects deliberate errors **at random positions chosen with a fixed seed**, saves `data/test/test_v1.csv`, and writes the answer key to `data/sealed/error_register_v1.json` with its hash. The positions are NOT written in any document an agent can read before detection.
4. **Detect without answers.** Detection code never imports or opens `data/sealed/`. Alerts are frozen (saved and hashed) before comparison.
5. **Compare.** Matching rule fixed in advance (SRS FR-EVAL-02). Report found, missed, precision, recall; discuss other alerts separately.
6. **Reference run.** Run on the untouched reference and explain its alerts.

### 7.1 Error plan (types and ranges only, positions random)

| # | Error type (brief Table 4) | Count | How it is made | Expected anomaly code |
|---|---|---|---|---|
| 1 | Single-value spike or drop | 3 | Shift 1 value by 4–8 × robust spread of quarterly changes (MAD × 1.4826, 20-quarter window); random sign | AN03 |
| 2 | Sustained level shift | 2 | Multiply 4 consecutive quarters by 1 ± (15–30%) | AN04 |
| 3 | Repeated value (stale) | 2 | Copy the previous quarter's value into 2–4 consecutive quarters | AN05 |
| 4 | Missing row | 1 | Delete one quarterly row (record its identifying fields) | AN01 (MISSING_PERIOD) |
| 5 | Missing value | 1 | Keep the row, empty the value | AN01 (MISSING_VALUE) |
| 6 | Cross-series inconsistency | 1 | Change CREDIT by 8–12% without changing RATIO for the same country and quarter | AN07 |
| 7 | Duplicate row | 1 | Duplicate one row exactly | AN02 |

Total: **11 deliberate errors**. Constraints: only periods from 2015-Q1 to 2026-Q1 (history before, at least one quarter after); no two errors on the same series within 4 quarters of each other; seed stored in the register.

## 8. Choice of detection methods

The brief requires ≥ 3 methods, including ≥ 1 predefined rule, together covering single outliers, context-dependent issues and changes over time.

| Method | Family | Catches | Why we chose it |
|---|---|---|---|
| M0 Data-quality rules (DQ-01…DQ-05) | Predefined rules | Missing period/value (AN01), duplicate (AN02), invalid value | Deterministic, explainable by construction |
| M1 Rule checks (DT-02, DT-03) | Predefined rules | Stale series (AN05), credit vs ratio inconsistency (AN07) | Deterministic; uses the relation implied GDP = credit ÷ ratio × 100 |
| M2 Robust z-score, MAD (DT-01) | Univariate statistics | Spikes and drops (AN03) | Resistant to extreme values; explainable ("5.8 times the usual spread") |
| M3 Change-point, PELT or CUSUM (DT-01b) | Change over time | Sustained level shifts (AN04) | Separates a lasting jump from a one-off spike |
| M4 Peer divergence (DT-04) | Context / comparison group | A country moving unlike the 5 others in the same quarter (AN06) | Covers "context-dependent issues"; explainable with peer median |
| (Optional) Isolation Forest | Multivariate ML | Unusual combination of changes | Only if time allows; seed saved |

## 9. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Not enough time (3 days) | Missing Must items | Agent team with parallel work packages; Must items first; QA gate at each batch |
| Detection overfits to known error positions | Unfair results | Random positions, sealed register, detection agents forbidden to read `data/sealed/` |
| Too many alerts on real data | Reviewer overload, low precision | Calibrated thresholds (section 6.2), grouping of alerts on the same observation |
| Replay gives different results | Fails acceptance | Deterministic code, pinned versions, saved seed, documented tolerance (1e-9) |
| Evidence pack incomplete | Fails acceptance | Checklist computed automatically, blockers shown in red, QA tests for missing evidence |
| Demo breaks live | Bad grade | Pre-generated runs as fallback, rehearsal, one-command start |

## 10. Assumptions (to confirm at SG Q&A: Mon 16:00, Tue 11:00 and 16:00)

- A1. Evidence retention period: **5 years**, set in config (to be confirmed with SG).
- A2. Reviewer identity is a typed ID (no real authentication in the MVP); roles are chosen in the interface.
- A3. Local file storage is acceptable for the MVP (no database server).
- A4. "Scheduling a run" can be shown as a scheduled CLI command (Windows Task Scheduler / cron line), not a server.
- A5. The control IDs (LD, DQ, DT, EX, RV, EV) follow the Executive MBA catalogue; they are a team design, not an SG standard.

## 11. Open questions for SG GSC

1. Is 5 years a reasonable assumed retention period for run evidence?
2. Do they prefer an HTML or a PDF readable report?
3. For the reviewer-time test, may jury members or classmates act as reviewers?
4. Is a local Streamlit app acceptable for the MPIT rollout, or do they expect an API?
