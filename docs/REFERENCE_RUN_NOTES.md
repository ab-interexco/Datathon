# AEGIS – Reference run notes (alerts on untouched BIS data)

SRS FR-EVAL-04 · brief §3.2 step 6 · owner: tech-writer · 14 December 2026, updated 15 December 2026 for the new official runs (profile v1.1 with M5)

**Official reference run:** `RUN-20261215-145947-reference-0bb2` (dataset `data/reference/reference_v1.csv`, profile BIS-CREDIT **v1.1**, catalogue v1.1, evidence checklist v1.1).
- Status COMPLETED; 1,188 rows loaded; load checks LD-01…05 and quality checks DQ-01…05 all PASS; explanation check EX-01 PASS (65 of 65 alerts complete).
- **65 alerts in 45 alert groups** (High 11, Medium 50, Low 4). By method: M2 35, M4 22, M3 4, **M5 4**.
- Evidence v1: 100% COMPLETE, 603 of 603 items ([evidence_v1/completeness.json](../runs/RUN-20261215-145947-reference-0bb2/evidence_v1/completeness.json)). Verify: 22 of 22 files unchanged.
- Replay `RUN-20261215-150002-reference-6b69`: 65 of 65 alert IDs identical, largest score difference 0 (tolerance 1e-9) ([replay file](../runs/RUN-20261215-145947-reference-0bb2/replay_RUN-20261215-150002-reference-6b69.json)).
- Source of every number below: [stage4_alerts.json](../runs/RUN-20261215-145947-reference-0bb2/stage4_alerts.json) (summaries, scores, `reference_values`). Readable report: [evidence_v1/report.html](../runs/RUN-20261215-145947-reference-0bb2/evidence_v1/report.html).

**What changed from the previous official run (profile v1.0).** The previous official reference run `RUN-20261214-152919-reference-539c` (61 alerts in 44 groups) stays in `runs/`. Profile v1.1 is v1.0 plus method **M5, the isolation forest** ([METHODS.md](METHODS.md) §5b, [DECISIONS.md](DECISIONS.md) D-067). All 61 earlier alerts are unchanged: same IDs, same scores, same ranks. M5 adds 4 alerts, all "For info" (Low):

| Alert | Group | M5 score (limit 0.70) | What M5 says | Note |
|---|---|---|---|---|
| `AN03-FR-RATIO-2020Q2-M5` | joins G-FR-RATIO-2020Q2 (rank 2) | 0.77 | Ratio change +15.00 pp, usually −2.56 to +3.96 pp | Episode A, COVID |
| `AN03-ES-RATIO-2020Q2-M5` | joins G-ES-RATIO-2020Q2 (rank 3) | 0.71 | Ratio change +11.70 pp, usually −5.16 to +1.36 pp | Episode A, COVID |
| `AN03-DE-CREDIT-2014Q4-M5` | joins G-DE-CREDIT-2014Q4 (rank 21) | 0.75 | Credit change −2.04%, usually −0.25% to +1.94% | Episode D, open question |
| `AN03-ES-CREDIT-2012Q4-M5` | **new group** G-ES-CREDIT-2012Q4 (rank 45) | 0.73 | Credit change −4.47%, usually −2.10% to +1.39% | New episode H, open question |

## 1. Read this first

- The reference data is **untouched** BIS data. "Untouched" does not mean "free of unusual movements". 2010–2026 contains the COVID shock and a period of high inflation.
- **An alert is a possible issue, never a confirmed error.** None of the alerts below is assumed to be a false positive. Each note gives *possible* genuine causes for a business reviewer to check. Only a reviewer decides, on the **You decide** page (classic app: Review page), with one of the review statuses: Real problem (Confirmed anomaly), Normal movement (Expected movement), False alarm (False positive) or Decide later (Deferred); every alert starts as Not decided yet (New). The optional AI suggestion on that page ([README.md](../README.md) §1.3) is only a draft; it was not used for these notes.
- The causes below are **hypotheses** written by the team from general economic knowledge and the numbers in the alerts. They were **not** checked against BIS release notes or national sources. 12 alert groups remain open questions (section 5).
- No review decision was recorded on the official reference run. The "possible outcome" column only suggests what a reviewer may conclude after checking.

How to read the tables: **Rank** = position in the review list (1 = review first). **Methods**: M2 robust z-score (one unusual quarterly change), M3 change-point (new lasting level), M4 peer divergence (country moved unlike the other 5), M5 isolation forest (the country's four movements of the quarter, taken together, are unlike its usual quarters). For M2, M3 and M4 the number in brackets is the score (how many typical spreads away from normal); their alert limit is 3.5. For M5 the score is between 0 and 1 (about 0.5 = ordinary quarter) and the alert limit is 0.70, which means "isolated about twice as fast as an ordinary quarter" ([METHODS.md](METHODS.md) §5b). M5 alerts are always "For info" (Low): extra evidence, never the main reason to act. Changes are quarter-on-quarter: % for CREDIT, percentage points (pp) for RATIO and GAP. Terms: [GLOSSARY.md](GLOSSARY.md). Methods: [METHODS.md](METHODS.md).

## 2. Economic mechanisms that explain most alerts

**(a) COVID GDP collapse, 2020-Q1 to Q2.** RATIO = credit ÷ GDP × 100. In 2020-Q2 lockdowns made nominal GDP fall sharply in every country, while credit did not fall. So every ratio jumped (e.g. France +15.0 pp in one quarter, against a usual +1.25 pp).

**(b) Credit rose at the same time.** Firms drew on existing credit lines in March 2020 and took state-guaranteed loans in 2020-Q2 (for example the French PGE, Spanish ICO and US Paycheck Protection Program schemes). This raised CREDIT itself while GDP fell, adding to the ratio jump.

**(c) GAP follows RATIO.** GAP = ratio minus its long-term trend (a one-sided Hodrick–Prescott trend computed by the BIS). The trend moves slowly, so almost all of a sudden ratio jump goes into the gap. A GAP alert in the same quarter as a RATIO alert is usually the same event seen twice.

**(d) Rebound and the one-year "base effect", 2020-Q3 to 2021-Q2.** GDP recovered from 2020-Q3, so ratios fell back. The BIS ratios are, to our understanding, computed against annual (rolling four-quarter) nominal GDP. If so, the very weak 2020-Q2 quarter leaves the GDP total exactly one year later. That can explain the sharp ratio and gap falls in **2021-Q2** for several countries (to confirm in the BIS methodology notes).

**(e) Timing differences between countries.** Countries were hit and recovered at different speeds (the US fell less and recovered earlier than Spain, France or Italy). The peer method (M4) compares each country with the median of the other five in the same quarter, so a different *timing* of the same shock can look like divergence.

**(f) Inflation 2021–2023.** High inflation raised nominal GDP quickly while credit growth slowed after interest-rate rises. Ratios and gaps then fell faster than usual.

**(g) Method behaviour.** M2 compares a change with the previous 20 quarters. After a long calm or steady period the typical spread is small, so a normal-size move can pass the limit (see [METHODS.md](METHODS.md) §3 limits). These alerts are real statistical outliers, but may be of low business importance.

**(h) Spanish banking restructuring, 2012.** Spain's private credit had been falling since 2009. In late 2012 the rescued banks were restructured and, to our understanding, transferred large real-estate loans to the state-backed asset-management company SAREB in December 2012, with large write-downs. Write-downs and transfers can lower measured credit in one quarter. This is a hypothesis to check against the BIS series notes and Banco de España sources.

## 3. Overview by episode

| Episode | Groups | Alerts | High alerts | Main mechanism | Open questions |
|---|---|---|---|---|---|
| A. COVID shock 2020-Q1/Q2 | 18 | 36 | 11 | (a) (b) (c) | 0 |
| B. Rebound and timing 2020-Q3 to 2021-Q2 | 14 | 18 | 0 | (d) (e) | 1 |
| C. Inflation period 2021-Q4 to 2023 | 3 | 3 | 0 | (f) | 1 |
| D. Germany 2014-Q4 | 3 | 5 | 0 | to check | 3 |
| E. France 2016-Q1 | 2 | 2 | 0 | to check | 2 |
| F. United Kingdom 2025-Q1 | 1 | 2 | 0 | to check | 1 |
| G. Isolated small moves 2015–2018 | 3 | 3 | 0 | (g) | 3 |
| H. Spain 2012-Q4 (M5 only) | 1 | 1 | 0 | (h) to check | 1 |
| **Total** | **45** | **65** | **11** | | **12** |

50 of the 65 alerts are in 2020–2021 (episodes A and B). The 4 change-point (M3) alerts are all GAP in 2020-Q2. No stale-series (DT-02) and no cross-series (DT-03) alert was raised on the reference data, as designed ([METHODS.md](METHODS.md) §8).

## 4. Notes per alert group

### A. COVID shock, 2020-Q1 and 2020-Q2 (18 groups, 36 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 1 | G-FR-GAP-2020Q2 | M2 (z 11.94), M3 (5.62), M4 (8.22) | Gap +12.87 pp (usual +0.13); new level ≈ 21.4 vs 5.2 before; peers +6.02 | (a)+(c): French ratio jump passed into the gap; France had one of the largest GDP falls among the six, hence the peer alert | Expected movement |
| 2 | G-FR-RATIO-2020Q2 | M2 (11.59), M4 (7.89), M5 (0.77) | Ratio +15.0 pp (usual +1.25); peers +5.9. M5: the four movements of France in 2020-Q2 together are rare; the ratio change stands out most | (a)+(b): deep GDP fall and strong PGE guaranteed lending. M5 sees the same event from another angle | Expected movement |
| 3 | G-ES-RATIO-2020Q2 | M2 (10.75), M4 (6.70), M5 (0.71) | Ratio +11.7 pp (usual −1.85, a falling trend); peers +5.9. M5: rare combination, the ratio change stands out most | (a)+(b): Spain had the largest GDP fall; ICO guaranteed loans | Expected movement |
| 4 | G-IT-RATIO-2020Q2 | M2 (9.74) | Ratio +5.9 pp (usual −0.6) | (a)+(b) | Expected movement |
| 5 | G-US-GAP-2020Q2 | M2 (7.95), M3 (9.34), M4 (4.16) | Gap +5.57 pp; level from about −4.5 to +4.1; peers +8.85 | (a)+(c). The peer alert is because the US gap rose *less* than the peers (smaller GDP fall) | Expected movement |
| 6 | G-ES-GAP-2020Q2 | M2 (8.69), M3 (5.77), M4 (4.80) | Gap +13.28 pp; level from about −46.2 to −23.9 | (a)+(c): very deep negative gap after years of deleveraging jumps with the GDP fall | Expected movement |
| 7 | G-US-RATIO-2020Q2 | M2 (8.47), M4 (6.07) | Ratio +5.9 pp (usual +0.25); peers +8.7 | (a)+(b): PPP loans; smaller rise than peers → peer alert | Expected movement |
| 8 | G-IT-GAP-2020Q2 | M2 (5.93), M3 (7.26) | Gap +6.02 pp; level from about −16.0 to −5.0 | (a)+(c) | Expected movement |
| 10 | G-US-CREDIT-2020Q1 | M2 (6.55) | Credit +2.73% (usual +1.12%) | (b): "dash for cash", firms drew on credit lines in March 2020 | Expected movement |
| 12 | G-ES-CREDIT-2020Q2 | M2 (6.23) | Credit +2.02% (usual −0.31%) | (b): state-guaranteed ICO loans reversed years of falling credit | Expected movement |
| 15 | G-DE-RATIO-2020Q2 | M2 (5.90), M4 (4.41) | Ratio +5.4 pp (usual +0.15); peers +8.7 | (a): Germany's GDP fell less than peers' → also a peer alert | Expected movement |
| 18 | G-DE-GAP-2020Q2 | M2 (5.43), M4 (4.89) | Gap +5.19 pp; peers +8.85 | (a)+(c), smaller than peers | Expected movement |
| 30 | G-FR-CREDIT-2020Q2 | M2 (4.49) | Credit +3.48% (usual +1.12%) | (b): PGE guaranteed loans | Expected movement |
| 31 | G-GB-RATIO-2020Q2 | M2 (4.48) | Ratio +8.7 pp (usual +0.4) | (a)+(b): UK GDP fall; Bounce Back and CBILS guaranteed loans | Expected movement |
| 33 | G-GB-GAP-2020Q2 | M2 (4.46) | Gap +8.85 pp | (a)+(c) | Expected movement |
| 37 | G-US-RATIO-2020Q1 | M2 (3.91) | Ratio +3.1 pp (usual +0.2) | (a)+(b): first COVID quarter, credit-line drawdowns | Expected movement |
| 40 | G-US-GAP-2020Q1 | M2 (3.67) | Gap +3.14 pp | (a)+(c) | Expected movement |
| 44 | G-US-CREDIT-2020Q2 | M2 (3.50) | Credit +1.99% (usual +1.12%) | (b): PPP loans; score exactly at the limit | Expected movement |

### B. Rebound and timing differences, 2020-Q3 to 2021-Q2 (14 groups, 18 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 9 | G-FR-GAP-2021Q2 | M2 (6.83), M4 (5.53) | Gap −8.52 pp (usual +0.52); peers −3.54 | (d)+(c): base effect one year after 2020-Q2; France's 2020 jump was larger, so its fall is larger | Expected movement |
| 11 | G-IT-GAP-2021Q2 | M2 (6.27) | Gap −4.35 pp | (d)+(c) | Expected movement |
| 13 | G-FR-RATIO-2021Q1 | M4 (6.14) | Ratio −1.6 pp while peers +1.1 | (e): French GDP recovered earlier than peers in early 2021 | Expected movement |
| 14 | G-FR-RATIO-2021Q2 | M2 (6.03), M4 (5.73) | Ratio −6.8 pp (usual +1.7); peers −4.4 | (d) | Expected movement |
| 16 | G-US-RATIO-2020Q3 | M4 (5.85) | Ratio +0.9 pp while peers +3.2 | (e): US GDP rebounded earlier | Expected movement |
| 17 | G-IT-RATIO-2021Q2 | M2 (5.67) | Ratio −4.4 pp | (d) | Expected movement |
| 22 | G-FR-GAP-2021Q1 | M4 (5.11) | Gap −3.90 pp while peers +0.73 | (e)+(c), same as rank 13 | Expected movement |
| 23 | G-ES-RATIO-2020Q4 | M2 (4.88), M4 (4.99) | Ratio +4.4 pp (usual −1.75); peers +2.1 | (a)/(e): Spain's GDP stayed weak longer (second wave, tourism), so its four-quarter GDP kept falling | Expected movement |
| 26 | G-US-RATIO-2020Q4 | M4 (4.64) | Ratio +1.1 pp while peers +3.6 | (e) | Expected movement |
| 28 | G-DE-GAP-2021Q2 | M2 (4.59) | Gap −3.04 pp | (d)+(c) | Expected movement |
| 29 | G-US-CREDIT-2021Q2 | M2 (4.56) | Credit +2.73% (usual +1.14%) | Possibly the 2021 round of US guaranteed small-business loans and strong corporate borrowing; not obvious | **Open question** |
| 32 | G-IT-RATIO-2020Q3 | M2 (4.48) | Ratio +3.2 pp (usual −0.45) | (a): with four-quarter GDP, the 2020 GDP losses keep raising the ratio for several quarters | Expected movement |
| 34 | G-US-GAP-2021Q2 | M2 (4.39) | Gap −2.24 pp | (d)+(c) | Expected movement |
| 39 | G-US-RATIO-2021Q2 | M4 (3.84) | Ratio −2.0 pp while peers −4.9 | (d)+(e): the US 2020 rise was smaller, so its base-effect fall is smaller | Expected movement |

### C. Inflation period, 2021-Q4 to 2023 (3 groups, 3 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 25 | G-IT-CREDIT-2021Q4 | M4 (4.67) | Credit +2.02% while peers +1.13% | Strong Italian lending in late 2021 (recovery, guaranteed loans still running) — plausible but not checked | **Open question** |
| 35 | G-FR-GAP-2023Q2 | M4 (4.05) | Gap −3.96 pp while peers −1.18 | (f): French credit slowed after rate rises while nominal GDP grew with inflation; France had a high gap to unwind | Expected movement |
| 36 | G-IT-RATIO-2022Q1 | M2 (4.05) | Ratio −3.0 pp (usual −0.3) | (f): high nominal GDP growth lowered the ratio | Expected movement |

### D. Germany, 2014-Q4 (3 groups, 5 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 20 | G-DE-GAP-2014Q4 | M2 (4.64), M4 (5.35) | Gap −3.50 pp (usual 0.00); peers −0.78 | Same event as ranks 21 and 27 | **Open question** |
| 21 | G-DE-CREDIT-2014Q4 | M2 (5.33), M5 (0.75) | Credit −2.04% in one quarter (usual +0.64%). M5: the four movements of Germany in 2014-Q4 together are rare; the credit change stands out most (usual range −0.25% to +1.94%) | A one-quarter fall of German private credit is unusual. Possible statistical break or reclassification (2014 was the year European national and financial accounts moved to the ESA 2010 standard), loan write-offs or sales. Check BIS series break notes | **Open question** (Deferred suggested) |
| 27 | G-DE-RATIO-2014Q4 | M2 (4.60) | Ratio −4.1 pp (usual −0.35) | Follows the credit fall | **Open question** |

### E. France, 2016-Q1 (2 groups, 2 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 24 | G-FR-CREDIT-2016Q1 | M4 (4.95) | Credit −0.05% while peers +1.07% (France usually grows faster than peers) | A pause in French credit growth for one quarter: possible reclassification, revision or debt repayment by large firms; not checked | **Open question** |
| 38 | G-FR-GAP-2016Q1 | M4 (3.85) | Gap −2.10 pp while peers +1.07 | Follows rank 24 | **Open question** |

### F. United Kingdom, 2025-Q1 (1 group, 2 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 19 | G-GB-CREDIT-2025Q1 | M2 (5.40), M4 (4.61) | Credit −2.26% (usual +0.59%); peers +0.68% | A drop in UK private credit in one quarter: possible source revision, reclassification, securitisation or repayment of large loans. Recent data may still be revised. Check BIS / Bank of England notes | **Open question** (Deferred suggested) |

### G. Isolated small moves, 2015–2018 (3 groups, 3 alerts)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 41 | G-ES-GAP-2016Q2 | M2 (3.60) | Gap +0.78 pp while it usually fell −2.85 pp a quarter | (g): Spanish deleveraging slowed; the move is small in absolute terms but unusual against a steady fall | **Open question** (possibly method limitation) |
| 42 | G-IT-RATIO-2015Q4 | M2 (3.57) | Ratio −2.1 pp (usual −0.25) | Possible GDP revision or bad-loan disposals by Italian banks; just above the limit | **Open question** |
| 43 | G-ES-RATIO-2018Q2 | M2 (3.52) | Ratio −0.2 pp while it usually fell −2.55 pp | (g): end of a steady deleveraging trend; just above the limit | **Open question** (possibly method limitation) |

### H. Spain, 2012-Q4 (1 group, 1 alert, found by M5 only)

| Rank | Group | Methods | What was flagged | Possible genuine cause | Possible outcome |
|---|---|---|---|---|---|
| 45 | G-ES-CREDIT-2012Q4 | M5 (0.73) | Credit −4.47% in one quarter (usual range −2.10% to +1.39%); in the same quarter the ratio fell 7.9 pp (usual range −5.16 to +1.36) and the gap 9.22 pp (usual range −6.25 to +4.28): three of the four movements are outside their usual range. M2 and M4 cannot score this quarter: it is inside the first 12 quarters they need as history | (h): Spanish bank restructuring and transfer of real-estate loans to SAREB in December 2012, on top of years of deleveraging. Plausible, not checked | **Open question** (Deferred suggested) |

Rank 45 is last because M5 alerts are Low ("For info") and the ranking puts severity first. This is the only alert group that M5 adds on its own; it shows what M5 is for: an unusual quarter in a period the other methods cannot see.

## 5. Open questions for a business reviewer

These 12 groups have no clear explanation in the team's view. A reviewer should check the BIS release notes, series break flags and national sources before choosing a status. If more information is needed, the right status is **Deferred** (with information needed, follow-up owner and target date).

1. **Germany 2014-Q4** (ranks 20, 21, 27): credit −2.04% in one quarter, also flagged by M5. Statistical break or real event?
2. **France 2016-Q1** (ranks 24, 38): one quarter of flat credit while peers grew.
3. **United Kingdom 2025-Q1** (rank 19): credit −2.26%. Revision or real repayment?
4. **United States 2021-Q2** (rank 29): credit +2.73%.
5. **Italy 2021-Q4** (rank 25): credit growth above peers.
6. **Spain 2012-Q4** (rank 45, M5 only): credit −4.47% in one quarter. Bank restructuring (SAREB transfer) or a series break?
7. **Small moves after long trends** (ranks 41, 42, 43): genuine, but may be of low business importance. If a reviewer judges them not worth action, the right status is **False positive** with feedback label `method_limitation` or `threshold_too_low`, so the feedback can inform a later governed threshold change ([README.md](../README.md) §9; in the app: Settings & changes).

The other 33 groups (episodes A, B, C except ranks 25 and 29) have a plausible economic explanation. A reviewer may record them as **Expected movement**, with the reason, after checking the explanation.

## 6. Link with the test run

The official validation run (test dataset; "Detection validation" in the app) `RUN-20261215-145950-test-4bf3` (profile v1.1) raised 85 alerts. Its evaluation ([evaluation.md](../runs/RUN-20261215-145950-test-4bf3/evaluation.md)) found all 11 deliberate changes (recall 1.0; precision 25 of 85 = 0.2941). Of the 60 test-run alerts that match no deliberate change, **59 have exactly the same alert IDs** as alerts of this reference run. They are the same genuine movements of the original BIS data, and the notes above apply to them too. The 60th is an M5 alert that the reference run does not have. M5 scores every country-quarter with one forest built on all the data, so changing a few values in the practice data can move the scores of other quarters a little. That is also why the 4 M5 alerts of this reference run do not appear in the practice run. None of these alerts is assumed to be a false positive.

Previous official validation run (profile v1.0): `RUN-20261214-152922-test-592b`, 82 alerts, 11 of 11 found, precision 23 of 82; its 59 unmatched alerts were all reference alerts.

## 7. Limits of these notes

- The causes are hypotheses, not verified facts. They were not checked against BIS documentation or national statistics.
- The statement that BIS ratios use four-quarter nominal GDP (mechanism d) is the team's understanding and should be confirmed in the BIS methodology notes.
- No real reviewer has yet recorded decisions on the reference run. The "possible outcome" column is a suggestion, not a decision.
- M5 alerts say only that a combination of movements is rare for that country; they do not say which number is off. Their limit (0.70) was set on this reference data only ([METHODS.md](METHODS.md) §5b).
