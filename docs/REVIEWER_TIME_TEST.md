# AEGIS – Reviewer-time test: protocol and results

SRS FR-UI-08, FR-EVAL-05 · brief §7.3 · owner: tech-writer · 14 December 2026, updated 15 December 2026 (participant = signed-in email, D-065/D-069; new official validation check)

> **Status on 15 December 2026: no real human session has happened yet. No human timings exist.**
> Only an **automated tool rehearsal** was run (section 5). It shows that the tool works. It does **not** measure reviewer time and supports **no time-saving claim**.
> The team must still run the real session (section 3) and fill in the tables of section 6 before submission.

## 1. Purpose

The test checks whether the AEGIS alert format helps a reviewer decide faster without changing the decisions. A **reviewer** looks at the same alerts in two formats and gives each alert one review status:

- **Format A – bare list:** series, quarter and score only (what a simple threshold report gives).
- **Format B – AEGIS explained alerts:** the ranked alerts with reason code, severity, plain summary, triggering factors, chart and supporting values.

Statuses (brief §5.3): Confirmed anomaly, Expected movement, False positive, Deferred. ("New" is not a decision.)

## 2. Protocol

| Item | Rule | Where it is set or recorded |
|---|---|---|
| Run | The official validation (test) check `RUN-20261215-145950-test-4bf3` (profile v1.1, 85 alerts in 55 groups). The rehearsal of section 5 used the previous official test run `RUN-20261214-152922-test-592b`; use the same check for every real reviewer | Session file `run_id` |
| Number of alerts | 10 to 20 (default 12); one alert per alert group, so the same observation is not shown twice | [config/reviewer_time_test_v1.0.yaml](../config/reviewer_time_test_v1.0.yaml) |
| Choice of alerts | "Automatic": a reproducible random choice using the profile seed (42), so every reviewer gets the **same** alerts. "Choose them" is also possible | Session `selection` |
| Same alerts in both formats | Yes: each reviewer decides every chosen alert once in A and once in B | `alert_ids` |
| Order of formats | **AB** (A then B) or **BA** (B then A). Half of the reviewers start with A, half with B | Session `format_order`; each decision has `position` first/second |
| Display order | Format A sorted by series and quarter; format B in AEGIS rank order | [aegis/evaluation/reviewer_time.py](../aegis/evaluation/reviewer_time.py) `session_alerts` |
| Timer | Starts when the alert appears, stops at "Record and next". Seconds are saved per decision | Decision `seconds`, `started_at`, `ended_at` |
| Skip | "Skip (cannot decide)" records nothing; the alert counts as unresolved | – |
| Participant | The **signed-in person**: the session's `reviewer_id` is the email typed at sign-in; there is no name field. Only that person can record the session's decisions (another signed-in person gets "This timing session belongs to another person…") | Session `reviewer_id` |
| Label | Every session is labelled **REAL** (a real reviewer; "Real test" in the app) or **REHEARSAL** (a try-out; "Rehearsal" in the app). Results are always shown per label | Session and decision `label` |
| Storage | `reviewer_time/sessions/<session_id>.json` (written once) and `reviewer_time/decisions/<session_id>.jsonl` (append-only; a repeated decision gets a new version, the latest counts) | [docs/DECISIONS.md](DECISIONS.md) D-030 |

Reviewers: at least 2 people, ideally 4 or more, not involved in building the detection. They should know the review statuses (one-minute briefing with [GLOSSARY.md](GLOSSARY.md)) but should not see the error register or the evaluation results.

## 3. How to run the real session (app, page "Reviewer timing test")

1. Start the app: double-click `run_app.bat`; the browser opens <http://localhost:8501>.
2. The reviewer **signs in with their own work email** (if someone else is signed in, click the email in the top bar → **Sign out** first). In the top bar ("You are:"), choose the role **Reviewer**.
3. In the menu, under "More", open **Reviewer timing test** (classic app: page 6 Reviewer time test).
4. In "Set up a test":
   - **Check to use**: the official validation check **`RUN-20261215-145950-test-4bf3`** ("Validation data (known issues) · 15 Dec … · 85 alerts"; in the v1 app: "Practice data · 15 Dec …").
   - **Number of alerts**: 12 (keep the same number for every reviewer). AEGIS picks the alerts, one per number, the same way for everyone.
   - **Reviewer**: nothing to type. The page shows "Recorded as <email>" – check it is the reviewer's own email.
   - **Order of the two formats**: reviewer 1 → **A first, then B**, reviewer 2 → **B first, then A**, and so on (alternate).
   - **Is this a real test or a rehearsal?**: **Real test** (not Rehearsal).
5. Click **Set up and begin →**, then **Start Format A** (or B, per the order). The clock starts when an alert appears and stops when the reviewer chooses one of the 4 answers under "What do you think it is?" (Real problem, Normal movement, False alarm, Decide later). The next alert follows. Do not discuss alerts with other reviewers during the test.
6. After both formats, the page shows the results of the session. Click **Download the results (Markdown)** and keep the file. Then **Sign out** before the next reviewer sits down.
7. When all reviewers are done, in "All sessions together" choose **Real test** and download the combined results.
8. Or from the command line: `.venv\Scripts\python -m aegis reviewer-time` (all sessions) or `--session <session_id>`. Copy the numbers into section 6.

Tip: do a short try-out in a **Rehearsal** session first so reviewers know the buttons; only Real test sessions count. The AI suggestion is not part of the timing screens: the test measures the two alert formats only.

## 4. How the results are computed

Code: `summarize()` in [aegis/evaluation/reviewer_time.py](../aegis/evaluation/reviewer_time.py). Only the latest decision per alert and format counts.

- **Median decision time per format:** all recorded seconds of that format (all selected sessions together) are sorted; the median is the middle value, or the average of the two middle values if the count is even (brief §7.3). The mean is also shown.
- **Median when seen first:** the same, using only decisions made in the format the reviewer saw *first*. This removes the learning effect (see section 7).
- **Time difference:** 100 × (median A − median B) ÷ median A. Positive = format B faster. It is reported only from recorded times; with no real sessions the tool says "Not measured yet: no time saving can be claimed".
- **Agreement %:** for each reviewer and alert decided in both formats, does the status in A equal the status in B? Agreement = same ÷ pairs compared. Disagreements are listed. **Agreement does not prove that a decision is correct.**
- **Unresolved:** (alert, format) slots without a decision (skipped or not reached) plus decisions with status Deferred. An alert deferred in both formats counts twice.
- **Order effect:** medians by order (AB vs BA) and when seen first.

## 5. Tool rehearsal (automated, 14 December 2026) – NOT a human measurement

Purpose: prove that the tool creates sessions, records timed decisions, and computes medians, agreement and unresolved alerts ([docs/DECISIONS.md](DECISIONS.md) D-035).

- Sessions `RT-20261214-153039-scriptrehearsal1-87ff` (order AB) and `RT-20261214-153041-scriptrehearsal2-5e2d` (order BA), 12 alerts each, from the official test run `RUN-20261214-152922-test-592b`. Label: **rehearsal**.
- The 48 decisions were made by a **script**, not a person: in format A the rule used the quarter only, in format B the reason code and the quarter. The seconds are the computer's processing time.
- Files: [reviewer_time/REHEARSAL_SUMMARY.md](../reviewer_time/REHEARSAL_SUMMARY.md), `reviewer_time/sessions/`, `reviewer_time/decisions/`.

**Data: REHEARSAL data – not a measurement with real reviewers.** Sessions 2, "reviewers" 2 (scripts), decisions 48.

| Measure | Format A (bare list) | Format B (explained, ranked) |
|---|---|---|
| Decisions | 24 | 24 |
| Median seconds per decision | 0.0 (machine time) | 0.0 (machine time) |
| Median when seen first | 0.0 | 0.0 |

- Agreement between formats: 91.7% over 24 pairs (a property of the two scripted rules, not of human judgement).
- Unresolved: 22 (0 without decision, 22 Deferred).
- Time: **Not measured yet: no time saving can be claimed.**

What the rehearsal shows: the tool works end to end (session creation with both orders, timed decisions, append-only storage, labels, medians, agreement, unresolved count, Markdown export). What it does **not** show: anything about how long humans take, or whether format B helps.

## 6. Results of the real session – TO BE FILLED BY THE TEAM

> Fill in after the real session. Until then this section is empty on purpose. Do not copy rehearsal numbers here.

Session details:

| Session ID | Reviewer (signed-in email) | Order | Label | Alerts | Date |
|---|---|---|---|---|---|
| | | AB | real | 12 | |
| | | BA | real | 12 | |
| | | | real | | |
| | | | real | | |

Main results (all REAL sessions):

| Measure | Format A (bare list) | Format B (explained, ranked) |
|---|---|---|
| Decisions | | |
| Median seconds per decision | | |
| Mean seconds per decision | | |
| Median when seen first | | |
| Median, order AB | | |
| Median, order BA | | |

| Measure | Value |
|---|---|
| Time difference B vs A (%) | |
| Agreement between formats (%) and pairs compared | |
| Unresolved (without decision / Deferred) | |
| Disagreements (alert, status A, status B) | |

Conclusion (one or two sentences, only what the numbers support): _to be written._

## 7. Limitations of the test

- **Learning effect.** Each reviewer sees the same alert twice. The second format benefits from the first look, so it tends to be faster. Mitigation: alternate AB and BA and compare "median when seen first". With few reviewers this does not remove the effect.
- **Small sample.** 10–20 alerts and a few reviewers give a rough indication, not a statistically reliable result.
- **Reviewers are not production reviewers.** Classmates or jury members are not SG business reviewers; their speed and decisions may differ.
- **Agreement is not correctness.** Two formats can agree on a wrong status. Correctness is measured separately by the evaluation against the error register.
- **Format B shows more text.** Reading the explanation takes time; format B may be slower but lead to better-founded decisions. The test measures time and agreement only.
- **Same alert set.** The automatic choice uses the profile seed, so every reviewer sees the same alerts; results apply to that set only.
- **Timer.** The timer measures from display to click, including any interruption. Very long times (> 3,600 s) are refused.
- **Identity.** The participant is the email typed at sign-in; nothing checks that it belongs to the person at the keyboard (identification, not authentication; [LIMITATIONS.md](LIMITATIONS.md) §7.3). The person running the session should check it.
- **Time savings are claimed only if measured** in REAL sessions and supported by the numbers above (brief §7.3, §8).
