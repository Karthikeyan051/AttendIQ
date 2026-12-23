@echo off
REM ============================================================
REM Phase 0 — Environment Setup Script
REM Run this ONCE to install all dependencies into the venv
REM ============================================================

SET ROOT=%~dp0
SET VENV=%ROOT%.venv
SET PYTHON=%VENV%\Scripts\python.exe
SET PIP=%VENV%\Scripts\pip.exe

echo.
echo ============================================================
echo  AI Attendance System — Phase 0 Setup
echo  Python 3.12 venv at: %VENV%
echo ============================================================
echo.

REM Activate venv
call %VENV%\Scripts\activate.bat

REM Upgrade pip
echo [1/5] Upgrading pip...
%PIP% install --upgrade pip

REM Install onnxruntime-gpu first (most likely to need attention)
echo.
echo [2/5] Installing ONNX Runtime GPU...
echo NOTE: If this fails for CUDA 13.0, see the note below.
%PIP% install onnxruntime-gpu

REM Install insightface
echo.
echo [3/5] Installing InsightFace...
%PIP% install insightface

REM Install ultralytics YOLO (AGPL-3.0 — internal use only)
echo.
echo [4/5] Installing Ultralytics YOLO (AGPL-3.0, internal use only)...
%PIP% install ultralytics

REM Install remaining requirements
echo.
echo [5/5] Installing remaining requirements...
%PIP% install -r "%ROOT%brain\requirements.txt"

echo.
echo ============================================================
echo  Installation complete!
echo  Now run the smoke test:
echo    %PYTHON% brain\scripts\phase0_smoke_test.py
echo ============================================================
echo.

REM NOTE FOR CUDA 13.0 (RTX 5050 Blackwell):
REM If onnxruntime-gpu doesn't see your GPU after install, try:
REM   pip install ort-nightly-gpu --index-url https://aiinfra.pkgs.visualstudio.com/PublicPackages/_packaging/ort-cuda-12-nightly/pypi/simple/
REM Or check: https://onnxruntime.ai/docs/install/#install-onnx-runtime-gpu-cuda-12x

