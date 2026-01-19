"""
主窗口 GUI
专业级字幕提取工具界面
"""
import os
from pathlib import Path
from typing import Optional, List
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFileDialog, QProgressBar, QTextEdit, QGroupBox,
    QComboBox, QCheckBox, QLineEdit, QSpinBox, QDoubleSpinBox,
    QScrollArea, QFrame, QSizePolicy, QTabWidget, QSplitter,
    QMenuBar, QMenu, QMessageBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QRadioButton, QButtonGroup
)
from PySide6.QtCore import Qt, QSize, Signal, QThread
from PySide6.QtGui import QFont, QPixmap, QIcon, QAction

from worker.processor import SubtitleProcessorWorker
from worker.translator_worker import TranslatorWorker
from core.config_manager import get_config_manager
from core.subtitle import SubtitleItem, SubtitleWriter
from core.logger import get_logger
from core.language_detector import LanguageDetector
import re


class StepIndicator(QWidget):
    """步骤指示器"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
    
    def setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setSpacing(10)
        
        self.steps = [
            ("创建任务", False),
            ("识别", False),
            ("优化", False),
            ("输出", False)
        ]
        
        self.labels = []
        for i, (name, _) in enumerate(self.steps):
            label = QLabel(f"{i+1}. {name}")
            label.setAlignment(Qt.AlignCenter)
            label.setStyleSheet("""
                QLabel {
                    padding: 8px 16px;
                    border: 2px solid #ccc;
                    border-radius: 4px;
                    background-color: #f0f0f0;
                }
            """)
            self.labels.append(label)
            layout.addWidget(label)
        
        layout.addStretch()
    
    def set_step(self, step_name: str):
        """设置当前步骤"""
        step_map = {
            "extracting": 0,
            "separating": 0,
            "vad_processing": 0,
            "transcribing": 1,
            "optimizing": 2,
            "writing": 3
        }
        
        step_idx = step_map.get(step_name, 0)
        
        for i, label in enumerate(self.labels):
            if i <= step_idx:
                label.setStyleSheet("""
                    QLabel {
                        padding: 8px 16px;
                        border: 2px solid #4CAF50;
                        border-radius: 4px;
                        background-color: #E8F5E9;
                        color: #2E7D32;
                        font-weight: bold;
                    }
                """)
            else:
                label.setStyleSheet("""
                    QLabel {
                        padding: 8px 16px;
                        border: 2px solid #ccc;
                        border-radius: 4px;
                        background-color: #f0f0f0;
                    }
                """)


class VideoInfoCard(QFrame):
    """视频信息卡片"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
        self.setStyleSheet("""
            QFrame {
                border: 1px solid #ddd;
                border-radius: 8px;
                background-color: #fafafa;
                padding: 16px;
            }
        """)
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        self.title_label = QLabel("未选择视频")
        self.title_label.setFont(QFont("Arial", 12, QFont.Bold))
        layout.addWidget(self.title_label)
        
        self.info_label = QLabel("")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
    
    def set_video_info(self, video_path: str, info: dict):
        """设置视频信息"""
        video_name = Path(video_path).name
        self.title_label.setText(f"📹 {video_name}")
        
        width = info.get("width", 0)
        height = info.get("height", 0)
        duration = info.get("duration", 0)
        size = info.get("size", 0)
        
        duration_str = self._format_duration(duration)
        size_str = self._format_size(size)
        
        info_text = f"""
        <table>
        <tr><td><b>分辨率:</b></td><td>{width} × {height}</td></tr>
        <tr><td><b>时长:</b></td><td>{duration_str}</td></tr>
        <tr><td><b>大小:</b></td><td>{size_str}</td></tr>
        </table>
        """
        self.info_label.setText(info_text)
    
    def _format_duration(self, seconds: float) -> str:
        """格式化时长"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    
    def _format_size(self, bytes_size: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_size < 1024.0:
                return f"{bytes_size:.2f} {unit}"
            bytes_size /= 1024.0
        return f"{bytes_size:.2f} TB"


class LogRedirector:
    """日志重定向器，将 stdout/stderr 重定向到 UI 日志窗口"""
    
    def __init__(self, log_callback):
        """
        初始化日志重定向器
        
        Args:
            log_callback: 日志回调函数，接收消息字符串
        """
        self.log_callback = log_callback
        self.original_stdout = None
        self.original_stderr = None
    
    def start(self):
        """开始重定向"""
        import sys
        
        self.original_stdout = sys.stdout
        self.original_stderr = sys.stderr
        
        # 创建自定义写入类
        class LogWriter:
            def __init__(self, callback, original_stream):
                self.callback = callback
                self.original_stream = original_stream
                self.buffer = []
            
            def write(self, text):
                if text.strip():  # 忽略空行
                    # 将文本添加到缓冲区
                    self.buffer.append(text)
                    # 如果遇到换行符，处理完整的行
                    if '\n' in text:
                        full_line = ''.join(self.buffer).rstrip()
                        if full_line:
                            self.callback(full_line)
                        self.buffer = []
                # 同时写入原始流（如果存在）
                if self.original_stream:
                    self.original_stream.write(text)
                return len(text)
            
            def flush(self):
                # 处理缓冲区中剩余的内容
                if self.buffer:
                    full_line = ''.join(self.buffer).rstrip()
                    if full_line:
                        self.callback(full_line)
                    self.buffer = []
                if self.original_stream:
                    self.original_stream.flush()
            
            def isatty(self):
                return False
        
        sys.stdout = LogWriter(self.log_callback, self.original_stdout)
        sys.stderr = LogWriter(self.log_callback, self.original_stderr)
    
    def stop(self):
        """停止重定向"""
        import sys
        if self.original_stdout:
            sys.stdout = self.original_stdout
        if self.original_stderr:
            sys.stderr = self.original_stderr


class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        # 延迟初始化非关键组件，先显示窗口
        self.video_path = None
        self.video_info = None
        self.worker = None
        self.translator_worker = None
        self.output_path = None
        self.current_subtitles = []  # 当前加载的字幕
        self.translated_subtitles = []  # 翻译后的字幕
        self.current_subtitle_path = None  # 当前字幕文件路径
        self.log_redirector = None
        
        # 先创建 UI（快速显示窗口）
        self.setup_ui()
        
        # 使用 QTimer 延迟执行非关键初始化
        from PySide6.QtCore import QTimer
        QTimer.singleShot(50, self._delayed_init)
    
    def _delayed_init(self):
        """延迟初始化非关键组件"""
        # 初始化日志和配置管理器（这些操作可能较慢）
        self.logger = get_logger()
        self.config_manager = get_config_manager()
        self.logger.info("应用程序启动")
        
        # 启动日志重定向
        self.log_redirector = LogRedirector(self.log)
        self.log_redirector.start()
    
    def setup_ui(self):
        """设置UI"""
        self.setWindowTitle("专业级字幕提取工具")
        self.setMinimumSize(1200, 800)
        
        # 创建菜单栏
        self.setup_menu_bar()
        
        # 创建选项卡界面
        self.setup_tabs()
    
    def setup_menu_bar(self):
        """设置菜单栏"""
        menubar = self.menuBar()
        
        # 文件菜单
        file_menu = menubar.addMenu("文件")
        
        open_subtitle_action = QAction("打开字幕文件", self)
        open_subtitle_action.triggered.connect(self.open_subtitle_file)
        file_menu.addAction(open_subtitle_action)
        
        # 添加分隔符
        file_menu.addSeparator()
        
        # 保存原始字幕菜单项
        self.save_original_action = QAction("保存原始字幕", self)
        self.save_original_action.triggered.connect(self.save_original_subtitles)
        self.save_original_action.setEnabled(False)
        file_menu.addAction(self.save_original_action)
        
        # 保存翻译结果菜单项
        self.save_translated_action = QAction("保存翻译结果", self)
        self.save_translated_action.triggered.connect(self.save_translated_subtitles)
        self.save_translated_action.setEnabled(False)
        file_menu.addAction(self.save_translated_action)
        
        # 设置菜单
        settings_menu = menubar.addMenu("设置")
        
        llm_config_action = QAction("LLM 配置", self)
        llm_config_action.triggered.connect(self.open_llm_config)
        settings_menu.addAction(llm_config_action)
    
    def setup_tabs(self):
        """设置选项卡界面"""
        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        # 创建选项卡
        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.North)
        
        # 第一个选项卡：视频解析字幕
        self.tab_extract = self.create_extract_tab()
        self.tabs.addTab(self.tab_extract, "📹 视频解析字幕")
        
        # 第二个选项卡：字幕翻译
        self.tab_translate = self.create_translate_tab()
        self.tabs.addTab(self.tab_translate, "🌐 字幕翻译")
        
        main_layout.addWidget(self.tabs)
    
    def create_extract_tab(self) -> QWidget:
        """创建视频解析字幕选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # 1. 步骤指示器
        self.step_indicator = StepIndicator()
        layout.addWidget(self.step_indicator)
        
        # 2. 视频选择和信息卡片
        video_group = QGroupBox("视频文件")
        video_layout = QVBoxLayout(video_group)
        
        select_layout = QHBoxLayout()
        self.select_btn = QPushButton("选择视频文件")
        self.select_btn.clicked.connect(self.select_video)
        select_layout.addWidget(self.select_btn)
        select_layout.addStretch()
        video_layout.addLayout(select_layout)
        
        self.video_info_card = VideoInfoCard()
        video_layout.addWidget(self.video_info_card)
        
        layout.addWidget(video_group)
        
        # 3. 设置区域（可滚动）
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        
        settings_widget = QWidget()
        settings_layout = QVBoxLayout(settings_widget)
        
        # 模型设置
        model_group = QGroupBox("模型设置")
        model_layout = QVBoxLayout(model_group)
        
        model_row1 = QHBoxLayout()
        model_row1.addWidget(QLabel("模型大小:"))
        self.model_combo = QComboBox()
        self.model_combo.addItems(["tiny", "base", "small", "medium", "large", "large-v2", "large-v3", "large-v3-turbo"])
        self.model_combo.setCurrentText("large-v2")
        model_row1.addWidget(self.model_combo)
        model_row1.addStretch()
        model_layout.addLayout(model_row1)
        
        model_row2 = QHBoxLayout()
        model_row2.addWidget(QLabel("运行设备:"))
        self.device_combo = QComboBox()
        self.device_combo.addItems(["auto", "cuda", "cpu"])
        model_row2.addWidget(self.device_combo)
        model_row2.addStretch()
        model_layout.addLayout(model_row2)
        
        model_row3 = QHBoxLayout()
        model_row3.addWidget(QLabel("语言:"))
        self.language_combo = QComboBox()
        self.language_combo.addItems(["auto", "zh", "en", "ja", "ko", "fr", "de", "es"])
        self.language_combo.setEditable(True)
        model_row3.addWidget(self.language_combo)
        model_row3.addStretch()
        model_layout.addLayout(model_row3)
        
        settings_layout.addWidget(model_group)
        
        # 可选处理模块
        optional_group = QGroupBox("可选处理模块")
        optional_layout = QVBoxLayout(optional_group)
        
        # 人声分离
        self.separation_check = QCheckBox("启用人声分离 (Demucs/MDX)")
        optional_layout.addWidget(self.separation_check)
        
        # VAD
        vad_layout = QVBoxLayout()
        self.vad_check = QCheckBox("启用 VAD (silero-vad)")
        vad_layout.addWidget(self.vad_check)
        
        vad_params = QHBoxLayout()
        vad_params.addWidget(QLabel("VAD 阈值:"))
        self.vad_threshold = QDoubleSpinBox()
        self.vad_threshold.setRange(0.0, 1.0)
        self.vad_threshold.setSingleStep(0.1)
        self.vad_threshold.setValue(0.3)
        self.vad_threshold.setDecimals(2)
        vad_params.addWidget(self.vad_threshold)
        vad_params.addStretch()
        vad_layout.addLayout(vad_params)
        optional_layout.addLayout(vad_layout)
        
        settings_layout.addWidget(optional_group)
        
        # 高级设置
        advanced_group = QGroupBox("高级设置")
        advanced_layout = QVBoxLayout(advanced_group)
        
        prompt_layout = QHBoxLayout()
        prompt_layout.addWidget(QLabel("Initial Prompt:"))
        self.initial_prompt = QLineEdit()
        self.initial_prompt.setPlaceholderText("可选：用于引导识别的提示词")
        prompt_layout.addWidget(self.initial_prompt)
        advanced_layout.addLayout(prompt_layout)
        
        duration_layout = QHBoxLayout()
        duration_layout.addWidget(QLabel("最短时长(秒):"))
        self.min_duration = QDoubleSpinBox()
        self.min_duration.setRange(0.1, 5.0)
        self.min_duration.setSingleStep(0.1)
        self.min_duration.setValue(0.5)
        self.min_duration.setDecimals(1)
        duration_layout.addWidget(self.min_duration)
        
        duration_layout.addWidget(QLabel("最长时长(秒):"))
        self.max_duration = QDoubleSpinBox()
        self.max_duration.setRange(1.0, 20.0)
        self.max_duration.setSingleStep(0.5)
        self.max_duration.setValue(7.0)
        self.max_duration.setDecimals(1)
        duration_layout.addWidget(self.max_duration)
        duration_layout.addStretch()
        advanced_layout.addLayout(duration_layout)
        
        settings_layout.addWidget(advanced_group)
        
        scroll.setWidget(settings_widget)
        layout.addWidget(scroll)
        
        # 4. 进度和日志
        progress_group = QGroupBox("处理进度")
        progress_layout = QVBoxLayout(progress_group)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel("就绪")
        progress_layout.addWidget(self.status_label)
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(150)
        self.log_text.setFont(QFont("Consolas", 9))
        progress_layout.addWidget(self.log_text)
        
        layout.addWidget(progress_group)
        
        # 5. 操作按钮
        button_layout = QHBoxLayout()
        
        button_layout.addStretch()
        
        self.start_btn = QPushButton("开始处理")
        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                padding: 10px 30px;
                font-size: 14px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.start_btn.clicked.connect(self.start_processing)
        self.start_btn.setEnabled(False)
        button_layout.addWidget(self.start_btn)
        
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.cancel_processing)
        self.cancel_btn.setEnabled(False)
        button_layout.addWidget(self.cancel_btn)
        
        layout.addLayout(button_layout)
        
        return widget
    
    def create_translate_tab(self) -> QWidget:
        """创建字幕翻译选项卡"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # 顶部：控制按钮和语言选择
        control_layout = QVBoxLayout()
        
        # 第一行：翻译方式选择
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("翻译方式:"))
        
        # 翻译方式按钮组
        self.translate_mode_group = QButtonGroup(self)
        self.local_translate_radio = QRadioButton("本地翻译 (NLLB)")
        self.online_translate_radio = QRadioButton("在线翻译 (LLM)")
        self.online_translate_radio.setChecked(True)  # 默认选择在线翻译
        self.translate_mode_group.addButton(self.local_translate_radio, 0)
        self.translate_mode_group.addButton(self.online_translate_radio, 1)
        
        mode_layout.addWidget(self.local_translate_radio)
        mode_layout.addWidget(self.online_translate_radio)
        mode_layout.addStretch()
        control_layout.addLayout(mode_layout)
        
        # 第二行：语言选择
        lang_layout = QHBoxLayout()
        
        # 源语言选择
        lang_layout.addWidget(QLabel("源语言:"))
        self.translate_src_lang = QComboBox()
        # 延迟加载语言列表（避免启动时加载重库）
        # 先添加常用语言，完整列表在首次使用时加载
        common_languages = ["中文简体", "中文繁体", "英文", "日文", "韩文", "法文", "德文", "西班牙文"]
        self.translate_src_lang.addItems(common_languages)
        self.translate_src_lang.setCurrentText("中文简体")  # 默认中文简体
        self.translate_src_lang.setMinimumWidth(150)  # 设置最小宽度
        lang_layout.addWidget(self.translate_src_lang)
        
        # 添加箭头图标或分隔符
        lang_layout.addWidget(QLabel("→"))
        
        # 目标语言选择
        lang_layout.addWidget(QLabel("目标语言:"))
        self.translate_target_lang = QComboBox()
        self.translate_target_lang.addItems(common_languages)
        self.translate_target_lang.setCurrentText("英文")  # 默认英文
        self.translate_target_lang.setMinimumWidth(150)  # 设置最小宽度
        lang_layout.addWidget(self.translate_target_lang)
        
        # 标记语言列表是否已完整加载
        self._languages_fully_loaded = False
        
        # 延迟加载完整语言列表（在首次打开翻译选项卡时）
        self.translate_src_lang.activated.connect(self._ensure_full_language_list)
        self.translate_target_lang.activated.connect(self._ensure_full_language_list)
        
        # 添加提示标签
        lang_hint = QLabel("（请从下拉框中选择目标语言）")
        lang_hint.setStyleSheet("color: #666; font-size: 11px;")
        lang_layout.addWidget(lang_hint)
        
        # 添加"开始翻译"和"停止翻译"按钮到语言选择行的后面
        lang_layout.addSpacing(20)  # 添加间距
        self.translate_btn_tab = QPushButton("开始翻译")
        self.translate_btn_tab.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                padding: 8px 20px;
                font-size: 14px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.translate_btn_tab.clicked.connect(self.translate_subtitles_tab)
        self.translate_btn_tab.setEnabled(False)
        lang_layout.addWidget(self.translate_btn_tab)
        
        # 停止翻译按钮
        self.stop_translate_btn = QPushButton("停止翻译")
        self.stop_translate_btn.setStyleSheet("""
            QPushButton {
                background-color: #f44336;
                color: white;
                padding: 8px 20px;
                font-size: 14px;
                font-weight: bold;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.stop_translate_btn.clicked.connect(self.stop_translation)
        self.stop_translate_btn.setEnabled(False)
        lang_layout.addWidget(self.stop_translate_btn)
        
        lang_layout.addStretch()
        control_layout.addLayout(lang_layout)  # 将语言选择布局添加到控制布局
        
        layout.addLayout(control_layout)
        
        # 分割器：左右两个表格
        splitter = QSplitter(Qt.Horizontal)
        
        # 左侧：当前字幕表格
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        
        left_layout.addWidget(QLabel("当前字幕（可编辑）:"))
        self.original_subtitle_table = QTableWidget()
        self.original_subtitle_table.setColumnCount(4)
        self.original_subtitle_table.setHorizontalHeaderLabels(["序号", "开始时间", "结束时间", "字幕文本"])
        self.original_subtitle_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.original_subtitle_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.original_subtitle_table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # 支持多选
        self.original_subtitle_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        self.original_subtitle_table.setAlternatingRowColors(True)
        self.original_subtitle_table.itemChanged.connect(self.on_original_table_changed)
        left_layout.addWidget(self.original_subtitle_table)
        
        # 左侧表格操作按钮
        left_btn_layout = QHBoxLayout()
        self.add_original_row_btn = QPushButton("添加行")
        self.add_original_row_btn.clicked.connect(self.add_original_row)
        left_btn_layout.addWidget(self.add_original_row_btn)
        
        self.delete_original_row_btn = QPushButton("删除行")
        self.delete_original_row_btn.clicked.connect(self.delete_original_row)
        left_btn_layout.addWidget(self.delete_original_row_btn)
        
        left_btn_layout.addStretch()
        left_layout.addLayout(left_btn_layout)
        
        splitter.addWidget(left_widget)
        
        # 右侧：翻译后的字幕表格
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        
        right_layout.addWidget(QLabel("翻译后的字幕（可编辑）:"))
        self.translated_subtitle_table = QTableWidget()
        self.translated_subtitle_table.setColumnCount(4)
        self.translated_subtitle_table.setHorizontalHeaderLabels(["序号", "开始时间", "结束时间", "字幕文本"])
        self.translated_subtitle_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.translated_subtitle_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.translated_subtitle_table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # 支持多选
        self.translated_subtitle_table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        self.translated_subtitle_table.setAlternatingRowColors(True)
        self.translated_subtitle_table.itemChanged.connect(self.on_translated_table_changed)
        right_layout.addWidget(self.translated_subtitle_table)
        
        splitter.addWidget(right_widget)
        
        # 设置分割器比例
        splitter.setSizes([500, 500])
        
        layout.addWidget(splitter)
        
        return widget
    
    def select_video(self):
        """选择视频文件"""
        # 使用原生Windows文件对话框
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择视频文件",
            "",
            "视频文件 (*.mp4 *.mkv *.avi);;所有文件 (*.*)"
        )
        
        if file_path:
            self.video_path = file_path
            self.start_btn.setEnabled(True)
            # 使用QTimer延迟执行日志和视频信息加载，避免阻塞
            from PySide6.QtCore import QTimer
            def delayed_after_select():
                self.log(f"已选择视频: {file_path}")
                # 异步加载视频信息，避免阻塞 UI
                self.load_video_info_async()
            QTimer.singleShot(10, delayed_after_select)
    
    def load_video_info_async(self):
        """异步加载视频信息（避免阻塞 UI）"""
        if not self.video_path:
            return
        
        # 先显示基本信息
        video_name = Path(self.video_path).name
        self.video_info_card.title_label.setText(f"📹 {video_name}")
        self.video_info_card.info_label.setText("正在加载视频信息...")
        
        # 创建后台线程加载视频信息
        from PySide6.QtCore import QThread, Signal
        
        class VideoInfoLoader(QThread):
            info_loaded = Signal(dict)
            error_occurred = Signal(str)
            
            def __init__(self, video_path):
                super().__init__()
                self.video_path = video_path
                # 复用extractor实例（如果存在）
                self.extractor = None
            
            def run(self):
                try:
                    from core.extractor import AudioExtractor
                    # 复用extractor实例或创建新实例
                    if self.extractor is None:
                        self.extractor = AudioExtractor()
                    video_info = self.extractor.get_video_info(self.video_path)
                    self.info_loaded.emit(video_info)
                except Exception as e:
                    self.error_occurred.emit(str(e))
                finally:
                    # 清理引用
                    self.extractor = None
        
        # 创建并启动加载线程
        self.video_info_loader = VideoInfoLoader(self.video_path)
        self.video_info_loader.info_loaded.connect(self._on_video_info_loaded)
        self.video_info_loader.error_occurred.connect(self._on_video_info_error)
        self.video_info_loader.start()
    
    def _on_video_info_loaded(self, video_info):
        """视频信息加载完成回调"""
        self.video_info = video_info
        self.video_info_card.set_video_info(self.video_path, self.video_info)
        self.video_info_loader = None
    
    def _on_video_info_error(self, error_msg):
        """视频信息加载失败回调"""
        self.log(f"加载视频信息失败: {error_msg}")
        # 显示基本信息
        video_name = Path(self.video_path).name
        self.video_info_card.title_label.setText(f"📹 {video_name}")
        self.video_info_card.info_label.setText(f"无法加载详细信息: {error_msg}")
        self.video_info_loader = None
    
    def load_video_info(self):
        """加载视频信息（同步版本，已废弃，使用 load_video_info_async）"""
        # 为了兼容性保留，但实际调用 load_video_info_async
        self.load_video_info_async()
    
    def start_processing(self):
        """开始处理"""
        if not self.video_path:
            self.log("错误: 请先选择视频文件")
            return
        
        # 准备配置
        config = {
            "video_path": self.video_path,
            "output_path": "",  # 自动生成
            "mode": "broadcast",
            "model_size": self.model_combo.currentText(),
            "device": self.device_combo.currentText(),
            "language": None if self.language_combo.currentText() == "auto" else self.language_combo.currentText(),
            "enable_separation": self.separation_check.isChecked(),
            "enable_vad": self.vad_check.isChecked(),
            "vad_threshold": self.vad_threshold.value(),
            "initial_prompt": self.initial_prompt.text() if self.initial_prompt.text() else None,
            "min_duration": self.min_duration.value(),
            "max_duration": self.max_duration.value()
        }
        
        # 创建并启动工作线程
        self.worker = SubtitleProcessorWorker(config)
        self.worker.progress_updated.connect(self.update_progress)
        self.worker.step_changed.connect(self.step_indicator.set_step)
        self.worker.finished.connect(self.on_finished)
        self.worker.error_occurred.connect(self.on_error)
        
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setValue(0)
        self.log("开始处理...")
        
        self.worker.start()
    
    def cancel_processing(self):
        """取消处理"""
        if self.worker and self.worker.isRunning():
            # 先请求停止，给线程机会清理资源
            self.worker.requestInterruption()
            # 等待线程结束（最多等待3秒）
            if not self.worker.wait(3000):
                # 如果等待超时，强制终止
                self.worker.terminate()
                self.worker.wait(1000)  # 再等待1秒确保终止
            # 清理worker引用
            self.worker = None
            self.log("处理已取消")
            self.start_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
    
    def update_progress(self, message: str, percentage: int):
        """更新进度"""
        # percentage == -1 表示不更新进度条（用于模型下载等独立进度）
        if percentage == -1:
            # 只更新状态标签和日志，不更新进度条
            self.status_label.setText(message)
            self.log(message)
        else:
            # 正常更新进度条和状态
            self.status_label.setText(message)
            self.progress_bar.setValue(percentage)
            self.log(message)
    
    def on_finished(self, success: bool, message: str, output_path: str):
        """处理完成"""
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        
        if success:
            self.log(f"✓ 处理成功！输出文件: {output_path}")
            self.progress_bar.setValue(100)
            self.output_path = output_path
            # 加载字幕到翻译选项卡
            self.load_subtitles_to_translate_tab(output_path)
            # 切换到翻译选项卡
            self.tabs.setCurrentIndex(1)
            QMessageBox.information(self, "完成", f"字幕提取完成！\n文件已保存到: {output_path}\n\n已自动切换到翻译界面，您可以进行翻译或编辑。")
        else:
            self.log(f"✗ {message}")
    
    def open_llm_config(self):
        """打开LLM配置对话框"""
        from ui.config_dialog import ConfigDialog
        dialog = ConfigDialog(self)
        dialog.exec()
    
    def open_subtitle_file(self):
        """打开字幕文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "打开字幕文件",
            "",
            "字幕文件 (*.srt *.ass);;所有文件 (*.*)"
        )
        
        if file_path:
            self.load_subtitles_to_translate_tab(file_path)
            # 切换到翻译选项卡
            self.tabs.setCurrentIndex(1)
    
    def load_subtitles_to_translate_tab(self, subtitle_path: str):
        """加载字幕到翻译选项卡"""
        try:
            # 验证文件路径
            subtitle_path_obj = Path(subtitle_path)
            if not subtitle_path_obj.exists() or not subtitle_path_obj.is_file():
                raise ValueError(f"字幕文件不存在或无效: {subtitle_path}")
            
            # 限制文件大小，防止DoS攻击（最大10MB）
            file_size = subtitle_path_obj.stat().st_size
            if file_size > 10 * 1024 * 1024:
                raise ValueError(f"字幕文件过大 ({file_size / 1024 / 1024:.2f} MB)，最大支持10MB")
            
            # 读取SRT文件
            subtitles = []
            with open(subtitle_path_obj, 'r', encoding='utf-8') as f:
                content = f.read()
                # 按空行分割
                blocks = re.split(r'\n\s*\n', content.strip())
                for block in blocks:
                    lines = block.strip().split('\n')
                    if len(lines) >= 3:
                        try:
                            # 解析时间轴
                            time_line = lines[1]
                            time_match = re.match(r'(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})', time_line)
                            if time_match:
                                h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, time_match.groups())
                                start = h1*3600 + m1*60 + s1 + ms1/1000.0
                                end = h2*3600 + m2*60 + s2 + ms2/1000.0
                                text = '\n'.join(lines[2:])
                                index = int(lines[0])
                                subtitles.append(SubtitleItem(
                                    index=index,
                                    start=start,
                                    end=end,
                                    text=text
                                ))
                        except:
                            continue
            
            self.current_subtitles = subtitles
            self.current_subtitle_path = subtitle_path
            
            # 自动检测语言并设置源语言下拉框
            self._auto_detect_and_set_language(subtitles)
            
            # 加载到左侧表格
            self._load_subtitles_to_table(self.original_subtitle_table, subtitles)
            
            # 清空右侧表格
            self.translated_subtitle_table.setRowCount(0)
            self.translated_subtitles = []
            self.save_translated_action.setEnabled(False)
            
            # 启用翻译按钮和保存原始字幕菜单项
            self.translate_btn_tab.setEnabled(True)
            self.stop_translate_btn.setEnabled(False)  # 停止按钮保持禁用
            self.save_original_action.setEnabled(True)
            
        except Exception as e:
            QMessageBox.warning(self, "错误", f"加载字幕文件失败: {e}")
    
    def _auto_detect_and_set_language(self, subtitles: List[SubtitleItem]):
        """
        自动检测字幕语言并设置源语言下拉框
        
        Args:
            subtitles: 字幕列表
        """
        try:
            # 确保语言列表已完整加载
            self._ensure_full_language_list()
            
            detector = LanguageDetector()
            detected_lang = detector.detect_from_subtitles(subtitles)
            
            if detected_lang:
                # 检查检测到的语言是否在下拉框中
                available_languages = [self.translate_src_lang.itemText(i) 
                                     for i in range(self.translate_src_lang.count())]
                
                if detected_lang in available_languages:
                    self.translate_src_lang.setCurrentText(detected_lang)
                    if hasattr(self, 'logger'):
                        self.logger.info(f"自动检测到源语言: {detected_lang}")
                    # 使用非阻塞方式提示用户
                    self.log(f"✓ 自动检测到字幕语言: {detected_lang}，源语言已自动设置")
                else:
                    if hasattr(self, 'logger'):
                        self.logger.warning(f"检测到语言 {detected_lang} 不在支持的语言列表中")
            else:
                if hasattr(self, 'logger'):
                    self.logger.info("无法自动检测字幕语言，请手动选择源语言")
        except Exception as e:
            if hasattr(self, 'logger'):
                self.logger.warning(f"语言检测失败: {e}，请手动选择源语言")
    
    def _load_subtitles_to_table(self, table: QTableWidget, subtitles: List[SubtitleItem]):
        """加载字幕到表格"""
        table.setRowCount(len(subtitles))
        
        for i, item in enumerate(subtitles):
            # 序号（从1开始连续编号）
            index_item = QTableWidgetItem(str(i + 1))
            index_item.setFlags(index_item.flags() & ~Qt.ItemIsEditable)
            table.setItem(i, 0, index_item)
            
            # 开始时间
            start_item = QTableWidgetItem(self._format_time(item.start))
            table.setItem(i, 1, start_item)
            
            # 结束时间
            end_item = QTableWidgetItem(self._format_time(item.end))
            table.setItem(i, 2, end_item)
            
            # 字幕文本
            text_item = QTableWidgetItem(item.text)
            table.setItem(i, 3, text_item)
    
    def _format_time(self, seconds: float) -> str:
        """格式化时间为 HH:MM:SS.mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
    
    def _parse_time(self, time_str: str) -> float:
        """解析时间字符串为秒数"""
        try:
            # 支持两种格式：HH:MM:SS.mmm 或 HH:MM:SS,mmm
            time_str = time_str.replace(',', '.')
            parts = time_str.split(':')
            if len(parts) == 3:
                hours = int(parts[0])
                minutes = int(parts[1])
                sec_parts = parts[2].split('.')
                secs = int(sec_parts[0])
                millis = int(sec_parts[1]) if len(sec_parts) > 1 else 0
                return hours * 3600 + minutes * 60 + secs + millis / 1000.0
        except:
            pass
        return 0.0
    
    def _get_subtitles_from_table(self, table: QTableWidget) -> List[SubtitleItem]:
        """从表格获取字幕列表"""
        subtitles = []
        for i in range(table.rowCount()):
            try:
                index_item = table.item(i, 0)
                start_item = table.item(i, 1)
                end_item = table.item(i, 2)
                text_item = table.item(i, 3)
                
                if start_item and end_item and text_item:
                    # 使用行号+1作为序号，确保连续编号
                    index = i + 1
                    start = self._parse_time(start_item.text())
                    end = self._parse_time(end_item.text())
                    text = text_item.text()
                    
                    if text.strip():  # 只添加非空字幕
                        subtitles.append(SubtitleItem(
                            index=index,
                            start=start,
                            end=end,
                            text=text
                        ))
            except Exception as e:
                print(f"解析第{i+1}行失败: {e}")
        
        return subtitles
    
    def on_original_table_changed(self, item: QTableWidgetItem):
        """原始字幕表格内容改变时的回调"""
        # 更新当前字幕列表
        self.current_subtitles = self._get_subtitles_from_table(self.original_subtitle_table)
    
    def add_original_row(self):
        """在原始字幕表格中添加新行（在选中行前面或后面插入）"""
        # 临时阻止信号，避免触发更新
        self._block_item_changed_signal()
        
        # 获取选中的行
        selected_rows = set()
        for item in self.original_subtitle_table.selectedItems():
            selected_rows.add(item.row())
        
        # 检查是否只选中了一行
        if len(selected_rows) == 0:
            # 没有选中行，在末尾添加
            insert_row = self.original_subtitle_table.rowCount()
        elif len(selected_rows) > 1:
            # 选中了多行，提示只能选中一行
            self._unblock_item_changed_signal()
            QMessageBox.warning(self, "提示", "添加字幕时只能选中一行，请先取消其他选择")
            return
        else:
            # 只选中了一行，弹出对话框选择在前面还是后面
            current_row = list(selected_rows)[0]
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle("选择位置")
            msg_box.setText(f"要在第 {current_row + 1} 行的前面还是后面添加？")
            btn_before = msg_box.addButton("前面", QMessageBox.YesRole)
            btn_after = msg_box.addButton("后面", QMessageBox.NoRole)
            btn_cancel = msg_box.addButton("取消", QMessageBox.RejectRole)
            msg_box.setDefaultButton(btn_before)
            
            reply = msg_box.exec()
            
            if msg_box.clickedButton() == btn_cancel:
                self._unblock_item_changed_signal()
                return
            elif msg_box.clickedButton() == btn_before:
                # 在前面添加
                insert_row = current_row
            elif msg_box.clickedButton() == btn_after:
                # 在后面添加
                insert_row = current_row + 1
            else:
                self._unblock_item_changed_signal()
                return
        
        self.original_subtitle_table.insertRow(insert_row)
        
        # 计算新行的默认时间
        if insert_row > 0:
            # 使用前一行（插入位置的前一行）的结束时间
            prev_end_item = self.original_subtitle_table.item(insert_row - 1, 2)
            if prev_end_item:
                prev_end = self._parse_time(prev_end_item.text())
                start_time = prev_end + 0.5
                end_time = start_time + 2.0
            else:
                start_time = 0.0
                end_time = 2.0
        else:
            start_time = 0.0
            end_time = 2.0
        
        # 序号（自动编号）
        index_item = QTableWidgetItem(str(insert_row + 1))
        index_item.setFlags(index_item.flags() & ~Qt.ItemIsEditable)
        self.original_subtitle_table.setItem(insert_row, 0, index_item)
        
        # 开始时间
        start_item = QTableWidgetItem(self._format_time(start_time))
        self.original_subtitle_table.setItem(insert_row, 1, start_item)
        
        # 结束时间
        end_item = QTableWidgetItem(self._format_time(end_time))
        self.original_subtitle_table.setItem(insert_row, 2, end_item)
        
        # 字幕文本
        text_item = QTableWidgetItem("")
        self.original_subtitle_table.setItem(insert_row, 3, text_item)
        
        # 恢复信号
        self._unblock_item_changed_signal()
        
        # 更新序号
        self._update_original_subtitle_indices()
        
        # 选中新添加的行
        self.original_subtitle_table.selectRow(insert_row)
        
        # 更新当前字幕列表
        self.current_subtitles = self._get_subtitles_from_table(self.original_subtitle_table)
    
    def delete_original_row(self):
        """删除原始字幕表格中选中的行（支持多选）"""
        # 获取所有选中的行（按行号倒序排列，避免删除时索引变化）
        selected_rows = set()
        for item in self.original_subtitle_table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要删除的行")
            return
        
        # 按行号倒序排列，从后往前删除，避免索引变化
        sorted_rows = sorted(selected_rows, reverse=True)
        count = len(sorted_rows)
        
        # 确认删除
        if count == 1:
            message = f"确定要删除第 {sorted_rows[0] + 1} 行吗？"
        else:
            message = f"确定要删除选中的 {count} 行吗？"
        
        reply = QMessageBox.question(
            self, "确认删除", message,
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            # 临时阻止信号
            self._block_item_changed_signal()
            
            # 从后往前删除，避免索引变化
            for row in sorted_rows:
                self.original_subtitle_table.removeRow(row)
            
            # 更新序号
            self._update_original_subtitle_indices()
            
            # 恢复信号
            self._unblock_item_changed_signal()
            
            # 更新当前字幕列表
            self.current_subtitles = self._get_subtitles_from_table(self.original_subtitle_table)
    
    def _block_item_changed_signal(self):
        """临时阻止 itemChanged 信号"""
        self.original_subtitle_table.blockSignals(True)
    
    def _unblock_item_changed_signal(self):
        """恢复 itemChanged 信号"""
        self.original_subtitle_table.blockSignals(False)
    
    def _update_original_subtitle_indices(self):
        """更新原始字幕表格的序号"""
        # 临时阻止信号，避免触发更新
        self._block_item_changed_signal()
        
        for i in range(self.original_subtitle_table.rowCount()):
            index_item = self.original_subtitle_table.item(i, 0)
            if index_item:
                index_item.setText(str(i + 1))
            else:
                # 如果序号列不存在，创建它
                index_item = QTableWidgetItem(str(i + 1))
                index_item.setFlags(index_item.flags() & ~Qt.ItemIsEditable)
                self.original_subtitle_table.setItem(i, 0, index_item)
        
        # 恢复信号
        self._unblock_item_changed_signal()
    
    def on_translated_table_changed(self, item: QTableWidgetItem):
        """翻译字幕表格内容改变时的回调"""
        # 更新翻译字幕列表
        self.translated_subtitles = self._get_subtitles_from_table(self.translated_subtitle_table)
        if self.translated_subtitles:
            self.save_translated_action.setEnabled(True)
    
    def save_original_subtitles(self):
        """保存原始字幕"""
        if not self.current_subtitles:
            QMessageBox.warning(self, "错误", "没有字幕可保存")
            return
        
        # 从表格获取最新数据
        self.current_subtitles = self._get_subtitles_from_table(self.original_subtitle_table)
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存原始字幕",
            self.current_subtitle_path or "",
            "字幕文件 (*.srt);;所有文件 (*.*)"
        )
        
        if file_path:
            try:
                SubtitleWriter.write_srt(self.current_subtitles, file_path)
                QMessageBox.information(self, "成功", f"字幕已保存到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"保存失败: {e}")
    
    def translate_subtitles_tab(self):
        """在翻译选项卡中翻译字幕"""
        # 确保语言列表已完整加载
        self._ensure_full_language_list()
        
        if not self.current_subtitles:
            QMessageBox.warning(self, "错误", "请先加载字幕文件")
            if hasattr(self, 'logger'):
                self.logger.warning("翻译失败: 未加载字幕文件")
            return
        
        # 获取翻译模式
        translate_mode = "local" if self.local_translate_radio.isChecked() else "online"
        
        # 获取语言选择
        src_language = self.translate_src_lang.currentText()
        target_language = self.translate_target_lang.currentText()
        
        # 验证语言选择
        if not src_language or not target_language:
            QMessageBox.warning(self, "错误", "请选择源语言和目标语言")
            if hasattr(self, 'logger'):
                self.logger.warning("翻译失败: 未选择语言")
            return
        
        if src_language == target_language:
            reply = QMessageBox.question(
                self, 
                "确认", 
                f"源语言和目标语言都是 '{src_language}'，是否继续？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
        
        # 读取LLM配置（即使选择本地翻译，也需要配置以便降级时使用）
        llm_config = self.config_manager.get_llm_config()
        
        # 如果选择在线翻译，检查API配置
        if translate_mode == "online":
            if not llm_config.get("api_key"):
                QMessageBox.warning(self, "错误", "请先在菜单中配置LLM API密钥")
                if hasattr(self, 'logger'):
                    self.logger.warning("翻译失败: 未配置LLM API密钥")
                return
        
        # 禁用开始翻译按钮，启用停止翻译按钮
        self.translate_btn_tab.setEnabled(False)
        self.translate_btn_tab.setText("翻译中...")
        self.stop_translate_btn.setEnabled(True)
        
        if hasattr(self, 'logger'):
            self.logger.info(f"用户请求翻译字幕")
            self.logger.info(f"  翻译模式: {translate_mode}")
            self.logger.info(f"  源语言: {src_language}")
            self.logger.info(f"  目标语言: {target_language}")
        
        # 创建翻译工作线程
        self.translator_worker = TranslatorWorker(
            subtitles=self.current_subtitles,
            translate_mode=translate_mode,
            src_language=src_language,
            target_language=target_language,
            api_key=llm_config.get("api_key", ""),
            base_url=llm_config.get("base_url", ""),
            model_name=llm_config.get("model_name", "gpt-3.5-turbo"),
            temperature=llm_config.get("temperature", 0.3)
        )
        
        self.translator_worker.progress_updated.connect(
            lambda msg, pct: self.translate_btn_tab.setText(f"翻译中... {pct}%")
        )
        self.translator_worker.finished.connect(self.on_translate_finished)
        
        self.translator_worker.start()
    
    def stop_translation(self):
        """停止翻译"""
        if self.translator_worker and self.translator_worker.isRunning():
            if hasattr(self, 'logger'):
                self.logger.info("用户请求停止翻译")
            self.translator_worker.stop()
            # 等待线程结束（最多等待3秒）
            if not self.translator_worker.wait(3000):
                # 如果等待超时，强制终止线程
                if hasattr(self, 'logger'):
                    self.logger.warning("翻译线程未在3秒内停止，强制终止")
                self.translator_worker.terminate()
                self.translator_worker.wait(1000)  # 再等待1秒确保终止
            # 清理worker引用
            self.translator_worker = None
            
            # 恢复按钮状态
            self.translate_btn_tab.setEnabled(True)
            self.translate_btn_tab.setText("开始翻译")
            self.stop_translate_btn.setEnabled(False)
            
            self.log("翻译已停止")
    
    def on_translate_finished(self, success: bool, translated: List[SubtitleItem], error_message: str):
        """翻译完成回调"""
        # 恢复按钮状态
        self.translate_btn_tab.setEnabled(True)
        self.translate_btn_tab.setText("开始翻译")
        self.stop_translate_btn.setEnabled(False)
        
        if success:
            self.translated_subtitles = translated
            
            # 加载到右侧表格
            self._load_subtitles_to_table(self.translated_subtitle_table, translated)
            
            # 启用保存菜单项
            self.save_translated_action.setEnabled(True)
            
            if hasattr(self, 'logger'):
                self.logger.info(f"翻译成功完成，共 {len(translated)} 条字幕")
            self.log("翻译完成！")
            QMessageBox.information(self, "成功", "翻译完成！")
        else:
            # 如果翻译被停止，显示已翻译的部分
            if "停止" in error_message and translated:
                self.translated_subtitles = translated
                self._load_subtitles_to_table(self.translated_subtitle_table, translated)
                self.save_translated_action.setEnabled(True)
                if hasattr(self, 'logger'):
                    self.logger.info(f"翻译已停止，已保存 {len(translated)} 条已翻译的字幕")
                self.log(f"翻译已停止，已完成 {len(translated)}/{len(self.current_subtitles)} 条字幕")
                QMessageBox.information(self, "提示", f"翻译已停止\n已完成 {len(translated)}/{len(self.current_subtitles)} 条字幕的翻译")
            else:
                if hasattr(self, 'logger'):
                    self.logger.error(f"翻译失败: {error_message}")
                self.log(f"翻译失败: {error_message}")
                QMessageBox.critical(self, "错误", f"翻译失败: {error_message}")
    
    def save_translated_subtitles(self):
        """保存翻译后的字幕"""
        # 从表格获取最新数据
        self.translated_subtitles = self._get_subtitles_from_table(self.translated_subtitle_table)
        
        if not self.translated_subtitles:
            QMessageBox.warning(self, "错误", "没有翻译结果可保存")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "保存翻译后的字幕",
            "",
            "字幕文件 (*.srt);;所有文件 (*.*)"
        )
        
        if file_path:
            try:
                SubtitleWriter.write_srt(self.translated_subtitles, file_path)
                QMessageBox.information(self, "成功", f"字幕已保存到: {file_path}")
            except Exception as e:
                QMessageBox.critical(self, "错误", f"保存失败: {e}")
    
    def open_editor(self):
        """打开字幕编辑器"""
        if not hasattr(self, 'output_path') or not self.output_path:
            self.log("错误: 请先完成字幕提取")
            return
        
        try:
            from ui.subtitle_editor import SubtitleEditor
            from core.subtitle import SubtitleItem
            import re
            
            # 验证文件路径
            output_path_obj = Path(self.output_path)
            if not output_path_obj.exists() or not output_path_obj.is_file():
                raise ValueError(f"字幕文件不存在: {self.output_path}")
            
            # 读取SRT文件（简单解析）
            subtitles = []
            with open(output_path_obj, 'r', encoding='utf-8') as f:
                content = f.read()
                # 按空行分割
                blocks = re.split(r'\n\s*\n', content.strip())
                for block in blocks:
                    lines = block.strip().split('\n')
                    if len(lines) >= 3:
                        try:
                            # 解析时间轴
                            time_line = lines[1]
                            time_match = re.match(r'(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})', time_line)
                            if time_match:
                                h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, time_match.groups())
                                start = h1*3600 + m1*60 + s1 + ms1/1000.0
                                end = h2*3600 + m2*60 + s2 + ms2/1000.0
                                text = '\n'.join(lines[2:])
                                index = int(lines[0])
                                subtitles.append(SubtitleItem(
                                    index=index,
                                    start=start,
                                    end=end,
                                    text=text
                                ))
                        except:
                            continue
            
            # 打开编辑器
            editor = SubtitleEditor(subtitles, self)
            editor.saved.connect(lambda path: self.log(f"字幕已保存: {path}"))
            editor.exec()
            
        except Exception as e:
            self.log(f"打开编辑器失败: {e}")
    
    
    def on_error(self, error_message: str):
        """处理错误"""
        self.log(f"错误: {error_message}")
    
    def _ensure_full_language_list(self):
        """确保语言列表已完整加载（延迟加载，避免启动时加载重库）"""
        if self._languages_fully_loaded:
            return
        
        try:
            from core.local_translator import LocalTranslator
            supported_languages = list(LocalTranslator.get_supported_languages().keys())
            
            # 更新语言下拉框
            current_src = self.translate_src_lang.currentText()
            current_target = self.translate_target_lang.currentText()
            
            self.translate_src_lang.clear()
            self.translate_src_lang.addItems(supported_languages)
            if current_src in supported_languages:
                self.translate_src_lang.setCurrentText(current_src)
            else:
                self.translate_src_lang.setCurrentText("中文简体")
            
            self.translate_target_lang.clear()
            self.translate_target_lang.addItems(supported_languages)
            if current_target in supported_languages:
                self.translate_target_lang.setCurrentText(current_target)
            else:
                self.translate_target_lang.setCurrentText("英文")
            
            self._languages_fully_loaded = True
        except Exception as e:
            # 如果加载失败，至少保持常用语言列表可用
            pass
    
    def log(self, message: str):
        """添加日志（同时输出到UI和文件）"""
        self.log_text.append(message)
        if hasattr(self, 'logger'):
            self.logger.info(message)

