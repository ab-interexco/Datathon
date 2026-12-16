# AEGIS MVP – Scope, assumptions, limitations and open decisions

Brief §6.3 and §7.2 ("disclose limitations") · SRS NFR-09 · owner: tech-writer · 14 December 2026, updated 15 December 2026 for the new interface (§7.1) and for the v1 features: M5, email sign-in, French, AI suggestion, online demo (§7.3); updated 16 December 2026 for V2 (§0: Ministral, French explanations, Detection validation, BIS downloads)

This page says plainly what AEGIS does, what it assumes, what it does not do, and what is still open. Decisions are numbered as in [DECISIONS.md](DECISIONS.md) (D-xxx). Terms: [GLOSSARY.md](GLOSSARY.md).

## 0. V2 (branch `v2`, 15–16 December 2026) – what changes and its limits

Sections 1 to 10 describe v1, the datathon submission. V2 changes the points below (D-074 to D-089). Where a later section says otherwise, this section wins for V2.

**Experimental model opinion** (D-074, D-079; [API.md](API.md) §14):
- **Experimental, for information only.** The training data of the team's models (XGBoost plausibility, XGBoost volume stability, XLM-RoBERTa control sorter) is **not yet documented**. Until it is, nobody can say whether a model saw data like ours. Nobody can say for sure that it never saw the sealed list of known issues of the validation data either (CLAUDE.md rule 3). So the opinion **changes no score, importance, alert ID, run or evaluation**. The 11 of 11 result does not use it. Test: `tests/test_model_service.py::test_opinions_change_nothing_and_log_is_append_only`.
- **Not validated on AEGIS data.** No accuracy has been measured on AEGIS alerts. On real AEGIS alert texts the control sorter's best answer was only **27.8 %** (the #1 alert of the validation run, `AN07-FR-CREDIT-2016Q1-M1`, tested live on 15 December) and **19 %** (another alert). The scores shown in the panel footer (plausibility F1 0.90, controls accuracy 93.2 %) are the model team's own validation figures, not measured on AEGIS data. Below 50 % the screen says "The model is unsure: no control stands out for this alert". The sorter knows 31 controls; AEGIS has 22 of its own.
- **Inputs are built by AEGIS and may not match the training definitions.** AEGIS computes the seven plausibility numbers and four volume numbers itself ([API.md](API.md) §14, field mapping). If the models were trained with other definitions (for example a ratio change in points rather than in %), the answers can be off. A value AEGIS cannot compute is sent as empty and listed, never guessed.
- **Not reproducible like detection.** A new model version can give a different answer. That is why each call is logged with its exact inputs, raw answer and model versions in `model_opinions.jsonl` (append-only). The log joins the proof folder at the next "Close review".
- **Needs the service.** If the model service or the network is down, the card shows a plain message and the rest of AEGIS works the same. Measured on 15 December: plausibility 77 ms, volume 15 ms, controls 185 ms.
- **What leaves AEGIS:** public BIS-derived numbers and AEGIS's own alert text, sent by the AEGIS server to the team's own service. Never names, emails or the key.

**Language model opinion – Ministral** (D-084, D-085, D-087; [API.md](API.md) §14):
- **Experimental, for information only**, like the other models: it changes no score, ranking, review, evidence rule or evaluation. How it was trained: [METHODS.md](METHODS.md) §11.1; the two training notebooks are in [models/training/](../models/training/), so the training can be read and audited. **They were saved without outputs:** the reported results (final loss 0.2274, 10 of 10 hard cases) come from the team's runs on Colab and were not re-run here. Re-running needs a GPU on Colab.
- **It classifies; it does not analyse the alert.** It sorts the case into one of 31 controls. Its "explanation" and "next step" are the control's standard definition, an illustrative example and a standard action from its training table, **not specific to the alert**. The illustrative example is why the screen shows an "invented example" apart from the answer.
- **Synthetic training data.** 744 examples written for training (31 controls × 24 phrasings, 12 French + 12 English), not real cases and not AEGIS alert texts.
- **Small benchmark.** The only measured result is 10 of 10 on 10 unseen hard cases, plus a final training loss of 0.2274. No accuracy has been measured on AEGIS alerts.
- **9 of its 31 controls are outside AEGIS** (HR-01..03, FIN-01..03, REG-01..03). An answer naming one of them does not fit BIS credit data; it is shown anyway, with its name.
- **On the validation data too (D-085).** Since settings v1.3 it also answers on checks of the validation data (known issues). Its answer is never read by the comparison with the sealed list, and the official validation run was locked and compared before. Risk accepted by the user: its answers may quote examples that look like the known issues, so on the validation data they must not be read as a hint about the sealed list.
- **Answer language (D-087).** The app sends the screen's language with each question. The model was trained in both languages, with a French and an English system prompt (instructions). The server's model file holds the French one, so in French AEGIS sends no instructions and the server uses it. In English AEGIS sends the English instructions with the question, exactly the ones used in training ([config/model_service_settings_v1.4.yaml](../config/model_service_settings_v1.4.yaml)); this longer request is slower. The English path was checked live on the real server (English answer, same control as in French, D-087), not measured on many alerts. The model may sometimes answer in the other language: the screen then shows a flag next to the answer, without hiding it.
- **Slow.** Measured on the team's GPU server on 16 December: about **48 s** in French and about **62 s** in English. Called from Render it is slower. One answer at a time per server; it runs in the background.
- The language asked and a fingerprint of the English instructions are logged in `model_opinions.jsonl`.

**French alert explanations and control names** (D-086; [config/french_texts_v1.0.yaml](../config/french_texts_v1.0.yaml)):
- **A display translation, not the official record.** The French explanation is built from the saved alert values each time a screen shows it. It is never saved, never fingerprinted and never compared on replay. The official text is the English explanation in the proof folder; on French screens it can be opened with "Voir le texte officiel (anglais)…". In a dispute, the English text counts.
- **Built by templates, not reviewed by a person sentence by sentence.** Each French sentence follows a fixed template, one per English template. Automated tests check that every alert of every saved check gets a French text, that it stays within 80 words, uses the team's 31 control names and none of the forbidden words that would call an alert a confirmed error (`tests/test_explain_fr.py`). No French speaker has read every generated text.
- If the French settings file is missing or broken, the screens show the English text. Old checks get French too, because nothing saved changes.
- The control names in French are the team's own list (the one Ministral uses). They are not an official SG translation.

**Detection validation** (D-088): the page "Practice results" is now called **Detection validation** (address `/validation`). This is wording and layout only. The numbers, the files, the command line (`aegis freeze`, `aegis evaluate`), the dataset key `test` and the rule that nothing but `aegis/evaluation/` reads the sealed list of known issues are unchanged. The screenshot `08_practice_results.png` was taken before the renaming; the new page is in `validation_en_1280.png` and `validation_fr_1280.png`.

**Import of BIS downloads** (D-089; [DATA_DICTIONARY.md](DATA_DICTIONARY.md) §2.1): "Import new data" also accepts the files downloaded from the BIS portal (`WS_TC`, `WS_CREDIT_GAP`; .zip or .csv; up to 4 files at once) and converts them with the active profile's rules ([aegis/data/bis_flat.py](../aegis/data/bis_flat.py), the same rules as the original data: byte-identical result with profile v1.0, `tests/test_import_bis.py`). Limits:
- **Only the BIS datasets `WS_TC` and `WS_CREDIT_GAP` are understood.** Any other BIS dataset is refused as "neither the AEGIS format nor a BIS download". With `WS_TC` alone, the credit gap is missing and a note says so.
- Only the profile's countries, series and quarters are kept; the rest of the file is left out (for example 1,188 rows kept of 214,284 read).
- **The download date recorded is the upload date**, not the BIS publication date. The BIS file does not say when it was published, so AEGIS cannot check how recent the data is.
- **The uploaded originals are not kept.** Only the converted file and its meta file (original names, SHA-256, rows read and kept, converter and profile versions) are saved. To prove the source later, keep the BIS files yourself; their fingerprints are in the meta file.
- Semicolon files saved by French Excel are refused with an explanation: their decimals may be commas, so reading them silently could change values.
- **No cap on the total size of one request** in the app: each file has a limit (20 MB per zip, 150 MB unzipped, 100 MB per BIS csv, 10 MB per AEGIS csv, 10 files per zip, 4 files per import, [config/import_settings_v1.1.yaml](../config/import_settings_v1.1.yaml)), but the total must be capped at the hosting level.
- A converted file is the user's own import, so it has no sealed list of known issues and no detection validation.

**No external AI provider** (D-075): the Anthropic AI assistant of v1 is removed. RV-03 is "Not active" again. Old runs keep `ai_suggestions.jsonl` in their append-only list so they still verify. The parts of §3, §4, §7.3 and §8 about the AI suggestion are v1 only.

**Accounts and roles** (D-076, D-078; [API.md](API.md) §15) – they replace the email sign-in and the team passcode:
- **Identification, not proof of identity – the known risk.** There is no password, no link and no email check. **Anyone who types an allowed address – the superadmin's `admin@societe-generale.fr` too – is signed in as that person** and gets that person's roles. The user accepted this for the demo. Refused sign-ins are only slowed down per connection (10 tries in 15 minutes). Mitigations: share the address only with those who need it, and deactivate or delete accounts after the demo. Real sign-in (company single sign-on) is not built.
- Only `@societe-generale.fr` addresses can get an account. An admin can **deactivate** an account (a pause; it can be reactivated) or **delete** it (D-081): either way the person's sessions end at once. The superadmin can never be deactivated or deleted, nobody deletes themselves, and only the superadmin deletes an admin. Deletion removes the account from the list, but **the record of who did what is kept for audit**: `users/users_log.jsonl` (append-only) keeps a "deleted" entry (who, when, by whom), and past decisions and runs keep the email they recorded. A deleted email can be added again later. Every change and every sign-in is logged in `users_log.jsonl`.
- A sign-in lasts 30 days and is renewed while the person keeps using AEGIS. Signing out ends the person's sessions on every browser.
- Accounts live in a git-ignored `users/` folder (a file). On the team PC that file is the only copy. On the live server (Render free) the disk is temporary, so the file is also copied to the Neon database and restored at every start (D-083). It is still a file store with a database copy, not a real user database. Each place keeps its own accounts: the team PC and the live server do not share them (the database copy is used only where the `DATABASE_URL` variable is set).
- **Four-eyes** approval of settings changes is enforced: the approver must be a different person from the requester. Rolling back to an earlier version is still a one-person action (permission `settings.approve`). Since D-080, settings changes are also allowed online (deploy settings v1.1), protected by roles and four-eyes.

**Hosting of V2** (D-082, D-083; [render.yaml](../render.yaml)):
- The live app runs on the **Render free plan (Frankfurt)** at <https://aegis-v2-vys8.onrender.com>. Its data is kept in a **Neon free Postgres database (Frankfurt)**. Both are in the EU; neither provider has a region in France. Cost: 0 €. The app does not need a laptop to be on.
- **The models stay on the team's own server** (the OVH VPS with the model service). The app calls them as an API at `https://ia.blueseatra.com/aegis` with the access key. Only public BIS-derived numbers and AEGIS's alert text are sent. The key is typed only in the Render dashboard.
- **Free-plan limits.** The app sleeps after 15 minutes without visits, and the first visit then takes about 1 minute. Open it a few minutes before a demo. Neon free gives 1 GB of storage. The free plans are for the demo, not for production ([SCALABILITY_FINANCE_RISKS.md](SCALABILITY_FINANCE_RISKS.md), V2 update, R-16).
- **What survives a restart.** Render's own disk is temporary. A small persistence layer (`api/persist.py`) copies the app's data folders (checks and proof folders, accounts, governance, imported files, timing tests, profiles made online) to one Neon table. It sends changes within seconds and once more when Render stops the app, then restores everything at start. The sealed list of known issues and secrets are never copied. Tested: `tests/test_persist.py`, `tests/test_persist_qa.py`, and a live restore after restart ([qa/live_render_run1.txt](../qa/live_render_run1.txt)). Changes made in the last seconds before a crash could be lost. **Background jobs are still held in memory:** a restart during a check leaves it "Running". Only one check at a time.
- **Speed.** One check takes about 23.6 s on Render free, against 2 s on the team PC (measured live, 15 December).
- **Sign-in brake.** Refused sign-ins are counted per visitor address. On Render (behind Cloudflare) the visitor address comes from Cloudflare's header (`AEGIS_TRUST_CLOUDFLARE=1`, defect D-25 fix). Elsewhere that header is ignored, so it cannot be faked. Low impact anyway, since sign-in is identification only.
- **Other way to host (not used):** Docker + Caddy on the team's own VPS, next to the model service. The files and guide are ready but were never run ([DEPLOY_V2.md](DEPLOY_V2.md)). With that setup, settings changes made on the server are reset at each rebuild; make lasting changes in git.

## 1. Scope

**In scope (built and tested):** the six processing stages (load, quality, detect, explain, review, evidence) for the BIS credit use case; a web interface with 9 pages (the new React app served by a thin local web API, plus the classic Streamlit app kept as a fallback); a command line; evidence packs with file index and SHA-256 fingerprints; integrity check; replay; freeze and evaluation against a sealed error register; a reviewer-time test tool; governed profile changes; a check of the user's own CSV file in the same format ("Import new data", D-060, §7.2); the optional detection method M5 isolation forest (on in profile v1.1, D-067); email sign-in (D-065); a French version of the screens (D-066); an optional AI suggestion for reviewers (D-070); an online demo mode (D-063, D-064); automated tests; documentation.

**Data:** public BIS data only. 6 countries (France, Germany, Italy, Spain, United Kingdom, United States) × 3 series (CREDIT, RATIO, GAP) × 66 quarters (2010-Q1 to 2026-Q2) = 1,188 values ([DATA_DICTIONARY.md](DATA_DICTIONARY.md)).

**Out of scope (SRS §1):** real user authentication (the email sign-in is identification only, §7.3), a database server, SG internal data, a production cloud deployment (the online demo of §7.3 is a temporary demo copy, added at the user's request), natural-language search, exchange-rate data.

## 2. Assumptions (from [01_ANALYSIS.md](01_ANALYSIS.md) §10)

| ID | Assumption | Where it shows | Status |
|---|---|---|---|
| A1 | Evidence is kept for **5 years**. | `evidence.retention_years: 5` in [the profile](../config/profile_bis_credit_v1.0.yaml); written in every `run.json` (`retention_years`, `retention_until`). Never in code (SRS FR-EVD-11). | To confirm with SG GSC. Changing it = new profile version. AEGIS records the period; it does **not** delete anything automatically. |
| A2 | Reviewer identity is the **email typed at sign-in** (new app, D-065; the classic app still uses a typed ID); roles are chosen in a selector (top bar "You are:" in the new app, sidebar in the classic app). | Sign-in page; `reviews.jsonl` (`reviewer_id` = the email). | Identification, not authentication: anyone can type any email or pick any role (§7.1, §7.3). |
| A3 | Local file storage is enough for the MVP (no database). | `runs/`, `governance/`, `reviewer_time/` folders. | Accepted for the datathon. |
| A4 | "Scheduling a run" = a scheduled CLI command. | Windows Task Scheduler example in [README.md](../README.md) §8. | Documented, not tested as a live scheduled task. |
| A5 | Control IDs (LD, DQ, DT, EX, RV, EV) follow the Executive MBA catalogue; they are a team design, not an SG standard. | [config/control_catalogue_v1.1.yaml](../config/control_catalogue_v1.1.yaml). | Accepted. |

## 3. Public-data restriction

- Only public BIS bulk downloads are used for the **original data and the validation data (known issues)** ([data/raw/SOURCE_RECORD.md](../data/raw/SOURCE_RECORD.md)). No SG data, logs, credentials or systems.
- **Your own files** ("Import new data", D-060) are the user's own data, not part of the AEGIS datasets. They stay on this PC, in `data/imported/`, which git ignores (D-061). Nothing is sent to an external service. The user is responsible for what they put in them (§7.2).
- No data is sent to an external service by the pipeline: loading, checks, detection, explanations, review rules and evidence make no calls to AI models or web APIs (SRS NFR-07).
- **Two exceptions, both decided by the user** and both limited to public BIS data:
  - **AI suggestion (D-070, v1 only; removed in V2, D-075):** when a reviewer clicks "Ask AI for a suggestion", the public BIS numbers of that one alert and its earlier decisions (no names, no emails) are sent to the Anthropic API. This relaxes CLAUDE.md rule 1 ("no LLM calls on data") for this feature only. It is optional, needs a key the user creates, and is off online (§7.3).
  - **Online demo (D-063):** the host (Cloudflare tunnel or Render) receives the app and the public BIS data. The sealed list of known issues is never copied there.
- Streamlit usage statistics are switched off (`.streamlit/config.toml`, D-032). The first-launch email question can be skipped with Enter.
- The new interface loads nothing from the internet: fonts are stored locally and the built bundle contains no external address (tests `test_web_static.py::test_FR_UI_dist_css_fonts_are_local`, `test_FR_UI_dist_bundle_has_no_external_calls`).
- The raw downloads are never modified; datasets are built by scripts and versioned.

## 4. What is implemented and tested vs only proposed

| Item | Status | Evidence |
|---|---|---|
| Six stages, CLI, 9 UI pages (new React app + classic Streamlit app) | Implemented and tested (React pages Detection validation – called Practice results before 16 December –, All past checks, Reviewer timing test, Trends over time, Settings & changes: finished in batch B6/B7; their browser walk is part of the final UI QA) | [TRACEABILITY.md](TRACEABILITY.md), [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) |
| Methods M0 (data-quality rules), M1 (stale, cross-series), M2 (robust z-score), M3 (change-point, PELT), M4 (peer divergence) | Implemented and tested | [METHODS.md](METHODS.md), `tests/test_detection.py` |
| **M5 isolation forest** (optional, SRS FR-DET-06, priority S) | **Implemented and tested** (D-067). Written with numpy only, because Windows on the build PC blocks scikit-learn (D-014). Off in profile v1.0, **on in profile v1.1** (the active profile; official runs of 15 December). Alerts are "For info" (Low), reason `UNUSUAL_COMBINATION`. Limits: §5. | `aegis/detection/iforest.py`; `tests/test_iforest.py` (16 tests), `tests/test_m5_qa.py`, `tests/test_ui_m5_classic.py`; [METHODS.md](METHODS.md) §5b |
| **CUSUM** change-point (named as an alternative in SRS FR-DET-04) | **Not implemented.** Only PELT works. Selecting `algorithm: cusum` logs the method as skipped with a reason (D-028). | [METHODS.md](METHODS.md) §4 |
| Readable report | **HTML only** (`report.html`, works offline). No PDF: no PDF library installed; the checklist records the PDF item as an exclusion with that reason. A PDF can be made with the browser's "Print → Save as PDF" (D-020). | [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) §3.8 |
| Experimental model opinion (V2, D-074) | **Implemented and tested with a mocked service**; one real call per endpoint made on 15 December. Information only (§0) | `api/model_service.py`; `tests/test_model_service.py` |
| Accounts, roles, four-eyes (V2, D-076, D-078) | **Implemented and tested.** Identification only, no password (§0) | `api/accounts.py`, `api/approval_api.py`; `tests/test_accounts.py` |
| Authentication, access control | v1: **Not implemented** (out of scope). Email sign-in = identification only (no password, no email sent, D-065); role chosen in a selector (A2). Only the Reviewer role ("Business reviewer" in the classic app) can save decisions and only the Control owner can change settings, but anyone can type any email and choose any role (§7.1, §7.3). | `tests/test_identity.py`, `tests/test_identity_security.py`; `tests/test_api_b4.py::test_FR_UI_11_only_a_reviewer_saves` |
| AI suggestion for reviewers (D-070) – **v1 only, removed in V2 (D-075)** | **Implemented and tested with a mocked API** (the tests replace the Anthropic service by a fake answer). One real call is to be checked by the Lead with the user's key. Suggestion only; a person saves every decision. | `api/assist.py`; `tests/test_ai_assist.py` (20 tests), `tests/test_evidence_ai_log.py` |
| RV-03 second review of accepted proposals (SRS FR-REV-07, C) | **V2: Not active** (no proposals, D-075). v1: **Implemented for the AI suggestions** (D-070): share of suggestions accepted unchanged against a limit of 80%; ALERT at or above it. It is a warning on the Proof folder page; no sample is drawn and no second review is forced. | `tests/test_ai_assist.py::test_rv03_maths_and_alert_threshold`; Proof folder card "AI suggestions in this check" |
| French version (D-066) | Implemented and tested in the browser (every page, 1280 and 390 px). Engine texts stay in English (§7.3). | `tests/browser/signin_fr_smoke.py`; [qa/UI_QA_REPORT.md](../qa/UI_QA_REPORT.md) §7 |
| Online demo (D-063, D-064) | V2: accounts and roles replace the passcode; live on Render free + Neon free (D-082, D-083), tested live on 15 December ([qa/live_render_run1.txt](../qa/live_render_run1.txt)). v1: implemented and tested (public mode, passcode, masking). Cloudflare quick tunnel used; Render files ready but not deployed by the team yet. | `tests/test_public_mode.py`, `tests/browser/online_smoke.py`; [qa/UI_QA_REPORT.md](../qa/UI_QA_REPORT.md) §6 |
| Deferred reminders and escalation (RV-02, FR-REV-05) | Implemented: overdue Deferred ("Decide later") alerts shown on the You decide page (classic: Review page); flagged for escalation after 14 days (profile). No e-mail or automatic notification. | `tests/test_pipeline_review.py` |
| Governed threshold change (FR-GOV-03) | Implemented and tested: new profile version, non-regression run, change log, activation. Approval is recorded as a requester ID and reason; there is no separate approver sign-off step with authentication. | `tests/test_e2e.py` |
| Scheduled runs (§4.11) | Documented command only (A4). | [README.md](../README.md) §8 |
| Reviewer-time test | Tool implemented and tested; **only an automated tool rehearsal was run; no human timings yet** (D-035). | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) |
| Hash chain between evidence versions | Partial: each new evidence version records the hashes of the earlier versions' files (including the earlier manifest), so versions form a chain. Not signed. | [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) §3.1 |
| Per-country thresholds, recalibration from feedback (brief App. D.3) | Proposed only. Feedback is exported (`feedback.csv`) for a future governed change. | – |

## 5. Detection limits (from [METHODS.md](METHODS.md))

- **Start of each series:** M2 and M4 need 12 quarters of history, so the first quarters of each series (2010-Q2 to 2013-Q1) cannot be scored by them.
- **Small changes:** a deliberate or real change smaller than about 3.5 typical spreads is not seen by M2/M4.
- **Calm periods:** after a long calm or steady period the typical spread is small, so the first normal-size move can be flagged (see [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) episode G).
- **Stale series (DT-02):** needs 3 identical values in a row; a run of 2 identical values, or a value refreshed with a tiny change, is not caught. 3 was chosen because RATIO is rounded to 1 decimal and 2 equal values happen naturally (11 times in the reference).
- **Cross-series (DT-03):** implied GDP = CREDIT ÷ RATIO × 100 must not change by more than 6% in a quarter. It cannot tell which of the two series is off. A real GDP fall larger than 6% in one quarter would raise an alert (none in 2010–2026 for these countries). It assumes the use case has a level series and a ratio series for each country.
- **Change-point (M3):** a shift starting less than 4 quarters before the last quarter (2026-Q2) cannot be confirmed as lasting. A ±15–30% shift on a GAP value close to zero is too small compared with GAP's natural swings to be detected as a shift. Gradual shifts may be measured smaller than they are.
- **Peers (M4):** only 5 peers; a shock that hits countries in different quarters can look like divergence (seen in 2020–2021).
- **Fixed method constants** (not tuning settings, D-028): 1.4826 (MAD to spread), √2, the M3 "hold half the shift" rule (overridable by `changepoint.hold_fraction`), "majority of peers" for a peer median, normalised score 1.0 for alerts without a score.
- **Alert consolidation** (D-027): a one-off value is reported once (the move back next quarter is recorded inside the alert), and follow-on alerts at the end of an episode are folded into the episode alert (`also_flagged`). Nothing is lost, but a reviewer must open the alert to see the folded evidence.
- **Out-of-limits values** are filed under AN03 with reason `OUT_OF_LIMITS` because the brief's catalogue has no separate code (D-012).
- **Evidence-gap alert AN08** is a run-level alert stored in the evidence folder, not in the frozen alert file (D-007, D-022).
- **M5 isolation forest** ([METHODS.md](METHODS.md) §5b):
  - It says that a country's combination of movements in a quarter is rare; it does **not** say which number is off. A person must look at the "What moved this quarter" table.
  - The limit 0.70 is a reasoned choice on one reference dataset (about 1% of quarters, same 4 alerts with seeds 42, 7 and 123), not a statistical guarantee. The next score on the reference data is 0.69, so there is no natural gap at 0.70. On other data it must be checked again.
  - One forest is built on all countries and quarters together. Changing a few values (as in the validation data) can move the scores of other quarters a little: the 4 M5 alerts of the reference run do not appear in the validation run, and the validation run has 1 M5 alert that matches no known issue and is not in the reference run.
  - Usual ranges use each country's whole history, so one very large movement (COVID) widens them a little for every quarter. A one-off value can make two quarters unusual (the move and the move back); M5 does not merge them as M2 and M4 do.
  - The first quarter (2010-Q1) and any quarter with a missing movement are skipped and logged; a country with fewer than 12 complete quarters is not scored.
  - M5 alerts are always Low ("For info"), so they rank after every Medium alert, even when they are the only signal (e.g. Spain 2012-Q4, rank 45 of 45).

## 6. Evaluation limits

- **Official results (profile v1.1):** validation run (test dataset) `RUN-20261215-145950-test-4bf3`: 11 of 11 deliberate changes found (recall 1.0), precision 25 of 85 alerts = 0.2941 (13 of 55 alert groups = 0.2364) ([evaluation.md](../runs/RUN-20261215-145950-test-4bf3/evaluation.md)). Previous official run (profile v1.0) `RUN-20261214-152922-test-592b`: 11 of 11, precision 23 of 82 = 0.2805 (12 of 54 groups).
- **Low precision is mostly genuine data:** 59 of the 60 alerts that match no deliberate change have the same alert ID as an alert on the untouched reference run (COVID 2020, rebound 2021, inflation 2021–23). They are possible genuine movements, not assumed false positives ([REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §6). The 60th is an M5 alert (§5).
- **M5 adds little to recall here.** M5 was among the methods that found 1 of the 2 sustained level shifts; the other methods found both anyway. Its value is as extra evidence on quarters other methods cannot score (reference: Spain 2012-Q4).
- **One test set, 11 errors.** The result comes from one seeded set of 11 errors (seed 20261214, D-016). With other positions or sizes, results may differ. Level-shift errors were placed on CREDIT and RATIO only (D-016), so detection of level shifts on GAP is not tested by the official test set.
- **No tuning on the register.** Thresholds, including the M5 limit 0.70, were calibrated on the reference data only; recall met the target, so no profile change was made after evaluation (D-034, D-067).
- **Matching rule** fixed before the first comparison ([config/matching_rule_v1.0.yaml](../config/matching_rule_v1.0.yaml)); an alert one quarter after the last changed quarter still counts as a match (a wrong value also moves the next quarter's change). An AN07 alert matches an error on the other series of the same country (D-015, D-029).

## 7. Other limitations

- **Tested platform:** Windows 11, Python 3.12.10 (D-003). Linux is supported by design (pathlib, `python -m`) but was not part of the final acceptance run.
- **Windows file handling:** data and run files must stay byte-exact; `.gitattributes` stops git from changing line endings, otherwise the load hash check (LD-03) fails (D-033).
- **Data age:** the load check LD-05 warns when the BIS download is older than 400 days (profile). The run continues.
- **Fixed series grid:** the profile expects quarterly data (`YYYY-Qn`). Monthly or daily data would need code changes.
- **Integrity, not protection:** SHA-256 fingerprints detect changes to evidence files; they do not prevent them. There is no digital signature or write-protected storage.
- **No authentication, local-only access** (v1; V2 adds accounts, §0): both apps listen only on this PC (new app: `127.0.0.1`, foreign host names refused, D-043; classic app: `localhost`, `.streamlit/config.toml`), so nobody on the network can open them; this compensates for the missing password, but also means it cannot be shared as a team service without real authentication first. The online demo (§7.3) is a separate copy protected by a team passcode.
- **Single user, local:** no multi-user locking. Two people saving decisions on the same run at the same time from two app windows is not tested.
- **Retention is recorded, not enforced:** AEGIS writes `retention_until` but never deletes or archives runs.
- **`run.json`** is written twice (RUNNING at start, final status at the end) so a crash leaves a visible status; afterwards it is never changed (D-013).

### 7.1 New interface (React app) – limits

The new app (`run_app.bat`, <http://localhost:8501>) changes the screens only; the business logic in `aegis/` is unchanged ([05_UI_REDESIGN.md](05_UI_REDESIGN.md) §2). Its own limits:

- **Sign-in is not a login.** You type an email; nothing checks it (§7.3). The role is chosen in the "You are:" selector in the top bar and remembered by the browser. The web API checks the role it receives: only **Reviewer** may save decisions or close the review (D-051), only **Control owner** may ask for a settings change or go back to an older version (D-055); other roles get a refusal (403) and see read-only forms. Because anyone can pick any role, this check prevents mistakes; it is not security.
- **Who closed the review and who asked for the comparison are in the server log only.** The sign-in email of the person who clicks "Close the review and update the proof folder" or "Compare with the sealed list" (before 16 December: "Open the answer card and compare") is written to the server window (log), not to the proof folder, because the `aegis` functions have no parameter for it and `aegis/` is frozen (D-049, D-053). Each decision in the proof folder still keeps its own reviewer (the email); "Lock the answers" keeps the email in `frozen.json`.
- **Background work is kept in memory.** Starting a check, running it again and a settings change run as background jobs held in the server's memory, one at a time ([API.md](API.md) §3). If the server is stopped (black window closed, Ctrl+C, PC restart) during a check, that check stays **RUNNING** in its `run.json` for ever and the page says AEGIS lost track of it. Nothing is lost or overwritten: the steps done so far are saved; start a new check. A RUNNING folder is never reused or repaired.
- **This PC only.** The app answers only on `127.0.0.1`; requests addressed to another host name are refused (D-043). It cannot be shared on a network without adding a login first.
- **Prebuilt interface.** `web/dist` is committed, so no Node.js is needed to use the app. Any change to `web/src/` needs a rebuild with Node.js (`cd web`, `npm ci`, `npm run build`). Nothing checks automatically that `web/dist` matches the latest `web/src/` (a test only checks that the build contains the menu labels and logo, `test_web_static.py::test_FR_UI_dist_bundle_is_current`): whoever changes `web/src/` must rebuild and commit `web/dist`.
- **Decision time from the server.** Decisions made in the app are always time-stamped by the server; a date sent by the browser is ignored (D-050). Back-dating is only possible from the command line option, as before.
- **Closing a review with open alerts.** "Close the review and update the proof folder" can be used before every alert is decided; the page shows how many are still undecided, and those alerts stay "Not decided yet" in the new version (D-058, same as the classic app).
- **"Lock the results" only on validation data.** The app offers freeze only for checks on the validation data (test dataset, D-053); `aegis freeze` on the command line still accepts any completed check, as before.
- **Small screens.** The app is designed for 1280 px and wider. On a phone-size window the menu becomes one scrolling row and the alerts table scrolls sideways inside its card (open Minor defects in [qa/DEFECTS.md](../qa/DEFECTS.md) at the time of writing).
- **One app at a time for decisions.** The new and the classic app share the same `runs\` folder. Decisions are appended, never overwritten, but two people deciding on the same check at the same time from two windows is not tested.

### 7.2 "Import new data" (your own file) – limits

Added at the user's request (D-060, D-061, D-062; web API [API.md](API.md) §10; settings [config/import_settings_v1.0.yaml](../config/import_settings_v1.0.yaml), V2 default [v1.1](../config/import_settings_v1.1.yaml) with the BIS download limits (§0); tests `tests/test_api_imports.py`). The `aegis` package was not changed for it.

- **CSV only, 10 MB, UTF-8.** Only `.csv` files are accepted (no Excel `.xlsx`). The limit is 10 MB. The text must be UTF-8 (in Excel: "CSV UTF-8"); a UTF-8 byte order mark (a hidden marker some programs add at the start) is accepted. Other files are refused before any check, with a message (`test_D060_import_precheck_422`, `test_D060_too_big_default_10MB_and_tiny_scratch_limit`).
- **Only files that match the profile get a full check.** A profile is the settings file of a use case. AEGIS checks your file with the profile in use: same 7 columns, same 6 countries, same 3 series, same 66 quarters (1,188 rows). Another row count gives the load warning LD-04; rows outside the profile's countries, series or quarters are set aside by the quality check DQ-01; if more than 20% are set aside, the check stops with FAILED_QUALITY (`test_D060_unknown_country_ld04_dq01_warnings_run_completes`, `test_D060_too_many_unknown_rows_failed_quality_message`). A short file shows many alerts, because each missing quarter is listed as a possible issue (`test_D060_LoadNote_short_file_5_rows`). Data of a new use case needs a new profile (README §9), not an import.
- **No detection validation.** "Lock the results" and "Compare with the sealed list" are refused for your own file: there is no sealed list of known issues, so precision and recall (share of alerts that match a known issue, share of known issues found) cannot be measured (D-061, `test_D060_renamed_reference_copy_same_61_alerts_and_saved_bytes`, which also checks that both are refused with 409 and nothing is written).
- **The load record still lists the BIS source addresses.** In the proof folder of a check on your own file, `stage1_load.json` still lists the BIS download addresses of the profile, because `aegis` is frozen. The app shows the upload instead (original file name, who uploaded it), and the meta file next to the saved copy records "user upload" (D-062). Read the proof folder with this in mind.
- **Only the original data can be downloaded as an example.** The validation data file, the raw downloads and the sealed list of known issues are never served (D-062, `test_D060_example_file_download_public_reference_only`).
- **The user is responsible for the content.** AEGIS does not check where an imported file comes from or whether it may be used. Do not import confidential or personal data. The rule "public BIS data only" applies to the original and the validation data; imported files are the user's own and stay on this PC.
- **Files are kept, never deleted.** Each upload is a new copy in `data/imported/`; nothing is overwritten or removed automatically. Delete old copies by hand if needed. These files are git-ignored and are not part of the submission (`test_D060_imported_user_files_are_git_ignored`). Each check of an imported file also keeps a copy of the file inside its own run folder (`runs/<run_id>/input/`), as for every run, so that it can be run again; run folders other than the six committed official runs (three with profile v1.1, three previous ones with v1.0) are git-ignored too.
- **New app only.** The classic Streamlit app has no import page.

### 7.3 Sign-in, online masking, AI suggestion, French – limits

**V2 accounts** (D-076, D-078; [API.md](API.md) §15) – replaces the email sign-in and the team passcode below:
- **Identification, not proof of identity.** Only people an administrator added (and left active) can sign in, by typing their email. There is no password, no link and no email check: **anyone who types an allowed address – the superadmin's `admin@societe-generale.fr` too – is signed in as that person** and gets that person's roles. Accepted by the user for the demo; refused sign-ins are only slowed down per connection. A stronger sign-in for administrators (`admin_requires_link`) is planned, not built.
- A sign-in lasts 30 days and is renewed while the person keeps using AEGIS. Signing out ends the person's sessions on every browser.
- Accounts live in a git-ignored `users/` folder on the server (file store); an online copy or a container has its own accounts unless `AEGIS_USERS_DIR` points to a kept volume.
- Four-eyes approval of settings changes is now enforced (approver ≠ requester); rolling back to an earlier version is still a one-person action (permission `settings.approve`).

**Email sign-in** (D-065, D-069; [API.md](API.md) §12):
- **Identification, not proof of identity.** No password, no confirmation email. Anyone can type anyone's address. The records say which email was typed, not who sat at the keyboard.
- **Plain ASCII work emails only.** Addresses with accents, international domain names, an underscore in the domain or characters such as `'` or `&` are refused (defect D-21 fix), so a few real addresses cannot be used.
- **Sign in again** after 12 hours, and on this PC after each restart of the app unless `AEGIS_SESSION_SECRET` is set.
- **Settings changes: requester = approver.** In the app, `requested_by` and `approved_by` are both the signed-in Control owner. This records who did it; it is **not** a four-eyes (two-person) approval. The command line still takes a typed `--requested-by`.
- **"Who will follow up?"** (Decide later) stays a free text field: it names another person, not the one deciding (D-068).
- Earlier records (official runs, previous decisions) keep the names typed before sign-in existed (e.g. `lead-official`, `aegis-lead`).
- The classic Streamlit app has no sign-in and still asks for a typed ID.

**Online demo: masking** (D-064, D-069):
- Online, other people's emails are masked (`a***@domain`) in every answer and download, including ZIP files. Masking finds addresses with the same pattern as sign-in, so every address that can sign in is masked (D-21 fix).
- Partial downloads ("byte ranges", the HTTP `Range` header) are ignored online and the full masked file is sent, so masking cannot be bypassed piece by piece (D-20 fix).
- A masked download is not byte-identical to the stored file, so its SHA-256 no longer matches the manifest. Check integrity with **Check nothing was changed** (done on the server, on the stored files) or on the team PC, where nothing is masked.
- The online storage is temporary (restarts erase new checks and decisions); the team passcode protects writing, not reading; behind Render the per-client brake on wrong passcodes can be bypassed with forged addresses, the global brake still applies ([qa/UI_QA_REPORT.md](../qa/UI_QA_REPORT.md) §6). Use a long passcode.

**AI suggestion – v1 only, removed in V2** (D-070, D-071, D-075; [API.md](API.md) §13):
- **A suggestion, never a decision.** The model can be wrong, or too sure of itself. It sees only the numbers of one alert; it does not know BIS release notes or national news unless they are in the data. The person must check before saving.
- **External service.** Public BIS data of the alert goes to the Anthropic API (US company). Needs internet, an API key and API credit (about 1 US cent per suggestion, team estimate). Off online and on any PC without the key. No local model in v1 (`provider: local` is a placeholder; [ROADMAP_V2.md](ROADMAP_V2.md)).
- **Not reproducible like detection.** The same question can get a different answer later. That is why every call (exact text sent, full answer, model) is logged in `ai_suggestions.jsonl`, and why the AI is kept out of alerts, scores and replay.
- **Tested with a mocked API.** The automated tests use a fake answer; a real call depends on the user's key and was not part of the automated suite.
- **RV-03 is a warning only.** It counts how often suggestions were accepted unchanged and shows ALERT at 80% or more. It does not stop anyone and draws no sample. With few suggestions, the percentage means little.
- **The AI log joins the proof folder at the next "Close review".** Until then it sits in the run folder, outside the latest evidence version ("in latest evidence: no").
- **Key handling is manual.** The key lives in `secrets.local.env` (git-ignored, also left out of the online image) or in an environment variable. Whoever has the PC can read it. Never commit or share it; revoke it in the Anthropic account if it leaks.

**French** (D-066):
- Screens, buttons, help texts and fixed messages (including the review error messages) are translated. **Alert summaries and other texts written by the engine (or by the AI suggestion), and every proof-folder file, stay in English**, tagged "Texte d'origine (anglais)" in French, because they are the fingerprinted official record.
- The command line, the reports (`report.html`, `evaluation.md`), the documentation and the classic Streamlit app are English only.
- The translation was checked by the team and by automated scans for left-over English, not by a professional translator.

## 8. Unresolved decisions and open questions

| # | Question | Current choice | Who decides |
|---|---|---|---|
| 1 | Is 5 years the right evidence retention period? | 5 years in the profile (A1) | SG GSC |
| 2 | HTML or PDF readable report? | HTML only; PDF via the browser (D-020) | SG GSC |
| 3 | May jury members or classmates act as reviewers in the reviewer-time test? | Not decided; no real session yet | SG GSC / team |
| 4 | Is a local app acceptable for the MPIT rollout, or is a shared service needed? | Local app + CLI, plus a temporary online demo. A shared service would need real authentication, a job store that survives restarts and multi-user locking first (§7.1, §7.3) | SG GSC / MPIT |
| 5 | Should M5 (isolation forest) stay on, and is the limit 0.70 right? | Built and on in profile v1.1 (D-067); limit set on the reference data only | Model/data specialist |
| 5b | May an external AI service see the data in production, or only a model on our own server? | V2: no external AI provider; only the team's own model service, information only (D-074, D-075). v1: Anthropic API for the demo only (D-070) | SG GSC / data protection |
| 5c | Is identification by email enough, or is real sign-in (company single sign-on) needed? | V2: accounts added by an admin, sign-in by email only, no password (D-078, known risk §0). v1: email only (D-065) |
| 5d | What data trained the team's models, and may their opinion ever influence a decision? | Being documented; information only until then (D-074) | Model/data specialist / SG GSC | SG GSC / MPIT |
| 6 | Should thresholds differ per country? | One threshold per method; proposal only | Control owner |
| 7 | The 12 open-question alert groups of the reference run (e.g. Germany 2014-Q4, UK 2025-Q1, Spain 2012-Q4) | Not reviewed | Business reviewer ([REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) §5) |
| 8 | Real reviewer-time measurement | Not done yet | Team, before submission |

## 9. Responsibilities, dependencies and failure handling (brief §6.3)

**Responsibilities.** Roles and what they do in AEGIS: [01_ANALYSIS.md](01_ANALYSIS.md) §3 (Production analyst, Business reviewer, Control owner, Internal reviewer/auditor, Model/data specialist). Each control has an owner and a reviewer role in [config/control_catalogue_v1.1.yaml](../config/control_catalogue_v1.1.yaml). The profile owner is the Control owner (`profile.owner_role`); the matching rule owner is the Model/data specialist.

**Dependencies.**
- Python 3.11+ (tested 3.12.10) and the pinned libraries in [requirements.txt](../requirements.txt): pandas, numpy, scipy, ruptures (change-point), PyYAML, pydantic (settings validation), Jinja2 (HTML report), streamlit and plotly (classic interface), fastapi, uvicorn and httpx (web API of the new interface and its tests, D-041), anthropic (v1 only: the optional AI suggestion, D-070; not installed in V2), pytest (tests), tzdata (Paris time zone on Windows). M5 uses numpy only; scikit-learn is never imported (D-067).
- Node.js: **not** needed to use AEGIS (the interface is prebuilt in `web/dist`); only to rebuild it after a change in `web/src/` (`npm ci`, `npm run build`).
- Data: the two BIS bulk downloads of 14 December 2026 in `data/raw/`. No network access is needed at run time, except for the optional AI suggestion.
- Internal: stages exchange data through defined contracts ([INTERFACES.md](INTERFACES.md)); the interface and the CLI call the same pipeline.

**Failure handling** (brief Appendix C.1; each failure leads to a stated response, so an incomplete result is never shown as a successful run):

| Stage | Failure | Response | Proof |
|---|---|---|---|
| 1 Load | Required columns, types or file hash wrong (LD-01/02/03) | Run stops, status `FAILED_LOAD`, reason logged; evidence pack still written, marked INCOMPLETE with an AN08 alert | `test_FR_LOAD_04_corrupted_file_stops_run`, `test_FR_EVD_05_failed_load_run_has_incomplete_pack` |
| 1 Load | Row count off by > 2% (LD-04) or data too old (LD-05) | WARN, run continues | `test_FR_LOAD_02_LD04_*`, `test_FR_LOAD_02_LD05_*` |
| 2 Quality | Missing, duplicate, out-of-limits, late data | Alerts raised; bad rows excluded; run stops (`FAILED_QUALITY`) only if more than 20% of rows are excluded | `test_FR_DQ_06_*` |
| 3 Detect | A method cannot run on a series (short history, no spread, solver error) | Logged as `skipped` with a reason; the rules and other methods continue | `test_FR_DET_09_*` |
| 3 Detect | Unexpected crash | Status `FAILED_DETECT`, outputs so far kept, partial evidence pack | `test_FR_EVD_12_failure_leaves_partial_pack_and_status` |
| 4 Explain | Missing field or summary numbers not equal to the score/threshold (EX-01) | Alert marked `explanation_status = INCOMPLETE`; counted as an evidence gap | `test_FR_EXP_05_*` |
| 5 Review | Required field missing for the chosen status | Decision refused with a clear message; nothing written; alert stays unresolved | `test_FR_REV_02_*` |
| 6 Evidence | Required item or blocker missing | Pack INCOMPLETE whatever the %, AN08 evidence-gap alert listing the missing items | `test_FR_EVD_05_*` |
| Evaluation | Run not frozen, or alerts changed after freezing | Comparison refused | `test_FR_EVAL_01_*` |

## 10. Open defects

See [qa/DEFECTS.md](../qa/DEFECTS.md). At the time of writing (15 December, afternoon): D-20 and D-21 (Major, online masking) are fixed and Verified by QA. Three Minor defects are open: D-22 (an unusual sign-in return address shows a page error instead of going home; no redirect leaves the site), D-23 (an unexpected AI error gives a generic message and is not logged) and D-24 (with a non-default governance settings file, runs and the Settings screen can read different files). No Blocker or Major defect is open.
