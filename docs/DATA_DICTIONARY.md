# AEGIS – Data dictionary

Version 1.1 · 14 December 2026, updated 15 December 2026 (sections 10–12: alert fields incl. method M5, person fields filled from the sign-in, AI log fields; V2: sections 13–14, model opinion log and accounts) · owner: data engineer (sections 10–12: tech-writer) · requirement FR-DATA-07

This page explains, in plain words, every file, column, code and unit used by AEGIS for the BIS credit use case: the datasets (sections 1–9), the alerts AEGIS writes (section 10), the person fields (section 11), the AI suggestion log (section 12, v1 only), and in V2 the model opinion log (section 13) and the accounts (section 14). The evidence files around them are described in [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md).

---

## 1. Where the data comes from

All data is **public** and comes from the Bank for International Settlements (BIS), the "central bank of central banks" in Basel, which publishes statistics on credit across countries.

| Raw file (in `data/raw/`, never modified) | What it contains | Downloaded from |
|---|---|---|
| `WS_TC_csv_flat.zip` (contains `WS_TC_csv_flat.csv`) | "Total credit": credit to the non-financial sector, quarterly, 40+ economies | https://data.bis.org/static/bulk/WS_TC_csv_flat.zip |
| `WS_CREDIT_GAP_csv_flat.zip` (contains `WS_CREDIT_GAP_csv_flat.csv`) | Credit-to-GDP ratio, its long-term trend and the gap between the two, quarterly | https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip |

Both were downloaded on 14 December 2026. Their exact fingerprints (SHA-256 hashes) are written in `data/raw/SOURCE_RECORD.md` and in the profiles `config/profile_bis_credit_v1.0.yaml` and `v1.1.yaml` (same sources). A **SHA-256 hash** is a 64-character code computed from a file's bytes: if even one byte changes, the code changes, so it proves a file is unchanged.

The raw files are read directly inside the zip; they are never extracted or edited.

## 2. How the reference dataset is built

`scripts/build_reference.py` (run: `.venv\Scripts\python scripts\build_reference.py`) does the following, using only the settings of the profile:

1. Checks the hash of each raw zip against the profile and `SOURCE_RECORD.md`. If one differs, it stops.
2. Cleans the column names: the raw header `BORROWERS_CTY:Borrowers' country` becomes `BORROWERS_CTY` (text before `:`).
3. Cleans the codes: the raw value `FR: France` becomes `FR` (text before `: `).
4. Drops rows with an empty `TIME_PERIOD` (the TC file starts with some header-only rows).
5. Keeps only the 3 selected series (filters in section 5), the 6 countries and the quarters 2010-Q1 to 2026-Q2.
6. Writes the values **exactly as published** by the BIS (same text, no rounding, no correction).
7. Sorts the rows by `series_id`, then `period`, and writes a meta file with the hash of the result.

It refuses to overwrite an existing output (nothing is ever overwritten; a change makes a new version).

The BIS format rules of steps 2–5 live in one place, `aegis/data/bis_flat.py`, shared by this script and by the web import below (the script's output is byte-identical to before the move).

### 2.1 Importing a BIS download (V2, "Import new data")

You can import the files exactly as downloaded from the BIS data portal: `WS_TC_csv_flat.zip` (total credit: gives CREDIT and RATIO) and/or `WS_CREDIT_GAP_csv_flat.zip` (gives GAP), or the `.csv` inside each zip, one or several files in the same import (settings `config/import_settings_v1.1.yaml`, section `bis`). AEGIS recognises a BIS download from its header (`TIME_PERIOD` and `OBS_VALUE` columns) and which dataset it is from the `STRUCTURE_ID` column (`BIS:WS_TC(2.0)` → `WS_TC`). It then applies steps 2–5 with the **active** profile (series filters, countries, period window), reading the file row by row so the 75 MB WS_TC file needs only about 2 MB of memory (about 2 seconds). The result is the same 7-column table as `reference_v1.csv` (with profile v1.0 and the two zips of `data/raw/` it is byte-identical) and is saved in `data/imported/` with its `.meta.json` (`source: "BIS download"`, each original file name, size and SHA-256, rows read and kept, converter and profile version). The uploaded originals are not kept. If only WS_TC is given, the GAP rows are simply absent (nothing is invented) and the import says so; the load and quality checks then report the missing rows as for any file. A file in the AEGIS format (the template) is still saved unchanged. A semicolon-separated file (French Excel) is refused with an explanation rather than converted, because its decimals may also use a comma.

## 3. Dataset files

| File | Rows | Purpose |
|---|---|---|
| `data/reference/reference_v1.csv` | 1,188 | Untouched BIS values: 6 countries × 3 series × 66 quarters. Used for the "reference run". It is not "clean": it contains real unusual movements (COVID 2020, inflation 2021–2023). |
| `data/reference/reference_v1.meta.json` | – | Description and fingerprint of the reference file (section 7). |
| `data/test/test_v1.csv` | 1,188 | A copy of the reference with 11 deliberate data problems added at random places (section 8). Used to measure how many problems AEGIS finds. |
| `data/test/test_v1.meta.json` | – | Description and fingerprint of the test file. Contains no information about the deliberate problems. |
| `data/sealed/error_register_v1.json` | – | The sealed list of known issues (the answer key of the detection validation). Not described here on purpose (section 8). |
| `data/sealed/REGISTER_HASH.txt` | – | The SHA-256 of the sealed list of known issues, so anyone can later prove it was not changed. |

File format: UTF-8 text, comma separator, dot as decimal mark, one header line, Unix line endings. An empty cell in `value` means "missing value".

## 4. Columns (tidy format, SRS §7.1)

"Tidy" means one row per observation: one series, one country, one quarter, one value.

| Column | Type | Meaning | Example |
|---|---|---|---|
| `series_id` | text | Unique name of a series, built as `<country>.<series>` | `FR.CREDIT` |
| `country` | text (2 letters, ISO code) | Borrowers' country (where the borrowers live) | `FR` |
| `series` | text | Which of the 3 measures (section 5) | `CREDIT`, `RATIO`, `GAP` |
| `source_dataset` | text | BIS dataset the value comes from | `WS_TC`, `WS_CREDIT_GAP` |
| `unit` | text | Unit of the value (section 6) | `XDC_BN`, `PCT_GDP`, `PP_GDP` |
| `period` | text `YYYY-Qn` | Calendar quarter; the value is measured at the **end** of the quarter | `2024-Q2` (April–June 2024) |
| `value` | number, or empty | The published figure, as text exactly as in the BIS file | `6238.628` |

No other column is kept (FR-DATA-03).

## 5. The three series

| `series` | Plain meaning | Source and filter (raw codes) |
|---|---|---|
| `CREDIT` | Total amount of credit (loans and debt securities) owed by households and non-financial companies of the country, to all lenders, at market value, in the country's own currency, in **billions** | `WS_TC`: FREQ=Q, TC_BORROWERS=P, TC_LENDERS=A, VALUATION=M, UNIT_TYPE=XDC, TC_ADJUST=A |
| `RATIO` | The same credit expressed as a **percentage of the country's GDP** (yearly economic output). 150 means credit equals 1.5 years of GDP. | `WS_TC`: FREQ=Q, TC_BORROWERS=P, TC_LENDERS=A, VALUATION=M, UNIT_TYPE=770, TC_ADJUST=A |
| `GAP` | The **credit-to-GDP gap**: how far the ratio is above (positive) or below (negative) its long-term trend, in percentage points. The trend is computed by the BIS with a statistical smoothing filter (Hodrick-Prescott, "HP"). A large positive gap is a classic early-warning signal of a credit boom. | `WS_CREDIT_GAP`: FREQ=Q, TC_BORROWERS=P, TC_LENDERS=A, CG_DTYPE=C |

How the series relate: `CREDIT ÷ RATIO × 100` gives an **implied GDP** (in billions of local currency). Real GDP moves slowly (at most about 5% in a quarter over 2010–2026), so a large jump of implied GDP suggests that CREDIT and RATIO do not agree with each other.

### Raw code meanings (used in the filters)

| Raw column | Code | Meaning |
|---|---|---|
| `FREQ` | `Q` | Quarterly data |
| `BORROWERS_CTY` | `FR` `DE` `IT` `ES` `GB` `US` | France, Germany, Italy, Spain, United Kingdom, United States |
| `TC_BORROWERS` | `P` | Private non-financial sector (households + non-financial companies) |
| `TC_LENDERS` | `A` | All lending sectors (banks and all other lenders, domestic and foreign) |
| `VALUATION` | `M` | Market value |
| `UNIT_TYPE` | `XDC` | Domestic currency |
| `UNIT_TYPE` | `770` | Percentage of GDP |
| `TC_ADJUST` | `A` | Adjusted for breaks (the BIS has corrected jumps caused by changes in statistical methods) |
| `CG_DTYPE` | `C` | Credit-to-GDP gap (actual ratio minus HP trend). Other codes not used: `A` actual ratio, `B` trend |
| `OBS_STATUS` | `A` | Normal value (all selected observations have this status; not kept as a column) |
| `UNIT_MULT` | `9` / `0` | Values are in billions / in units (not kept as a column; reflected in `unit`) |

## 6. Units

| `unit` | Used by | Meaning | Decimals in the file |
|---|---|---|---|
| `XDC_BN` | `CREDIT` | Billions of domestic currency: euro (EUR) for FR, DE, IT, ES; pound sterling (GBP) for GB; US dollar (USD) for US. Amounts are **not comparable across countries** without conversion. | up to 3 |
| `PCT_GDP` | `RATIO` | Percent of GDP | up to 1 |
| `PP_GDP` | `GAP` | Percentage points of GDP (difference between two percentages); can be negative | up to 4 |

Values are written in the shortest form, as the BIS does: trailing zeros are dropped (`181` means 181.0, `7.272` means 7.2720).

How AEGIS measures a "quarterly change" (from the profile): for `CREDIT`, the percentage change `100 × ln(value ÷ previous value)`; for `RATIO` and `GAP`, the simple difference `value − previous value`.

## 7. Meta files (`*.meta.json`)

Each dataset file has a meta file next to it. The application checks it when loading (stage 1).

| Key | Meaning |
|---|---|
| `dataset_name` | `reference` or `test` |
| `version` | Dataset version (`v1`) |
| `schema_version` | Version of the column layout (`1.0`) |
| `file_name` | Name of the CSV file described |
| `sha256` | Fingerprint of the CSV file; the loader recomputes it and compares |
| `row_count` | Number of data rows (header not counted) |
| `columns` | The 7 column names, in order |
| `created_at` | When the file was made (Paris time, ISO format) |
| `download_date` | When the raw BIS data was downloaded; used to check the data is not too old |
| `sources` | For each raw zip: dataset, path, file inside the zip, URL, SHA-256, download date |
| `filters` | For each series: source dataset and the raw-code filters of section 5 |
| `countries` | Country codes and names |
| `periods` | First and last quarter kept |
| `units` | For each series: unit code, label, decimals, change type, and the raw BIS unit and multiplier per country |
| `generator` | Script and version that made the file (reference: also the profile file, version and hash used) |
| `derived_from` | `null` for the reference; for the test set, the reference file and its SHA-256 |

## 8. The test set and the sealed register

`scripts/make_test_set.py` (run: `.venv\Scripts\python scripts\make_test_set.py`, optional `--seed`, default 20261214) copies the reference and adds **11 deliberate problems** at **random** places. The random choice uses a fixed seed (a number that makes the random draw repeatable), stored only in the sealed register.

Types and counts (from `docs/01_ANALYSIS.md` §7.1). **Where they are is deliberately not written anywhere an analyst or the detection code can read.**

| Type | Count | What was done | Expected anomaly code |
|---|---|---|---|
| Single-value spike or drop | 3 | One value moved by 4 to 8 times the usual size of quarterly changes, up or down | AN03 |
| Sustained level shift | 2 | 4 consecutive quarters multiplied by 1 ± 15–30% (CREDIT or RATIO only) | AN04 |
| Repeated value (stale) | 2 | The previous quarter's value copied into the next 2–4 quarters | AN05 |
| Missing row | 1 | One quarter's row deleted | AN01 (missing period) |
| Missing value | 1 | Row kept, value emptied | AN01 (missing value) |
| Cross-series inconsistency | 1 | CREDIT changed by 8–12% while RATIO of the same country and quarter kept unchanged | AN07 |
| Duplicate row | 1 | One row copied exactly | AN02 |

Rules followed: only quarters 2015-Q1 to 2026-Q1 (so there are at least 20 quarters of history before and one quarter after); no two problems on the same series within 4 quarters of each other. Because of one deleted row and one duplicated row, the test file also has 1,188 rows.

Modified values follow the same number format as the reference (rounded to the decimals of the series, trailing zeros dropped), so the format does not give away which values were changed.

The sealed list of known issues (error register) `data/sealed/error_register_v1.json` lists, for each problem: its id, series, country, period(s), type, expected anomaly code, original and new values (for a deleted row: its identifying fields), and the parameters used. Its SHA-256 is in `data/sealed/REGISTER_HASH.txt`. **Sealing rule:** nothing in the pipeline or detection code reads this folder; it is opened only by the evaluation step after the test run's alerts are frozen.

### 8.1 Register format (keys and types only, no content)

This is for the evaluation code. It is taken from the generator source (`scripts/make_test_set.py`, generator version 1.0), not from the file. JSON, UTF-8, 2-space indent.

`REGISTER_HASH.txt`: one line, `<sha256 hex>  error_register_v1.json` (two spaces between hash and file name).

**Top level**

| Key | Type |
|---|---|
| `register_name` | str |
| `register_version` | str (e.g. `v1`) |
| `warning` | str |
| `created_at` | str (ISO 8601, Europe/Paris) |
| `generator` | object `{script: str, version: str}` |
| `seed` | int |
| `rng` | str |
| `profile` | object `{file: str, sha256: str}` |
| `reference` | object `{file: str, sha256: str, row_count: int}` |
| `test` | object `{file: str, sha256: str, row_count: int}` |
| `plan` | list[object]: `{error_type: str, label: str, count: int, expected_anomaly_code: str, series: list[str], how: str}` + optional `k_range: list[float]`, `length: int`, `length_range: list[int]`, `pct_range: list[float]`, `linked_series: str` |
| `constraints` | object `{first_period: str, last_period: str, min_quarters_between_errors_same_series: int, history_and_next_quarter_required: bool, spread_window_quarters: int, mad_scale: float, max_draw_attempts: int}` |
| `error_count` | int |
| `counts_by_type` | object `{<error_type>: int}` |
| `errors` | list[error entry] |

**Error entry** (keys always present)

| Key | Type |
|---|---|
| `error_id` | str, pattern `E` + 2 digits |
| `error_type` | str, one of the 7 values below |
| `error_type_label` | str |
| `expected_anomaly_code` | str (`AN01`…`AN07`) |
| `expected_reason_code` | str (see table below) |
| `series_id` | str (`<CTY>.<SERIES>`) |
| `country` | str |
| `series` | str (`CREDIT`/`RATIO`/`GAP`) |
| `unit` | str |
| `periods` | list[str] (`YYYY-Qn`, every modified quarter, in order) |
| `first_period` | str |
| `last_period` | str |
| `next_period` | str (quarter just after `last_period`) |
| `match_window` | object `{first: str, last: str, rule: str}`; `last` = `next_period`, except `missing_row` where `first` = `last` = the deleted period |
| `action` | str, one of the 7 values below |
| `original_values` | list[object `{period: str, value: float}`] |
| `new_values` | list[object `{period: str, value: float or null}`]; empty list for `missing_row`; `value` null for `missing_value` |
| `parameters` | object, keys depend on the type (below) |

Keys present only for one type: `deleted_row` (object, the 7 dataset columns, all str) for `missing_row`; `duplicated_row` (same shape) for `duplicate_row`; `other_series_id` (str, the RATIO series of the same country) for `cross_series_inconsistency`.

| `error_type` | `action` | `expected_anomaly_code` | `expected_reason_code` | `parameters` keys (types) |
|---|---|---|---|---|
| `single_value_spike_or_drop` | `shift_value` | AN03 | `POINT_SPIKE` or `POINT_DROP` | `sign` int (+1/−1), `k_multiplier` float, `robust_spread` float, `spread_window_used` int, `change_kind` str, `shift_in_change_units` float, `mad_scale` float, `spread_based_on` str |
| `sustained_level_shift` | `multiply` | AN04 | `PERSISTENT_SHIFT` | `direction` int, `pct` float, `multiplier` float, `quarters` int |
| `repeated_value` | `copy_previous` | AN05 | `STALE_SERIES` | `quarters_overwritten` int, `copied_from_period` str, `copied_value` float, `identical_run_length` int |
| `missing_row` | `delete_row` | AN01 | `MISSING_PERIOD` | `rows_deleted` int |
| `missing_value` | `empty_value` | AN01 | `MISSING_VALUE` | `value_emptied` bool |
| `cross_series_inconsistency` | `change_credit_only` | AN07 | `CROSS_SERIES_INCONSISTENCY` | `direction` int, `pct` float, `multiplier` float, `other_series_value_unchanged` float |
| `duplicate_row` | `duplicate_row` | AN02 | `DUPLICATE` | `copies_added` int |

## 9. How to check the files yourself

- Windows PowerShell: `Get-FileHash data\reference\reference_v1.csv -Algorithm SHA256` and compare with `sha256` in `reference_v1.meta.json` (same for the test file).
- Rebuilding the reference from the raw zips gives the same hash (the build is repeatable). The script refuses to overwrite: point it to another folder with `--app-settings` (a copy of `config/app_settings_v1.0.yaml` with other paths) to compare.

## 10. Alert fields (`stage4_alerts.json`, `stage4_alerts.csv`)

An **alert** is a possible issue for a person to review, never a confirmed error. Every alert has the fields below (SRS FR-EXP-01). Example values are from the official reference run `RUN-20261215-145947-reference-0bb2`, alert `AN03-DE-CREDIT-2014Q4-M5`.

| Field | Type | Meaning | Example |
|---|---|---|---|
| `alert_id` | text | Fixed name: anomaly code, country, series, quarter (`YYYYQn`), method. Does not depend on the run, so a replay can compare by ID | `AN03-DE-CREDIT-2014Q4-M5` |
| `run_id` | text | The check that raised it | `RUN-20261215-145947-reference-0bb2` |
| `group_id` | text | All alerts on the same series and quarter share one group and one rank | `G-DE-CREDIT-2014Q4` |
| `rank` | integer | Position of the group in the review list (1 = review first), by severity, then normalised score, then number of methods | `21` |
| `series_id`, `country`, `series`, `period` | text | Where the alert sits (section 4) | `DE.CREDIT`, `DE`, `CREDIT`, `2014-Q4` |
| `observed_value` | number or empty | The value in the data for that quarter | `3956.632` |
| `expected_range` | [low, high] or empty | The band the method considered normal for this value (for M5: previous value moved by the series' usual change ± 2 spreads) | `[4027.74, 4117.03]` |
| `method`, `method_version` | text | Which method raised it (M0 … M5, EV) and its version | `M5`, `M5_IFOREST v1.0` |
| `control_id` | text | Control of the catalogue (`config/control_catalogue_v1.1.yaml`) | `DT-01` |
| `anomaly_code` | text | AN01 … AN08 (brief Appendix A) | `AN03` |
| `reason_code` | text | Type of possible issue (table below) | `UNUSUAL_COMBINATION` |
| `severity` | text | `High` / `Medium` / `Low`; on screen "Check first" / "Check soon" / "For info" | `Low` |
| `score`, `threshold` | number | The method's score and its alert limit (not a probability) | `0.7496`, `0.7` |
| `comparison_group` | list of text | Peer series used (M4, M5) | `["ES.CREDIT", "FR.CREDIT", …]` |
| `supporting_observations` | list of `{series_id, period, value}` | Values shown with the alert so the reviewer can check it | 20 values (see below) |
| `triggering_factors` | list of text | Short sentences saying what made the alert fire | "Unusual combination score 0.75 is above the alert limit of 0.7 (200 random trees)" |
| `reference_values` | object | Every number the method used; keys depend on the method (M5: below) | – |
| `summary` | text | Plain-English explanation, at most 80 words, quoting the score and the limit; it ends by saying the alert needs review | – |
| `explanation_status` | text | `COMPLETE`, or `INCOMPLETE` when a field is missing or the quoted numbers differ (control EX-01) | `COMPLETE` |
| `review_status` | text | Status when the alert was written: always `New`. The current status comes from `reviews.jsonl` (section 11) | `New` |

**Reason codes and methods**

| `reason_code` | Simple words on screen | `anomaly_code` | Method | `control_id` |
|---|---|---|---|---|
| `MISSING_PERIOD`, `MISSING_VALUE` | A quarter is missing · A value is empty | AN01 | M0 | DQ-01 |
| `DUPLICATE` | Same row twice | AN02 | M0 | DQ-02 |
| `OUT_OF_LIMITS` | Impossible value | AN03 | M0 | DQ-03 |
| `POINT_SPIKE`, `POINT_DROP` | Sudden jump · Sudden drop | AN03 | M2 robust z-score | DT-01 |
| `PERSISTENT_SHIFT` | Jumped and stayed | AN04 | M3 change-point | DT-01 |
| `STALE_SERIES` | Same value repeated | AN05 | M1 | DT-02 |
| `PEER_DIVERGENCE` | Unlike other countries | AN06 | M4 peers | DT-04 |
| `CROSS_SERIES_INCONSISTENCY` | Credit and ratio don't match | AN07 | M1 | DT-03 |
| **`UNUSUAL_COMBINATION`** | **Unusual mix of movements** | **AN03** | **M5 isolation forest** ("Machine learning: unusual mix") | **DT-01** |
| `EVIDENCE_GAP` | Something missing in the proof | AN08 | EV | EV-01 / EV-02 |

Checked against the alerts of the official v1.1 runs (reference and validation data). Severity: M0 and M1 follow the catalogue (e.g. DUPLICATE and CROSS_SERIES_INCONSISTENCY High); M2 is High or Medium depending on the score; M3 is High and M4 Medium in these runs; M5 is always Low.

### 10.1 Method M5 – isolation forest (profile v1.1)

M5 looks at four movements of a country in one quarter **together** and flags the quarter when that combination is rare for the country (decision D-067, [METHODS.md](METHODS.md) §5b). It is switched on in profile v1.1 (`detection.iforest.enabled: true`) and off in v1.0.

- **Always** `reason_code` = `UNUSUAL_COMBINATION`, `anomaly_code` = `AN03`, `control_id` = `DT-01`, `severity` = `Low` (on screen "For info": extra evidence, never the main reason to act).
- `score` is between 0 and 1 (about 0.5 = an ordinary quarter); `threshold` = 0.70 (`detection.iforest.score_threshold`).
- The alert sits on the series whose movement stands out most, so it joins the M2/M4 group of that series and quarter when there is one.
- `supporting_observations`: the usual quarters of that series, the other two series of the country, and the peers' credit in the quarter and the quarter before.
- The screen shows `reference_values.features` as the table **What moved this quarter**.

**`reference_values` of an M5 alert**

| Key | Type | Meaning |
|---|---|---|
| `features` | object of 4 entries | The four movements, keyed `change_credit`, `change_ratio`, `change_gap`, `peer_dev` (each described below) |
| `standout_feature`, `standout_series_id`, `standout_z` | text, text, number | The movement furthest from its usual value, its series, and its distance in robust spreads (negative = below usual) |
| `n_outside_usual_range` | integer | How many of the 4 movements are outside their usual range |
| `usual_range_spreads` | number | Width of the usual range: median ± this many robust spreads (2.0, about 95% of ordinary quarters) |
| `change`, `change_kind`, `unit_label` | number, text, text | The quarterly change of the alert's series: `log_pct` (log change × 100, CREDIT) or `diff` (difference, RATIO and GAP); unit `%` or `pp` |
| `previous_period`, `previous_value` | text, number | The quarter before and its value |
| `peer_values`, `peer_median` | object `{country: change}`, number | Credit change of each peer in the quarter, and their median |
| `n_estimators`, `subsample_used`, `max_depth` | integers | Trees (200), points drawn per tree (256), depth limit (8) |
| `n_points` | integer | Country-quarters scored by the forest (390 on the reference data) |
| `mean_path_length`, `c_subsample` | numbers | Average number of cuts needed to isolate this quarter, and the average for an ordinary point (≈ 10.24); score = 2^(−mean_path_length ÷ c_subsample) |
| `random_seed` | integer | Seed of the random draws (42), so a replay gives the same score |
| `threshold_rule` | text | `score_threshold` (fixed limit) or the top-share rule if the limit is left empty |

**Each entry of `features`**

| Key | Type | Meaning |
|---|---|---|
| `kind` | text | `change` (the series' quarterly change) or `peer_deviation` (credit change minus the peers' median) |
| `label`, `series`, `series_id`, `unit_label` | text | Which series and unit |
| `value` | number | The movement this quarter |
| `median`, `spread`, `spread_method` | number, number, text | The country's usual value over its whole history and its robust spread (`1.4826 x MAD`) |
| `z` | number | Distance from usual, in spreads: (value − median) ÷ spread |
| `usual_low`, `usual_high` | numbers | The usual range: median ± `usual_range_spreads` × spread |
| `outside_usual_range` | true / false | Whether the value is outside that range |

**`model_evidence.json` for M5:** `method` M5, `version` `M5_IFOREST v1.0`, `seed` 42 and every setting in `parameters` (trees, sample size, limit, severity, features, standardisation). Quarters that cannot be scored (a missing movement, e.g. 2010-Q1) are listed in `stage3_detect.json` with the reason.

**Alert groups** (`groups[]` in `stage4_alerts.json`): `group_id`, `rank`, `series_id`, `country`, `series`, `period`, `severity` (highest of its alerts), `methods` (e.g. `["M2", "M5"]`), `alert_ids`, `max_norm_score` (largest score ÷ threshold).

## 11. Person fields – who did what (email sign-in)

Since the email sign-in (decisions D-065, D-069), the new app fills every "who" field with the **email the person signed in with**: lower case, plain ASCII, at most 254 characters (`config/identity_settings_v1.0.yaml`). Anything typed by the client for these fields is ignored. This is **identification, not proof of identity**: no password, no email sent ([LIMITATIONS.md](LIMITATIONS.md) §7.3).

| File | Field | Filled with |
|---|---|---|
| `runs/<id>/run.json` | `run_by` | the signed-in email (start a check, run it again) |
| `runs/<id>/reviews.jsonl` | `reviewer_id` | the email of the person who saved the decision |
| `runs/<id>/frozen.json` | `frozen_by` | the email of the person who locked the answers |
| `runs/<id>/ai_suggestions.jsonl` (v1 only) | `by` | the email of the person who asked for, or acted on, the suggestion (section 12) |
| `runs/<id>/model_opinions.jsonl` (V2) | `by` | the email of the person who clicked "Ask the models" (section 13) |
| `data/imported/<file>.meta.json` | `uploaded_by` (also in `sources[0]`) | the email of the person who uploaded the file |
| `reviewer_time/sessions/<id>.json` | `reviewer_id` | the participant = the signed-in person; only they can record that session's decisions |
| `governance/change_log.jsonl` | `requested_by`, `approved_by` | v1: both the signed-in Control owner (not a four-eyes approval). V2: `requested_by` = the signed-in analyst; `approved_by` stays empty, the approval is in `change_approvals.jsonl` |
| `governance/change_approvals.jsonl` (V2) | `by`, `requested_by` | the approver (always a different person from the requester, four-eyes) and the requester |
| `users/users.json`, `users/users_log.jsonl` (V2) | `created_by`, `updated_by`, `by` | the admin who added or changed the account; `system (first start)` for the superadmin; `command line` for `python -m aegis users add` (section 14) |
| `governance/active_profile.jsonl` | `set_by` | the email of the person who made a version active |

- "Who will follow up?" (`follow_up_owner`, required for Deferred / "Decide later") stays free text: it names another person (D-068).
- Who closed a review or asked for a comparison is written to the server log only, not to a run file.
- The command line and the classic Streamlit app still take a typed name or ID (`--run-by`, `--requested-by`, the Review page field). Records made before 15 December keep their typed names (e.g. `lead-official`); the official v1.1 runs were made from the command line (`run_by` = `aegis-lead`, `replay`; `frozen_by` = `cli`).
- **Online demo:** other people's emails are masked in every answer and download, e.g. `a***@interexco.fr` (first character + `***` + domain); you see your own in full. The stored files are not changed.

## 12. AI suggestion log (`runs/<id>/ai_suggestions.jsonl`) – v1 only

> **V2:** the AI assistant is removed (D-075); V2 writes no new `ai_suggestions.jsonl`. Files written by v1 stay valid and verify. RV-03 is "Not active" in V2.

Written only when someone clicks **Ask AI for a suggestion** on You decide (decision D-070); absent otherwise (absent in the official runs). JSON Lines: one record per line, UTF-8. **Append-only** (D-071): lines are only added; a changed or cut earlier line is an integrity problem. It joins the proof folder at the next "Close review" (component Review, with its SHA-256). Full API description: [API.md](API.md) §13. **The API key is never written in this file**, nor in any other run file, log or answer.

**Suggestion record** (`"type": "suggestion"`, one per AI call, failed calls included)

| Field | Type | Meaning |
|---|---|---|
| `type` | text | `suggestion` |
| `suggestion_id` | text | `AI-YYYYMMDD-HHMMSS-<8 hex>` |
| `alert_id`, `run_id` | text | The alert and check |
| `at` | text (ISO 8601, profile time zone) | Server time of the call |
| `by` | text | Signed-in email of the person who asked (section 11) |
| `provider`, `model`, `effort` | text | `anthropic`, `claude-opus-5-5`, `low` (from `config/ai_assist_settings_v1.0.yaml`) |
| `prompt_version`, `settings_version` | text | `ai-assist-prompt v1.0`, settings version `1.0` |
| `request` | object | Exactly what was sent: `system` text, `messages`, `output_schema`, `betas`, `fallbacks`. Contains the public BIS data of that one alert and its earlier decisions **without names or emails** |
| `ok` | true / false | Whether a usable suggestion came back |
| `stop_reason` | text or null | Why the model stopped (e.g. `end_turn`, `refusal`, `max_tokens`) |
| `raw_answer` | object or null | The full answer of the API |
| `suggestion` | object or null | The checked suggestion: `suggested_status` (Confirmed anomaly / Expected movement / False positive / Deferred), `reason_draft` (≤ 60 words), `feedback_label` (only for False positive, else null), `confidence` (`low` / `medium` / `high`), `what_to_check` (≤ 3 short texts) |
| `problems` | list of text | Why an answer was refused (e.g. not in the expected form) |
| `usage` | object | Tokens used (input, output) |
| `request_id`, `model_served` | text | Identifier of the API request and the model that actually answered |
| `error` | text or null | Plain message when the call failed |

**Outcome record** (`"type": "outcome"`, at most one per suggestion – only the first counts)

| Field | Type | Meaning |
|---|---|---|
| `type` | text | `outcome` |
| `suggestion_id`, `alert_id` | text | Which suggestion |
| `outcome` | text | `accepted_unchanged` (same status, reason and feedback label as suggested), `edited` (same status, other reason or label), `rejected` (other status, or "Ignore") |
| `source` | text | `derived from the saved decision` (the server compared the saved decision with the suggestion) or `set by the reviewer` (e.g. "Ignore") |
| `decision_version`, `decision_status` | integer, text | The saved decision it was compared with (empty for "Ignore") |
| `at`, `by` | text | When and who (signed-in email) |

**RV-03** (accepted-proposal check) is computed from these lines: share of suggestions with an outcome that were `accepted_unchanged`; ALERT when it is 80% or more (`rv03_accept_unchanged_threshold_pct`). Shown on the Proof folder page ("AI suggestions in this check") and in `GET /api/runs/{id}/assist/summary`. The AI output is **not** part of the alert record: alerts, scores, IDs and replay never use it.

## 13. Model opinion log (`runs/<id>/model_opinions.jsonl`) – V2

Written only when a signed-in person with the permission `model_opinion.ask` (reviewer, analyst, admin) clicks **Ask the models** (decisions D-074, D-079). It is absent otherwise, including in the official runs as committed. JSON Lines: one record per line, UTF-8. **Append-only:** lines are only added. It is listed in `append_only_files` of checklist v1.2 ([config/evidence_checklist_v1.2.yaml](../config/evidence_checklist_v1.2.yaml)). The result is an **experimental model opinion – for information only**. It changes no alert field, score, importance or evaluation. Full description: [API.md](API.md) §14, [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) §2.

| Field | Type | Meaning |
|---|---|---|
| `type` | text | always `model_opinion` |
| `opinion_id` | text | `MO-<date>-<time>-<8 hex>`, e.g. `MO-20261215-101500-1a2b3c4d` |
| `run_id` | text | the check the opinion is about |
| `target` | object | `{"kind": "alert", "alert_id", "country", "period", "series_id", "method"}` for an alert, `{"kind": "quality"}` for the amount of data |
| `at` | date-time | server time with offset |
| `by` | text | signed-in email |
| `service` | object | `url` actually called (base + prefix), `settings_version` of `config/model_service_settings_v1.x.yaml` |
| `model_versions` | object or null | versions reported by the service's `/models` (service, registry date, per model: algorithm, validation scores, file) |
| `models_answer_sha256` | text or null | SHA-256 of the `/models` answer used |
| `feature_check` | object | only when the service lists other input names than AEGIS sends |
| `calls[]` | list | one per part asked: `part` (`plausibility`, `controls`, `volume_stability`), `endpoint`, `request` (exact values sent), `status_code`, `latency_ms`, `ok`, `answer` (raw answer), `parsed`, `error` |
| `plausibility_inputs`, `volume_inputs` | object | the values computed by AEGIS, how each was computed (`sources`), and `not_computed` (feature + why). A value that cannot be computed is sent as empty (null), never guessed |
| `plausibility` | object | `label` (Plausible / Doubtful / Implausible), `probabilities`, `confidence_pct`, … |
| `controls` | object | per engine: `top_control`, `top_confidence_pct`, `unsure` (true below 50 %), `top[]` (control ID, name, score, `in_aegis_catalogue`) |
| `volume_stability` | object | `label` (Stable / Drifting / Broken), `probabilities`, `confidence_pct`, … |
| `ok`, `error` | true/false, text | whether the request succeeded; plain message if not |
| `experimental` | true | always true |

**Inputs sent** (all derived from the public BIS data of the run, computed by AEGIS's own detection code; mapping in [API.md](API.md) §14):
- **Plausibility** (for the alert's country and quarter): `credit_chg_pct`, `ratio_chg_pct`, `implied_gdp_chg_pct` (%), `credit_z`, `ratio_z` (robust z-scores), `peer_dev_credit`, `peer_dev_ratio` (gap to the median of the other countries).
- **Controls sorter:** the alert's plain-English summary (stage 4).
- **Volume stability** (for the whole check): `row_ratio_vs_baseline` (rows received ÷ expected), `missing_rate_pct`, `duplicate_rate_pct`, `drift_4q_pct` (%).

The key is never in the file. The log joins the proof folder, with its fingerprint, at the next **Close review**.

## 14. Accounts (`users/`) – V2

A git-ignored folder on the server (path from `users_dir` in [config/accounts_settings_v1.1.yaml](../config/accounts_settings_v1.1.yaml) (the default; v1.0 kept), or the environment variable `AEGIS_USERS_DIR`; on the team's server a Docker volume). It is not part of any run's evidence pack and never goes into git or the Docker image. Decisions D-076, D-078; [API.md](API.md) §15.

**`users.json`** – current state (format `aegis-users-1`, written atomically), with one entry per email under `users`:

| Field | Type | Meaning |
|---|---|---|
| `email` | text | lower case; only `@societe-generale.fr` (setting `allowed_domains`) |
| `roles` | list | any of `viewer`, `reviewer`, `analyst`, `approver`, `admin` ([config/roles_v1.0.yaml](../config/roles_v1.0.yaml)) |
| `active` | true/false | only active accounts can sign in. Deactivated accounts stay in the file. A **deleted** account (D-081) leaves this file; its history stays in `users_log.jsonl` |
| `session_version` | number | raised on sign-out and deactivation, which ends every open session of the person |
| `created_at`, `created_by` | date-time, text | when and by whom the account was added (`system (first start)` for the superadmin) |
| `updated_at`, `updated_by` | date-time, text | last change |
| `last_sign_in_at` | date-time or null | last successful sign-in |

**`users_log.jsonl`** – every change, append-only: `at`, `action` (`user_added`, `roles_changed`, `deactivated`, `reactivated`, `deleted`, `signed_in`, `signed_out`), `email` (the account concerned), `by` (who did it; the person themselves for sign-in and sign-out; `command line` for the CLI), `details` (e.g. `roles`, or `old` / `new` for a role change).

**Deletion (D-081).** An admin can delete an account (not the superadmin, not their own, and only the superadmin deletes an admin). The entry leaves `users.json` and the person's sessions end at once. The `deleted` line in `users_log.jsonl` keeps who, when and by whom. Past decisions (`reviews.jsonl` `reviewer_id`), runs (`run_by`) and the other records keep the email they recorded, so the audit trail is complete. The email can be added again later as a new account.

**`session.key`** – random key that signs the sign-in cookie, used only when `AEGIS_SESSION_SECRET` is not set. Never shown or copied.

The superadmin `admin@societe-generale.fr` (setting `superadmin_email`) is created automatically the first time the accounts are read. **Known risk:** signing in is identification, not proof of identity ([LIMITATIONS.md](LIMITATIONS.md) §0).

