@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  py -3.13 -m venv .venv
  if errorlevel 1 goto fail
)
"%PY%" -c "import sys; assert sys.version_info[:2]==(3,13)"
if errorlevel 1 goto fail
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
"%PY%" -m pip install --no-index --find-links=offline\windows-x64 -r requirements-dev.lock
if errorlevel 1 goto fail
"%PY%" -m pip install --no-index -e . --no-deps --no-build-isolation
if errorlevel 1 goto fail
"%PY%" -m pytest -q
if errorlevel 1 goto fail
if not exist "demo\A.json" (
  "%PY%" -m finding_desk.cli demo --phase start
  if errorlevel 1 goto fail
)
echo Open http://127.0.0.1:8765 in a browser. Press Ctrl+C here to stop.
"%PY%" -m finding_desk.cli serve --mode local
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup stopped. Check the output above and README.md. Use standard 64-bit Python 3.13.
pause
exit /b 1
