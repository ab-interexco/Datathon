@echo off
REM Installs the AEGIS agent team and permissions for Claude Code
cd /d "%~dp0"
if not exist ".claude\agents" mkdir ".claude\agents"
copy /Y "agent_setup\agents\*.md" ".claude\agents\" >nul
copy /Y "agent_setup\settings.json" ".claude\settings.json" >nul
echo.
echo AEGIS agent team installed in .claude\agents :
dir /B ".claude\agents"
echo.
echo Next: open a terminal here, type  claude  and paste the prompt from START_PROMPT.md
pause
