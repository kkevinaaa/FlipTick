@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
title FlipTick SC7 light-sleep test
"%USERPROFILE%\.platformio\penv\Scripts\python.exe" tools\run_light_sleep.py --guided --out logs\light_sleep_20261202
if errorlevel 1 pause
