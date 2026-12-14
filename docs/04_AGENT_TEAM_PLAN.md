# AEGIS MVP – Agent team and delivery plan

Version 1.0 · 14 December 2026 · Hard deadline: Wed 16 Dec 2026, 12:00 Paris (aim to finish everything by Tue 16 Dec 20:00 at the latest, leaving Wednesday morning for rehearsal).

## 1. The team

Only the **Lead** talks to the user. All other agents are Claude Code subagents (`.claude/agents/*.md`). They never talk to the user; they report to the Lead. Agents never talk to each other directly: the Lead passes work, results and defects between them.

| Agent | File | Owns (only this agent edits these paths) |
|---|---|---|
| **Lead** (main Claude Code session) | `CLAUDE.md` | `docs/PROGRESS.md`, `docs/DECISIONS.md`, integration, git commits, final summary |
| data-engineer | `.claude/agents/data-engineer.md` | `scripts/build_reference.py`, `scripts/make_test_set.py`, `data/reference/`, `data/test/`, `data/sealed/`, `docs/DATA_DICTIONARY.md` |
| pipeline-engineer | `.claude/agents/pipeline-engineer.md` | `aegis/config.py`, `models.py`, `context.py`, `io_utils.py`, `aegis/pipeline/*`, `aegis/__main__.py`, `requirements.txt`, `pyproject.toml`, `setup.bat`, `run_app.bat` |
| detection-scientist | `.claude/agents/detection-scientist.md` | `aegis/detection/*`, `docs/METHODS.md` |
| evidence-engineer | `.claude/agents/evidence-engineer.md` | `aegis/evidence/*`, `aegis/evaluation/*`, `aegis/governance/*`, `config/evidence_checklist_v1.0.yaml`, `config/matching_rule_v1.0.yaml`, `docs/EVIDENCE_FIELDS.md` |
| ui-ux-designer | `.claude/agents/ui-ux-designer.md` | `app/*`, `.streamlit/*` |
| qa-tester | `.claude/agents/qa-tester.md` | `tests/*`, `qa/*` (defect list, test reports) |
| tech-writer | `.claude/agents/tech-writer.md` | `README.md`, remaining `docs/*.md` (GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST) |

Shared, read-only for all: `docs/01_ANALYSIS.md`, `docs/02_SRS.md`, `docs/03_TECHNICAL_DESIGN.md`, `config/profile_bis_credit_v1.0.yaml`, `config/control_catalogue_v1.0.yaml`, `data/raw/`.
If an agent needs a change in a file it does not own, it asks the Lead in its report; the Lead routes it to the owner.

## 2. The QA loop (how work is checked and sent back)

1. An agent finishes a task and reports: what it built, files changed, how to run it, tests it ran.
2. The Lead sends the result to **qa-tester**.
3. qa-tester writes/runs tests against the SRS acceptance criteria and checks the screens. It writes every problem to `qa/DEFECTS.md`:
   `| D-xx | severity (Blocker/Major/Minor) | requirement ID | owner agent | what fails | how to reproduce | status (Open/Fixed/Verified) |`
4. The Lead sends each Open defect to its **owner agent** with the reproduction steps.
5. The owner fixes it and reports back; qa-tester re-tests and marks it Verified or re-opens it.
6. A phase is closed only when qa-tester reports **no Open Blocker or Major defects** for that phase.

## 3. Phases (the Lead runs them in order, without stopping, launching agents in parallel where marked ∥)

### Phase 0 – Foundations (sequential, ~45 min)
- Lead: `git init`, create the folder layout of `03_TECHNICAL_DESIGN.md` §3, `docs/PROGRESS.md`.
- pipeline-engineer: requirements.txt (pinned), virtual env instructions, `aegis/models.py` (all contracts), `config.py` (loads and validates the 2 provided YAML files), `context.py`, `io_utils.py`, CLI skeleton, `run_app.bat`/`setup.bat`.
- qa-tester: pytest setup, `tests/test_config.py`, `tests/test_sealing.py` (static scan: no path to `data/sealed` in `aegis/pipeline` or `aegis/detection`).
- Gate: `pytest` green, `python -m aegis --help` works.

### Phase 1 – Build the parts (∥ five agents at once, ~3 h)
- ∥ data-engineer: reference dataset (1,188 rows) + meta; test dataset + sealed register (11 errors, random positions, seed); data dictionary.
- ∥ pipeline-engineer: stage 1 Load (LD-01…05), stage 2 Quality (DQ-01…05), runner writing each stage output, `run.json`, execution log.
- ∥ detection-scientist: M1 rules (DT-02, DT-03), M2 robust z, M3 change-point, M4 peers, ranking/grouping, `model_evidence`. Develops and calibrates **on the reference dataset only**; may create its own synthetic toy series for unit tests. Never reads `data/sealed/` or `scripts/make_test_set.py` output details.
- ∥ evidence-engineer: manifest, checklist YAML + completeness calculation, environment.json, HTML report template, verify (EV-03), matching rule YAML.
- ∥ ui-ux-designer: theme, layout, all 9 pages built against a **fixture run** (`app/fixtures/sample_run/` that follows the data contracts), so the UI does not wait for the backend.
- Then qa-tester: unit tests for each part; defects loop.

### Phase 2 – Integrate (∥ where possible, ~3 h)
- pipeline-engineer: stage 4 Explain (templates, EX-01 check), stage 5 Review (validation per status, append-only JSONL), end-to-end runner stages 1→4→6.
- evidence-engineer: evidence v1/v2 generation, replay (EV-04), freeze, evaluate, reviewer-time test backend, governance change (S).
- ui-ux-designer: switch every page from fixtures to real runs; Review form wired to `validate_decision`; Evidence page buttons (verify, replay); Evaluation page with sealed/unsealed states; reviewer-time test page with timers.
- qa-tester: end-to-end tests: reference run, test run, freeze → evaluate, review decision → evidence v2, replay identical, delete a file → INCOMPLETE + AN08, summaries ≤ 80 words and no forbidden words, required fields refused; UI smoke test (`streamlit run` headless + `AppTest` where possible).
- Gate: SRS §6 items 1–7 pass.

### Phase 3 – Results, docs and demo readiness (~2 h)
- Lead: run the official **reference run** and **test run** (CLI), freeze the test run, then evaluate. Record run IDs in `docs/PROGRESS.md`.
- detection-scientist: if recall < 9/11, analyse missed **error types** (not positions), adjust **profile** parameters through a new profile version (v1.1) with a change-log entry, rerun, re-evaluate. Never tune on the register's positions. Document honestly.
- tech-writer: README (setup from zero on Windows, run, replay, demo), GLOSSARY, METHODS review, EVIDENCE_FIELDS review, LIMITATIONS, REFERENCE_RUN_NOTES (explain each reference alert), TRACEABILITY (SRS ID → code → test → evidence file), DEMO_SCRIPT (15–20 min, minute by minute), SUBMISSION_CHECKLIST, REVIEWER_TIME_TEST template (to be filled with real timings by the team).
- ui-ux-designer: polish (wording, empty states, error messages, loading states, consistent colours), screenshots in `docs/screenshots/`.
- qa-tester: final acceptance run of SRS §6 (all 10 items) from a **clean clone** following README only; final `qa/FINAL_QA_REPORT.md`.
- Lead: final commit, summary to the user.

## 4. Rules every agent follows

1. Read `CLAUDE.md`, `docs/02_SRS.md` and the sections of `docs/03_TECHNICAL_DESIGN.md` relevant to the task before coding.
2. Settings only in config files. Never hard-code thresholds, windows, countries, limits, seeds or retention.
3. Never read, print or open `data/sealed/` (except evidence-engineer's `aegis/evaluation/` code at run time, and the Lead when running `aegis evaluate` after freezing).
4. Never overwrite evidence, decisions or raw data: write a new version.
5. Every backend change that affects what users see must be reflected in the screens: report it to the Lead so the ui-ux-designer updates the interface in the same phase.
6. Plain language in every user-facing text. "Alert" means possible issue, never "error".
7. Work in small steps; after each step run the relevant tests; report with: done / files / how to check / open issues. Keep reports short.
8. Cite SRS requirement IDs in code docstrings and test names (e.g. `test_FR_EVD_05_missing_blocker_marks_incomplete`).

## 5. Progress tracking

`docs/PROGRESS.md` (Lead): table of phases, tasks, owner, status, SRS IDs, defects open, last update time. Updated after every agent report. `qa/DEFECTS.md` (qa-tester). `docs/DECISIONS.md` (Lead): every assumption or design decision taken without asking the user.
