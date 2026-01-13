"""
模型管理模块
统一管理所有模型的下载和存储位置
"""
import os
from pathlib import Path
from typing import Optional


class ModelManager:
    """模型管理器，统一管理模型下载目录"""
    
    def __init__(self, models_dir: Optional[str] = None):
        """
        初始化模型管理器
        
        Args:
            models_dir: 模型目录路径，如果为 None 则使用项目根目录下的 models 目录
        """
        if models_dir is None:
            # 获取项目根目录
            project_root = Path(__file__).parent.parent
            self.models_dir = project_root / "models"
        else:
            self.models_dir = Path(models_dir)
        
        # 创建模型目录（如果不存在）
        self.models_dir.mkdir(parents=True, exist_ok=True)
        
        # 设置子目录
        self.whisper_dir = self.models_dir / "whisper"
        self.demucs_dir = self.models_dir / "demucs"
        self.vad_dir = self.models_dir / "vad"
        
        # 创建子目录
        self.whisper_dir.mkdir(parents=True, exist_ok=True)
        self.demucs_dir.mkdir(parents=True, exist_ok=True)
        self.vad_dir.mkdir(parents=True, exist_ok=True)
        
        # 设置环境变量，让各个库使用我们的模型目录
        self._setup_environment()
    
    def _setup_environment(self):
        """设置环境变量，让各个库使用指定的模型目录"""
        # Whisper 使用 download_root 参数，通过环境变量设置
        os.environ["WHISPER_CACHE_DIR"] = str(self.whisper_dir)
        
        # Demucs 使用 torch.hub，设置 TORCH_HOME
        # 但 Demucs 可能使用自己的缓存，我们需要在加载时指定
        os.environ["TORCH_HOME"] = str(self.demucs_dir)
        
        # VAD 模型也使用 torch.hub
        # 已经在 TORCH_HOME 中设置
    
    def get_whisper_model_path(self, model_name: str) -> Path:
        """
        获取 Whisper 模型路径
        
        Args:
            model_name: 模型名称（如 "base", "large-v2" 等）
            
        Returns:
            模型文件路径
        """
        # Whisper 模型文件命名格式：{model_name}.pt
        return self.whisper_dir / f"{model_name}.pt"
    
    def whisper_model_exists(self, model_name: str) -> bool:
        """
        检查 Whisper 模型是否存在
        
        Args:
            model_name: 模型名称
            
        Returns:
            如果模型文件存在返回 True
        """
        model_path = self.get_whisper_model_path(model_name)
        return model_path.exists()
    
    def get_models_dir(self) -> Path:
        """获取模型根目录"""
        return self.models_dir
    
    def get_whisper_dir(self) -> Path:
        """获取 Whisper 模型目录"""
        return self.whisper_dir
    
    def get_demucs_dir(self) -> Path:
        """获取 Demucs 模型目录"""
        return self.demucs_dir
    
    def get_vad_dir(self) -> Path:
        """获取 VAD 模型目录"""
        return self.vad_dir


# 全局模型管理器实例
_model_manager: Optional[ModelManager] = None


def get_model_manager(models_dir: Optional[str] = None) -> ModelManager:
    """
    获取全局模型管理器实例
    
    Args:
        models_dir: 模型目录路径，仅在首次调用时生效
        
    Returns:
        模型管理器实例
    """
    global _model_manager
    if _model_manager is None:
        _model_manager = ModelManager(models_dir)
    return _model_manager

