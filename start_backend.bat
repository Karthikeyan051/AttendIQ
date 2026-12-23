@echo off
title AI Attendance — Backend Server (port 8000)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo.
echo  =====================================================
echo   AI Attendance  —  FastAPI Backend
echo   http://localhost:8000       API root
echo   http://localhost:8000/docs  Swagger UI
echo   ws://localhost:8000/ws/stream  WebSocket stream
echo  =====================================================
echo.
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --log-level info
pause

