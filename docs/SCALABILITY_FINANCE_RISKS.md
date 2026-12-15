# AEGIS – Scaling up: cost and risks

Owner: QA and automation (person 5) · 15 December 2026 · Branch `scalabilite-financiere-et-risques` · Status: **analysis and proposal. Nothing on this page is built or tested in v1, apart from the measured facts it quotes.**

This page answers one question: **what would it cost, and what could go wrong, if AEGIS grew from today's single dataset to many production lines?** It is mostly about money, because that is what decides whether a rollout goes ahead.

How to read the numbers. Each one has one of three tags:
- **measured**: taken from the v1 official runs or from a file in this repository;
- **price**: a public list price;
- **assumption**: a team estimate, not measured, to confirm with SG GSC before any decision.

All of them are in one file, [config/scalability_cost_model_v1.0.yaml](../config/scalability_cost_model_v1.0.yaml). The tables below are produced by [scripts/scalability_cost_model.py](../scripts/scalability_cost_model.py) from that file (section 9). The brief asks teams to "distinguish a tested result from a proposed benefit" (§8). Here, every benefit is a **proposed** benefit.

## 1. Key findings

1. **The machine is not the cost.** One check of 1,188 rows takes about 2 seconds and leaves 1.2 MB of evidence (measured). At 200 production lines, that is about 2 hours of computer time and 280 GB of evidence per month. Hosting, storage and the AI suggestion together stay under 3,000 € a month.
2. **People are the cost, and they grow with the number of alerts.** Reviewing alerts costs about 36,000 € a month for a department of 20 lines and 180,000 € for the group. That needs 6 and 29 full-time reviewers, at 4 minutes per alert (assumption). This cost does not grow with the number of datasets. It grows with **alerts per run × minutes per alert**.
3. **Precision is therefore the main financial lever.** On the practice data, 25 of the 85 alerts (29%) match a planted error (measured). The other alerts are not all useless: some are real unusual movements. But every extra alert costs reviewer time. Halving the alerts per run saves as much as halving the review time.
4. **Onboarding new datasets is the largest one-off cost.** Making AEGIS a shared service costs about 75 person-days. Adding a use case costs about 10 person-days each (assumption, the ~20% specific part of the Project Management 80/20 target). For 199 extra datasets, that is about 2,000 person-days (1.3 M€). Reuse, not hosting, decides the rollout budget.
5. **The pay-back rests on one unmeasured number:** the time saved on collecting evidence by hand (45 minutes per run, assumption). With that value, a department pays back in about 19 months and the group in about 11. At 15 minutes per run, it takes 55 years for a department and 4 years for the group. **Measure it before promising any saving.**

## 2. What scales well and what does not (today's v1)

| Part | Scales well? | Why it matters for cost | Source |
|---|---|---|---|
| Detection and evidence | Yes | About 2 s and 1.2 MB per check of 1,188 rows; settings are in files, so a new dataset needs a profile, not new code | measured (run.json, run folders) |
| Evidence storage | Yes | Grows linearly; even 5 years for 200 lines stays under 300 GB | measured × assumption |
| AI suggestion | Yes, if the model is chosen well | Cost per call is between 0.1 and 3 cents depending on the model; caching and overnight batches can halve it | price |
| Running on one PC, one user | **No** | No multi-user locking; background jobs are lost if the server stops; files instead of a database ([LIMITATIONS.md](LIMITATIONS.md) §7.1) | v1 limitation |
| Sign-in and approvals | **No** | Email identification only, no company sign-on, no real four-eyes approval of settings changes ([LIMITATIONS.md](LIMITATIONS.md) §7.3) | v1 limitation |
| Detection tuned on one dataset | **Unknown** | Thresholds are global; another dataset may give many more alerts, so more reviewer time ([METHODS.md](METHODS.md)) | v1 limitation |
| Human review | **No, linear** | Every alert needs a person; review hours grow with alerts | brief §5.3 |

## 3. Scenarios

| Scenario | Production lines | Checks per line per month | Alerts per check | AI model |
|---|---|---|---|---|
| Pilot (today's scope) | 1 (BIS credit) | 4 | 65 (measured) | Claude Opus 5.5 |
| Department | 20 | 20 (each business day) | 30 (after tuning, assumption) | Claude Sonnet 5.5 |
| Group | 200 | 20 | 15 (after tuning, assumption) | Claude Haiku 5.5 |

The pilot is AEGIS as it is today. The department and group scenarios need the one-off work of section 4.3 first: a shared service, company sign-on and a database.

## 4. Results

### 4.1 Volume and running cost per month

| | Pilot | Department | Group |
|---|---|---|---|
| Checks (runs) | 4 | 400 | 4 000 |
| Alerts to review | 260 | 12 000 | 60 000 |
| Computer time (hours) | 0.00 | 0.22 | 2.22 |
| Review time (hours) | 17 | 800 | 4 000 |
| Reviewers needed (full-time) | 0.1 | 5.7 | 28.6 |
| Evidence kept after 5 years (GB) | 0.3 | 28.1 | 281.2 |
| Hosting | 0 € | 400 € | 2 500 € |
| Evidence storage | 0 € | 1 € | 14 € |
| AI suggestion | 4 € | 86 € | 13 € |
| Run and maintain (people) | 750 € | 3 750 € | 15 000 € |
| **Total running cost of AEGIS** | **754 €** | **4 238 €** | **17 527 €** |
| Running cost per check | 188 € | 10.59 € | 4.38 € |

**Economies of scale.** The cost per check falls from 188 € to 4 €, because a fixed maintenance team is shared over more checks. More than 85% of the running cost is people who maintain the tool, not technology.

### 4.2 People cost of reviewing alerts

| | Pilot | Department | Group |
|---|---|---|---|
| Review cost per month | 780 € | 36 000 € | 180 000 € |

This cost exists with or without AEGIS, because alerts have to be checked by a person (brief §5.3). It is shown separately because it is **8 to 10 times the running cost** of AEGIS at department and group scale and grows with every extra alert. AEGIS can reduce it through better ranking and explanations, but only the reviewer-time test can show by how much ([REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md), not done with real reviewers yet).

### 4.3 One-off cost and proposed pay-back

| | Pilot | Department | Group |
|---|---|---|---|
| One-off work (person-days) | 0 | 265 | 2 065 |
| One-off cost (650 €/day) | 0 € | 172 250 € | 1 342 250 € |
| Manual evidence work avoided per month (**proposed**) | 135 € | 13 500 € | 135 000 € |
| Net effect per month (avoided – running cost) | –619 € | 9 262 € | 117 473 € |
| Pay-back (months) | never | 18.6 | 11.4 |

The one-off work is:
- a shared service: 60 days (company sign-on, a database instead of files, background jobs that survive restarts, multi-user locking);
- a security, data-protection and model-risk review: 15 days;
- 10 days per new use case.

**The pilot never pays back on its own.** It is not meant to: its job is to prove that detection works, evidence is complete and replays are identical. It has done that on v1 (11 of 11 planted errors found, evidence 100% complete, replay identical: [qa/FINAL_QA_REPORT.md](../qa/FINAL_QA_REPORT.md)).

### 4.4 Sensitivity: which assumption matters

Total running cost / review cost / pay-back in months, one assumption changed at a time:

| Change | Pilot | Department | Group |
|---|---|---|---|
| Base case | 754 € / 780 € / never | 4 238 € / 36 000 € / 18.6 | 17 527 € / 180 000 € / 11.4 |
| Review takes 2 min per alert instead of 4 | 754 € / 390 € / never | 4 238 € / 18 000 € / 18.6 | 17 527 € / 90 000 € / 11.4 |
| Review takes 8 min per alert | 754 € / 1 560 € / never | 4 238 € / 72 000 € / 18.6 | 17 527 € / 360 000 € / 11.4 |
| Alerts per check doubled (no tuning) | 758 € / 1 560 € / never | 4 324 € / 72 000 € / 18.8 | 17 540 € / 360 000 € / 11.4 |
| AI on every alert with Opus 5.5 | 758 € / 780 € / never | 4 497 € / 36 000 € / 19.1 | 19 242 € / 180 000 € / 11.6 |
| Manual evidence takes 15 min per check, not 45 | 754 € / 780 € / never | 4 238 € / 36 000 € / 657.0 | 17 527 € / 180 000 € / 48.9 |

What this shows:
- **The AI model choice hardly matters.** Using the most expensive model on every alert adds under 2,000 € a month at group scale.
- **Alerts per check and minutes per alert drive the review cost.** Each one doubles the review cost when it doubles.
- **The manual-evidence time drives the pay-back.** It is the first number to measure.

## 5. Levers to keep scaling affordable

| Lever | Effect | Status in v1 |
|---|---|---|
| Thresholds per country or series, recalibrated from reviewer feedback | Fewer alerts per check → less review time | Proposed ([ROADMAP_V2.md](ROADMAP_V2.md) §4); feedback already saved in `feedback.csv` |
| Ranking: review High first, sample Low | Reviewers spend time where the risk is | Ranking and severity exist; sampling rule not defined |
| Reuse: a new dataset = a new profile and catalogue version, no new code | Keeps onboarding near 10 days per use case | Built: settings only in config files ([README.md](../README.md) §9) |
| Cheaper AI model, prompt caching, overnight batch suggestions (–50%) | Cuts the AI cost, which is already small | Model is a setting in `config/ai_assist_settings_v1.0.yaml`; caching and batch not built |
| Local AI model for internal data | Needed as soon as data is not public; adds a server with a graphics card (GPU) to the budget | Placeholder `provider: local` ([ROADMAP_V2.md](ROADMAP_V2.md) §1) |
| Storage tiers: recent evidence on fast storage, older evidence archived | Keeps 5-year retention cheap | Retention is a setting (`evidence.retention_years`, assumption A1) |
| Shared service only when more than a few lines | Avoids 75 days of one-off work too early | Decision for SG GSC ([LIMITATIONS.md](LIMITATIONS.md) §8, question 4) |

## 6. Risk register

Scales:
- **Likelihood** (L) and **impact** (I) go from 1 (low) to 3 (high). **Score** = L × I, so 6 or more means act before rollout.
- **Owner** uses the roles of the brief (§2.2).
- **Early warning** is the number to watch.

| ID | Area | Risk | L | I | Score | What reduces it | Existing control in AEGIS | Owner | Early warning |
|---|---|---|---|---|---|---|---|---|---|
| R-01 | Financial | Too many alerts on new datasets: review cost grows faster than planned | 3 | 3 | **9** | Tune thresholds per dataset before go-live; pilot each new line for 1 month; cap alerts per check | DT-01…DT-04 thresholds in the profile; governed changes (FR-GOV-03) | Control owner | Alerts per check above plan; share of "False positive" decisions |
| R-02 | Financial | The saving on manual evidence is smaller than assumed: no pay-back | 2 | 3 | **6** | Measure today's manual time on 3 real production lines before the business case | – (not measurable in AEGIS) | Project sponsor | Measured minutes per check below 30 |
| R-03 | Financial | Onboarding costs more than 10 days per use case (data harder to map than BIS) | 2 | 3 | **6** | Onboarding checklist, a fixed tidy data format, reuse rate measured per wave | Tidy format (docs/INTERFACES.md), profile and catalogue versions | Project manager | Person-days per onboarding; share of code changes vs settings |
| R-04 | Financial | AI price or exchange rate changes | 2 | 1 | 2 | Model is a setting; budget alert; local model option | `ai_assist_settings` (model, provider, off switch) | IT / MPIT | Monthly AI bill vs budget |
| R-05 | Operational | Shared use on v1 architecture: decisions overwritten, checks lost after a restart | 3 | 3 | **9** | Do the shared-service work (database, job store, locking) **before** a second team uses it | Nothing is overwritten (versions); a lost check stays RUNNING and is visible | IT / MPIT | Number of users per run; RUNNING checks older than 1 hour |
| R-06 | Operational | Reviewers cannot keep up: backlog of "New" or "Deferred" alerts | 2 | 3 | **6** | Size the review team from section 4.2; escalate Deferred after the set days | RV-01/RV-02 controls; `review.deferred_escalation_days` setting; undecided count on Close review | Business reviewer lead | Undecided alerts at Close review; Deferred older than the limit |
| R-07 | Model | Detection misses real issues on new data (methods tuned on BIS credit) | 2 | 3 | **6** | Repeat the practice test (planted errors, sealed answers) for each new dataset before go-live | Freeze → evaluate procedure; sealed register; found/missed report | Model or data specialist | Recall on the practice test below 9 of 11 |
| R-08 | Model | Reviewers accept the AI suggestion without thinking (automation bias) | 2 | 2 | 4 | Train reviewers; keep "AI suggestion – you decide"; watch the share accepted unchanged | RV-03 accepted-proposal check (alert at 80%); AI log in evidence | Control owner | Share of AI suggestions accepted unchanged |
| R-09 | Compliance | Internal (non-public) data sent to an external AI service | 2 | 3 | **6** | Switch the AI off or to a local model before any internal data; data-protection review | `provider: off`; AI off in public mode; only one alert's data is sent | Data protection officer | Any dataset not tagged public with `provider: anthropic` |
| R-10 | Compliance | Evidence kept longer or shorter than the bank's retention rule | 2 | 2 | 4 | Confirm the retention period (assumption A1 = 5 years) with SG GSC | `evidence.retention_years` setting; nothing is deleted by AEGIS | Internal auditor | Retention not confirmed by go-live |
| R-11 | Security | Weak sign-in: anyone with the link can record decisions | 3 | 3 | **9** | Company sign-on and roles before shared use; local-only until then | Localhost only (D-05); passcode and masking in public mode | IT security | Shared use requested before sign-on |
| R-12 | Security | Model files from outside run code when loaded (`.joblib`) | 1 | 3 | 3 | Rebuild or check files before use; never load unknown files | Model pack kept out of v1 (D-072) | IT security | A new model file proposed |
| R-13 | People | Key-person dependency: only the datathon team knows the code | 3 | 2 | **6** | Hand-over sessions, documented run book, 2 named maintainers | More than 700 automated tests, full docs (README, METHODS, API) | Project sponsor | Fewer than 2 people able to release a fix |
| R-14 | Technology | Windows blocks a library (scikit-learn), so M5 is not available on some PCs | 2 | 1 | 2 | Run on a managed server, not on user PCs | M5 off by default on blocked PCs; setup.bat warns (D-014) | IT / MPIT | Setup warning on a user PC |
| R-15 | Vendor | Dependence on one AI provider and on free libraries | 1 | 2 | 2 | Provider is a setting; libraries pinned in requirements.txt; AEGIS works with the AI off | Pinned versions (NFR-03); AI optional | IT / MPIT | Provider terms or price change |

**Top risks before any rollout (score 9):** R-01 too many alerts, R-05 shared use on the v1 architecture, R-11 weak sign-in. R-05 and R-11 are solved by the one-off shared-service work (section 4.3). R-01 needs tuning per dataset and should be measured line by line.

## 7. Numbers to watch every month (key risk indicators)

| Indicator | Where it comes from | Alert level (proposal) |
|---|---|---|
| Alerts per check, per dataset | `stage4_alerts.json` of each run | Above the planned value of the scenario |
| Share of "False positive" decisions | `reviews.jsonl` | Above 50% over a month |
| Undecided or Deferred alerts at Close review | Close review count, RV-02 | Any Deferred older than `review.deferred_escalation_days` |
| Median review minutes per alert | Reviewer-time tool | Above 4 min (the budget assumption) |
| Share of AI suggestions accepted unchanged | RV-03 panel, `ai_suggestions.jsonl` | 80% (setting `rv03_accept_unchanged_threshold_pct`) |
| Evidence completion | `completeness.json` | Below 100% on any run |
| AI cost per month | AI provider bill, `usage` field in `ai_suggestions.jsonl` | Above budget |

## 8. Decisions needed from SG GSC

1. Measure the time spent today collecting evidence by hand for one run, on 3 real production lines. This decides the pay-back (R-02).
2. Run the reviewer-time test with real reviewers. It replaces the 4-minute assumption (R-01, R-06).
3. Choose between a local tool per team and one shared service. A shared service needs the 75 days of one-off work first (R-05, R-11).
4. Give the policy for AI on internal data: off, local model, or approved external service (R-09).
5. Confirm the evidence retention period (R-10).

## 9. Limits of this analysis and how to reproduce it

- Most inputs are **assumptions**. The script shows how the result moves when they change, but it does not make them true.
- Run time and evidence size are measured on 1,188 rows only. Larger datasets were not tested: run a load test before the department scenario.
- The cost of a local AI model (graphics-card server) and of the company's internal recharge prices are not included.
- Reviewer cost uses one hourly rate for every country and role.

To reproduce the tables, or try other values (edit the YAML file, never the script):

```
.venv\Scripts\python scripts\scalability_cost_model.py           # tables as on this page
.venv\Scripts\python scripts\scalability_cost_model.py --json    # raw figures
.venv\Scripts\python -m pytest -q tests/test_scalability_cost_model.py
```

The tests recompute the formulas from the config file. They also check that the "measured" values still match the v1 official runs: alert counts, precision and evidence size.
