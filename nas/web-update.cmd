@echo off
cd /d "%~dp0"
if exist "..\.venv\Scripts\python.exe" set "PATH=%~dp0..\.venv\Scripts;%PATH%"
title Elec - Dashboard update
python -X utf8 upgrade.py --web-only
