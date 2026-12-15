# AEGIS – Roadmap for v2

Owner: tech-writer · 15 December 2026 · Status: **proposal only. Nothing on this page is built or tested in v1.** What v1 does and does not do: [LIMITATIONS.md](LIMITATIONS.md).

v1 is the datathon submission (branch `v1`, official runs of profile v1.1). These are the next steps the team has identified, in the order we would take them.

## 1. A local AI model instead of the external API

- **Today (v1):** the optional AI suggestion on You decide calls Claude Opus 5.5 through the Anthropic API, an external service. The user allowed this for the demo only, with public BIS data ([DECISIONS.md](DECISIONS.md) D-070).
- **v2:** run a language model on the team's own machine, so no data leaves it. The switch already exists: `provider: local` in [config/ai_assist_settings_v1.0.yaml](../config/ai_assist_settings_v1.0.yaml) is a placeholder that today answers "A local AI model is not available in this version." Everything around the model stays the same: "AI suggestion – you decide", the append-only AI log `ai_suggestions.jsonl`, and the RV-03 check of suggestions accepted unchanged.
- **To decide first:** which model, on which hardware (a GPU, i.e. a graphics card that runs AI models fast), and how to judge its suggestions before use.

## 2. Control classifier from the team's model pack

- The team trained a **GPU model pack** (`aegis_gpu_models.zip`, 731 MB): an XLM-RoBERTa control classifier (a language model that sorts a text into categories, saved as `.safetensors`), a TF-IDF control router (a simple word-count model) and two XGBoost classifiers, "plausibility" and "volume stability" (saved as `.joblib`).
- It is **kept outside the repository**, in `C:\Users\PC\aegis_models_v2\`, and is **not part of v1** ([DECISIONS.md](DECISIONS.md) D-072), because:
  - `.joblib` files can run code when they are loaded, so they must be checked or rebuilt before use;
  - the training data of the two XGBoost models is not documented; it must not come from the sealed error register (CLAUDE.md rule 3), or any evaluation would be unfair;
  - scikit-learn, which these files need, is blocked by Windows on the team PC (D-014);
  - about 1.1 GB unpacked is too big for git, the online server and the proof folder.
- **v2 candidate:** use the control classifier to route an issue to the right control in the catalogue (including the new controls of section 3), with a person confirming the routing, as for every AI output.

## 3. Controls for other kinds of data (HR, finance, regulatory)

The Executive MBA prototype v1.8 lists 9 business-specific controls that v1 does not code, because they do not apply to BIS credit data (jury sheet [CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx](CONTROLS_PROTOTYPE_v1.8_vs_AEGIS.xlsx), "Not implemented (as in prototype)"):

| Area | Controls |
|---|---|
| HR | HR-01 payroll headcount vs HR system headcount · HR-02 joiner and leaver consistency · HR-03 personal-data minimisation |
| Finance | FIN-01 trial balance sums to zero · FIN-02 intercompany reconciliation · FIN-03 exchange-rate validity |
| Regulatory reporting | REG-01 regulatory taxonomy · REG-02 cross-template consistency · REG-03 use of default values |

v2 would add them the AEGIS way: a new dataset in the tidy format, a new profile and catalogue version, and rule checks with their own reason codes and evidence ([README.md](../README.md) §9). HR data is personal data, so HR-03 and a data-protection review come first.

## 4. Other items carried over from v1

- Real sign-in (company single sign-on) instead of email identification, and a real four-eyes approval for settings changes ([LIMITATIONS.md](LIMITATIONS.md) §7.3).
- A permanent online service (Render files are ready; storage that survives restarts; a job store that survives restarts).
- The real reviewer-time test with human reviewers, if not done before submission ([REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md)).
- Per-country thresholds and recalibration from reviewer feedback (`feedback.csv`), through governed profile changes.
