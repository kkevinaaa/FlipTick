@echo off
setlocal
set "PYTHON=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo PlatformIO Python not found. Run viewer/server.py with Python and pyserial.
  pause
  exit /b 1
)
"%PYTHON%" "%~dp0viewer\launch.py"
if errorlevel 1 pause
