@echo off
if exist "%~dp0Evidence.exe" (
  start "" "%~dp0Evidence.exe"
) else if exist "%~dp0runtime\pythonw.exe" (
  start "" "%~dp0runtime\pythonw.exe" "%~dp0evidence_gui.py"
) else (
  start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0evidence_gui.py"
)
