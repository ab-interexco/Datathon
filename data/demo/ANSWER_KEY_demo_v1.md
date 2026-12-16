# Demo dataset – answer key (public)

File: `data/demo/demo_all_anomalies_v1.csv` (1187 rows, SHA-256 `1b837c182ae22495…`).
Made by `scripts/make_demo_all_anomalies.py` from the untouched reference file (public BIS data).
This is a **demo file, not the official test set**: positions are fixed and public. Every flag AEGIS raises is a *possible issue* for a reviewer to check, never a confirmed error.

| # | Kind of issue | Series | Quarter(s) | What was changed | Expected flag |
|---|---|---|---|---|---|
| DEMO-01 | Missing row (a quarter is absent) | FR.GAP | 2019-Q2 | row deleted | AN01 MISSING_PERIOD (DQ-01) |
| DEMO-02 | Latest quarter missing (late data) | US.GAP | 2026-Q2 | row deleted | AN01 MISSING_PERIOD, High because it is the latest quarter (DQ-01) + timeliness note (DQ-04) |
| DEMO-03 | Empty value (row kept, number blank) | DE.GAP | 2017-Q1 | -5.8953 → (empty) | AN01 MISSING_VALUE (DQ-01) |
| DEMO-04 | Duplicate row (same series and quarter twice) | ES.RATIO | 2021-Q3 | row duplicated | AN02 DUPLICATE (DQ-02) |
| DEMO-05 | Value outside plausible limits | GB.GAP | 2016-Q2 | -20.124 → 180 | OUT_OF_LIMITS (DQ-03): GAP limits are -150..150; value excluded from detection |
| DEMO-06 | Single-value spike (up) | IT.GAP | 2016-Q4 | -16.5366 → -11.7982 | AN03 UNUSUAL_CHANGE (M2 robust z, DT-01); peer divergence AN06 may also appear |
| DEMO-07 | Single-value drop (down) | ES.GAP | 2023-Q2 | -36.8093 → -62.6054 | AN03 UNUSUAL_CHANGE (M2 robust z, DT-01); peer divergence AN06 may also appear |
| DEMO-08 | Sustained level shift (+25% for 8 quarters) | GB.CREDIT | 2017-Q1 → 2018-Q4 | 3278.583 → 4098.229 (first quarter shown) | AN04 LEVEL_SHIFT (M3 change-point, DT-01) on GB.CREDIT and GB.RATIO, + M5 isolation forest 'For info' alert; implied GDP unchanged so no AN07 |
| DEMO-09 | Repeated value (series not refreshed) | FR.RATIO | 2023-Q1 → 2023-Q3 | 223.1 → 224.9 (first quarter shown) | AN05 STALE_SERIES (M1 rule DT-02): 4 identical values in a row from 2022-Q4 |
| DEMO-10 | Country jumps unlike its 5 peers (+6%, level kept) | DE.CREDIT | 2024-Q3 | 5967.091 → 6325.116 | AN06 PEER_DIVERGENCE (M4, DT-04); may also show as AN03/AN04; implied GDP unchanged |
| DEMO-11 | Credit and ratio disagree | ES.CREDIT | 2019-Q3 | 1912.547 → 2103.802 | AN07 CROSS_SERIES (M1 rule DT-03): implied GDP moves about 10% (limit 6%); AN03 may also appear |
| DEMO-12 | Unusual mix of movements (all 3 series at once) | US.CREDIT | 2015-Q3 | 27356.492 → 28450.752 | AN03 (M2) on the 3 US series at once + AN06 (M4); the M5 'For info' alert is shown on DEMO-08 |

Not in a data file: **AN08 evidence incomplete** is about the evidence pack of a run, not the data. Load failures (wrong columns, bad period format) stop the run before any check, so they are not mixed in here.

Reference data also contains genuine unusual movements (COVID 2020, inflation 2021-2023): alerts there are expected and are not injected issues.
