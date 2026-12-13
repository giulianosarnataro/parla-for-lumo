@echo off
rem Avviato da Chrome (native messaging). Non scrivere nulla su stdout.
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" run.py --native
) else (
  python run.py --native
)
