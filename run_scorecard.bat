@echo off
REM ====================================================================
REM  UAE Soil Health Scorecard - one-click launcher (Windows)
REM  Cranfield-Silal Soil & Water Project, Deliverable D2.
REM
REM  Double-click this file to start the app. On first run it builds a
REM  local virtual environment and installs dependencies; later runs
REM  start instantly. All data stays on this machine - nothing is sent
REM  to any external service.
REM ====================================================================

setlocal
cd /d "%~dp0"

REM --- locate a Python interpreter ------------------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo Python was not found on this PC.
  echo Install Python 3.10 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" during setup, then run this again.
  echo.
  pause
  exit /b 1
)

REM --- create the virtual environment on first run --------------------
if not exist ".venv\Scripts\python.exe" (
  echo Creating local environment ^(first run only^)...
  %PY% -m venv .venv
  if errorlevel 1 ( echo Could not create the environment. & pause & exit /b 1 )
)

set "VENV_PY=.venv\Scripts\python.exe"

REM --- install dependencies once (marker file avoids reinstalling) ----
if not exist ".venv\.installed" (
  echo Installing dependencies ^(first run only, may take a minute^)...
  "%VENV_PY%" -m pip install --upgrade pip
  "%VENV_PY%" -m pip install -r requirements.txt
  if errorlevel 1 ( echo Dependency install failed. & pause & exit /b 1 )
  echo done> ".venv\.installed"
)

REM --- launch ----------------------------------------------------------
echo.
echo Starting the UAE Soil Health Scorecard...
echo A browser tab will open at http://localhost:8501
echo Keep this window open while you use the app; close it to stop.
echo.
"%VENV_PY%" -m streamlit run streamlit_app.py

endlocal
