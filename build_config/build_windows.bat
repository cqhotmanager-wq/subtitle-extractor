@echo off
REM PyInstaller build script for Windows - Optimized for Fast Startup
REM subtitle-extractor Windows Build (ONEDIR mode)

setlocal enabledelayedexpansion

echo ========================================
echo subtitle-extractor Windows Build
echo Optimized for Fast Startup (ONEDIR mode)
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
    echo Current directory: %CD%
    echo Expected location: %PROJECT_ROOT%\main.py
    dir /b "%PROJECT_ROOT%" | findstr /i "main.py"
    exit /b 1
)

REM Verify we're in the right directory
echo Current working directory: %CD%
echo Project root: %PROJECT_ROOT%
if exist "%PROJECT_ROOT%\main.py" (
    echo ✓ Found main.py
) else (
    echo ✗ main.py not found
    exit /b 1
)

echo Project root: %PROJECT_ROOT%
echo Build mode: ONEDIR (faster startup)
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
echo Output directory: %BUILD_DIR%\subtitle-extractor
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
echo Output directory: %BUILD_DIR%\subtitle-extractor
echo Executable: %BUILD_DIR%\subtitle-extractor\subtitle-extractor.exe
echo.
echo To test the executable, run:
echo   %BUILD_DIR%\subtitle-extractor\subtitle-extractor.exe
echo.
echo Note: The executable is in ONEDIR mode for faster startup.
echo       All dependencies are in the same directory.
echo.

endlocal
