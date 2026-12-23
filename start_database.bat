@echo off
REM ============================================================
REM Start PostgreSQL + pgvector and pgAdmin in Docker
REM ============================================================

cd /d "%~dp0"

echo.
echo ============================================================
echo  Starting PostgreSQL + pgvector Container (Docker)
echo ============================================================
echo.

docker compose -f docker\docker-compose.yml up -d

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Failed to start Docker container.
    echo Please ensure Docker Desktop is open and running on your laptop.
    echo.
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo Waiting 5 seconds for PostgreSQL to initialize...
timeout /t 5 /nobreak > nul

echo.
echo Initializing schema and pgvector extension...
.venv\Scripts\python.exe brain\scripts\init_database.py

echo.
echo ============================================================
echo  PostgreSQL + pgvector is RUNNING!
echo  - PostgreSQL Host: localhost:5432
echo  - pgAdmin Web Dashboard: http://localhost:5050
echo ============================================================
echo.
pause

