# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Windows - Optimized for Fast Startup
subtitle-extractor Windows Build Configuration (ONEDIR mode)

优化策略：
1. 使用 onedir 模式，避免解压临时文件的开销
2. 精简 Qt 插件，只保留 platforms 和 imageformats
3. 延迟导入 AI 库（通过移除顶层 hiddenimports）
4. 排除不必要的模块
"""

import sys
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

# 获取项目根目录（更健壮的路径查找）
spec_file = Path(SPECPATH).resolve()
# spec 文件在 build_config/ 目录下，项目根目录是上一级
project_root = spec_file.parent.parent.resolve()

# 验证并回退：如果找不到 main.py，尝试其他方法
main_py = project_root / "main.py"
if not main_py.exists():
    # 回退方案1：尝试使用当前工作目录
    cwd = Path(os.getcwd()).resolve()
    if (cwd / "main.py").exists():
        project_root = cwd
        main_py = cwd / "main.py"
        print(f"✓ Found main.py in current directory: {main_py}")
    # 回退方案2：尝试上一级目录
    elif (cwd.parent / "main.py").exists():
        project_root = cwd.parent
        main_py = cwd.parent / "main.py"
        print(f"✓ Found main.py in parent directory: {main_py}")
    else:
        # 如果都找不到，提供详细的错误信息
        print(f"✗ Error: Cannot find main.py")
        print(f"  Checked locations:")
        print(f"    - {project_root / 'main.py'}")
        print(f"    - {cwd / 'main.py'}")
        print(f"    - {cwd.parent / 'main.py'}")
        print(f"  Spec file location: {spec_file}")
        print(f"  Current working directory: {cwd}")
        raise RuntimeError(f"main.py not found. Checked: {project_root / 'main.py'}, {cwd / 'main.py'}, {cwd.parent / 'main.py'}")

print(f"✓ Using project root: {project_root}")
print(f"✓ Main script: {main_py}")

# ==================== 数据文件 ====================
datas = []

# Whisper assets（必需）
try:
    import whisper
    whisper_path = Path(whisper.__file__).parent
    assets = whisper_path / "assets"
    if assets.exists():
        datas.append((str(assets), "whisper/assets"))
        print(f"✓ Found Whisper assets: {assets}")
except Exception as e:
    print(f"⚠ Warning: Could not find Whisper assets: {e}")

# Qt 插件（只保留必需的）
# platforms: Windows 平台插件（必需）
# imageformats: 图片格式支持（可选，如果不需要显示图片可以移除）
try:
    import PySide6
    pyside6_path = Path(PySide6.__file__).parent
    
    # 只收集 platforms 插件（Windows 必需）
    platforms_path = pyside6_path / "plugins" / "platforms"
    if platforms_path.exists():
        datas += collect_data_files("PySide6", subdir="plugins/platforms")
        print(f"✓ Found Qt platforms plugin")
    
    # imageformats 插件（可选，用于显示图片）
    imageformats_path = pyside6_path / "plugins" / "imageformats"
    if imageformats_path.exists():
        datas += collect_data_files("PySide6", subdir="plugins/imageformats")
        print(f"✓ Found Qt imageformats plugin")
except Exception as e:
    print(f"⚠ Warning: Could not find PySide6 plugins: {e}")

# ==================== Hidden Imports ====================
# 策略：只包含运行时必需的模块，不包含顶层导入
# AI 库（torch, whisper, transformers）将在使用时动态导入

hiddenimports = [
    # PySide6 核心模块（必需）
    "PySide6.QtCore",
    "PySide6.QtGui", 
    "PySide6.QtWidgets",
    
    # 标准库模块（PyTorch 依赖）
    "unittest",
    "unittest.mock",
    
    # 音频处理基础库（轻量级，可以提前导入）
    "numpy",
    "scipy",
    "soundfile",
    "librosa",
    "pydub",
    "audioread",
    "srt",
    "PIL",
    "PIL.Image",
    
    # NLTK（transformers/langchain 依赖）
    "nltk",
    "nltk.util",
    "nltk.metrics",
    "nltk.metrics.scores",
    "nltk.collocations",
    
    # 注意：以下 AI 库不在这里导入，将在使用时动态导入：
    # - torch, torch._C (在 core/whisper_broadcast.py 等文件中按需导入)
    # - whisper (在 core/whisper_broadcast.py 中按需导入)
    # - transformers (在 core/local_translator.py 中按需导入)
    # - langchain, langchain_openai (在 core/translator.py 中按需导入)
    # - demucs (在 core/separator.py 中按需导入)
    # - silero_vad (在 core/vad.py 中按需导入)
]

# 如果需要确保 PySide6 子模块被包含，可以添加：
# hiddenimports += collect_submodules("PySide6.QtCore")
# hiddenimports += collect_submodules("PySide6.QtGui")
# hiddenimports += collect_submodules("PySide6.QtWidgets")
# 但通常不需要，PyInstaller 会自动检测

# ==================== Analysis ====================
a = Analysis(
    [str(main_py)],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        # 排除不必要的模块，减少打包体积和启动时间
        "tkinter",          # GUI 框架（使用 PySide6）
        "matplotlib",       # 绘图库（不需要）
        "xmlrpc",          # XML-RPC（不需要）
        "distutils",        # 已废弃
        "test",            # 测试模块
        # 注意：不要排除 "email"，pkg_resources 需要它
        # "email",         # ❌ 不能排除，pkg_resources 依赖
        # "http",          # ❌ 不能排除，某些库可能依赖
        # "urllib3",       # ❌ 不能排除，网络库依赖
    ],
    noarchive=False,  # 使用 archive 模式可以加快启动
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# ==================== ONEDIR 模式 ====================
# onedir 模式优势：
# 1. 启动速度快（不需要解压临时文件）
# 2. 文件组织清晰（所有依赖在一个目录）
# 3. 便于调试和更新

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # 关键：排除二进制文件到单独目录
    name="subtitle-extractor",
    console=False,  # GUI 应用，不显示控制台
    icon=str(project_root / "build_config" / "icon.ico") if (project_root / "build_config" / "icon.ico").exists() else None,
    debug=False,  # 发布版本关闭调试
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,  # 不 strip，避免破坏符号
    upx=False,   # 关闭 UPX 压缩，加快启动速度
    name="subtitle-extractor",
)
