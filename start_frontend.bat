@echo off
title AI Attendance — Frontend Dev Server (port 5173)
cd /d "%~dp0frontend"
echo.
echo  =====================================================
echo   AI Attendance  —  React Frontend (Dev mode)
echo   http://localhost:5173     App
echo   Make sure backend is running on port 8000 first!
echo  =====================================================
echo.
pnpm run dev
pause

