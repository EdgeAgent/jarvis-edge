@echo off
REM =====================================================================
REM  build-windows.bat - one-command Jarvis.exe build (Windows / Nitro)
REM
REM  Run from the repo root on Kevin's Windows machine:
REM      build-windows.bat
REM
REM  What it does:
REM    1. finds Python 3.11+ (py launcher preferred)
REM    2. creates .venv and installs runtime deps + PyInstaller
REM    3. runs the full unit-test suite - a red suite stops the build
REM    4. builds dist\Jarvis\Jarvis.exe via packaging\jarvis.spec
REM       (onedir portable folder: Jarvis.exe + _internal\)
REM    5. copies any models already downloaded in this repo into the
REM       portable folder (otherwise first launch downloads them)
REM    6. zips the portable folder to dist\Jarvis-portable.zip
REM       (the Phone Hands model: unzip anywhere, double-click)
REM
REM  A Windows .exe can only be built on Windows - PyInstaller does
REM  not cross-compile. This script IS the build; there is no other.
REM =====================================================================
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Building Jarvis.exe

REM --- 1. Python -------------------------------------------------------
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    set "PY=py -3"
) else (
    set "PY=python"
)
%PY% --version >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Python not found. Install Python 3.11+ from python.org
    echo        and tick "Add python.exe to PATH", then re-run.
    exit /b 1
)
for /f "tokens=2" %%v in ('%PY% --version 2^>^&1') do set "PYVER=%%v"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Python %PYVER% is too old - Jarvis needs Python 3.11+.
    echo        Install a current Python from python.org, then re-run.
    exit /b 1
)
echo [ok] Python %PYVER%

REM --- 2. venv + deps --------------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating .venv
    %PY% -m venv .venv
    if %ERRORLEVEL% NEQ 0 ( echo [FAIL] venv creation failed. & exit /b 1 )
)
set "VPY=.venv\Scripts\python.exe"
%VPY% -m pip install --upgrade pip
if %ERRORLEVEL% NEQ 0 ( echo [FAIL] pip upgrade failed. & exit /b 1 )
%VPY% -m pip install -r requirements.txt pyinstaller
if %ERRORLEVEL% NEQ 0 ( echo [FAIL] dependency install failed. & exit /b 1 )
echo [ok] Dependencies installed

REM --- 3. Tests gate the build -----------------------------------------
%VPY% -m unittest discover -s tests
if %ERRORLEVEL% NEQ 0 (
    echo [FAIL] Test suite is red - not building an exe on red tests.
    exit /b 1
)
echo [ok] Tests green

REM --- 4. PyInstaller ---------------------------------------------------
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
%VPY% -m PyInstaller --clean --noconfirm packaging\jarvis.spec
if %ERRORLEVEL% NEQ 0 ( echo [FAIL] PyInstaller build failed. & exit /b 1 )
if not exist "dist\Jarvis\Jarvis.exe" (
    echo [FAIL] Build finished but dist\Jarvis\Jarvis.exe is missing.
    exit /b 1
)
if not exist "dist\Jarvis\_internal\presence-web\index.html" (
    echo [FAIL] Build finished but the command-center UI
    echo        ^(presence-web\index.html^) is not in the bundle -
    echo        the exe would boot to a missing UI. Not shipping that.
    exit /b 1
)
if not exist "dist\Jarvis\_internal\presence-web\vendor\anime.min.js" (
    echo [FAIL] Build finished but the UI's vendored anime.js
    echo        ^(presence-web\vendor\anime.min.js^) is not in the
    echo        bundle - the exe's UI would lose its spring motion.
    echo        Not shipping that.
    exit /b 1
)
echo [ok] dist\Jarvis\Jarvis.exe built (command-center UI bundled)

REM --- 5. Portable folder extras ---------------------------------------
if not exist "dist\Jarvis\models" mkdir "dist\Jarvis\models"
if not exist "dist\Jarvis\state" mkdir "dist\Jarvis\state"
copy /y README.md "dist\Jarvis\README.md" >nul
if exist "models\sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8" (
    echo [..] Copying already-downloaded models into the portable folder
    robocopy models "dist\Jarvis\models" /E /NFL /NDL /NJH /NJS >nul
    if !ERRORLEVEL! GEQ 8 ( echo [FAIL] Model copy failed. & exit /b 1 )
    echo [ok] Models copied - the folder runs offline out of the box
) else (
    echo [..] No local models found - first launch of Jarvis.exe will
    echo     download them ^(~1 GB, one time^) into dist\Jarvis\models.
)

REM --- 6. Zip the portable folder --------------------------------------
where powershell >nul 2>nul
if %ERRORLEVEL%==0 (
    powershell -NoProfile -Command "Compress-Archive -Path 'dist\Jarvis' -DestinationPath 'dist\Jarvis-portable.zip' -Force"
    if %ERRORLEVEL%==0 echo [ok] dist\Jarvis-portable.zip
)

echo.
echo ============================================================
echo  DONE: dist\Jarvis\Jarvis.exe
echo  Double-click it: first-run setup, then the brain + server
echo  stay up in that window and the command center opens in
echo  your browser. Zip is dist\Jarvis-portable.zip
echo ============================================================
endlocal
