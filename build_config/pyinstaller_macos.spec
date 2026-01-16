# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for macOS
subtitle-extractor macOS Build Configuration
"""

import sys
import os
from pathlib import Path

block_cipher = None

# Get project root directory
# SPECPATH points to this spec file, so go up two levels to get project root
spec_file = Path(SPECPATH).resolve()
project_root = spec_file.parent.parent.resolve()

# Verify main.py exists
main_py = project_root / 'main.py'
if not main_py.exists():
    # Fallback: try using current working directory
    cwd = Path(os.getcwd()).resolve()
    if (cwd / 'main.py').exists():
        project_root = cwd
    elif (cwd.parent / 'main.py').exists():
        project_root = cwd.parent
    else:
        raise FileNotFoundError(f"Cannot find main.py. Checked: {project_root / 'main.py'}, {cwd / 'main.py'}")

# Data files to include
datas = [
    # Add any data files here if needed
]

# Hidden imports - packages that PyInstaller can't auto-detect
hiddenimports = [
    # PySide6/Qt
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    'PySide6.QtOpenGL',
    'PySide6.QtOpenGLWidgets',
    
    # Transformers & ML
    'transformers',
    'transformers.models',
    'transformers.tokenization_utils',
    'transformers.configuration_utils',
    'transformers.modeling_utils',
    'transformers.models.nllb',
    'transformers.models.nllb.tokenization_nllb',
    
    # LangChain
    'langchain',
    'langchain_openai',
    'langchain_core',
    'langchain_core.messages',
    
    # OpenAI Whisper
    'whisper',
    'whisper.model',
    'whisper.audio',
    'whisper.decoding',
    
    # Audio processing
    'librosa',
    'soundfile',
    'pydub',
    'audioread',
    
    # PyTorch
    'torch',
    'torch.nn',
    'torch.utils',
    'torch._C',
    'torch._C._fft',
    'torch._C._nn',
    'torch._C._jit',
    'torch._C._autograd',
    
    # Demucs
    'demucs',
    'demucs.separate',
    
    # VAD
    'silero_vad',
    
    # Other
    'numpy',
    'scipy',
    'pandas',
    'tqdm',
    'srt',
    'PIL',
    'PIL.Image',
]

# Binaries to include
binaries = []

a = Analysis(
    [str(project_root / 'main.py')],
    pathex=[str(project_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'tkinter',
        'test',
        'unittest',
        'pydoc',
        'xmlrpc',
        'distutils',
    ],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='subtitle-extractor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # GUI application
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / 'build_config' / 'icon.icns') if (project_root / 'build_config' / 'icon.icns').exists() else None,
)

app = BUNDLE(
    exe,
    name='subtitle-extractor.app',
    icon=str(project_root / 'build_config' / 'icon.icns') if (project_root / 'build_config' / 'icon.icns').exists() else None,
    bundle_identifier='com.subtitleextractor.app',
    version='1.0.0',
    info_plist={
        'NSPrincipalClass': 'NSApplication',
        'NSHighResolutionCapable': 'True',
        'NSRequiresAquaSystemAppearance': 'False',
        'CFBundleShortVersionString': '1.0.0',
        'CFBundleVersion': '1.0.0',
        'NSHumanReadableCopyright': 'Copyright © 2024',
        'LSMinimumSystemVersion': '10.13',
    },
)
