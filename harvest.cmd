@echo off
chcp 65001 >nul
set "HERE=%~dp0"
if exist "%HERE%harvester\.venv\Scripts\python.exe" (
  "%HERE%harvester\.venv\Scripts\python.exe" -X utf8 "%HERE%harvest.py" %*
) else (
  python -X utf8 "%HERE%harvest.py" %*
)
