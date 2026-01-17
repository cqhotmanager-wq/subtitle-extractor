"""
日志管理模块
统一管理日志输出，同时输出到控制台和文件
"""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional

# 禁用 logging 模块的异常抛出，避免日志错误导致程序崩溃
# 这必须在创建任何 logger 之前设置
logging.raiseExceptions = False


def _get_base_dir() -> Path:
    """
    获取基础目录（模型和日志的根目录）
    在打包后的应用中，使用当前运行目录；否则使用项目根目录
    """
    # 检测是否是打包后的应用
    is_frozen = getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')
    
    if is_frozen:
        # 打包后的应用：使用当前运行目录（可执行文件所在目录）
        if hasattr(sys, '_MEIPASS'):
            # PyInstaller 临时目录，使用可执行文件所在目录
            exe_path = Path(sys.executable)
            base_dir = exe_path.parent
        else:
            # 其他打包方式，使用当前工作目录
            base_dir = Path.cwd()
    else:
        # 开发模式：使用项目根目录
        base_dir = Path(__file__).parent.parent
    
    return base_dir


class Logger:
    """日志管理器"""
    
    _instance: Optional['Logger'] = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if not self._initialized:
            try:
                # 获取基础目录（自动检测打包模式）
                base_dir = _get_base_dir()
                self.log_dir = base_dir / "log"
                
                # 创建日志目录（如果失败，使用临时目录）
                try:
                    self.log_dir.mkdir(parents=True, exist_ok=True)
                except (OSError, PermissionError) as e:
                    # 如果无法创建日志目录，使用临时目录
                    import tempfile
                    temp_dir = Path(tempfile.gettempdir()) / "subtitle_extractor_logs"
                    temp_dir.mkdir(parents=True, exist_ok=True)
                    self.log_dir = temp_dir
                
                # 创建日志文件名（按日期）
                today = datetime.now().strftime("%Y-%m-%d")
                log_file = self.log_dir / f"{today}.log"
                
                # 配置 logging
                self.logger = logging.getLogger("subtitle_extractor")
                self.logger.setLevel(logging.DEBUG)
                
                # 避免重复添加处理器
                if not self.logger.handlers:
                    # 文件处理器（如果失败，只使用控制台）
                    file_handler = None
                    try:
                        file_handler = logging.FileHandler(
                            log_file,
                            encoding='utf-8',
                            mode='a'  # 追加模式
                        )
                        file_handler.setLevel(logging.DEBUG)
                    except (OSError, PermissionError, IOError) as e:
                        # 文件处理器创建失败，只使用控制台
                        file_handler = None
                    
                    # 控制台处理器（总是创建，作为后备）
                    console_handler = logging.StreamHandler()
                    console_handler.setLevel(logging.INFO)
                    
                    # 格式化器
                    formatter = logging.Formatter(
                        '%(asctime)s - %(levelname)s - %(message)s',
                        datefmt='%Y-%m-%d %H:%M:%S'
                    )
                    
                    # 只添加成功创建的处理器
                    if file_handler:
                        try:
                            file_handler.setFormatter(formatter)
                            self.logger.addHandler(file_handler)
                        except Exception:
                            # 如果添加文件处理器失败，继续使用控制台
                            pass
                    
                    try:
                        console_handler.setFormatter(formatter)
                        self.logger.addHandler(console_handler)
                    except Exception:
                        # 如果连控制台处理器都失败，创建一个基本的
                        basic_handler = logging.StreamHandler()
                        basic_handler.setLevel(logging.WARNING)
                        self.logger.addHandler(basic_handler)
                
                Logger._initialized = True
            except Exception as e:
                # 如果初始化完全失败，创建一个基本的logger
                self.logger = logging.getLogger("subtitle_extractor")
                self.logger.setLevel(logging.WARNING)
                if not self.logger.handlers:
                    basic_handler = logging.StreamHandler()
                    basic_handler.setLevel(logging.WARNING)
                    self.logger.addHandler(basic_handler)
                Logger._initialized = True
                # 静默失败，不抛出异常
    
    def info(self, message: str):
        """记录信息日志"""
        try:
            self.logger.info(message)
        except Exception:
            # 静默失败，避免日志系统错误导致程序崩溃
            pass
    
    def debug(self, message: str):
        """记录调试日志"""
        try:
            self.logger.debug(message)
        except Exception:
            # 静默失败，避免日志系统错误导致程序崩溃
            pass
    
    def warning(self, message: str):
        """记录警告日志"""
        try:
            self.logger.warning(message)
        except Exception:
            # 静默失败，避免日志系统错误导致程序崩溃
            pass
    
    def error(self, message: str):
        """记录错误日志"""
        try:
            self.logger.error(message)
        except Exception:
            # 静默失败，避免日志系统错误导致程序崩溃
            pass
    
    def exception(self, message: str):
        """记录异常日志（包含堆栈跟踪）"""
        try:
            self.logger.exception(message)
        except Exception:
            # 静默失败，避免日志系统错误导致程序崩溃
            pass


def get_logger() -> Logger:
    """获取日志管理器实例"""
    return Logger()

