# AEGIS – Roadmap for v2

Owner: tech-writer · 15 December 2026, updated the same evening for V2 (branch `v2`) and on 16 December 2026 (D-084 to D-089) · What v1 and V2 do and do not do: [LIMITATIONS.md](LIMITATIONS.md) (§0 for V2).

v1 is the datathon submission (branch `v1`, official runs of profile v1.1). V2 (branch `v2`) builds on it. This page shows what V2 has done and what is still to come.

## Done in V2 (15–16 December 2026)

| Item | Status | Where |
|---|---|---|
| **No external AI provider.** The Anthropic AI assistant of v1 is removed. RV-03 is "Not active" again (D-075). The "local model instead of the external API" step of the first roadmap is replaced by the team's own model service below. | Done | [API.md](API.md) §13 |
| **Team's own model service, used as an API** (D-074, D-079). On the team's OVH server: XGBoost **plausibility** (Plausible / Doubtful / Implausible), XGBoost **volume stability** (Stable / Drifting / Broken), and the XLM-RoBERTa **control sorter** over 31 controls ("the model is unsure" under 50 %). Called only on a click, by the AEGIS server. Logged in `model_opinions.jsonl` (append-only, checklist v1.2). | Done, **experimental, for information only**: it changes no score, importance, alert ID or evaluation | [API.md](API.md) §14, [EVIDENCE_FIELDS.md](EVIDENCE_FIELDS.md) |
| The model pack is **not inside AEGIS**. The `.joblib` / `.safetensors` files of D-072 stay on the model server, so AEGIS never loads them, and scikit-learn is still not needed on the team PC. | Done | D-072, D-074 |
| **Accounts and roles** (D-076, D-078). Superadmin `admin@societe-generale.fr`; an admin adds `@societe-generale.fr` people with roles (viewer, reviewer, analyst, approver, admin) in Settings → Access management. Sign-in by typing the email, no password. Every account change is logged. | Done. **Known risk:** identification, not proof of identity | [API.md](API.md) §15 |
| **Real four-eyes approval of settings changes** (requester ≠ approver), also online (D-076, D-080). | Done | `governance/change_approvals.jsonl` |
| **Permanent online service at no cost**: Render free + Neon free (Frankfurt), live at <https://aegis-v2-vys8.onrender.com>; data copied to Neon and restored at each start (D-082, D-083). The models stay on the team's server, called as an API. | Done, tested live on 15 December ([qa/live_render_run1.txt](../qa/live_render_run1.txt)) | [render.yaml](../render.yaml); option not used: [DEPLOY_V2.md](DEPLOY_V2.md) |
| **Language model opinion (Ministral)** (D-084, D-085). The team's fine-tuned `aegis-ministral:v2` on the team's GPU server names a control and a recommended action for one alert, on click, in the background. Also on the validation data since settings v1.3. Information only, logged in `model_opinions.jsonl`. | Done | [API.md](API.md) §14 |
| **Ministral answers in the screen's language** (D-087). French uses the French instructions built into the model; English sends the English instructions with the question, exactly the ones used in training (settings v1.4). Training facts: [METHODS.md](METHODS.md) §11.1. Measured: ~48 s FR, ~62 s EN on the team's server. | Done | `config/model_service_settings_v1.4.yaml` |
| **French alert explanations and control names** (D-086). Built on display from the saved values; the official English text stays in the proof folder. Old checks get French too. | Done | `config/french_texts_v1.0.yaml`, `aegis/pipeline/explain_fr.py` |
| **"Detection validation"** replaces "Practice results" (D-088): validation data (known issues), sealed list of known issues, a "Validation result" panel. Wording only; numbers unchanged (11 of 11). | Done | [GLOSSARY.md](GLOSSARY.md) |
| **Import BIS portal downloads directly** (D-089): `WS_TC`, `WS_CREDIT_GAP`, .zip or .csv, several at once, converted with the profile's rules. | Done | [README.md](../README.md) §1.1, [DATA_DICTIONARY.md](DATA_DICTIONARY.md) §2.1 |

## Still to do

### 1. Make the model opinion trustworthy enough to use

- **Document the training data** of the three models: source, period, labels, and proof that none of it comes from the sealed error register (CLAUDE.md rule 3). Until then the opinion stays experimental.
- **Measure the models on AEGIS data.** For example: on the reference run, how often the plausibility model agrees with reviewer decisions, and whether the control sorter's top 3 contains the control AEGIS itself names. The sorter answered only 19 % on a real AEGIS alert text, so it may need training on AEGIS-style texts.
- **Agree the input definitions** with the model team (for example whether a ratio change is in % or in points). The setting already exists in `config/model_service_settings_v1.1.yaml`.
- **Ministral:** re-run the training notebooks of [models/training/](../models/training/) on a Colab GPU and keep their outputs, so the reported loss and 10-of-10 result can be checked; measure it on real AEGIS alerts (the only benchmark is 10 unseen synthetic cases), and measure the quality of its English answers (and the share flagged "language not followed") before relying on them. Reduce the answer time (about 1 minute).
- **French explanations:** have a French-speaking reviewer read a sample of the generated French texts and confirm the team's French control names with the control owner.
- Only after that, decide through a governed change whether an opinion may influence anything (for example the order of the list). A person would still decide every alert.

### 2. Real sign-in

- Replace sign-in by email with the company single sign-on (SSO), or at least one-time sign-in links for administrators (`admin_requires_link`, reserved in the settings, not built).
- Move accounts from a file to a database if several servers are needed (the store interface is ready: `api/accounts_store.py`).

### 3. Controls for other kinds of data (HR, finance, regulatory)

The Executive MBA prototype v1.8 lists 9 business-specific controls that AEGIS does not code, because they do not apply to BIS credit data (jury sheet [CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx](CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx), "Not implemented (as in prototype)"):

| Area | Controls |
|---|---|
| HR | HR-01 payroll headcount vs HR system headcount · HR-02 joiner and leaver consistency · HR-03 personal-data minimisation |
| Finance | FIN-01 trial balance sums to zero · FIN-02 intercompany reconciliation · FIN-03 exchange-rate validity |
| Regulatory reporting | REG-01 regulatory taxonomy · REG-02 cross-template consistency · REG-03 use of default values |

They would be added the AEGIS way: a new dataset in the tidy format, a new profile and catalogue version, and rule checks with their own reason codes and evidence ([README.md](../README.md) §9). The team's control sorter already knows 31 controls (to confirm: the 31 of the prototype, which include these 9). It could then suggest which control an issue belongs to, with a person confirming. HR data is personal data, so HR-03 and a data-protection review come first.

### 4. Running the service

- A job store that survives restarts (background jobs are still held in memory).
- Keep settings changes made on the server across rebuilds. Today they are reset at each rebuild on purpose, and lasting changes are made in git ([DEPLOY_V2.md](DEPLOY_V2.md) §7).
- Automatic backups of the volumes.

### 5. Carried over from v1

- The real reviewer-time test with human reviewers ([REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md)).
- Per-country thresholds and recalibration from reviewer feedback (`feedback.csv`), through governed profile changes.
