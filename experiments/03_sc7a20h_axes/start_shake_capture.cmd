@echo off
chcp 65001 >nul
set "PYTHONUTF8=1"
set "CAPTURE_PY=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if not exist "%CAPTURE_PY%" (
  echo PlatformIO Python was not found.
  pause
  exit /b 1
)
"%CAPTURE_PY%" "%~dp0tools\capture.py" --plan shake --prepare %*
pause
