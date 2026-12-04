@echo off
setlocal
start "" "%~dp0FlipTick_UI_Sandbox\FlipTick_UI_Sandbox.eez-project"
if errorlevel 1 (
  echo Install EEZ Studio and associate .eez-project files with it, then try again.
  pause
  exit /b 1
)
