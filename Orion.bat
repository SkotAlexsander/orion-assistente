@echo off
REM Sobe o Orion sem janela de console.
REM Para ver os logs enquanto ele roda, use:  .venv\Scripts\python.exe -m orion
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" -m orion
