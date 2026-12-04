@echo off
setlocal
set "EEZ_EXE=D:\EEZ-Studio\app\EEZ Studio.exe"
if not exist "%EEZ_EXE%" (
  echo EEZ Studio not found at "%EEZ_EXE%".
  pause
  exit /b 1
)
start "" "%EEZ_EXE%" "%~dp0FlipTick_UI_Sandbox\FlipTick_UI_Sandbox.eez-project"
