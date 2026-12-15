# Evaluation of run RUN-20261215-145950-test-4bf3

Evaluated 2026-12-15T15:00:06+01:00 with matching rule AEGIS-MATCHING-RULE v1.0 (fixed before the first comparison). Alerts frozen 2026-12-15T15:00:05+01:00 (SHA-256 afb7af73531a2965...).

> Matching rule: An alert matches an error when it is on the same series_id (for AN07 the other series of the same country also counts) and its period is between the first modified period and the period just after the last one (for a deleted row: the missing period). An error is found when at least one alert matches.

## Results

- Deliberate changes found: **11 of 11** (recall 100%).
- Alerts linked to a deliberate change: **25 of 85** (precision 29%; by alert group 13 of 55, 24%).
- Alerts not linked to a deliberate change: 60 (listed below; they may be genuine movements in the original data and still need review).
- Register file hash check: matches the recorded hash.

## Per deliberate change

| Id | Type | Series | Period(s) | Expected code | Found | Methods | Matching alerts |
|---|---|---|---|---|---|---|---|
| E01 | single_value_spike_or_drop | US.GAP | 2021-Q3 | AN03 | Found | M2, M4 | AN03-US-GAP-2021Q4-M2, AN06-US-GAP-2021Q3-M4 |
| E02 | single_value_spike_or_drop | DE.RATIO | 2017-Q1 | AN03 | Found | M2, M4 | AN03-DE-RATIO-2017Q1-M2, AN06-DE-RATIO-2017Q1-M4 |
| E03 | single_value_spike_or_drop | ES.CREDIT | 2023-Q1 | AN03 | Found | M1, M2, M4 | AN03-ES-CREDIT-2023Q1-M2, AN06-ES-CREDIT-2023Q1-M4, AN07-ES-CREDIT-2023Q1-M1 |
| E04 | sustained_level_shift | GB.CREDIT | 2021-Q4, 2022-Q1, 2022-Q2, 2022-Q3 | AN04 | Found | M1, M2, M3, M4 | AN03-GB-CREDIT-2021Q4-M2, AN04-GB-CREDIT-2021Q4-M3, AN06-GB-CREDIT-2021Q4-M4, AN07-GB-CREDIT-2021Q4-M1 |
| E05 | sustained_level_shift | FR.CREDIT | 2016-Q1, 2016-Q2, 2016-Q3, 2016-Q4 | AN04 | Found | M1, M2, M3, M4, M5 | AN03-FR-CREDIT-2016Q1-M2, AN03-FR-CREDIT-2016Q1-M5, AN03-FR-CREDIT-2017Q1-M5, AN04-FR-CREDIT-2016Q1-M3, AN06-FR-CREDIT-2016Q1-M4, AN07-FR-CREDIT-2016Q1-M1 |
| E06 | repeated_value | FR.GAP | 2023-Q3, 2023-Q4, 2024-Q1 | AN05 | Found | M1 | AN05-FR-GAP-2023Q3-M1 |
| E07 | repeated_value | US.RATIO | 2023-Q4, 2024-Q1, 2024-Q2, 2024-Q3 | AN05 | Found | M1 | AN05-US-RATIO-2023Q4-M1 |
| E08 | missing_row | ES.CREDIT | 2019-Q4 | AN01 | Found | M0 | AN01-ES-CREDIT-2019Q4-M0 |
| E09 | missing_value | GB.GAP | 2024-Q4 | AN01 | Found | M0 | AN01-GB-GAP-2024Q4-M0 |
| E10 | cross_series_inconsistency | IT.CREDIT | 2017-Q2 | AN07 | Found | M1, M2, M4 | AN03-IT-CREDIT-2017Q2-M2, AN06-IT-CREDIT-2017Q2-M4, AN07-IT-CREDIT-2017Q2-M1 |
| E11 | duplicate_row | GB.RATIO | 2023-Q2 | AN02 | Found | M0 | AN02-GB-RATIO-2023Q2-M0 |

## By type of change

| Type | Changes | Found | Missed | Methods |
|---|---|---|---|---|
| cross_series_inconsistency | 1 | 1 | 0 | M1 (1), M2 (1), M4 (1) |
| duplicate_row | 1 | 1 | 0 | M0 (1) |
| missing_row | 1 | 1 | 0 | M0 (1) |
| missing_value | 1 | 1 | 0 | M0 (1) |
| repeated_value | 2 | 2 | 0 | M1 (2) |
| single_value_spike_or_drop | 3 | 3 | 0 | M1 (1), M2 (3), M4 (3) |
| sustained_level_shift | 2 | 2 | 0 | M1 (2), M2 (2), M3 (2), M4 (2), M5 (1) |

## Alerts not linked to a deliberate change (60)

These are possible issues on the original BIS data or effects of a nearby change. They are
not counted as found changes and are not assumed to be false alarms.

| Rank | Alert | Series | Period | Method | Reason | Severity |
|---|---|---|---|---|---|---|
| 4 | AN03-FR-GAP-2020Q2-M2 | FR.GAP | 2020-Q2 | M2 | POINT_SPIKE | High |
| 4 | AN03-FR-GAP-2020Q2-M5 | FR.GAP | 2020-Q2 | M5 | UNUSUAL_COMBINATION | Low |
| 4 | AN04-FR-GAP-2020Q2-M3 | FR.GAP | 2020-Q2 | M3 | PERSISTENT_SHIFT | High |
| 4 | AN06-FR-GAP-2020Q2-M4 | FR.GAP | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 5 | AN03-FR-RATIO-2020Q2-M2 | FR.RATIO | 2020-Q2 | M2 | POINT_SPIKE | High |
| 5 | AN06-FR-RATIO-2020Q2-M4 | FR.RATIO | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 6 | AN03-ES-RATIO-2020Q2-M2 | ES.RATIO | 2020-Q2 | M2 | POINT_SPIKE | High |
| 6 | AN06-ES-RATIO-2020Q2-M4 | ES.RATIO | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 7 | AN03-IT-RATIO-2020Q2-M2 | IT.RATIO | 2020-Q2 | M2 | POINT_SPIKE | High |
| 9 | AN03-ES-GAP-2020Q2-M2 | ES.GAP | 2020-Q2 | M2 | POINT_SPIKE | High |
| 9 | AN04-ES-GAP-2020Q2-M3 | ES.GAP | 2020-Q2 | M3 | PERSISTENT_SHIFT | High |
| 9 | AN06-ES-GAP-2020Q2-M4 | ES.GAP | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 10 | AN03-US-RATIO-2020Q2-M2 | US.RATIO | 2020-Q2 | M2 | POINT_SPIKE | High |
| 10 | AN06-US-RATIO-2020Q2-M4 | US.RATIO | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 11 | AN03-US-GAP-2020Q2-M2 | US.GAP | 2020-Q2 | M2 | POINT_SPIKE | High |
| 11 | AN04-US-GAP-2020Q2-M3 | US.GAP | 2020-Q2 | M3 | PERSISTENT_SHIFT | High |
| 11 | AN06-US-GAP-2020Q2-M4 | US.GAP | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 12 | AN03-IT-GAP-2020Q2-M2 | IT.GAP | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 12 | AN04-IT-GAP-2020Q2-M3 | IT.GAP | 2020-Q2 | M3 | PERSISTENT_SHIFT | High |
| 16 | AN06-FR-RATIO-2021Q1-M4 | FR.RATIO | 2021-Q1 | M4 | PEER_DIVERGENCE | Medium |
| 17 | AN03-FR-GAP-2021Q2-M2 | FR.GAP | 2021-Q2 | M2 | POINT_DROP | Medium |
| 17 | AN06-FR-GAP-2021Q2-M4 | FR.GAP | 2021-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 18 | AN03-US-CREDIT-2020Q1-M2 | US.CREDIT | 2020-Q1 | M2 | POINT_SPIKE | Medium |
| 19 | AN03-FR-RATIO-2021Q2-M2 | FR.RATIO | 2021-Q2 | M2 | POINT_DROP | Medium |
| 19 | AN06-FR-RATIO-2021Q2-M4 | FR.RATIO | 2021-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 21 | AN03-IT-GAP-2021Q2-M2 | IT.GAP | 2021-Q2 | M2 | POINT_DROP | Medium |
| 22 | AN06-US-RATIO-2020Q3-M4 | US.RATIO | 2020-Q3 | M4 | PEER_DIVERGENCE | Medium |
| 24 | AN03-IT-RATIO-2021Q2-M2 | IT.RATIO | 2021-Q2 | M2 | POINT_DROP | Medium |
| 25 | AN03-DE-RATIO-2020Q2-M2 | DE.RATIO | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 25 | AN06-DE-RATIO-2020Q2-M4 | DE.RATIO | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 26 | AN03-DE-GAP-2020Q2-M2 | DE.GAP | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 26 | AN06-DE-GAP-2020Q2-M4 | DE.GAP | 2020-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 27 | AN03-DE-GAP-2014Q4-M2 | DE.GAP | 2014-Q4 | M2 | POINT_DROP | Medium |
| 27 | AN06-DE-GAP-2014Q4-M4 | DE.GAP | 2014-Q4 | M4 | PEER_DIVERGENCE | Medium |
| 28 | AN03-DE-CREDIT-2014Q4-M2 | DE.CREDIT | 2014-Q4 | M2 | POINT_DROP | Medium |
| 29 | AN06-FR-GAP-2021Q1-M4 | FR.GAP | 2021-Q1 | M4 | PEER_DIVERGENCE | Medium |
| 30 | AN03-ES-RATIO-2020Q4-M2 | ES.RATIO | 2020-Q4 | M2 | POINT_SPIKE | Medium |
| 30 | AN06-ES-RATIO-2020Q4-M4 | ES.RATIO | 2020-Q4 | M4 | PEER_DIVERGENCE | Medium |
| 31 | AN03-ES-CREDIT-2020Q2-M2 | ES.CREDIT | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 33 | AN06-US-RATIO-2020Q4-M4 | US.RATIO | 2020-Q4 | M4 | PEER_DIVERGENCE | Medium |
| 34 | AN03-DE-RATIO-2014Q4-M2 | DE.RATIO | 2014-Q4 | M2 | POINT_DROP | Medium |
| 35 | AN03-DE-GAP-2021Q2-M2 | DE.GAP | 2021-Q2 | M2 | POINT_DROP | Medium |
| 36 | AN06-FR-GAP-2023Q2-M4 | FR.GAP | 2023-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 37 | AN03-US-CREDIT-2021Q2-M2 | US.CREDIT | 2021-Q2 | M2 | POINT_SPIKE | Medium |
| 38 | AN03-GB-RATIO-2020Q2-M2 | GB.RATIO | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 39 | AN03-IT-RATIO-2020Q3-M2 | IT.RATIO | 2020-Q3 | M2 | POINT_SPIKE | Medium |
| 40 | AN03-GB-GAP-2020Q2-M2 | GB.GAP | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 41 | AN03-US-GAP-2021Q2-M2 | US.GAP | 2021-Q2 | M2 | POINT_DROP | Medium |
| 42 | AN03-GB-CREDIT-2025Q1-M2 | GB.CREDIT | 2025-Q1 | M2 | POINT_DROP | Medium |
| 42 | AN06-GB-CREDIT-2025Q1-M4 | GB.CREDIT | 2025-Q1 | M4 | PEER_DIVERGENCE | Medium |
| 43 | AN03-IT-RATIO-2022Q1-M2 | IT.RATIO | 2022-Q1 | M2 | POINT_DROP | Medium |
| 44 | AN03-FR-CREDIT-2020Q2-M2 | FR.CREDIT | 2020-Q2 | M2 | POINT_SPIKE | Medium |
| 45 | AN03-US-RATIO-2020Q1-M2 | US.RATIO | 2020-Q1 | M2 | POINT_SPIKE | Medium |
| 46 | AN06-FR-GAP-2016Q1-M4 | FR.GAP | 2016-Q1 | M4 | PEER_DIVERGENCE | Medium |
| 47 | AN06-US-RATIO-2021Q2-M4 | US.RATIO | 2021-Q2 | M4 | PEER_DIVERGENCE | Medium |
| 48 | AN03-US-GAP-2020Q1-M2 | US.GAP | 2020-Q1 | M2 | POINT_SPIKE | Medium |
| 49 | AN03-ES-GAP-2016Q2-M2 | ES.GAP | 2016-Q2 | M2 | POINT_SPIKE | Medium |
| 50 | AN03-IT-RATIO-2015Q4-M2 | IT.RATIO | 2015-Q4 | M2 | POINT_DROP | Medium |
| 51 | AN03-ES-RATIO-2018Q2-M2 | ES.RATIO | 2018-Q2 | M2 | POINT_SPIKE | Medium |
| 52 | AN03-US-CREDIT-2020Q2-M2 | US.CREDIT | 2020-Q2 | M2 | POINT_SPIKE | Medium |
