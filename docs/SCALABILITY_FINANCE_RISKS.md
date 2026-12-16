# AEGIS – Scaling up: cost and risks

Owner: QA and automation (person 5) · 15 December 2026 · Branch `scalabilite-financiere-et-risques` · Status: **analysis and proposal. Nothing on this page is built or tested in v1, apart from the measured facts it quotes.** · **V2 update added on 15 December 2026: see [V2 update](#v2-update-15-december-2026); the original sections 1–9 are unchanged.**

This page answers one question: **what would it cost, and what could go wrong, if AEGIS grew from today's single dataset to many production lines?** It is mostly about money, because that is what decides whether a rollout goes ahead.

How to read the numbers. Each one has one of three tags:
- **measured**: taken from the v1 official runs or from a file in this repository;
- **price**: a public list price;
- **assumption**: a team estimate, not measured, to confirm with SG GSC before any decision.

All of them are in one file, [config/scalability_cost_model_v1.0.yaml](../config/scalability_cost_model_v1.0.yaml). The tables below are produced by [scripts/scalability_cost_model.py](../scripts/scalability_cost_model.py) from that file (section 9). The brief asks teams to "distinguish a tested result from a proposed benefit" (§8). Here, every benefit is a **proposed** benefit.

## V2 update (15 December 2026)

> **Credit.** Sections 1 to 9 below are the original analysis by **Ann Yebe Ollomo** (QA and automation, person 5), written from v1 and merged into branch `v2` as commit `40c7f53`. They are **kept unchanged**. This section only adds what V2 changes. It was written by the tech-writer at the Lead's request. The cost model, the formulas and the method are Ann's. V2 only changes the input values: a new settings file, [config/scalability_cost_model_v1.1.yaml](../config/scalability_cost_model_v1.1.yaml). Version 1.0 is kept, and the script is unchanged.

### V2.1 What changed in the inputs

| Input | v1.0 (sections 1–9) | V2 (settings v1.1) | Tag |
|---|---|---|---|
| AI suggestion (Claude through the Anthropic API) | 4 € / 86 € / 13 € a month | **0 €**: the assistant is removed, and AEGIS calls no external AI provider (D-075) | measured (code) |
| Team's own model service (experimental model opinion, D-074) | – | **One GPU server**: the team's OVH VPS with one NVIDIA Tesla T4. **400 € a month, a placeholder** of the order of a public list price for a cloud GPU server with one T4. **The real price is to confirm with the team.** It is added to "Hosting" in every scenario | **assumption** |
| Hosting of the app, pilot | 0 € (an existing PC) | **0 €**: Render free (Frankfurt) + Neon free Postgres (Frankfurt), live at <https://aegis-v2-vys8.onrender.com> (D-082, D-083) | measured (today's deployment) + price |
| Hosting, department / group | 400 € / 2,500 € | 800 € / 2,900 € (the same assumptions + the GPU server) | assumption |
| Time per check | 2 s on the team PC | 2 s kept for the model. **23.6 s on Render free**, measured live (replay 14.1 s; one model opinion 1.6 s round trip) | measured ([qa/live_render_run1.txt](../qa/live_render_run1.txt)) |
| Model service time per call | – | plausibility 77 ms, volume 15 ms, controls 185 ms | measured ([API.md](API.md) §14) |
| Free storage | – | **Neon free = 1 GB** | price / limit |

Why "Hosting" holds the GPU server: the script has one hosting line per scenario and no separate line for a model service. Rather than change the teammate's script, v1.1 adds the GPU server into `hosting_eur_per_month` and shows the breakdown in the settings comments. A test checks that the pilot hosting equals Render + Neon + GPU server (`tests/test_scalability_cost_model.py::test_v11_no_external_ai_and_hosting_includes_the_gpu_server`).

### V2.2 Results with the V2 settings

Produced by `.venv\Scripts\python scripts\scalability_cost_model.py --config config\scalability_cost_model_v1.1.yaml`. Amounts are per month in EUR. The v1.0 figure is in brackets where it changed.

| | Pilot | Department | Group |
|---|---|---|---|
| Checks (runs) | 4 | 400 | 4 000 |
| Alerts to review | 260 | 12 000 | 60 000 |
| Computer time, team PC speed (hours) | 0.00 | 0.22 | 2.22 |
| Computer time, Render free speed (23.6 s per check) | 94 s | 2.6 h | 26 h |
| Review time (hours) | 17 | 800 | 4 000 |
| Reviewers needed (full-time) | 0.1 | 5.7 | 28.6 |
| Evidence kept after 5 years (GB) | 0.3 (fits Neon free, 1 GB) | 28.1 (paid storage needed) | 281.2 |
| Hosting (incl. GPU server) | 400 € (0 €) | 800 € (400 €) | 2 900 € (2 500 €) |
| Evidence storage | 0 € | 1 € | 14 € |
| AI suggestion | **0 €** (4 €) | **0 €** (86 €) | **0 €** (13 €) |
| Run and maintain (people) | 750 € | 3 750 € | 15 000 € |
| **Total running cost of AEGIS** | **1 150 €** (754 €) | **4 551 €** (4 238 €) | **17 914 €** (17 527 €) |
| Running cost per check | 287.50 € (188 €) | 11.38 € (10.59 €) | 4.48 € (4.38 €) |
| Review cost (people) | 780 € | 36 000 € | 180 000 € |
| One-off cost | 0 € | 172 250 € | 1 342 250 € |
| Manual evidence work avoided (**proposed**, assumption) | 135 € | 13 500 € | 135 000 € |
| Net effect per month | –1 015 € (–619 €) | 8 949 € (9 262 €) | 117 086 € (117 473 €) |
| Pay-back (months) | never | **19.2** (18.6) | **11.5** (11.4) |

Sensitivity (total running cost / review cost / pay-back in months):

| Change | Pilot | Department | Group |
|---|---|---|---|
| Base case | 1 150 € / 780 € / never | 4 551 € / 36 000 € / 19.2 | 17 914 € / 180 000 € / 11.5 |
| Review takes 2 min per alert instead of 4 | 1 150 € / 390 € / never | 4 551 € / 18 000 € / 19.2 | 17 914 € / 90 000 € / 11.5 |
| Review takes 8 min per alert | 1 150 € / 1 560 € / never | 4 551 € / 72 000 € / 19.2 | 17 914 € / 360 000 € / 11.5 |
| Alerts per check doubled (no tuning) | 1 150 € / 1 560 € / never | 4 551 € / 72 000 € / 19.2 | 17 914 € / 360 000 € / 11.5 |
| Hosting doubled (app hosting + GPU server, e.g. a second server for availability) – *new in V2* | 1 550 € / 780 € / never | 5 351 € / 36 000 € / 21.1 | 20 814 € / 180 000 € / 11.8 |
| Manual evidence takes 15 min per check, not 45 | 1 150 € / 780 € / never | 4 551 € / 36 000 € / **never** | 17 914 € / 180 000 € / 49.6 |

(The v1.0 line "AI on every alert with Opus 5.5" is dropped: V2 has no AI cost per alert.)

### V2.3 What this means (Ann's five findings still hold)

1. **The machine is still not the cost.** With no external AI, the only new technology cost is the GPU server for the experimental model opinion. That cost is an assumption, to confirm. Even at Render free speed (23.6 s per check), the group scenario needs about 26 hours of computer time a month.
2. **People are still the cost.** Review cost is unchanged: 36,000 € a month for a department and 180,000 € for the group, at 4 minutes per alert (assumption).
3. **Precision is still the lever.** 25 of 85 alerts (29 %) match a known issue of the validation data (measured). Halving alerts per check halves review cost.
4. **The GPU server makes the pilot dearer: 1,150 € instead of 754 € a month.** The model opinion is experimental and changes nothing (D-074, D-079). So the pilot could switch it off and save this cost, unless the team already pays for the server for other work (to confirm).
5. **The pay-back still rests on one unmeasured number.** With 45 minutes of manual evidence work per check (assumption), a department pays back in 19.2 months and the group in 11.5. With 15 minutes, **a department never pays back** in V2: the running cost (4,551 €) is higher than the saving (4,500 €). In v1.0 it took 657 months. **Measure it before promising any saving.**

### V2.4 Risk register re-scored for V2

Same scales and owners as section 6. The v1 score is kept in brackets. Risks not listed here (R-01, R-02, R-03, R-06, R-07, R-10, R-13, R-14) are unchanged.

| ID | Risk (V2 wording) | L | I | Score (v1) | What changed in V2 | Still to do | Owner | Early warning |
|---|---|---|---|---|---|---|---|---|
| R-11 | Weak sign-in on a public address | 2 | 3 | **6** (9) | Accounts added by an admin, roles and permissions checked by the server, four-eyes on settings changes, deactivate or delete at once (D-076, D-078, D-081) | **Still email-only identification**: anyone who types an allowed email, the superadmin's too, gets in (D-078). Company sign-on before any real data | IT security | Shared use with non-public data requested before sign-on |
| R-05 | Shared use: lost work after a restart, parallel use | 2 | 3 | **6** (9) | Data now survives restarts: runs, accounts, governance, imports, timing and profiles are copied to Neon and restored at start (D-083, QA live restore test) | **Still one check at a time**, and background jobs are held in memory: a restart during a check loses that check. No multi-user locking | IT / MPIT | Checks left RUNNING; restarts per week |
| R-09 | Internal data sent to an outside AI service | 1 | 3 | 3 (6) | No external AI provider (D-075). The only outside call is the team's own model service, on a click: public BIS-derived numbers and AEGIS's alert text | The model server is the team's, not the bank's. A data-protection review is needed before any internal data | Data protection officer | A non-public dataset with the model opinion switched on |
| R-04 | AI price or exchange rate changes | 1 | 1 | 1 (2) | No AI bill any more. The cost risk moves to the GPU server price (assumption, sensitivity row "Hosting doubled") | Confirm the GPU server price | IT / MPIT | Server invoice vs budget |
| R-08 | Reviewers follow the machine without thinking (automation bias) | 1 | 2 | 2 (4) | The model opinion proposes no status and no reason. It is labelled "experimental – for information only" and changes no score, importance or evaluation (D-074, D-079). Every call is logged | A strong percentage (e.g. "Implausible 99.6 %") can still sway a person. RV-03 is not active in V2, so nothing measures it. Train reviewers | Control owner | Decisions that copy the model label, sampled by the internal reviewer |
| R-15 | Dependence on one AI provider | 1 | 1 | 1 (2) | No AI provider. Libraries still pinned | Dependence on free hosting plans: see R-16 | IT / MPIT | – |
| R-12 | Model files run code when loaded (`.joblib`) | 1 | 2 | 2 (3) | AEGIS does not load the model files. The models run behind an API on the team's own server, and AEGIS only sends numbers and text (D-072, D-074) | The risk now sits on the model server: its owner must check the files | IT security / model service owner | A new model file deployed on the server |
| **R-16** *(new)* | Free plans: the app sleeps after 15 minutes without visits, so the first visit takes about 1 minute; free-plan limits (Neon 1 GB) | 3 | 1 | 3 (–) | – | Open the site 2 minutes before a demo. A paid plan before any real use | IT / MPIT | First-page time; Neon storage used vs 1 GB |
| **R-17** *(new)* | A single GPU server for the model service (single point of failure) | 2 | 1 | 2 (–) | Low impact by design: AEGIS works the same without it, shows a plain message, and logs the failed call (tested with a mocked service) | A restart procedure, or a second server if the opinion ever becomes part of the process (sensitivity row "Hosting doubled") | Model or data specialist | Failed model calls in `model_opinions.jsonl` |
| **R-18** *(new)* | The public GitHub repository exposes the sealed list of known issues (`data/sealed/`): any new comparison on the validation data is no longer blind, and the 11-of-11 result can be questioned | 3 | 2 | **6** (–) | The official comparison was made after freezing, with thresholds set on the original data only (D-034). The sealed list of known issues is never copied to the server | **Make the repository private** (or remove the answer key from it and rewrite history), and create a new sealed practice set for any future evaluation | **Project sponsor** | Repository visibility; any new evaluation on the old practice set |

**Top risks in V2 (score 6 or more):** R-01 too many alerts (9, unchanged), R-05 shared use (6), R-11 sign-in (6), R-18 public sealed list of known issues (6), and the unchanged R-02, R-03, R-06, R-07 and R-13 (6). **The first action is quick and free:** make the repository private (R-18).

### V2.5 Numbers to watch, V2 changes to section 7

- The lines "Share of AI suggestions accepted unchanged" and "AI cost per month" no longer apply (no AI provider).
- New: **failed model calls** and **model service time** (`model_opinions.jsonl`), **GPU server cost** (invoice vs budget), **first-visit time** of the free plan, and **Neon storage used** (limit 1 GB).

## 1. Key findings

1. **The machine is not the cost.** One check of 1,188 rows takes about 2 seconds and leaves 1.2 MB of evidence (measured). At 200 production lines, that is about 2 hours of computer time and 280 GB of evidence per month. Hosting, storage and the AI suggestion together stay under 3,000 € a month.
2. **People are the cost, and they grow with the number of alerts.** Reviewing alerts costs about 36,000 € a month for a department of 20 lines and 180,000 € for the group. That needs 6 and 29 full-time reviewers, at 4 minutes per alert (assumption). This cost does not grow with the number of datasets. It grows with **alerts per run × minutes per alert**.
3. **Precision is therefore the main financial lever.** On the validation data, 25 of the 85 alerts (29%) match a known issue (measured). The other alerts are not all useless: some are real unusual movements. But every extra alert costs reviewer time. Halving the alerts per run saves as much as halving the review time.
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

**The pilot never pays back on its own.** It is not meant to: its job is to prove that detection works, evidence is complete and replays are identical. It has done that on v1 (11 of 11 known issues found, evidence 100% complete, replay identical: [qa/FINAL_QA_REPORT.md](../qa/FINAL_QA_REPORT.md)).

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
| R-07 | Model | Detection misses real issues on new data (methods tuned on BIS credit) | 2 | 3 | **6** | Repeat the detection validation (known issues, sealed list) for each new dataset before go-live | Freeze → evaluate procedure; sealed register; found/missed report | Model or data specialist | Recall on the detection validation below 9 of 11 |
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
