@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0runtime\pythonw.exe"
if not exist "%PY%" set "PY=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PY%" (echo Runtime Python ausente. Reinstale pelo instalador oficial. & pause & exit /b 1)
start "" "%PY%" -Es "%~dp0start_gui.py" --verificador
