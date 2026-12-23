@echo off
cd /d "%~dp0"

echo.
echo ============================================================
echo  Enrolled Biometric Profiles in Database
echo ============================================================
echo.

.venv\Scripts\python.exe brain\scripts\enroll.py --list

echo.
pause

