"""
专业级桌面字幕提取工具
主程序入口
"""
import sys
import os
from pathlib import Path
from PySide6.QtWidgets import QApplication
from ui.main_window import MainWindow


def _fix_whisper_assets():
    """修复打包后 whisper assets 文件路径问题（延迟执行，避免启动时加载重库）"""
    is_frozen = getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')
    if is_frozen and hasattr(sys, '_MEIPASS'):
        try:
            # 只设置环境变量，不导入 whisper 模块
            meipass = Path(sys._MEIPASS)
            whisper_assets = meipass / 'whisper' / 'assets'
            if whisper_assets.exists():
                # 设置环境变量帮助 whisper 找到 assets
                os.environ['WHISPER_ASSETS_DIR'] = str(whisper_assets)
        except Exception:
            pass


def main():
    """主函数"""
    # 快速修复打包后的 whisper assets 路径（不导入重库）
    _fix_whisper_assets()
    
    # 修复打包后的 Qt 插件路径
    if getattr(sys, 'frozen', False):
        import os
        from pathlib import Path
        # PyInstaller 打包后的临时目录
        base_path = Path(sys._MEIPASS)
        # 设置 Qt 插件路径
        qt_plugins_path = base_path / 'PySide6' / 'plugins'
        if qt_plugins_path.exists():
            os.environ['QT_PLUGIN_PATH'] = str(qt_plugins_path)
    
    app = QApplication(sys.argv)
    
    # 设置应用样式
    app.setStyle("Fusion")
    
    # 创建主窗口（先显示窗口，再执行非关键初始化）
    window = MainWindow()
    window.show()
    
    # 使用 QTimer 延迟执行非关键初始化，让窗口先显示出来
    from PySide6.QtCore import QTimer
    def delayed_init():
        # 延迟初始化操作可以放在这里
        pass
    QTimer.singleShot(100, delayed_init)
    
    # 运行应用
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

