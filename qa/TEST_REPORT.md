# AEGIS MVP – Test report (running log, owner: qa-tester)

Command: `.venv/Scripts/python -m pytest -q` (from the project root).

## Phase 0 – Foundations (2026-12-14)

Test files
- `tests/conftest.py` – project root on `sys.path`; fixtures `project_root`, `profile_path`, `catalogue_path`, `tmp_profile`, `tmp_catalogue` (mutable copies in `tmp_path`), `mutate_yaml` helper. Real config files are never edited.
- `tests/test_config.py` – NFR-01 / FR-GOV-01 / NFR-08 support:
  - valid files load (profile v1.0, catalogue v1.0, all 22 controls LD-01..05, DQ-01..05, DT-01..04, EX-01, RV-01..03, EV-01..04, brief App. C.2 fields filled); `load_all()` with defaults, explicit paths, and from another working directory;
  - `ConfigError` on: missing profile file, missing catalogue file, invalid YAML, missing field (`robust_z.threshold`), missing section (`evidence`), wrong type (`threshold: "abc"`, message names file + field), `completion_threshold_pct: 150`, robust_z window < min_history, peers window < min_history, review statuses missing one, review status renamed, catalogue without EV-02, duplicate control id;
  - static scan for hard-coded settings in `aegis/detection` and `aegis/pipeline` (+ scanner self-test);
  - `make_run_id` format `RUN-YYYYMMDD-HHMMSS-<dataset>-<4 hex>`;
  - io_utils: every `write*` function refuses to overwrite (FileExistsError, file unchanged), `copy_file_new` refuses overwrite, `append_jsonl` keeps earlier bytes, `sha256_file` correct;
  - `python -m aegis --help` exits 0 and lists run, replay, verify, freeze, evaluate, list, change.
- `tests/test_sealing.py` – FR-DATA-06 / D-008: static scan of `aegis/**` (except `aegis/evaluation/`) and `app/**` for `data/sealed` paths, quoted `"sealed"` path parts, `error_register`, and imports of `aegis.evaluation` from pipeline/detection (absolute, relative, string). Comments and docstrings are ignored; "Register sealed" UI text is allowed. Two self-tests on planted files in `tmp_path`.

Results: see the run entries below.

### Run 1 – 2026-12-14 (before pipeline-engineer modules existed)
23 failed / 8 passed / 1 skipped – `aegis.config`, `aegis.context`, `aegis.__main__` not yet written (pending, not defects).

### Run 2 – 2026-12-14 (after config.py, context.py, __main__.py delivered)
32 tests: **30 passed, 2 failed, 1 skipped**.
- Failed (both D-01, provided catalogue file): `test_FR_GOV_01_catalogue_controls_have_brief_fields`, `test_FR_GOV_01_catalogue_entries_have_no_stray_keys`.
- Skipped: `test_NFR_01_no_hardcoded_thresholds` (aegis/detection and aegis/pipeline still empty – will run in Phase 1).
- Sealing scanner refinement: `aegis/config.py:514` uses `if "sealed" in parts: raise ...` (a guard that refuses sealed paths). The scanner now allows a quoted "sealed" only when it is an operand of a comparison; building a path with "sealed" still fails (self-tests updated).
- `python -m aegis --help` exits 0 and lists run, replay, verify, freeze, evaluate, list, change (+ reviewer-time).
- Not yet present: `pyproject.toml`, `requirements.txt` (pipeline-engineer, in progress) – pytest currently runs with default discovery from the project root.

Verdict Phase 0: **GATE BLOCKED** by D-01 (Major, Lead).

### Run 3 – 2026-12-14 (after D-010: catalogue v1.1, stray keys refused, pyproject/requirements delivered)
Tests switched to `config/control_catalogue_v1.1.yaml` (version "1.1"). Added: `test_FR_GOV_01_catalogue_v1_0_refused_stray_keys`, `test_FR_GOV_01_catalogue_v1_1_restores_full_texts`, `test_FR_GOV_01_stray_control_key_raises_config_error`.
`.venv/Scripts/python -m pytest -q` (testpaths from pyproject.toml): **35 passed, 0 failed, 1 skipped** (hard-coded-settings scan, waiting for Phase 1 modules). No test imports sklearn (D-014).
D-01 Verified. Verdict Phase 0: **GATE PASSED**.
