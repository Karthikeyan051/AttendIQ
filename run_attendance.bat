@echo off
cd /d "%~dp0"

echo.
echo ============================================================
echo  AI Attendance Phase 2: Classroom ^& Office Ceiling-Corner
echo  GPU Acceleration: NVIDIA GeForce RTX 5050
echo ============================================================
echo  - Green Box   : Confirmed Present ^& Looking Forward (e.g. Karthikeyan 84%%)
echo  - Cyan Box    : Desk Active (Looking down at laptop / taking notes)
echo  - Amber Box   : Away Grace Period (stepped away briefly, countdown)
echo  - Yellow Box  : Uncertain match / review queue
echo  - Red Box     : Unknown student / visitor
echo.
echo  * Feature: ZERO duplicate boxes (Spatial IoU Suppression)
echo  * Feature: Box NEVER vanishes when head is tilted or looking away
echo  * Feature: Dynamic Seat ^& Bench Anchoring ([Seat #1] Karthikeyan)
echo.
echo  Press 'Q' or ESC in the video window anytime to quit.
echo ============================================================
echo.

.venv\Scripts\python.exe brain\scripts\run_pipeline.py

echo.
pause
