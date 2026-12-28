@echo off
setlocal
cd /d "%~dp0"
echo Run this after resolving Access review for Checkout in the browser.
pause
".venv\Scripts\python.exe" -m finding_desk.cli demo --phase followup
if errorlevel 1 (
  echo Check README.md. Existing samples are never overwritten.
) else (
  echo Now import demo\B.json in the browser.
)
pause
