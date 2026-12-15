@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" set "PATH=%~dp0.venv\Scripts;%PATH%"
start "" pythonw.exe "%~dp0desktop.pyw"
