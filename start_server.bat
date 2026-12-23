@echo off
title AI Attendance System - Full Stack Launcher
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_server.ps1" %*
pause

