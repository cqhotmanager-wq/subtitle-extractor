"""
专业级桌面字幕提取工具
主程序入口

启动优化：
1. 在导入任何模块前设置 Qt 插件路径，避免 Qt 扫描全盘
2. 延迟导入 AI 库（torch, whisper 等），避免启动时加载 300MB DLL
3. 使用 QTimer 延迟非关键初始化
"""
import sys
import os
from pathlib import Path

# ==================== 关键：在导入 PySide6 之前设置插件路径 ====================
# 这可以避免 Qt 在启动时扫描整个文件系统查找插件
if getattr(sys, "frozen", False):
    # 打包后的应用
    base = os.path.dirname(sys.executable)
    # 设置 Qt 平台插件路径（Windows 必需）
    qt_platform_plugin_path = os.path.join(base, "PySide6", "plugins", "platforms")
    os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = qt_platform_plugin_path
    # 设置 Qt 插件路径（备用）
    qt_plugin_path = os.path.join(base, "PySide6", "plugins")
    os.environ["QT_PLUGIN_PATH"] = qt_plugin_path
    print(f"✓ Set Qt plugin path: {qt_platform_plugin_path}")

# 现在可以安全导入 PySide6
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer

# 延迟导入 UI 模块（避免立即导入所有依赖）
from ui.main_window import MainWindow


def _fix_whisper_assets():
    """
    修复打包后 whisper assets 文件路径问题
    
    注意：这里只设置环境变量，不导入 whisper 模块
    这样可以避免启动时加载 torch/whisper 的 300MB DLL
    """
    is_frozen = getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')
    if is_frozen and hasattr(sys, '_MEIPASS'):
        try:
            meipass = Path(sys._MEIPASS)
            whisper_assets = meipass / 'whisper' / 'assets'
            if whisper_assets.exists():
                # 设置环境变量帮助 whisper 找到 assets
                os.environ['WHISPER_ASSETS_DIR'] = str(whisper_assets)
                print(f"✓ Set Whisper assets path: {whisper_assets}")
        except Exception as e:
            print(f"⚠ Warning: Could not set Whisper assets path: {e}")


def main():
    """主函数"""
    # 1. 快速修复打包后的 whisper assets 路径（不导入重库）
    _fix_whisper_assets()
    
    # 2. 修复打包后的 Qt 插件路径（如果之前没设置）
    if getattr(sys, 'frozen', False) and 'QT_PLUGIN_PATH' not in os.environ:
        base_path = Path(sys.executable).parent
        qt_plugins_path = base_path / 'PySide6' / 'plugins'
        if qt_plugins_path.exists():
            os.environ['QT_PLUGIN_PATH'] = str(qt_plugins_path)
    
    # 3. 创建 QApplication（这是第一个会加载 Qt DLL 的地方）
    app = QApplication(sys.argv)
    
    # 4. 设置应用样式
    app.setStyle("Fusion")
    
    # 5. 创建主窗口（先显示窗口，再执行非关键初始化）
    # 注意：MainWindow 的导入会触发 worker.processor 的导入
    # 但 worker.processor 中的 AI 库导入是延迟的（在 run() 方法中）
    window = MainWindow()
    window.show()
    
    # 6. 使用 QTimer 延迟执行非关键初始化，让窗口先显示出来
    # 这样可以给用户快速反馈，同时后台加载重库
    def delayed_init():
        # 延迟初始化操作可以放在这里
        # 例如：预加载模型、检查更新等
        pass
    
    QTimer.singleShot(100, delayed_init)
    
    # 7. 运行应用
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
