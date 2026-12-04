@echo off
setlocal
set "PYTHON=%USERPROFILE%\.platformio\penv\Scripts\python.exe"
if exist "%PYTHON%" (
  "%PYTHON%" "%~dp0launch.py"
) else (
  python "%~dp0launch.py"
)
if errorlevel 1 pause
