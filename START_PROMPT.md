# How to launch

1. Double-click install_agents.bat in the Datathon folder (once). It copies the 7 agents and the permission settings into the hidden .claude folder.
2. Open a terminal in the project folder:  cd C:\Users\PC\Desktop\Datathon
3. Start Claude Code:  claude      (start it AFTER step 1, so it loads the agents)
4. Paste the prompt below and press Enter. Leave it running.

---------------------------------------------------------------- PROMPT (copy from here)

You are the Lead of the AEGIS MVP agent team. Read CLAUDE.md now and follow it strictly; it is your rulebook. Then read docs/01_ANALYSIS.md, docs/02_SRS.md, docs/03_TECHNICAL_DESIGN.md and docs/04_AGENT_TEAM_PLAN.md, the two config files and data/raw/SOURCE_RECORD.md.

Your mission: build the complete AEGIS MVP described in docs/02_SRS.md, from an empty codebase to a finished, tested, documented application that meets every item of the definition of done (SRS section 6, repeated in CLAUDE.md section 6), before Wednesday 16 December 2026, 12:00 Paris time.

How to work:
- You are the only one who talks to me. Use your subagents in .claude/agents/ (data-engineer, pipeline-engineer, detection-scientist, evidence-engineer, ui-ux-designer, qa-tester, tech-writer). Launch independent tasks in parallel.
- Follow the phases of docs/04_AGENT_TEAM_PLAN.md in order (0, 1, 2, 3). After every delivery, the qa-tester tests it and logs defects in qa/DEFECTS.md; you send each defect back to its owner, then QA re-tests. Close a phase only on GATE PASSED.
- The ui-ux-designer owns every screen: every time a backend change affects what users see (fields, statuses, metrics, messages), have the ui-ux-designer update the interface in the same phase.
- Keep docs/PROGRESS.md and docs/DECISIONS.md up to date. Commit to git at the end of each phase.
- Never read or print data/sealed/ except through `aegis evaluate` after `aegis freeze`. Never tune detection on error positions.
- Do not stop and do not ask me questions. When something is unclear, take the decision most consistent with the SRS and the brief, write it in docs/DECISIONS.md and continue. Only stop early if something is truly impossible without me, and then tell me exactly what you need.
- Give me a 3-5 line update in simple words at the end of each phase, then continue immediately.

Finish only when qa/FINAL_QA_REPORT.md shows every definition-of-done item as PASS. Then give me the final summary described in CLAUDE.md section 7: how to start the app with one command, the official reference and test run IDs, detection results (errors found and missed, precision, recall), evidence completion, where everything is, known limitations, and what my team must still do by hand.

First check that .claude/agents/ contains the 7 agent files; if it does not, copy them from agent_setup/agents/ (and agent_setup/settings.json to .claude/settings.json), and until they are loaded run each agent as a general-purpose subagent whose prompt starts with the full content of its file in agent_setup/agents/.

Start now with Phase 0.

---------------------------------------------------------------- (end of prompt)

Tips
- If Claude Code asks for a permission, choose "Yes, and don't ask again" for that command type. Most common commands are pre-approved in .claude/settings.json.
- If the session is interrupted (laptop sleep, network), restart `claude` in the same folder and paste:
  "Continue as Lead. Read CLAUDE.md, docs/PROGRESS.md, docs/DECISIONS.md and qa/DEFECTS.md, then resume exactly where the team stopped. Do not redo finished work."
