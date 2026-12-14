# AEGIS MVP – Traceability: requirement → code → test → evidence

Brief §6.3 ("link requirements to the evidence supplied") · SRS (all IDs) · owner: tech-writer · 14 December 2026

How to read: each SRS requirement ([02_SRS.md](02_SRS.md)) → the code that implements it → the automated tests that check it (all in `tests/`, run with `.venv\Scripts\python -m pytest -q`) → where the result can be seen (evidence file in a run folder, or a screen). Test results: [qa/TEST_REPORT.md](../qa/TEST_REPORT.md).

Official runs used as evidence:
- Reference: `runs/RUN-20261214-152919-reference-539c/` (written **REF/** below)
- Test: `runs/RUN-20261214-152922-test-592b/` (written **TEST/** below)
- Replay of the reference: `runs/RUN-20261214-152928-reference-7c3d/`

Priority: M = Must, S = Should, C = Could. Status: **Done** = implemented and tested; **Partial** = implemented, only part tested or part not built; **Not implemented** = honest gap (see [LIMITATIONS.md](LIMITATIONS.md)).

## 1. Data preparation (DATA)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-DATA-01 | M | `data/raw/` + `data/raw/SOURCE_RECORD.md`; hashes also in the profile `sources` | `test_data.py::test_FR_DATA_01_raw_hashes_match_source_record` | `data/raw/SOURCE_RECORD.md`; REF/`stage1_load.json` (`sources`) | Done |
| FR-DATA-02 | M | `scripts/build_reference.py` | `test_FR_DATA_02_reference_1188_rows_and_meta`, `test_FR_DATA_02_build_reference_refuses_overwrite_of_real_outputs`, `test_FR_DATA_02_build_reference_reproducible_and_no_overwrite` | `data/reference/reference_v1.csv` + `.meta.json` | Done |
| FR-DATA-03 | M | `scripts/build_reference.py` (columns of SRS §7.1) | `test_FR_DATA_03_only_required_columns` | `data/reference/reference_v1.csv` header | Done |
| FR-DATA-04 | M | `scripts/make_test_set.py` (seed 20261214, D-016) | `test_FR_DATA_04_test_set_differs_from_reference`, `test_FR_DATA_04_test_set_same_shape_as_reference` | `data/test/test_v1.csv` + `.meta.json` | Done |
| FR-DATA-05 | M | `scripts/make_test_set.py` | `test_FR_DATA_05_register_hash_file_present` (existence only; never opened) | `data/sealed/REGISTER_HASH.txt`; TEST/`evaluation.json` (`register` hash check: matches) | Done |
| FR-DATA-06 | M | Rule D-008; register path only in `config/matching_rule_v1.0.yaml`; `aegis/config.py` refuses sealed paths | `test_sealing.py::test_FR_DATA_06_no_sealed_access_outside_evaluation`, `test_FR_DATA_06_scanner_catches_planted_violations`, `test_FR_DATA_06_scanner_allows_plain_words_and_evaluation` | Evaluation page "Register sealed" state | Done |
| FR-DATA-07 | M | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | `test_FR_DATA_07_data_dictionary_present` | `docs/DATA_DICTIONARY.md` | Done |

## 2. Stage 1 – Load (LOAD)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-LOAD-01 | M | `aegis/pipeline/load.py::stage_load`; `aegis/pipeline/runner.py::run` | `test_pipeline_load.py::test_FR_LOAD_01_both_datasets_load`; `test_pipeline_runner.py::test_FR_LOAD_01_end_to_end_run_completes`, `test_FR_LOAD_01_runs_go_to_configured_runs_folder` | REF/ and TEST/`stage1_load.json`; Home page | Done |
| FR-LOAD-02 | M | `aegis/pipeline/load.py` (LD-01…LD-05) | `test_FR_LOAD_02_controls_pass_on_reference`, `test_FR_LOAD_02_LD04_row_count_out_of_tolerance_warns`, `test_FR_LOAD_02_LD05_old_data_warns` | REF/`stage1_load.json` `checks[]`; Alerts page KPI "checks" | Done |
| FR-LOAD-03 | M | `aegis/pipeline/load.py::stage_load` | `test_FR_LOAD_03_stage1_file_keys` | REF/`stage1_load.json`, `input/` | Done |
| FR-LOAD-04 | M | `aegis/pipeline/runner.py` (`FAILED_LOAD`, evidence still built) | `test_FR_LOAD_04_corrupted_file_stops_run`; `test_evidence.py::test_FR_EVD_05_failed_load_run_has_incomplete_pack` | `run.json` status, `evidence_v1/completeness.json` INCOMPLETE + `an08_alert.json` | Done |

## 3. Stage 2 – Data quality (DQ)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-DQ-01 | M | `aegis/pipeline/quality.py::stage_quality` (DQ-01) | `test_pipeline_quality.py::test_FR_DQ_01_missing_period_vs_missing_value`, `test_FR_DQ_01_latest_period_missing_is_high`, `test_FR_DQ_01_latest_value_empty_is_high`; `test_pipeline_explain.py::test_FR_DQ_test_run_has_each_data_quality_reason` | TEST/`stage2_quality.json` (DQ-01 WARN); alerts AN01 MISSING_PERIOD / MISSING_VALUE in TEST/`stage4_alerts.json` | Done |
| FR-DQ-02 | M | `quality.py` (DQ-02) | `test_FR_DQ_02_duplicate` | TEST/`stage2_quality.json` (DQ-02 FAIL); AN02 alert | Done |
| FR-DQ-03 | M | `quality.py` (DQ-03, limits from profile; AN03 OUT_OF_LIMITS, D-012) | `test_FR_DQ_03_out_of_limits` | `stage2_quality.json` | Done |
| FR-DQ-04 | M | `quality.py` (DQ-04) | `test_FR_DQ_04_timeliness` | `stage2_quality.json` | Done |
| FR-DQ-05 | M | `quality.py` (DQ-05 counts) | `test_FR_DQ_05_reconciliation` | `stage2_quality.json` `counts`; `evidence_v1/summary_metrics.json` `rows` | Done |
| FR-DQ-06 | M | `quality.py`, `runner.py` (stop above `quality.stop_if_excluded_pct_above`) | `test_FR_DQ_06_outputs_and_clean_csv`, `test_FR_DQ_06_stop_above_excluded_threshold`, `test_FR_DQ_06_continue_below_excluded_threshold`, `test_FR_DQ_reference_is_clean` | `stage2_quality.json`, `stage2_clean.csv` | Done |

## 4. Stage 3 – Detection (DET)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-DET-01 | M | `aegis/detection/rules.py::Rules` (DT-02) | `test_detection.py::test_FR_DET_01_stale_three_identical_values`, `test_FR_DET_01_two_identical_values_no_alert`, `test_FR_DET_01_no_stale_alert_on_reference` | TEST/`evaluation.md` (both repeated-value changes found by M1); no AN05 in REF | Done |
| FR-DET-02 | M | `rules.py::Rules` (DT-03) | `test_FR_DET_02_cross_series`, `test_FR_DET_02_no_cross_series_alert_on_reference` | TEST/`evaluation.md` (cross-series change found); Alerts page two-series chart | Done |
| FR-DET-03 | M | `aegis/detection/robust_z.py::RobustZ` (M2) | `test_FR_DET_03_spike_and_drop`, `test_FR_DET_03_severity_follows_score`, `test_FR_DET_03_short_series_skipped_not_crash`, `test_FR_DET_03_window_from_profile` | REF/`stage4_alerts.json` (35 M2 alerts); Alerts page chart with expected band | Done |
| FR-DET-04 | M | `aegis/detection/changepoint.py::ChangePoint` (M3, PELT) | `test_FR_DET_04_persistent_shift`, `test_FR_DET_04_one_off_spike_is_not_a_shift` | TEST/`evaluation.md` (both level shifts found, M3 among methods) | Partial: PELT done; **CUSUM not implemented** (logged as skipped, D-028) |
| FR-DET-05 | M | `aegis/detection/peers.py::Peers` (M4, D-025) | `test_FR_DET_05_peer_divergence` | REF/`stage4_alerts.json` (AN06 with `comparison_group`, peer values); Alerts page peers chart | Done |
| FR-DET-06 | S | `aegis/detection/__init__.py::build_methods` (M5 slot only) | `test_FR_DET_no_sklearn_import` (checks scikit-learn is not imported) | profile `iforest.enabled: false`; `model_evidence.json` has no M5 | **Not implemented** (M5 not built, D-014) |
| FR-DET-07 | M | method classes `model_evidence()`; `aegis/pipeline/runner.py` writes `model_evidence.json` | `test_FR_DET_07_model_evidence_and_method_version`, `test_FR_DET_raw_alert_contract` | REF/`model_evidence.json`; `method_version` in every alert | Done |
| FR-DET-08 | M | `aegis/detection/ranking.py::rank_and_group`; `consolidate.py` | `test_FR_DET_08_ranking_without_gaps`, `test_FR_DET_08_ranking_tie_breaks`; `test_pipeline_explain.py::test_FR_EXP_02_groups_ranked_without_gaps` | REF/`stage4_alerts.json` `groups` (ranks 1–44); Alerts page ranked table | Done |
| FR-DET-09 | S | `aegis/detection/base.py::skip`, `__init__.py::run_detection` | `test_FR_DET_09_solver_failure_is_skipped`, `test_FR_DET_09_empty_input_no_crash` | `stage3_detect.json` `skipped[]` | Done |
| FR-DET-10 | M | deterministic methods, sorted processing | `test_FR_DET_10_two_calls_identical`, `test_FR_DET_10_row_order_does_not_matter`, `test_FR_DET_run_detection_is_pure`; `test_pipeline_runner.py::test_FR_DET_10_determinism_two_reference_runs` | REF/`replay_RUN-20261214-152928-reference-7c3d.json` (61/61 identical, max diff 0) | Done |

## 5. Stage 4 – Explanation (EXP)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-EXP-01 | M | `aegis/pipeline/explain.py::explain_alert`, `stage_explain`; `aegis/models.py::Alert` | `test_pipeline_explain.py::test_FR_EXP_01_all_mandatory_fields`; `test_e2e.py::test_SRS6_4_every_alert_reason_code_observations_80_words` | REF/ and TEST/`stage4_alerts.json`; `completeness.json` alert items | Done |
| FR-EXP-02 | M | `aegis/models.py::make_alert_id`, `make_group_id` | `test_FR_EXP_02_alert_id_and_group_id_format`, `test_FR_EXP_02_groups_ranked_without_gaps` | Replay file: identical IDs | Done |
| FR-EXP-03 | M | `explain.py` templates (`_t_point`, `_t_shift`, …), `word_count`, `forbidden_found` | `test_FR_EXP_03_summaries_short_and_no_forbidden_words` | Alert summaries (Alerts page, `report.html`) | Done |
| FR-EXP-04 | M | detection `supporting_window`/`obs`; `explain.py` | `test_FR_EXP_04_supporting_observations`, `test_FR_EXP_04_previous_and_next_quarters_on_reference` | Alerts page "supporting observations" table | Done |
| FR-EXP-05 | M | `explain.py::ex01_problems` (EX-01, exact number check after QA defect D-02) | `test_FR_EXP_05_template_alert_is_complete`, `test_FR_EXP_05_number_mismatch_marks_incomplete`, `test_FR_EXP_05_missing_field_marks_incomplete`, `test_FR_EXP_05_number_check_is_exact`, `test_FR_EXP_05_missing_reference_values_marks_incomplete` | `stage4_alerts.json` `ex01`; `summary_metrics.json` `explanation_incomplete` = 0 | Done |
| FR-EXP-06 | M | `explain.py::stage_explain`, `alerts_csv_text` | `test_FR_EXP_06_json_and_csv_written` | REF/`stage4_alerts.json`, `stage4_alerts.csv` | Done |

## 6. Stage 5 – Human review (REV)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-REV-01 | M | profile `review.statuses`; `aegis/models.py::Alert.review_status` | `test_pipeline_review.py::test_FR_REV_01_profile_statuses` | Review page status selector | Done |
| FR-REV-02 | M | `aegis/pipeline/review.py::validate_decision`, `record_decision` | `test_FR_REV_02_complete_decision_is_valid`, `test_FR_REV_02_missing_required_field_refused`, `test_FR_REV_02_status_new_refused`, `test_FR_REV_02_unknown_status_refused`, `test_FR_REV_02_bad_feedback_label_refused`, `test_FR_REV_02_target_date_before_decision_refused`, `test_FR_REV_02_decided_at_needs_timezone`, `test_FR_REV_02_record_refuses_incomplete_and_alert_stays_new`, `test_FR_REV_02_record_refuses_unknown_alert`; `test_ui.py::test_FR_REV_02_review_page_refuses_missing_fields` | Review page inline messages; `reviews.jsonl` | Done |
| FR-REV-03 | M | `review.py::record_decision`, `current_status`, `decision_history`; `io_utils.append_jsonl` | `test_FR_REV_03_append_only_versions`, `test_FR_REV_03_decided_at_defaults_to_paris_time` | `reviews.jsonl`; Review page decision history | Done |
| FR-REV-04 | M | `review.py::close_review` → `aegis/evidence/pack.py::build_evidence` | `test_evidence.py::test_FR_REV_04_close_review_creates_v2_with_reviews`; `test_e2e.py::test_SRS6_7_ui_review_decision_then_close_review` | `evidence_v2/` (v1 kept); Review page button "Close review & regenerate evidence" | Done |
| FR-REV-05 | S | `review.py::review_reminders`; Review page `overdue` | `test_FR_REV_05_overdue_deferred_reminder` | Review page overdue list | Done |
| FR-REV-06 | S | `review.py::feedback_csv_text` | `test_FR_REV_06_feedback_csv` | Review page "Download feedback (CSV)" | Done |
| FR-REV-07 | C | – | – | – | **Not implemented** (C): the app never proposes a status, so RV-03 has nothing to check |

## 7. Stage 6 – Evidence (EVD)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-EVD-01 | M | `aegis/evidence/pack.py::build_evidence`, `_new_version_dir` | `test_evidence.py::test_FR_EVD_01_pack_has_all_components`, `test_FR_EVD_01_second_build_creates_v2_and_keeps_v1` | REF/`evidence_v1/` (7 files) + run files; Evidence page | Done |
| FR-EVD-02 | M | `aegis/evidence/manifest.py` | `test_FR_EVD_02_manifest_hashes_recompute` | REF/`evidence_v1/manifest.json`; Evidence page manifest table | Done |
| FR-EVD-03 | M | `config/evidence_checklist_v1.0.yaml`; `aegis/evidence/checklist.py::validate_checklist`, `ChecklistEvaluator` | `test_FR_EVD_04_completion_at_least_95_and_complete` (uses the checklist) | `config_snapshot/evidence_checklist_v1.0.yaml`; `completeness.json` `items[]` | Done |
| FR-EVD-04 | M | `checklist.py::evaluate_checklist` | `test_FR_EVD_04_completion_at_least_95_and_complete`, `test_FR_EVD_04_zeros_written_not_blank`; `test_e2e.py::test_SRS6_5_completion_and_complete_rule` | REF/ and TEST/`evidence_v1/completeness.json` (100%); Evidence page gauge | Done |
| FR-EVD-05 | M | `pack.py::make_an08_alert`; EV-01/EV-02 in `checklist.py` | `test_FR_EVD_05_missing_blocker_marks_incomplete`, `test_FR_EVD_05_missing_profile_snapshot_marks_incomplete`, `test_FR_EVD_05_failed_load_run_has_incomplete_pack` | `completeness.json` `blockers`, `controls`; `an08_alert.json` when incomplete; Evidence page red blockers | Done |
| FR-EVD-06 | M | `aegis/evidence/report.py::render_report`, `templates/` | `test_FR_EVD_06_report_html` | REF/`evidence_v1/report.html` | Partial: HTML only, **no PDF** (D-020) |
| FR-EVD-07 | M | `pack.py::build_environment` | `test_FR_EVD_07_environment_keys` | REF/`evidence_v1/environment.json` | Done |
| FR-EVD-08 | M | `load.py` (copy to `input/` + `.sha256`) | `test_FR_EVD_08_input_copy_hash` | REF/`input/reference_v1.csv` + `.sha256` | Done |
| FR-EVD-09 | M | `aegis/evidence/replay.py::replay`, `compare_alerts` | `test_FR_EVD_09_replay_identical_ids_and_scores`, `test_FR_EVD_09_replay_detects_difference`; `test_e2e.py::test_SRS6_6_cli_replay_identical` | REF/`replay_RUN-20261214-152928-reference-7c3d.json`; Evidence page "Replay the run" | Done |
| FR-EVD-10 | S | `aegis/evidence/verify.py::verify` | `test_FR_EVD_10_verify_intact_on_untouched_run`, `test_FR_EVD_10_verify_detects_modified_file`, `test_FR_EVD_10_verify_detects_missing_file`, `test_FR_EVD_10_verify_cli_exit_code`; `test_e2e.py::test_SRS6_1_cli_list_and_verify` | `aegis verify` output (REF: 22/22 intact); Evidence page "Verify integrity" | Done |
| FR-EVD-11 | M | `aegis/context.py::add_years`, `create_run_context` (from profile) | `test_FR_EVD_11_retention_from_profile` | REF/`run.json` `retention_years`, `retention_until` | Done |
| FR-EVD-12 | M | `aegis/context.py::RunWriter`, `runner.py` | `test_pipeline_load.py::test_FR_EVD_12_failure_leaves_partial_pack_and_status` | `execution_log.jsonl`; `run.json` `FAILED_<STAGE>` | Done |

## 8. Interface (UI)

UI pages are in `app/` (`Home.py`, `pages/1_Alerts.py` … `pages/8_Governance.py`, shared parts in `app/ui/`). Every page is started in two smoke tests: `test_ui.py::test_FR_UI_pages_start_on_sample_fixture` and `test_FR_UI_pages_start_on_real_reference_run` (no exception, no error message). Where no other test exists, the page was checked by hand and by these smoke tests only.

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-UI-01 | M | `app/Home.py` | `test_e2e.py::test_SRS6_1_ui_run_button_creates_completed_run[reference/test]` + smoke tests | Home page | Done |
| FR-UI-02 | M | `app/pages/1_Alerts.py`, `app/ui/components.py` | smoke tests | Alerts page (KPI row, filters, ranked table) | Done (filters checked by hand) |
| FR-UI-03 | M | `1_Alerts.py`, `app/ui/alert_view.py`, `app/ui/charts.py` | smoke tests | Alerts page detail, charts | Done (checked by hand) |
| FR-UI-04 | M | `app/pages/2_Review.py` → `review.validate_decision` | `test_ui.py::test_FR_REV_02_review_page_refuses_missing_fields`; `test_e2e.py::test_SRS6_7_ui_review_decision_then_close_review` | Review page | Done |
| FR-UI-05 | M | `app/pages/4_Runs.py` → `aegis/pipeline/runs.py::list_runs` | smoke tests; `test_pipeline_runner.py::test_NFR_runs_list_and_load` | Runs page | Done |
| FR-UI-06 | M | `app/pages/3_Evidence.py` → `verify`, `replay` | smoke tests; backend tests FR-EVD-09/10 | Evidence page | Done |
| FR-UI-07 | M | `app/pages/5_Evaluation.py` → `aegis/evaluation/freeze.py`, `evaluate.py` | `test_ui.py::test_FR_UI_07_evaluation_locked_before_freeze` | Evaluation page (locked, then results) | Done |
| FR-UI-08 | M | `app/pages/6_Reviewer_time_test.py` → `aegis/evaluation/reviewer_time.py` | `test_e2e.py::test_FR_UI_08_reviewer_time_record_and_summarize`, `test_FR_UI_08_reviewer_time_fewer_than_10_alerts_refused`, `test_FR_UI_08_reviewer_time_status_new_refused`, `test_FR_UI_08_reviewer_time_invalid_session_writes_nothing` | Reviewer time test page; `reviewer_time/` | Done (tool); human session pending |
| FR-UI-09 | S | `app/pages/7_Monitoring.py` | smoke tests | Monitoring page | Done (checked by hand) |
| FR-UI-10 | S | `app/pages/8_Governance.py` → `aegis/governance/change.py` | smoke tests; FR-GOV-03 tests | Governance page | Done |
| FR-UI-11 | S | `app/ui/components.py` (role selector), `app/ui/state.py::get_role` | `test_ui.py::test_FR_UI_11_review_disabled_for_other_roles` | Sidebar "Your role" | Done |
| FR-UI-12 | M | `app/ui/components.py::alert_banner`, `app/ui/theme.py`, `.streamlit/config.toml` | `test_ui.py::test_FR_UI_alert_pages_show_possible_issue_banner` | Banner on Alerts and Review pages | Done |

## 9. Evaluation (EVAL)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-EVAL-01 | M | `aegis/evaluation/freeze.py::freeze`; `evaluate.py` refuses unfrozen runs | `test_evidence.py::test_FR_EVAL_01_evaluate_refuses_unfrozen`, `test_FR_EVAL_01_evaluate_refuses_alerts_changed_after_freeze`, `test_FR_EVAL_01_freeze_once_and_refuses_failed_run`, `test_FR_EVAL_01_evaluate_refuses_reference_dataset`; `test_e2e.py::test_CLI_evaluate_refused_before_freeze`, `test_CLI_evaluate_refused_after_alerts_changed`, `test_CLI_freeze_refused_on_failed_run_and_unknown_run` | TEST/`frozen.json` (frozen 15:29:31, before evaluation 15:29:35) | Done |
| FR-EVAL-02 | M | `config/matching_rule_v1.0.yaml`; `evaluate.py::alert_matches`, `error_window` | `test_FR_EVAL_02_period_window_first_to_last_plus_one`, `test_FR_EVAL_02_deleted_row_only_missing_period`, `test_FR_EVAL_02_an07_other_series_counts` | TEST/`config_snapshot/matching_rule_v1.0.yaml` | Done |
| FR-EVAL-03 | M | `evaluate.py::evaluate`, `compare`, `evaluation_markdown` | `test_FR_EVAL_03_evaluate_with_synthetic_register`, `test_FR_EVAL_03_compare_counts_and_excludes_an08`; `test_e2e.py::test_SRS6_2_freeze_then_evaluate_mechanics` | TEST/`evaluation.json`, `evaluation.md`: 11/11 found, recall 100%, precision 28.0%; Evaluation page | Done |
| FR-EVAL-04 | M | document | – (document) | [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) | Done |
| FR-EVAL-05 | M | `reviewer_time.py::summarize`, `results_markdown`; document | FR-UI-08 tests | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) | Partial: tool rehearsal only; **real human results pending** |

## 10. Governance (GOV) and command line (CLI)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| FR-GOV-01 | M | `config/control_catalogue_v1.1.yaml` (v1.0 kept, D-010); `aegis/config.py::load_catalogue` | `test_config.py::test_FR_GOV_01_catalogue_has_all_controls`, `test_FR_GOV_01_catalogue_controls_have_brief_fields`, `test_FR_GOV_01_catalogue_entries_have_no_stray_keys`, `test_FR_GOV_01_catalogue_v1_0_refused_stray_keys`, `test_FR_GOV_01_catalogue_v1_1_restores_full_texts`, `test_FR_GOV_01_stray_control_key_raises_config_error`, `test_FR_GOV_01_catalogue_missing_control_raises_config_error`, `test_FR_GOV_01_catalogue_duplicate_control_raises_config_error` | REF/`config_snapshot/control_catalogue_v1.1.yaml`; Governance page catalogue table | Done |
| FR-GOV-02 | M | `aegis/context.py`, `pack.py::build_environment` | `test_FR_EVD_07_environment_keys`, `test_FR_DET_07_model_evidence_and_method_version` | REF/`run.json` (profile, catalogue, checklist versions); `environment.json` `versions` | Done |
| FR-GOV-03 | S | `aegis/governance/change.py::change`, `request_change`, `activate_profile`; CLI `change` | `test_e2e.py::test_FR_GOV_03_change_creates_new_version`, `test_FR_GOV_03_change_refused`, `test_FR_GOV_03_change_needs_reason_and_requester` | `governance/change_log.jsonl`; Governance page (no official change made, D-034) | Done |
| CLI (§4.11) | M/S | `aegis/__main__.py::build_parser` (run, replay, verify, freeze, evaluate, list, change, reviewer-time) | `test_config.py::test_NFR_08_cli_help_lists_commands`; `test_e2e.py::test_SRS6_1_cli_run_completed_with_complete_evidence`, `test_SRS6_1_cli_list_and_verify`, `test_SRS6_6_cli_replay_identical` | [README.md](../README.md) §3 | Done |
| Scheduling (§4.11) | S | Windows Task Scheduler command | – | [README.md](../README.md) §7 | Documented only (A4) |

## 11. Non-functional requirements (NFR)

| ID | P | Code | Tests | Evidence / screen | Status |
|---|---|---|---|---|---|
| NFR-01 | M | `config/*.yaml`; `aegis/config.py` (pydantic validation) | `test_config.py::test_NFR_01_*` (18 tests, incl. `test_NFR_01_no_hardcoded_thresholds`, `test_NFR_01_hardcoded_scanner_self_test`) | `config/`; `config_snapshot/` in each run | Done (fixed method constants listed in [METHODS.md](METHODS.md) §9, D-028) |
| NFR-02 | M | `aegis/pipeline/*`, `aegis/detection/*`, `aegis/evidence/*` separate; UI and CLI call `runner.run` | `test_FR_DET_run_detection_is_pure`, `test_FR_DET_raw_alert_contract`; UI and CLI e2e tests | [INTERFACES.md](INTERFACES.md) | Done |
| NFR-03 | M | `requirements.txt` (pinned); seeds in profile | `test_FR_DET_10_*`, `test_FR_EVD_09_*` | `environment.json` (`pip_freeze`, `aegis_source_sha256`, seeds) | Done |
| NFR-04 | M | – | `test_pipeline_runner.py::test_NFR_04_reference_run_under_60_seconds` | `execution_log.jsonl` timestamps (about 2–3 s per run) | Done |
| NFR-05 | M | `setup.bat`, `run_app.bat`, `pathlib`, `python -m` | clean-copy test by qa-tester ([qa/FINAL_QA_REPORT.md](../qa/FINAL_QA_REPORT.md)) | [README.md](../README.md) §1–2 | Done on Windows 11; Linux not part of the final acceptance |
| NFR-06 | M | `aegis/io_utils.py` (`write_*_new`, `append_jsonl`, `copy_file_new`) | `test_NFR_08_io_utils_writer_refuses_overwrite`, `test_NFR_08_copy_file_new_refuses_overwrite`, `test_NFR_08_append_jsonl_keeps_previous_lines`, `test_FR_EVD_01_second_build_creates_v2_and_keeps_v1`, `test_FR_REV_03_append_only_versions` | `evidence_v1` unchanged after v2; `reviews.jsonl` | Done |
| NFR-07 | M | no network calls; `.streamlit/config.toml` `gatherUsageStats = false` | `test_FR_DET_no_sklearn_import` (no optional ML import); code review | [LIMITATIONS.md](LIMITATIONS.md) §3 | Done (no automated network test) |
| NFR-08 | M | `tests/` | full suite (`pytest -q`); reference run, each error type (synthetic and official evaluation), missing evidence → INCOMPLETE + AN08, replay, sealing, ≤ 80 words, required review fields | [qa/TEST_REPORT.md](../qa/TEST_REPORT.md) | Done |
| NFR-09 | M | UI texts; docs | `test_FR_UI_alert_pages_show_possible_issue_banner`, `test_FR_EXP_03_summaries_short_and_no_forbidden_words` | [GLOSSARY.md](GLOSSARY.md) | Done |

## 12. SRS §6 definition of done → proof

| # | Criterion | Proof |
|---|---|---|
| 1 | Both datasets end-to-end from UI and CLI | `test_SRS6_1_*`; REF/ and TEST/ `run.json` COMPLETED |
| 2 | Test run frozen, then evaluated; recall ≥ 9/11 | TEST/`frozen.json`, `evaluation.md`: 11/11, precision 28.0% |
| 3 | Reference run alerts explained | [REFERENCE_RUN_NOTES.md](REFERENCE_RUN_NOTES.md) (44 groups) |
| 4 | 100% alerts with reason code + supporting observations; ≤ 80 words | `test_SRS6_4_*`; `completeness.json` alert items 100% |
| 5 | Evidence ≥ 95%, COMPLETE only if nothing missing | REF/ and TEST/`evidence_v1/completeness.json` 100% COMPLETE; `test_SRS6_5_*`, `test_FR_EVD_05_*` |
| 6 | Replay identical IDs, score diff ≤ 1e-9 | REF/`replay_RUN-20261214-152928-reference-7c3d.json` (61/61, diff 0) |
| 7 | Review decision in UI, required fields enforced, evidence v2 | `test_SRS6_7_ui_review_decision_then_close_review`; demo ([DEMO_SCRIPT.md](DEMO_SCRIPT.md)) |
| 8 | Reviewer-time tool works; results file labelled | [REVIEWER_TIME_TEST.md](REVIEWER_TIME_TEST.md) (rehearsal labelled; real session pending) |
| 9 | pytest green; README tested from a clean copy | [qa/TEST_REPORT.md](../qa/TEST_REPORT.md), [qa/FINAL_QA_REPORT.md](../qa/FINAL_QA_REPORT.md) |
| 10 | All docs present | [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) |
