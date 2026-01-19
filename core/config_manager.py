"""
配置管理模块
管理LLM翻译配置
"""
import json
from pathlib import Path
from typing import Dict, Any, Optional


class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        初始化配置管理器
        
        Args:
            config_path: 配置文件路径，如果为 None 则使用项目根目录下的 config.json
        """
        if config_path is None:
            # 获取项目根目录
            project_root = Path(__file__).parent.parent
            self.config_path = project_root / "config.json"
        else:
            self.config_path = Path(config_path)
        
        # 默认配置
        self.default_config = {
            "llm": {
                "api_key": "",
                "base_url": "",
                "model_name": "gpt-3.5-turbo",
                "temperature": 0.3
            }
        }
        
        # 加载配置
        self.config = self.load_config()
    
    def load_config(self) -> Dict[str, Any]:
        """加载配置文件"""
        if self.config_path.exists():
            try:
                # 验证文件大小，防止DoS攻击
                file_size = self.config_path.stat().st_size
                if file_size > 1024 * 1024:  # 限制配置文件大小不超过1MB
                    print(f"配置文件过大 ({file_size} 字节)，使用默认配置")
                    return self.default_config.copy()
                
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    # 验证配置结构
                    if not isinstance(config, dict):
                        print("配置文件格式错误，使用默认配置")
                        return self.default_config.copy()
                    
                    # 合并默认配置，确保所有字段都存在
                    merged_config = self.default_config.copy()
                    merged_config.update(config)
                    
                    # 验证关键字段类型
                    if "llm" in merged_config and isinstance(merged_config["llm"], dict):
                        llm_config = merged_config["llm"]
                        # 确保temperature是数字且在合理范围内
                        if "temperature" in llm_config:
                            try:
                                temp = float(llm_config["temperature"])
                                if temp < 0 or temp > 2:
                                    llm_config["temperature"] = 0.3
                                else:
                                    llm_config["temperature"] = temp
                            except (ValueError, TypeError):
                                llm_config["temperature"] = 0.3
                    
                    return merged_config
            except json.JSONDecodeError as e:
                print(f"配置文件JSON格式错误: {e}，使用默认配置")
                return self.default_config.copy()
            except Exception as e:
                print(f"加载配置失败: {e}，使用默认配置")
                return self.default_config.copy()
        else:
            # 配置文件不存在，创建默认配置
            self.save_config(self.default_config.copy())
            return self.default_config.copy()
    
    def save_config(self, config: Optional[Dict[str, Any]] = None):
        """
        保存配置到文件
        
        Args:
            config: 要保存的配置，如果为 None 则保存当前配置
        """
        if config is None:
            config = self.config
        
        try:
            # 确保目录存在
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(self.config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"保存配置失败: {e}")
    
    def get_llm_config(self) -> Dict[str, Any]:
        """获取LLM配置"""
        return self.config.get("llm", self.default_config["llm"])
    
    def set_llm_config(self, api_key: str = "", base_url: str = "", 
                      model_name: str = "gpt-3.5-turbo", temperature: float = 0.3):
        """
        设置LLM配置
        
        Args:
            api_key: API密钥
            base_url: API基础URL
            model_name: 模型名称
            temperature: 温度参数
        """
        self.config["llm"] = {
            "api_key": api_key,
            "base_url": base_url,
            "model_name": model_name,
            "temperature": temperature
        }
        self.save_config()
    
    def get_config(self) -> Dict[str, Any]:
        """获取完整配置"""
        return self.config


# 全局配置管理器实例
_config_manager: Optional[ConfigManager] = None


def get_config_manager(config_path: Optional[str] = None) -> ConfigManager:
    """
    获取全局配置管理器实例
    
    Args:
        config_path: 配置文件路径，仅在首次调用时生效
        
    Returns:
        配置管理器实例
    """
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager(config_path)
    return _config_manager

