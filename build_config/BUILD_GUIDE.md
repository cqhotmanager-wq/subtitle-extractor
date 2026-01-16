# PyInstaller Build Guide for subtitle-extractor

Complete guide for building standalone executables using PyInstaller.

## 📋 Table of Contents

1. [Project Structure](#project-structure)
2. [Prerequisites](#prerequisites)
3. [Windows Build](#windows-build)
4. [macOS Build](#macos-build)
5. [Icon Configuration](#icon-configuration)
6. [GUI vs CLI Flags](#gui-vs-cli-flags)
7. [Hidden Imports](#hidden-imports)
8. [Common Errors](#common-errors)
9. [Build Verification](#build-verification)

---

## 📁 Project Structure

```
subtitle-extractor/
├── build_config/
│   ├── pyinstaller_windows.spec    # Windows spec file
│   ├── pyinstaller_macos.spec        # macOS spec file
│   ├── build_windows.bat           # Windows build script
│   ├── build_macos.sh               # macOS build script
│   ├── icon.ico                     # Windows icon (optional)
│   ├── icon.icns                    # macOS icon (optional)
│   └── BUILD_GUIDE.md               # This file
├── core/                            # Core modules
├── ui/                              # GUI modules
├── worker/                          # Worker threads
├── main.py                          # Entry point
├── requirements.txt                 # Dependencies
└── README.md
```

---

## 🔧 Prerequisites

### Windows
- Python 3.9+ (64-bit)
- pip
- Visual C++ Redistributable (for PyTorch)
- ffmpeg (must be in PATH or bundled)

### macOS
- Python 3.9+ (Intel or Apple Silicon)
- pip3
- Xcode Command Line Tools: `xcode-select --install`
- ffmpeg: `brew install ffmpeg`

### Install PyInstaller
```bash
pip install pyinstaller
```

---

## 🪟 Windows Build

### Quick Build
```cmd
cd build_config
build_windows.bat
```

### Manual Build
```cmd
pyinstaller --clean --noconfirm build_config\pyinstaller_windows.spec
```

### Output
- Executable: `dist/subtitle-extractor.exe`
- Size: ~500MB - 2GB (depending on included models)

### Windows-Specific Notes
- **Console Window**: Set `console=False` in spec file for GUI apps
- **Icon**: Use `.ico` format (16x16, 32x32, 48x48, 256x256)
- **Antivirus**: May flag large executables; consider code signing
- **Dependencies**: Ensure Visual C++ Redistributable is installed

---

## 🍎 macOS Build

### Quick Build
```bash
chmod +x build_config/build_macos.sh
cd build_config
./build_macos.sh
```

### Manual Build
```bash
pyinstaller --clean --noconfirm build_config/pyinstaller_macos.spec
```

### Output
- Application: `dist/subtitle-extractor.app`
- Size: ~500MB - 2GB

### macOS-Specific Notes
- **Architecture**: Build separately for Intel (`x86_64`) and Apple Silicon (`arm64`)
- **Icon**: Use `.icns` format (512x512 recommended)
- **Code Signing**: Required for distribution outside App Store
- **Notarization**: Required for macOS 10.15+ (Gatekeeper)

### Build for Specific Architecture

**Intel (x86_64):**
```bash
arch -x86_64 python3 -m PyInstaller --clean --noconfirm build_config/pyinstaller_macos.spec
```

**Apple Silicon (arm64):**
```bash
arch -arm64 python3 -m PyInstaller --clean --noconfirm build_config/pyinstaller_macos.spec
```

### Universal Binary (Both Architectures)
Requires building twice and using `lipo`:
```bash
# Build for Intel
arch -x86_64 python3 -m PyInstaller --clean --noconfirm build_config/pyinstaller_macos.spec
mv dist/subtitle-extractor.app dist/subtitle-extractor-intel.app

# Build for Apple Silicon
arch -arm64 python3 -m PyInstaller --clean --noconfirm build_config/pyinstaller_macos.spec
mv dist/subtitle-extractor.app dist/subtitle-extractor-arm.app

# Merge (requires Xcode)
lipo -create \
    dist/subtitle-extractor-intel.app/Contents/MacOS/subtitle-extractor \
    dist/subtitle-extractor-arm.app/Contents/MacOS/subtitle-extractor \
    -output dist/subtitle-extractor.app/Contents/MacOS/subtitle-extractor
```

---

## 🎨 Icon Configuration

### Windows (.ico)
- **Format**: ICO
- **Sizes**: 16x16, 32x32, 48x48, 256x256 (multi-resolution)
- **Location**: `build_config/icon.ico`
- **Spec File**: `icon='build_config/icon.ico'`

**Create ICO from PNG:**
```bash
# Using ImageMagick
magick convert icon.png -define icon:auto-resize=16,32,48,256 icon.ico

# Using online tools: https://convertio.co/png-ico/
```

### macOS (.icns)
- **Format**: ICNS
- **Size**: 512x512 (recommended)
- **Location**: `build_config/icon.icns`
- **Spec File**: `icon='build_config/icon.icns'`

**Create ICNS from PNG:**
```bash
# Using iconutil (macOS only)
mkdir icon.iconset
sips -z 16 16 icon.png --out icon.iconset/icon_16x16.png
sips -z 32 32 icon.png --out icon.iconset/icon_16x16@2x.png
sips -z 32 32 icon.png --out icon.iconset/icon_32x32.png
sips -z 64 64 icon.png --out icon.iconset/icon_32x32@2x.png
sips -z 128 128 icon.png --out icon.iconset/icon_128x128.png
sips -z 256 256 icon.png --out icon.iconset/icon_128x128@2x.png
sips -z 256 256 icon.png --out icon.iconset/icon_256x256.png
sips -z 512 512 icon.png --out icon.iconset/icon_256x256@2x.png
sips -z 512 512 icon.png --out icon.iconset/icon_512x512.png
iconutil -c icns icon.iconset
mv icon.icns build_config/
```

---

## 🖥️ GUI vs CLI Flags

### GUI Application (Current)
```python
exe = EXE(
    ...
    console=False,  # No console window
    ...
)
```

**Characteristics:**
- No console window
- Clean GUI-only interface
- Errors logged to file or GUI dialogs
- Better user experience

### CLI Application (If Needed)
```python
exe = EXE(
    ...
    console=True,  # Show console window
    ...
)
```

**When to use CLI:**
- Debugging builds
- Command-line tools
- Scripts that need stdout/stderr

---

## 🔍 Hidden Imports

PyInstaller can't always auto-detect all imports, especially:
- Dynamic imports
- Plugin systems
- C extensions
- Framework-specific modules

### Common Hidden Imports for This Project

**PySide6/Qt:**
```python
hiddenimports = [
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    'PySide6.QtOpenGL',
    'PySide6.QtOpenGLWidgets',
]
```

**Transformers:**
```python
hiddenimports = [
    'transformers',
    'transformers.models.nllb',
    'transformers.models.nllb.tokenization_nllb',
]
```

**PyTorch:**
```python
hiddenimports = [
    'torch._C',
    'torch._C._fft',
    'torch._C._nn',
    'torch._C._jit',
]
```

### Finding Missing Imports

1. **Run with debug mode:**
```bash
pyinstaller --log-level=DEBUG your.spec
```

2. **Check import errors:**
```bash
# Windows
dist\subtitle-extractor.exe 2>&1 | findstr "ImportError"

# macOS
./dist/subtitle-extractor.app/Contents/MacOS/subtitle-extractor 2>&1 | grep ImportError
```

3. **Use `--collect-all`:**
```python
# In spec file
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all('transformers')
```

---

## ⚠️ Common Errors & Solutions

### 1. "ModuleNotFoundError: No module named 'X'"

**Solution:**
- Add to `hiddenimports` in spec file
- Use `--collect-all` hook
- Check if module is in `excludes` list

### 2. "Failed to execute script 'main'"

**Solution:**
- Run with console enabled to see error: `console=True`
- Check logs in `%TEMP%/_MEIxxxxx/` (Windows) or `/tmp/_MEIxxxxx/` (macOS)
- Verify all dependencies are included

### 3. "FileNotFoundError: [Errno 2] No such file or directory"

**Solution:**
- Add data files to `datas` in spec file:
```python
datas = [
    ('path/to/data', 'data'),
]
```

### 4. PyTorch CUDA errors

**Solution:**
- Ensure CUDA DLLs are included:
```python
binaries = [
    ('path/to/cuda/*.dll', '.'),  # Windows
]
```

### 5. Large executable size

**Solution:**
- Use `--exclude-module` for unused packages
- Consider onefile vs onedir mode
- Use UPX compression (already enabled)

### 6. macOS: "subtitle-extractor cannot be opened"

**Solution:**
- Code sign the app:
```bash
codesign --deep --force --verify --verbose --sign "Developer ID Application: Your Name" dist/subtitle-extractor.app
```

- Remove quarantine:
```bash
xattr -cr dist/subtitle-extractor.app
```

### 7. ffmpeg not found

**Solution:**
- Bundle ffmpeg binary:
```python
binaries = [
    ('/usr/local/bin/ffmpeg', '.'),  # macOS
    ('C:/ffmpeg/bin/ffmpeg.exe', '.'),  # Windows
]
```

- Or ensure ffmpeg is in PATH

### 8. Model files not found

**Solution:**
- Models are downloaded at runtime, ensure write permissions
- Or bundle models:
```python
datas = [
    ('models/', 'models/'),
]
```

---

## ✅ Build Verification Checklist

### Pre-Build
- [ ] All dependencies installed (`pip install -r requirements.txt`)
- [ ] PyInstaller installed (`pip install pyinstaller`)
- [ ] Icon files created (if using)
- [ ] ffmpeg available in PATH or bundled
- [ ] Test application runs: `python main.py`

### Build Process
- [ ] Build completes without errors
- [ ] No missing module warnings
- [ ] Output file exists in `dist/`
- [ ] File size is reasonable (~500MB - 2GB expected)

### Post-Build Testing

**Windows:**
- [ ] Executable runs: `dist\subtitle-extractor.exe`
- [ ] GUI appears correctly
- [ ] No console window (if `console=False`)
- [ ] Icon displays in Explorer
- [ ] Test on clean Windows VM (if possible)

**macOS:**
- [ ] App runs: `open dist/subtitle-extractor.app`
- [ ] GUI appears correctly
- [ ] Icon displays in Finder
- [ ] No Gatekeeper warnings (if code signed)
- [ ] Test on clean macOS VM (if possible)

### Functionality Tests
- [ ] Video file selection works
- [ ] Processing starts without errors
- [ ] Models download correctly (if not bundled)
- [ ] Subtitle generation works
- [ ] Translation features work
- [ ] File saving works

### Distribution
- [ ] Code signed (macOS)
- [ ] Notarized (macOS 10.15+)
- [ ] Antivirus scan passes (Windows)
- [ ] Test installer/package (if created)
- [ ] Documentation updated with build info

---

## 📦 Advanced: Creating Installers

### Windows (NSIS/Inno Setup)
```bash
# Using Inno Setup
# Create installer.iss script, then:
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer.iss
```

### macOS (DMG)
```bash
# Using create-dmg
brew install create-dmg
create-dmg --volname "subtitle-extractor" dist/subtitle-extractor.dmg dist/
```

---

## 🔗 Additional Resources

- [PyInstaller Documentation](https://pyinstaller.org/)
- [PyInstaller Spec File](https://pyinstaller.org/en/stable/spec-files.html)
- [PySide6 Deployment](https://doc.qt.io/qtforpython/deployment.html)
- [PyTorch Deployment](https://pytorch.org/tutorials/recipes/deployment.html)

---

## 📝 Notes

- **Model Files**: Currently downloaded at runtime. Consider bundling for offline use.
- **ffmpeg**: External dependency. Ensure it's available or bundle it.
- **CUDA**: GPU support requires CUDA DLLs. Bundle if needed.
- **File Size**: Large due to ML models. Consider onefile vs onedir mode.
- **Updates**: Models update automatically. Consider versioning strategy.

---

**Last Updated**: 2024-01-15
