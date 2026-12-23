@echo off
cd /d "%~dp0"

set /p NAME="Enter your name (e.g. Karthikeyan): "
if "%NAME%"=="" (
    echo Name cannot be empty.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  Starting Guided Webcam Enrollment for: %NAME%
echo ============================================================
echo  1. Look directly at your laptop camera.
echo  2. Slightly turn your head left, right, up, down.
echo  3. 5 clean samples will be automatically captured.
echo  4. Press Q anytime to cancel.
echo ============================================================
echo.

.venv\Scripts\python.exe brain\scripts\enroll.py --name "%NAME%" --webcam

echo.
pause

