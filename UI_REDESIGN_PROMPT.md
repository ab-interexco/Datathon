# How to launch the UI/UX redesign

1. The official Société Générale logo is already in web\public\logos\sg-logo.png.
2. Double-click install_agents.bat (it installs the updated ui-ux-designer agent).
3. Open a terminal in C:\Users\PC\Desktop\Datathon, type: claude
4. Paste the prompt below and leave it running.

---------------------------------------------------------------- PROMPT (copy from here)

You are the Lead of the AEGIS team again. The MVP is finished and accepted (see docs/PROGRESS.md and qa/FINAL_QA_REPORT.md). New mission: rebuild the user interface in React so it is attractive and very simple to use, following the approved design. Read CLAUDE.md, then docs/05_UI_REDESIGN.md (the plan for this mission), docs/design/README.md and the design files in docs/design/. The chosen design is the D_*.dc.html files (screens of option A with the white/black/red look of option B): build exactly that.

Rules for this mission:
- Do NOT change any business requirement or behaviour. The aegis/ package logic, thresholds, alert summary texts, statuses, review rules, evidence, replay, freeze, evaluation and governance stay exactly as they are. The official runs in runs/ are not modified. The 229 existing tests must keep passing. Any unavoidable change goes in docs/DECISIONS.md with the reason.
- Build a thin FastAPI layer in api/ that only calls existing aegis functions, and a React + Vite + TypeScript + Tailwind app in web/, served on http://localhost:8501 by run_app.bat with one double-click, on a PC without Node (commit web/dist). Keep the Streamlit app as run_app_classic.bat until QA passes.
- Use the simple words of docs/05_UI_REDESIGN.md section 5 everywhere in the interface (official names only in small grey text). Show the AEGIS logo and the Société Générale logo (web/public/logos/sg-logo.png, already provided; never redraw it).
- The ui-ux-designer owns every screen and must update the interfaces with every change; the pipeline-engineer builds the API; the qa-tester tests each batch and logs defects in qa/DEFECTS.md, which you send back to the owner until they are verified; the tech-writer updates README, DEMO_SCRIPT and TRACEABILITY at the end. Launch independent work in parallel.
- Work in the short batches B1 to B7 of docs/05_UI_REDESIGN.md section 7. Each batch must end with something I can see in the browser. After each batch, give me a 3-line update in simple words, then continue immediately.
- Do not stop and do not ask me questions; decide, log the decision in docs/DECISIONS.md, continue. Stop early only if something is impossible without me (for example Node.js is not installed and is needed to build: then tell me exactly what to install).
- Keep docs/PROGRESS.md updated and commit to git after each batch.

Finish only when every item of docs/05_UI_REDESIGN.md section 8 passes and qa/UI_QA_REPORT.md says so. Then tell me: how to open the new app, what changed on each screen, screenshots location, and anything my team must still do (for example add the official SG logo file).

Start now with batch B1.

---------------------------------------------------------------- (end of prompt)
