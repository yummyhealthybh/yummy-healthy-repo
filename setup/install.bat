@echo off
REM Installs the brain agents, commands and guard hooks into .claude
cd /d "%~dp0.."
if not exist .claude\agents mkdir .claude\agents
if not exist .claude\commands mkdir .claude\commands
if exist .claude\settings.json copy /Y .claude\settings.json .claude\settings.backup.json >nul
xcopy /Y /Q setup\claude\agents\*.md .claude\agents\ >nul
xcopy /Y /Q setup\claude\commands\*.md .claude\commands\ >nul
copy /Y setup\claude\settings.json .claude\settings.json >nul
echo.
echo Done! Restart Claude Code in this folder.
pause
