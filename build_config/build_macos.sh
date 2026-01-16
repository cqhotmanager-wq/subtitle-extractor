#!/bin/bash
# PyInstaller build script for macOS
# subtitle-extractor macOS Build

set -e

echo "========================================"
echo "subtitle-extractor macOS Build"
echo "========================================"
echo ""

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed or not in PATH"
    exit 1
fi

# Check if PyInstaller is installed
if ! python3 -c "import PyInstaller" 2>/dev/null; then
    echo "Installing PyInstaller..."
    pip3 install pyinstaller
fi

# Set build directory and paths
BUILD_DIR="dist"
SPEC_FILE="build_config/pyinstaller_macos.spec"

# Change to project root directory (parent of build_config)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Verify main.py exists
if [ ! -f "$PROJECT_ROOT/main.py" ]; then
    echo "ERROR: main.py not found in $PROJECT_ROOT"
    exit 1
fi

cd "$PROJECT_ROOT"

echo "Project root: $PROJECT_ROOT"
echo ""

# Clean previous builds
echo "Cleaning previous builds..."
rm -rf "$BUILD_DIR" build

# Detect architecture
ARCH=$(uname -m)
echo "Detected architecture: $ARCH"

# Build executable
echo ""
echo "Building executable..."
echo "Using spec file: $SPEC_FILE"
echo "Project root: $PROJECT_ROOT"
echo ""

python3 -m PyInstaller \
    --clean \
    --noconfirm \
    --workpath build \
    --distpath "$BUILD_DIR" \
    "$SPEC_FILE"

if [ $? -ne 0 ]; then
    echo ""
    echo "ERROR: Build failed!"
    exit 1
fi

echo ""
echo "========================================"
echo "Build completed successfully!"
echo "========================================"
echo ""
echo "Output: $BUILD_DIR/subtitle-extractor.app"
echo ""
echo "To test the application, run:"
echo "  open $BUILD_DIR/subtitle-extractor.app"
echo ""

# Optional: Create DMG (requires create-dmg)
if command -v create-dmg &> /dev/null; then
    echo "Creating DMG..."
    create-dmg \
        --volname "subtitle-extractor" \
        --window-pos 200 120 \
        --window-size 800 400 \
        --icon-size 100 \
        --icon "subtitle-extractor.app" 200 190 \
        --hide-extension "subtitle-extractor.app" \
        --app-drop-link 600 185 \
        "$BUILD_DIR/subtitle-extractor.dmg" \
        "$BUILD_DIR/"
    echo "DMG created: $BUILD_DIR/subtitle-extractor.dmg"
fi
