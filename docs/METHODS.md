# AEGIS – Detection methods and calibration report

Owner: detection-scientist. Code: `aegis/detection/`. Settings: `config/profile_bis_credit_v1.0.yaml`
(section `detection`); `config/profile_bis_credit_v1.1.yaml` = v1.0 + M5 switched on (section 5b).
Requirements: SRS FR-DET-01 … FR-DET-10.

**An alert is a possible issue that needs review, never a confirmed error.** Every method below
points a reviewer at an unusual observation and shows the numbers behind it; the reviewer decides.

## 1. Overview

| Code | Method (version) | Control | Catches (anomaly code) | Family |
|---|---|---|---|---|
| M0 | Data-quality rules (stage 2, pipeline) | DQ-01…DQ-05 | AN01 missing period/value, AN02 duplicate, AN03 out of limits | Predefined rules |
| M1 | Rule checks `M1_RULES (DT-02 v1.0; DT-03 v1.0)` | DT-02, DT-03 | AN05 stale series, AN07 credit vs ratio inconsistency | Predefined rules |
| M2 | Robust z-score `M2_ROBUST_Z v1.0` | DT-01 | AN03 spike or drop (one unusual value) | Statistics on one series |
| M3 | Change-point (PELT) `M3_PELT v1.0` | DT-01 | AN04 persistent level shift | Change over time |
| M4 | Peer divergence `M4_PEERS v1.0` | DT-04 | AN06 country moving unlike its peers | Context / comparison group |
| M5 | Isolation forest `M5_IFOREST v1.0` (optional) | DT-01 | AN03 `UNUSUAL_COMBINATION`: an unusual combination of a country's movements. Off in profile v1.0, **on in v1.1** | Machine learning (pure numpy) |

How they complement each other:
- **Rules (M0, M1)** catch problems that have an exact definition (a missing row, three identical
  values, credit and ratio telling different stories). They need no history and cannot be fooled by
  volatility.
- **M2** asks "is this quarter's change unusual for this series?" It catches one-off spikes and drops.
- **M3** asks "did the series move to a new level and stay there?" A one-off spike is not a shift
  (it does not last), a shift is not a spike (it lasts); M2 and M3 separate the two.
- **M4** asks "did this country move unlike the other five in the same quarter?" A shock that hits
  every country (COVID in 2020) is normal for the peers, so M4 can tell a common movement from a
  country-specific one, which M2 alone cannot.
- **M5** (profile v1.1 only) asks "is this country's quarter, taken as a whole, unlike its usual
  quarters?" It looks at four movements together (credit, ratio and gap changes, and the credit change
  compared with peers). Each movement may look only a little unusual on its own, but the combination may
  be rare. M5 is extra evidence with Low severity. It can also score the early quarters that M2 and M4
  cannot score.
- When several methods flag the same series and quarter, the alerts are grouped and the group ranks
  higher (more methods agreeing).

Control IDs: the SRS calls the change-point check "DT-01b". In the control catalogue (v1.1) a
single control, DT-01 "Unusual change", covers both M2 (spikes and drops) and M3 (sustained shifts),
so M3 alerts carry control_id DT-01.

Words used below:
- **Quarterly change**: for CREDIT, the log change × 100 (about the % change); for RATIO and GAP, the
  difference in percentage points (pp).
- **Median**: the middle value. **MAD** (median absolute deviation): the middle distance to the median.
  **Robust spread** = 1.4826 × MAD (comparable to a standard deviation, but not pulled by extreme values).
- **Robust z-score** = |value − median| ÷ robust spread: "how many typical spreads away".

## 2. M1 – Rule checks

### DT-02 Stale series (AN05 `STALE_SERIES`)
- **Purpose:** find values that were not refreshed (the same number copied quarter after quarter).
- **Rule:** a run of `stale.min_identical` = **3** or more consecutive quarters with the same value,
  compared after rounding to the series' published decimals (CREDIT 3, RATIO 1, GAP 4).
- **Alert:** one per run, placed on the first quarter that repeats the previous value; all quarters of
  the run are listed (`repeated_periods`). Score = run length, threshold = 3. Severity Medium.
- **Why 3 and not 2:** RATIO is published with one decimal, so two equal quarters in a row happen
  naturally (11 times in the reference data). Three in a row never happens in the reference data.
- **Limits:** a value refreshed with a tiny change (e.g. +0.001) is not caught; a run of exactly 2
  identical values is not caught.

### DT-03 Cross-series consistency (AN07 `CROSS_SERIES_INCONSISTENCY`)
- **Purpose:** credit (CREDIT) and the credit-to-GDP ratio (RATIO) must move together, because
  RATIO = CREDIT ÷ GDP × 100. If one moves without the other, one of them may be wrong.
- **Rule:** implied GDP = CREDIT ÷ RATIO × 100 for each country and quarter; alert when its
  quarter-on-quarter change exceeds `cross_series.max_implied_gdp_change_pct` = **6.0%** in absolute value.
- **Alert:** attached to the country's CREDIT series (decision D-015); `reference_values.other_series_id`
  names the RATIO series; supporting observations show credit, ratio and implied GDP (`<CTY>.IMPLIED_GDP`).
  Expected range = the credit values that would keep implied GDP within ±6% given the reported ratio.
  Score = |implied GDP change %|, threshold = 6.0. Severity High.
- **Calibration:** in the reference data the largest implied GDP change is 5.2% (Spain), the 99th
  percentile 4.1%, so 6% gives no alert on real data.
- **One-off value:** if implied GDP jumps in one quarter and comes back the next (two-quarter change
  within 6%), a single alert is raised on the first quarter and records the move back.
- **Limits:** implied GDP also reflects GDP revisions and exchange-rate effects in the source; a real
  GDP collapse larger than 6% in one quarter would raise an alert (none in 2010–2026 for these countries).
  The rule cannot say which of the two series is off.

## 3. M2 – Robust z-score (AN03 `POINT_SPIKE` / `POINT_DROP`)
- **Purpose:** find a single quarter whose change is far from the usual changes of that series.
- **Window:** the previous `robust_z.window` = **20** quarterly changes of the same series (at least
  `min_history` = **12**, otherwise the quarter is not scored; a series with fewer than 13 changes is
  skipped and logged).
- **Score:** |change − median| ÷ robust spread. If the MAD is zero, the mean absolute deviation is
  used; if that is zero too, the quarter is skipped and logged.
- **Alert:** score > `threshold` = **3.5**. `POINT_SPIKE` if the change is above the median,
  `POINT_DROP` if below. Severity **High** if score ≥ `high_if_score_at_least` = **7.0**, else Medium.
- **Expected range:** previous value moved by median ± 3.5 × spread, converted back to a value.
- **One-off value merged:** a wrong value at quarter t also makes the change at t+1 jump the other way.
  If the t+1 change is opposite and the two-quarter change is normal (robust z of the two-quarter
  move ≤ 3.5, spread × √2), only one alert is raised (on t) and it records the move back.
- **Limits:** the first 12 quarters of each series (2010-Q2 … 2013-Q1) cannot be scored; a small
  error (under about 3.5 spreads) is not seen; a long period of calm makes the spread small, so the
  first normal-size move after it can be flagged.

## 4. M3 – Change-point (PELT) (AN04 `PERSISTENT_SHIFT`)
- **Purpose:** find a quarter from which the series sits at a different level and stays there.
- **Step 1 – candidates:** quarterly changes are standardised with the whole-series median and robust
  spread; PELT (library `ruptures`, cost `model` = **l2**, `min_size` = **3**, `penalty` = **8.0**)
  proposes the quarters where the changes behave differently. In plain words: PELT cuts the series
  into pieces so that each piece is as uniform as possible. The **l2 cost** measures how uneven a piece
  is (the sum of squared distances to the piece's average). The **penalty** is the price paid for each
  extra cut, so a higher penalty gives fewer change points. **min_size** is the shortest piece allowed
  (3 quarters).
- **Step 2 – measure the shift:** each candidate is moved by up to ±2 quarters (`min_size` − 1) to the
  split with the largest shift. The average of the `compare_quarters` = **4** quarters from the split
  ("after") is compared with the level expected without a break: the average of the 4 quarters before,
  moved forward by the usual quarterly change around that date (median of the changes inside the two
  windows, leaving out the change at the split itself). This stops a steady trend (credit growing
  1% a quarter, a ratio falling 2 points a quarter) from looking like a shift. CREDIT is measured on
  log levels, so the shift is a % of the level.
- **Step 3 – size test:**
  - CREDIT and RATIO (always positive): relative shift = |after − expected| ÷ expected must be ≥
    `min_relative_shift` = **10%**.
  - GAP (crosses zero): a % of a level close to zero is meaningless (a move from −0.4 to 8.7 would be
    "+2,454%"). The shift is compared with the series' own usual 4-quarter level moves:
    |shift − median move| ÷ robust spread of moves must be ≥ **3.5** (`robust_z.threshold`, the same
    "unusual" limit as M2). `reference_values.shift_measure` says which test was used.
- **Step 4 – duration test:** from the split, each quarter must stay beyond the expected path plus
  half the shift; the number of consecutive quarters that do is the duration, which must be ≥
  `min_duration_quarters` = **4**. A one-off spike fails this test.
- **Temporary shift:** when the level later moves back, the move back is recorded in the first alert
  (`reference_values.moved_back`) rather than raised as a second shift.
- **Score for ranking:** relative shift ÷ 10% × 3.5 (CREDIT, RATIO) or the standardised shift (GAP);
  threshold = 3.5 in both cases, so the score passes the threshold exactly when the shift passes its
  limit. Severity High.
- **Fixed part of the method (v1.0):** the "half the shift" hold rule (technical design §7); a new
  profile version can change it with `changepoint.hold_fraction`.
- **Limits:** a shift that starts less than 4 quarters before the last quarter (2026-Q2) cannot be
  confirmed as lasting and is not raised by M3 (M2/M4 usually flag its first quarter); a shift on GAP
  must be large compared with GAP's natural swings (several points a year), so a ±15–30% change of a
  gap close to zero is not detectable as a shift; shifts that build up gradually over several
  quarters may be measured smaller than they are. `algorithm: cusum` is not implemented in v1.0 (the
  method is skipped with a logged reason if selected).

## 5. M4 – Peer divergence (AN06 `PEER_DIVERGENCE`)
- **Purpose:** find a country whose quarterly change differs from the other countries in the same
  quarter much more than usual.
- **Comparison group:** for each series type (CREDIT, RATIO, GAP) and quarter, the other countries of
  the profile (5 peers). A peer median needs a majority of the other countries to have a change that
  quarter; at least 3 countries must have the series.
- **Deviation:** d = change(country) − median change of the peers.
- **Window:** the previous `peers.window` = **20** quarters of d for that country (at least
  `min_history` = **12**).
- **Score:** |d − usual d| ÷ robust spread of past d, where usual d is the median of past d. Alert
  when score > `threshold` = **3.5**. Severity Medium.
- **Design choice (vs technical design §7 "score = |d| ÷ spread"):** some countries grow steadily
  faster or slower than their peers (French credit grew about 1 point a quarter faster than the peer
  median for years). Measuring d against the country's own usual deviation avoids flagging that
  normal difference every quarter. On the reference data this removes 8 alerts (30 → 22) that are
  only a steady growth difference. The spread is per country, not pooled across countries, because
  volatility differs a lot between countries.
- **Expected range:** previous value moved by (peer median + usual d) ± 3.5 × spread.
- **Supporting observations:** the series' own quarters plus each peer's value in the previous and the
  current quarter; `reference_values.peer_values` holds every peer's change.
- **One-off divergence merged** into one alert, as in M2.
- **Limits:** with only 5 peers, one peer's own problem moves the peer median a little (the median
  limits this); a shock that hits countries in different quarters can look like divergence (2020-Q2
  vs 2020-Q3 in the reference data).

## 5b. M5 – Isolation forest (AN03 `UNUSUAL_COMBINATION`, optional, profile v1.1)
- **Purpose:** extra evidence. M5 finds a country-quarter whose four movements, taken together, are
  unlike that country's usual quarters ("an unusual combination of movements"). Each movement can be only
  a little unusual on its own. M5 never says what is wrong: a person looks at the numbers and decides.
- **How it works, in plain words:** an *isolation forest* (Liu, Ting and Zhou, 2008) builds many random
  "trees". Each tree cuts the data again and again at random places. An unusual point is separated from
  the others in a few cuts; an ordinary point needs many. The score is high (close to 1) when a point is
  isolated quickly in most trees, and about 0.5 or less for ordinary points.
- **Features** (per country and quarter, `iforest.feature_series` and `iforest.peer_series`):
  `change_credit`, `change_ratio`, `change_gap`: the quarterly change of each series, defined exactly
  as the profile's `series.*.change` (log change × 100 for CREDIT, difference for RATIO and GAP);
  `peer_dev`: the credit change minus the median credit change of the other countries in the same
  quarter (as M4; a majority of the peers must have a change).
- **Standardisation:** each feature is turned into "spreads from usual":
  (value − median) ÷ (1.4826 × MAD), with the median and MAD of **that country's own whole history**
  (mean absolute deviation if the MAD is zero, as M2). This way a volatile country is not flagged just
  for being volatile.
- **Forest:** one forest for all countries together (390 country-quarters on the reference data).
  It has `n_estimators` = **200** trees. Each tree uses `max_samples` = **256** points drawn at random
  and stops at depth ceil(log2(256)) = 8. At each cut a feature is chosen at random, and the cut value is
  drawn at random between that feature's smallest and largest value in the node.
  Path length h = depth reached + c(points left in the leaf), with c(n) = 2·(ln(n−1) + 0.5772) −
  2·(n−1)/n.
  **Score** s = 2^(−average h ÷ c(256)).
- **Implementation:** written in numpy only (no scikit-learn, decision D-067). The only random source
  is `numpy.random.default_rng(iforest.random_seed = 42)` and the draws always happen in the same order,
  so every run and every replay gives bit-for-bit the same scores. The seed is in `model_evidence`
  and in the evidence pack.
- **Alert:** when score > `score_threshold` = **0.70**. If `score_threshold` is left empty, the top
  `contamination` share (2%) of scores is flagged instead. Severity `severity` = **Low**. Control DT-01
  ("Unusual change"). Reason `UNUSUAL_COMBINATION`, anomaly code **AN03** (unusual value, decision
  D-067). The alert is placed on the series whose feature stands out most (largest |spreads|; `peer_dev`
  belongs to CREDIT). It therefore groups with any M2/M4 alert on the same series and quarter.
- **What the reviewer sees:** the score and limit; all four movements, each with its **usual range**
  (median ± `usual_range_spreads` = **2** robust spreads, about 95% of ordinary quarters) and its
  distance in spreads; which movement stands out most and how many are outside their usual range. The
  supporting observations are the usual quarters of that series, the other two series of the country
  and the peers' credit in the quarter and the quarter before. `reference_values.features` holds every
  number. The expected range is the previous value moved by the series' usual change ± 2 spreads.
- **Skipped (FR-DET-09):** a quarter with a missing feature is not scored and is logged, with the
  quarter and the missing feature. This includes the first quarter (2010-Q1), which has no previous
  quarter, so there are 6 log lines on the reference data. A country with fewer than `min_history` =
  **12** complete quarters is not scored. With fewer than 3 countries there is no peer feature, so M5 is
  skipped.
- **Calibration (reference data only):** with the threshold at 0.70, M5 raises **4 alerts**:
  FR.RATIO 2020-Q2 and ES.RATIO 2020-Q2 (COVID, already flagged by M2/M4), DE.CREDIT 2014-Q4 (already
  flagged), and ES.CREDIT 2012-Q4, a new group. In 2012-Q4 Spanish credit fell 4.5% with the ratio and
  the gap. M2/M4 cannot score that quarter because it falls in their first 12 quarters. The next score
  is 0.69, below the limit. With seeds 7 and 123 the same 4 country-quarters are the only ones above
  0.70, so the result does not depend on a lucky seed. Profile v1.1 on the test dataset: 3 M5 alerts
  (count only). The M0–M4 alerts are unchanged on both datasets.
- **Why the score limit is 0.70 (for the jury):**
  1. *What the score means.* s = 2^(−h̄ ÷ c(256)), where h̄ is the average number of cuts needed to
     isolate the quarter over the 200 trees and c(256) ≈ **10.2** is the average number of cuts expected for
     an ordinary point in a sample of 256. The formula maps the number of cuts to a score between 0 and 1:

     | Score | Average cuts to isolate | Reading |
     |---|---|---|
     | 0.50 | ≈ 10.2 (the norm) | ordinary quarter |
     | 0.60 | ≈ 7.5 | somewhat apart |
     | **0.70** | **≈ 5.3** | **isolated about twice as fast as an ordinary quarter** |
     | 0.80 | ≈ 3.3 | very isolated |
     | → 1 | → 0 | isolated almost at once |

     The authors of the method read the score the same way: close to 1 means anomaly, clearly below 0.5
     means normal, and all scores near 0.5 means no clear anomaly. In practice limits between 0.6 and
     0.7 are common.
  2. *Why 0.70 here.*
     - **Clear meaning:** "isolated in half the usual number of cuts" is easy to explain and defend.
     - **Few alerts:** about 1% of quarters on the reference data (4 of 390). M5 is extra evidence next
       to M1–M4, not the main method, so it must not flood the reviewer.
     - **Stable:** the same 4 quarters stay above the limit with seeds 42, 7 and 123.
     - **Fair:** calibrated on the reference data only, never on the positions of the hidden test errors
       (CLAUDE.md rule 3).
     - **Meaningful:** the flagged quarters make economic sense (COVID 2020-Q2 for France and Spain; the
       2012-Q4 Spanish credit fall).
  3. *What 0.70 is not.* The next score on the reference data is 0.69, so there is no natural gap in the
     scores at 0.70. The limit is a reasoned choice (the "twice as fast" rule, about 1% of alerts,
     stable across seeds), not a statistical guarantee. On other data it must be checked again. It is a
     profile setting (`detection.iforest.score_threshold`), changed only through a new profile version;
     if left empty, the top 2% of scores (`contamination`) are flagged instead.
- **Limits:** M5 does not say which number is off. It only says that the combination is rare. The
  usual ranges use the whole history, so one very large movement (COVID) widens them a little for every
  quarter. A one-off value can make two quarters unusual (the move and the move back); M5 does not
  merge them as M2 and M4 do. With only about 65 quarters per country, the score threshold is a judgement on
  one reference dataset. The scores depend on the seed and on the number of trees, but only slightly
  (about ±0.01 between seeds with 200 trees).

## 6. Grouping, follow-on alerts and ranking (FR-DET-08, decision D-006)
- **Follow-on alerts** (`aegis/detection/consolidate.py`): when M3 finds a temporary shift that moved
  back, the M2/M4 alerts in the opposite direction at the move-back quarter, and the DT-03 alert of the
  same country at that quarter, describe the end of the same episode. The same holds for the first
  quarter after a stale run (the "catch-up" move). These alerts are not raised separately; they are
  listed in the episode alert (`reference_values.also_flagged`, with method, reason, score and
  threshold) and a triggering factor says so. Nothing is lost from the evidence.
- **Groups:** all alerts on the same series and quarter form one group `G-<CTY>-<SERIES>-<PERIOD>`;
  each method's alert keeps its own evidence.
- **Rank:** by group severity (High 3, Medium 2, Low 1 from `ranking.severity_weight`), then by the
  largest normalised score (score ÷ threshold; data-quality alerts without a score count as 1.0),
  then by the number of methods agreeing, then by group ID (so ties are always broken the same way).
  Ranks run 1…n without gaps; every alert of a group carries the group's rank.

## 7. Fallback, determinism, model evidence
- **Fallback (FR-DET-09):** a series with too little history, a quarter without measurable spread, or
  a solver failure becomes a `skipped` entry `{method, series_id, reason}`; the other series and
  methods continue. An unexpected failure of one method or series never stops the run.
- **Determinism (FR-DET-10):** no random numbers in M1–M4; M5 uses only the profile seed, with draws
  always in the same order (section 5b). The processing order is fixed (sorted series), so
  the same input and profile give the same alert IDs and scores. Checked: two runs on the reference give
  byte-identical output. Runtime ≈ 1.5 s for 1,188 rows.
- **Model evidence:** for each method, `model_evidence` records method, name, version, all parameters
  (from the profile), history window and seed (`"not applicable"` for M1–M4, the profile seed for M5).
- **No external services, no scikit-learn:** M5 is written in numpy. scikit-learn is never imported
  (decisions D-014, D-067; checked by `tests/test_iforest.py`).

## 8. Calibration on the reference data (`data/reference/reference_v1.csv`, profile v1.0)

Alerts on the untouched reference data (2010-Q1 → 2026-Q2, 6 countries × 3 series, 1,188 values):

| Method | CREDIT | RATIO | GAP | Total |
|---|---|---|---|---|
| M1 DT-02 stale | 0 | 0 | 0 | 0 |
| M1 DT-03 cross-series | 0 | – | – | 0 |
| M2 robust z | 7 | 15 | 13 | 35 |
| M3 change-point | 0 | 0 | 4 | 4 |
| M4 peers | 3 | 10 | 9 | 22 |
| **Total** | 10 | 25 | 26 | **61** |

By series (M2 / M3 / M4): DE.CREDIT 1/0/0 · DE.RATIO 2/0/1 · DE.GAP 3/0/2 · ES.CREDIT 1/0/0 ·
ES.RATIO 3/0/2 · ES.GAP 2/1/1 · FR.CREDIT 1/0/1 · FR.RATIO 2/0/3 · FR.GAP 2/1/5 · GB.CREDIT 1/0/1 ·
GB.RATIO 1/0/0 · GB.GAP 1/0/0 · IT.CREDIT 0/0/1 · IT.RATIO 5/0/0 · IT.GAP 2/1/0 · US.CREDIT 3/0/0 ·
US.RATIO 2/0/4 · US.GAP 3/1/1.

- The official reference run `RUN-20261214-152919-reference-539c` reproduces these figures exactly:
  61 alerts in 44 groups (8 High groups, 36 Medium). 48 of the 61 alerts are in 2020–2021 (COVID: GDP
  collapse then rebound moves every ratio and gap); the 4 M3 alerts are all GAP in 2020-Q2.
  Others include 2014-Q4 (Germany: credit, ratio and gap all move; the cause still needs to be
  checked in the BIS source notes), 2016-Q1 (France) and 2025-Q1 (United Kingdom credit drop). These are expected to be genuine movements. Each one is explained in
  [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md).
- M2 counts (7/15/13) match the analysis (docs/01_ANALYSIS.md §6.2). No stale or cross-series alert,
  as required by FR-DET-01 and the 5.2% maximum implied GDP change.
- No method was skipped on the reference data.

**Own synthetic check (not the test set).** To check that each method reacts to the kind of problem it
is meant for, we copied the reference data and changed values at positions we chose at random
ourselves (spikes of 4–8 spreads, 4-quarter level changes of ±15–30%, values copied 2–4 times, credit
changed 8–12%), 30–60 cases per run. Result over several runs: stale and cross-series cases always
found with the right code; spikes found with AN03 in about 95% of cases; level shifts on CREDIT and
RATIO found with AN04, while level shifts on a GAP close to zero are only seen by M2/M4 or not at all
(see M3 limits). The sealed test register was not used for any of this.

## 9. Parameters (all from the profile; none in code)

| Setting | Value (v1.0) | Used by |
|---|---|---|
| `detection.rules.stale.min_identical` | 3 | DT-02 |
| `detection.rules.cross_series.max_implied_gdp_change_pct` | 6.0 | DT-03 |
| `detection.robust_z.window` / `min_history` | 20 / 12 | M2 |
| `detection.robust_z.threshold` / `high_if_score_at_least` | 3.5 / 7.0 | M2, M3 score scale, M3 GAP test |
| `detection.changepoint.algorithm` / `model` / `penalty` / `min_size` | pelt / l2 / 8.0 / 3 | M3 |
| `detection.changepoint.compare_quarters` / `min_relative_shift` / `min_duration_quarters` | 4 / 0.10 / 4 | M3 |
| `detection.peers.window` / `min_history` / `threshold` | 20 / 12 / 3.5 | M4 |
| `detection.*.severity` | Medium (DT-02, M4), High (DT-03, M3) | all |
| `ranking.severity_weight` | High 3, Medium 2, Low 1 | ranking |
| `explanation.history_quarters_shown` / `next_quarters_shown` | 4 / 1 | supporting observations |
| `detection.iforest.enabled` | false (v1.0) / **true (v1.1)** | M5 |
| `detection.iforest.feature_series` / `peer_series` | CREDIT, RATIO, GAP / CREDIT | M5 features |
| `detection.iforest.n_estimators` / `max_samples` / `random_seed` | 200 / 256 / 42 | M5 forest |
| `detection.iforest.score_threshold` / `contamination` | 0.70 / 0.02 (used only if no score threshold) | M5 alert |
| `detection.iforest.min_history` / `severity` / `usual_range_spreads` / `control_id` | 12 / Low / 2.0 / DT-01 | M5 |

Fixed parts of the method definitions (mathematical constants or rules written in the technical
design, not tuning knobs): 1.4826 (MAD to spread), √2 (spread of a two-quarter move), "half the shift"
hold rule of M3 (overridable by `changepoint.hold_fraction`), "majority of peers" for a peer median,
normalised score 1.0 for alerts without a score (INTERFACES §2). M5: Euler's constant 0.5772… in c(n),
tree depth limit ceil(log2(subsample)), and the score formula 2^(−h/c) (Liu et al. 2008). DT-03 uses the series named CREDIT
and RATIO (overridable by `cross_series.credit_series` / `ratio_series`).

## 10. Official results (test run, profile v1.0, no tuning)

Official runs: reference `RUN-20261214-152919-reference-539c`, test `RUN-20261214-152922-test-592b`.
The test run was frozen before it was compared with the sealed error register. We received only
results grouped by error type. No setting or code was changed after the comparison.

**Recall: 11 of 11 deliberate errors found.** Methods that flagged each type:

Note: the test set did not contain a level shift on a GAP series (decision D-016). M3 on GAP, which
uses its own test (section 4), was therefore not tested against the register.

| Error type | Found | Methods that flagged it | What each method contributed |
|---|---|---|---|
| Single-value spike or drop | 3/3 | M2, M4 (also M1) | M2 sees an unusual change for the series. M4 sees the country move unlike its peers. On a CREDIT or RATIO value, DT-03 also sees credit and ratio drift apart. |
| Sustained level shift | 2/2 | M3, M2, M4, M1 | M3 confirms a new level that lasted at least 4 quarters. M2/M4 flag the jump into it. DT-03 flags the credit/ratio mismatch. |
| Repeated (stale) value | 2/2 | M1 DT-02 | Only a rule can see this: copied values produce no unusual change. |
| Missing row | 1/1 | M0 (DQ-01) | Completeness check, reason `MISSING_PERIOD`. |
| Missing value | 1/1 | M0 (DQ-01) | Completeness check, reason `MISSING_VALUE`. |
| Cross-series inconsistency | 1/1 | M1 DT-03, M2, M4 | DT-03 sees implied GDP jump. M2/M4 see the unusual credit change. |
| Duplicate row | 1/1 | M0 (DQ-02) | Uniqueness check. |

Rules (M0, M1) and statistical methods (M2–M4) cover each other. No single method would have found
all 11 errors. Several types were flagged by more than one method, so those alerts ranked higher.

**Precision: 23 of 82 alerts (28.0%), 12 of 54 alert groups.** What this number means:
- The 59 alerts that match no deliberate error each have exactly the same alert ID as an alert on
  the untouched reference run. These are genuine movements in the real BIS data, mostly the 2020–2021
  COVID shock (see section 8 and `docs/REFERENCE_RUN_NOTES.md`). They are not caused by the injected
  changes, and a reviewer can recognise them from the reference run.
- All 22 alerts that are new in the test set match a deliberate error. Precision on what changed
  between the two datasets is therefore 100%.
- The low overall precision reflects the data: real data is "not clean", and the methods are meant
  to show unusual real movements for review. A higher threshold would hide them, and would also risk
  missing smaller errors. With only 11 deliberate errors, these figures are indicative and do not
  establish general performance.

**Limits still valid** (sections 2–5):
- A ±15–30% change of a GAP value close to zero cannot be detected as a level shift.
- M3 cannot confirm a shift that starts less than 4 quarters before the last quarter.
- M2 and M4 cannot score the first 12 quarters of each series.
- DT-02 misses a run of only 2 identical values, or a value refreshed with a tiny change.
- DT-03 cannot say which of credit or ratio is off.
- These results come from one test set with 11 errors. Other error sizes or positions could give
  different results.

## 11. Experimental model opinions (V2) – not detection methods

Added by the tech-writer on 16 December 2026 at the Lead's request. The model opinions of V2 are
**not** detection methods. They create no alert, change no score, rank, review, evidence rule or
evaluation, and are shown "for information only" (D-074, D-084). How AEGIS calls them, what it
sends and what it logs: [API.md](API.md) §14. Their limits: [LIMITATIONS.md](LIMITATIONS.md) §0.

### 11.1 Ministral: how it was trained

Source: the team's two Google Colab notebooks, now in this repository in
[models/training/](../models/training/) (`AEGIS_Ministral_8B_FineTuning_T4.ipynb` = data and
fine-tuning, `AEGIS_Export_Ollama_GGUF.ipynb` = merge and export; overview in
[models/training/README.md](../models/training/README.md)). They can be read and audited. They were
saved **without outputs**, so the results below (final loss 0.2274, 10 of 10) come from the team's
own runs on Colab and were not re-run here. Re-running needs a GPU on Colab (and a download of the
base model). AEGIS itself never runs them: the model is served by Ollama and called as an API.

- **Base model:** `mistralai/Ministral-3-8B-Instruct-2512`, an 8-billion-parameter language model
  (a model that reads and writes text).
- **Fine-tuning:** LoRA (low-rank adaptation: a small set of extra weights trained on top of the
  frozen base model), rank r = 64, alpha = 64, BF16 precision, on one Colab A100 GPU, 4 epochs
  (4 passes over the training data), with the Unsloth and TRL libraries.
- **Training data:** 744 **synthetic** examples, written for training, not taken from real cases:
  31 controls × 24 phrasings each (12 in French + 12 in English), including hard cases that sit
  between two close controls. Split 85 % training / 15 % validation. Final training loss 0.2274.
- **Check after training:** 10 of 10 correct on 10 unseen hard cases. This is a small benchmark;
  it does not measure accuracy on AEGIS alerts.
- **Served as:** the fine-tuned weights were merged into the base model and exported to GGUF
  Q4_K_M (a compressed 4-bit format, about 4.9 GB), served by Ollama (a program that runs language
  models) on the team's GPU server as `aegis-ministral:v2`, temperature 0 (the most likely answer
  every time).
- **Instructions (system prompts):** a French one and an English one, both from training. The
  server's model file uses the French one. When the screen is in English, AEGIS sends the English
  one with the question, exactly as used in training (D-087, `config/model_service_settings_v1.4.yaml`).

**What its answer is.** The model **sorts the case into one of 31 controls**. The "explanation" and
"next step" it writes are the control's standard definition, an illustrative example and a standard
action, as in its training table. They are **not specific to the alert**. The illustrative example
is why the screen shows an "invented example" apart from the rest of the answer: it is not about
the alert being reviewed. 9 of the 31 controls (HR-01..03, FIN-01..03, REG-01..03) are outside
AEGIS; an answer naming one of them does not fit BIS credit data.
