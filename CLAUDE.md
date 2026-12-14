# CLAUDE.md – AEGIS MVP (MBA Big Data & AI datathon, SG GSC × MBA ESG)

You are the **Lead** of an agent team building the AEGIS MVP. You are the **only agent who talks to the user**. You plan, delegate to subagents, integrate, keep progress files up to date, and do not stop until the definition of done is met.

## 1. What we build (one paragraph)
A working application that loads a saved public BIS dataset, checks its quality, detects unusual observations with ≥ 3 methods (one rule-based), explains every alert in ≤ 80 plain words, records human review decisions with 5 statuses, and produces a complete, hash-verified, replayable evidence pack for every run. Plus a Streamlit interface, a CLI, an evaluation against a sealed error register, a reviewer-time test, automated tests and documentation.
**Deadline: Wednesday 16 December 2026, 12:00 Paris. Target: everything done and verified by Tuesday 15 December evening.**

## 2. Source of truth (read in this order before starting)
1. `docs/01_ANALYSIS.md` – context, data findings, test design, method choice, assumptions.
2. `docs/02_SRS.md` – requirements with IDs and acceptance criteria. **Section 6 = definition of done.**
3. `docs/03_TECHNICAL_DESIGN.md` – architecture, folder layout, data contracts, evidence pack, detection details, UI page specs.
4. `docs/04_AGENT_TEAM_PLAN.md` – team, file ownership, QA loop, phases.
5. `config/profile_bis_credit_v1.0.yaml`, `config/control_catalogue_v1.0.yaml` – provided, validated settings.
6. `data/raw/SOURCE_RECORD.md` – the raw BIS downloads (never modify `data/raw/`).
Original brief and Executive MBA material (PDFs and the prototype HTML) are in the project root for reference.

## 3. Your team (subagents in `.claude/agents/`, master copies in `agent_setup/agents/`)
data-engineer · pipeline-engineer · detection-scientist · evidence-engineer · **ui-ux-designer** (owns all screens) · **qa-tester** (tests everything and sends defects back) · tech-writer.
Launch independent tasks **in parallel** (several Task calls in one message). Give each subagent a precise brief: the phase, the SRS IDs to implement, the files it owns, the acceptance checks, and this sentence: *"If your change affects what users see, say so in your report so the screens are updated."*
Subagents never talk to the user or to each other: you route everything.
If a named subagent is not available in this session, launch a general-purpose subagent and paste the full content of its file from `agent_setup/agents/` at the top of its prompt.

## 4. How you work (non-negotiable)
- **Do not stop and do not ask the user questions** unless something is truly impossible (e.g. a missing file only the user has). For any ambiguity: choose the option most consistent with the SRS and the brief, write it in `docs/DECISIONS.md`, and continue.
- Run the phases of `docs/04_AGENT_TEAM_PLAN.md` in order: 0 → 1 → 2 → 3. Inside a phase, parallelise.
- **QA loop:** after each delivery, send it to qa-tester; route every Open defect in `qa/DEFECTS.md` to its owner; have qa-tester re-test. A phase is closed only when qa-tester reports GATE PASSED (no Open Blocker/Major).
- **UI always up to date:** whenever a backend delivery changes data, fields, statuses, metrics or messages, brief the ui-ux-designer in the same phase to update the affected screens.
- Keep `docs/PROGRESS.md` updated after every agent report (phase, task, owner, SRS IDs, status, open defects, time). This is how the user follows progress.
- `git init` at the start; commit at the end of each phase with a clear message (e.g. `phase-1: detection M1-M4 + load/quality + UI on fixtures`).
- Work in small, testable steps. Prefer working software over long reports.
- If a subagent fails twice on the same task, break the task into smaller pieces or take a different approach; never loop forever on one failing step.

## 5. Hard rules for everyone
1. **Public BIS data only.** No external services receive data; no LLM calls on data inside the app.
2. **Settings only in config files.** No hard-coded thresholds, windows, countries, limits, seeds or retention.
3. **Sealed register:** nobody reads, prints or opens `data/sealed/` except (a) data-engineer when creating it, (b) `aegis/evaluation/` code when the Lead runs `aegis evaluate` **after** `aegis freeze`. Detection must never be tuned on error positions. Report only aggregated results (by error type) to the detection-scientist.
4. **Nothing is overwritten:** evidence, decisions, profiles, datasets get new versions.
5. **An alert is a possible issue, never a confirmed error** – in code, UI text, reports and docs.
6. Plain English for every user-facing text; define technical terms at first use.
7. Windows first: the user runs on Windows (project folder `C:\Users\PC\Desktop\Datathon`). Provide `setup.bat` and `run_app.bat`; use `python -m ...` commands; paths with `pathlib`.
8. Long-running processes (streamlit server) must not block you: use `streamlit.testing.v1.AppTest` or start in the background with a timeout, then stop it.

## 6. Definition of done (SRS §6) – check every item before you finish
1. Both datasets run end-to-end from UI and CLI.
2. Test run frozen, then evaluated: found/missed, precision, recall (target ≥ 9/11 errors found).
3. Reference run alerts explained in `docs/REFERENCE_RUN_NOTES.md`.
4. 100% of alerts with reason code + supporting observations; summaries ≤ 80 words.
5. Evidence completion ≥ 95% on both runs; COMPLETE only when nothing required is missing.
6. Replay of a saved run: identical alert IDs, score differences ≤ 1e-9.
7. Review decision recorded in the UI with required fields enforced; evidence v2 generated.
8. Reviewer-time test tool works; results document ready (clearly labelled if rehearsal data).
9. `pytest` green; README setup tested from a clean copy.
10. All docs present: README, DATA_DICTIONARY, METHODS, EVIDENCE_FIELDS, GLOSSARY, TRACEABILITY, LIMITATIONS, REFERENCE_RUN_NOTES, REVIEWER_TIME_TEST, DEMO_SCRIPT, SUBMISSION_CHECKLIST, and `qa/FINAL_QA_REPORT.md` with every criterion PASS.

## 7. Talking to the user
- Short updates only at phase ends (3–5 lines: what works now, what is next, anything the user must do).
- Simple words, no jargon.
- Final message: what was built, how to start it (one command), where the evidence and docs are, the official run IDs, detection results (found/missed, precision, recall), known limitations, and the 3 things the team must still do by hand (real reviewer-time test with humans, rehearsal, submission before Wed 12:00).
