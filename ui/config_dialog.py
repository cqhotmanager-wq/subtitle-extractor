"""
LLM配置对话框
"""
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QDoubleSpinBox, QFormLayout
)
from PySide6.QtCore import Qt
from core.config_manager import get_config_manager


class ConfigDialog(QDialog):
    """LLM配置对话框"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("LLM 配置")
        self.setMinimumWidth(500)
        self.config_manager = get_config_manager()
        self.setup_ui()
        self.load_config()
    
    def setup_ui(self):
        """设置UI"""
        layout = QVBoxLayout(self)
        
        form_layout = QFormLayout()
        
        # API Key
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setPlaceholderText("输入API密钥")
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        form_layout.addRow("API Key:", self.api_key_edit)
        
        # Base URL
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("API地址（如: https://api.openai.com/v1）")
        form_layout.addRow("Base URL:", self.base_url_edit)
        
        # Model Name
        self.model_name_edit = QLineEdit()
        self.model_name_edit.setPlaceholderText("gpt-3.5-turbo")
        form_layout.addRow("模型名称:", self.model_name_edit)
        
        # Temperature
        self.temperature_spin = QDoubleSpinBox()
        self.temperature_spin.setRange(0.0, 2.0)
        self.temperature_spin.setSingleStep(0.1)
        self.temperature_spin.setDecimals(1)
        form_layout.addRow("Temperature:", self.temperature_spin)
        
        layout.addLayout(form_layout)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self.save_btn = QPushButton("保存")
        self.save_btn.clicked.connect(self.save_config)
        btn_layout.addWidget(self.save_btn)
        
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self.cancel_btn)
        
        layout.addLayout(btn_layout)
    
    def load_config(self):
        """加载配置"""
        llm_config = self.config_manager.get_llm_config()
        self.api_key_edit.setText(llm_config.get("api_key", ""))
        self.base_url_edit.setText(llm_config.get("base_url", ""))
        self.model_name_edit.setText(llm_config.get("model_name", "gpt-3.5-turbo"))
        self.temperature_spin.setValue(llm_config.get("temperature", 0.3))
    
    def save_config(self):
        """保存配置"""
        self.config_manager.set_llm_config(
            api_key=self.api_key_edit.text(),
            base_url=self.base_url_edit.text(),
            model_name=self.model_name_edit.text() or "gpt-3.5-turbo",
            temperature=self.temperature_spin.value()
        )
        self.accept()

