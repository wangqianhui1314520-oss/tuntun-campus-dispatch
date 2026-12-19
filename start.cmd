@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.11 or newer first.
  pause
  exit /b 1
)
if exist ".venv\Scripts\python.exe" (
  set "PYTHON=.venv\Scripts\python.exe"
) else (
  set "PYTHON=python"
)
"%PYTHON%" -B -c "import fastapi,uvicorn" >nul 2>&1
if errorlevel 1 (
  call setup.cmd
  if errorlevel 1 exit /b 1
  set "PYTHON=.venv\Scripts\python.exe"
)
"%PYTHON%" -B -X utf8 server.py %*
if errorlevel 1 pause
