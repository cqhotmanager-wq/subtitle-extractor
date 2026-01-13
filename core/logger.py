"""
日志管理模块
统一管理日志输出，同时输出到控制台和文件
"""

import logging
from pathlib import Path
from datetime import datetime
from typing import Optional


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
            # 获取项目根目录
            project_root = Path(__file__).parent.parent
            self.log_dir = project_root / "log"
            
            # 创建日志目录
            self.log_dir.mkdir(parents=True, exist_ok=True)
            
            # 创建日志文件名（按日期）
            today = datetime.now().strftime("%Y-%m-%d")
            log_file = self.log_dir / f"{today}.log"
            
            # 配置 logging
            self.logger = logging.getLogger("subtitle_extractor")
            self.logger.setLevel(logging.DEBUG)
            
            # 避免重复添加处理器
            if not self.logger.handlers:
                # 文件处理器
                file_handler = logging.FileHandler(
                    log_file,
                    encoding='utf-8',
                    mode='a'  # 追加模式
                )
                file_handler.setLevel(logging.DEBUG)
                
                # 控制台处理器
                console_handler = logging.StreamHandler()
                console_handler.setLevel(logging.INFO)
                
                # 格式化器
                formatter = logging.Formatter(
                    '%(asctime)s - %(levelname)s - %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S'
                )
                
                file_handler.setFormatter(formatter)
                console_handler.setFormatter(formatter)
                
                self.logger.addHandler(file_handler)
                self.logger.addHandler(console_handler)
            
            Logger._initialized = True
    
    def info(self, message: str):
        """记录信息日志"""
        self.logger.info(message)
    
    def debug(self, message: str):
        """记录调试日志"""
        self.logger.debug(message)
    
    def warning(self, message: str):
        """记录警告日志"""
        self.logger.warning(message)
    
    def error(self, message: str):
        """记录错误日志"""
        self.logger.error(message)
    
    def exception(self, message: str):
        """记录异常日志（包含堆栈跟踪）"""
        self.logger.exception(message)


def get_logger() -> Logger:
    """获取日志管理器实例"""
    return Logger()

