# Quick Start Guide - PyInstaller Builds

## Windows

```cmd
cd build_config
build_windows.bat
```

Output: `dist/subtitle-extractor.exe`

## macOS

```bash
chmod +x build_config/build_macos.sh
cd build_config
./build_macos.sh
```

Output: `dist/subtitle-extractor.app`

## Prerequisites

1. Install PyInstaller:
```bash
pip install pyinstaller
```

2. Install all dependencies:
```bash
pip install -r requirements.txt
```

3. Ensure ffmpeg is in PATH

## Icon Setup (Optional)

- Windows: Place `icon.ico` in `build_config/`
- macOS: Place `icon.icns` in `build_config/`

See BUILD_GUIDE.md for detailed instructions.
