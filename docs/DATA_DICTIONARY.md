# AEGIS – Data dictionary

Version 1.0 · 14 December 2026 · owner: data engineer · requirement FR-DATA-07

This page explains, in plain words, every file, column, code and unit used by AEGIS for the BIS credit use case.

---

## 1. Where the data comes from

All data is **public** and comes from the Bank for International Settlements (BIS), the "central bank of central banks" in Basel, which publishes statistics on credit across countries.

| Raw file (in `data/raw/`, never modified) | What it contains | Downloaded from |
|---|---|---|
| `WS_TC_csv_flat.zip` (contains `WS_TC_csv_flat.csv`) | "Total credit": credit to the non-financial sector, quarterly, 40+ economies | https://data.bis.org/static/bulk/WS_TC_csv_flat.zip |
| `WS_CREDIT_GAP_csv_flat.zip` (contains `WS_CREDIT_GAP_csv_flat.csv`) | Credit-to-GDP ratio, its long-term trend and the gap between the two, quarterly | https://data.bis.org/static/bulk/WS_CREDIT_GAP_csv_flat.zip |

Both were downloaded on 14 December 2026. Their exact fingerprints (SHA-256 hashes) are written in `data/raw/SOURCE_RECORD.md` and in the profile `config/profile_bis_credit_v1.0.yaml`. A **SHA-256 hash** is a 64-character code computed from a file's bytes: if even one byte changes, the code changes, so it proves a file is unchanged.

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

## 3. Dataset files

| File | Rows | Purpose |
|---|---|---|
| `data/reference/reference_v1.csv` | 1,188 | Untouched BIS values: 6 countries × 3 series × 66 quarters. Used for the "reference run". It is not "clean": it contains real unusual movements (COVID 2020, inflation 2021–2023). |
| `data/reference/reference_v1.meta.json` | – | Description and fingerprint of the reference file (section 7). |
| `data/test/test_v1.csv` | 1,188 | A copy of the reference with 11 deliberate data problems added at random places (section 8). Used to measure how many problems AEGIS finds. |
| `data/test/test_v1.meta.json` | – | Description and fingerprint of the test file. Contains no information about the deliberate problems. |
| `data/sealed/error_register_v1.json` | – | The answer key (sealed). Not described here on purpose (section 8). |
| `data/sealed/REGISTER_HASH.txt` | – | The SHA-256 of the answer key, so anyone can later prove it was not changed. |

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

The answer key `data/sealed/error_register_v1.json` lists, for each problem: its id, series, country, period(s), type, expected anomaly code, original and new values (for a deleted row: its identifying fields), and the parameters used. Its SHA-256 is in `data/sealed/REGISTER_HASH.txt`. **Sealing rule:** nothing in the pipeline or detection code reads this folder; it is opened only by the evaluation step after the test run's alerts are frozen.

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
