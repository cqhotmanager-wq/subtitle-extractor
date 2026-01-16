@echo off
REM PyInstaller build script for Windows
REM subtitle-extractor Windows Build

setlocal enabledelayedexpansion

echo ========================================
echo subtitle-extractor Windows Build
echo ========================================
echo.

REM Check if Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    exit /b 1
)

REM Check if PyInstaller is installed
python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
    if errorlevel 1 (
        echo ERROR: Failed to install PyInstaller
        exit /b 1
    )
)

REM Set build directory and paths
set BUILD_DIR=dist
set SPEC_FILE=build_config\pyinstaller_windows.spec

REM Change to project root directory (parent of build_config)
cd /d %~dp0..
set PROJECT_ROOT=%CD%

REM Verify main.py exists
if not exist "%PROJECT_ROOT%\main.py" (
    echo ERROR: main.py not found in %PROJECT_ROOT%
    exit /b 1
)

echo Project root: %PROJECT_ROOT%
echo.

REM Clean previous builds
echo Cleaning previous builds...
if exist %BUILD_DIR% rmdir /s /q %BUILD_DIR%
if exist build rmdir /s /q build

REM Build executable
echo.
echo Building executable...
echo Using spec file: %SPEC_FILE%
echo Project root: %PROJECT_ROOT%
echo.

python -m PyInstaller ^
    --clean ^
    --noconfirm ^
    --workpath build ^
    --distpath %BUILD_DIR% ^
    %SPEC_FILE%

if errorlevel 1 (
    echo.
    echo ERROR: Build failed!
    exit /b 1
)

echo.
echo ========================================
echo Build completed successfully!
echo ========================================
echo.
echo Output: %BUILD_DIR%\subtitle-extractor.exe
echo.
echo To test the executable, run:
echo   %BUILD_DIR%\subtitle-extractor.exe
echo.

endlocal
