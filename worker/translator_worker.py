"""
翻译工作线程
在后台执行字幕翻译，避免阻塞UI
支持本地翻译（NLLB）和在线翻译（LLM）
"""
from PySide6.QtCore import QThread, Signal, QMutex
from typing import List
from core.subtitle import SubtitleItem
from core.translator import translate
from core.logger import get_logger


class TranslatorWorker(QThread):
    """翻译工作线程"""
    
    # 信号定义 - PySide6 中信号参数需要使用基本类型或 object
    progress_updated = Signal(str, int)  # (message, percentage)
    finished = Signal(bool, object, str)  # (success, translated_subtitles, error_message)
    
    def __init__(self, subtitles: List[SubtitleItem], translate_mode: str,
                 src_language: str, target_language: str,
                 api_key: str = "", base_url: str = "",
                 model_name: str = "gpt-3.5-turbo", temperature: float = 0.3):
        """
        初始化翻译工作线程
        
        Args:
            subtitles: 要翻译的字幕列表
            translate_mode: 翻译模式，"local" 或 "online"
            src_language: 源语言（显示名称，如 "中文简体"）
            target_language: 目标语言（显示名称，如 "英文"）
            api_key: API密钥（仅在线翻译需要）
            base_url: API基础URL（仅在线翻译需要）
            model_name: 模型名称（仅在线翻译需要）
            temperature: 温度参数（仅在线翻译需要）
        """
        super().__init__()
        self.logger = get_logger()
        self.subtitles = subtitles
        self.translate_mode = translate_mode
        self.src_language = src_language
        self.target_language = target_language
        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name
        self.temperature = temperature
        self._stop_flag = False
        self._mutex = QMutex()
    
    def run(self):
        """执行翻译任务"""
        try:
            self.logger.info("=" * 60)
            self.logger.info("开始翻译任务")
            self.logger.info(f"翻译模式: {self.translate_mode}")
            self.logger.info(f"源语言: {self.src_language}")
            self.logger.info(f"目标语言: {self.target_language}")
            self.logger.info(f"字幕数量: {len(self.subtitles)}")
            
            if self.translate_mode == "online":
                self.logger.info(f"模型: {self.model_name}")
                self.logger.info(f"Base URL: {self.base_url}")
                self.logger.info(f"Temperature: {self.temperature}")
            
            # 初始化翻译器
            if self.translate_mode == "local":
                self.progress_updated.emit("正在加载本地翻译模型...", 5)
                self.logger.info("正在加载本地翻译模型（NLLB）...")
                # 本地翻译模型会在首次使用时自动加载
            else:
                self.progress_updated.emit("正在初始化在线翻译器...", 10)
                self.logger.info("正在初始化在线翻译器（LLM）...")
            
            self.progress_updated.emit("开始翻译字幕...", 20)
            self.logger.info("开始翻译字幕...")
            
            # 逐条翻译字幕
            translated = []
            total = len(self.subtitles)
            
            for i, subtitle in enumerate(self.subtitles):
                # 检查是否被停止
                self._mutex.lock()
                should_stop = self._stop_flag
                self._mutex.unlock()
                
                if should_stop:
                    self.logger.info(f"翻译被用户停止，已完成 {len(translated)}/{total} 条")
                    self.progress_updated.emit(f"翻译已停止（已完成 {len(translated)}/{total} 条）", 
                                             20 + int(70 * (len(translated) / total)))
                    self.finished.emit(False, translated, "翻译被用户停止")
                    return
                
                try:
                    # 计算进度
                    progress = 20 + int(70 * (i / total))
                    self.progress_updated.emit(f"正在翻译第 {i+1}/{total} 条...", progress)
                    
                    self.logger.info(f"开始翻译第 {i+1}/{total} 条字幕")
                    self.logger.debug(f"  原文: {subtitle.text[:100]}{'...' if len(subtitle.text) > 100 else ''}")
                    self.logger.debug(f"  翻译参数: mode={self.translate_mode}, src={self.src_language}, tgt={self.target_language}")
                    self.logger.debug(f"  API配置: api_key={'已设置' if self.api_key else '未设置'}, base_url={self.base_url}, model={self.model_name}")
                    
                    # 使用统一翻译接口
                    translated_text = translate(
                        text=subtitle.text,
                        src_lang=self.src_language,
                        tgt_lang=self.target_language,
                        mode=self.translate_mode,
                        api_key=self.api_key,
                        base_url=self.base_url,
                        model_name=self.model_name,
                        temperature=self.temperature
                    )
                    
                    self.logger.info(f"第 {i+1}/{total} 条翻译成功")
                    self.logger.debug(f"  翻译结果: {translated_text[:100]}{'...' if len(translated_text) > 100 else ''}")
                    
                    # 检查翻译结果是否为空或与原文相同
                    if not translated_text or not translated_text.strip():
                        self.logger.warning(f"第 {i+1} 条翻译结果为空，使用原文")
                        translated_text = subtitle.text
                    elif translated_text.strip() == subtitle.text.strip():
                        self.logger.warning(f"第 {i+1} 条翻译结果与原文相同，可能翻译失败")
                    
                    # 创建翻译后的字幕项（保持原时间轴）
                    translated.append(SubtitleItem(
                        index=subtitle.index,
                        start=subtitle.start,
                        end=subtitle.end,
                        text=translated_text
                    ))
                    
                    self.logger.debug(f"第 {i+1}/{total} 条翻译完成")
                    
                except Exception as e:
                    # 单条翻译失败，记录错误但继续处理
                    self.logger.error(f"第 {i+1} 条翻译失败: {e}")
                    import traceback
                    self.logger.exception(f"第 {i+1} 条翻译异常详情:")
                    self.logger.warning(f"第 {i+1} 条翻译失败，使用原文")
                    translated.append(SubtitleItem(
                        index=subtitle.index,
                        start=subtitle.start,
                        end=subtitle.end,
                        text=subtitle.text  # 使用原文
                    ))
            
            # 再次检查是否被停止（在完成前）
            self._mutex.lock()
            should_stop = self._stop_flag
            self._mutex.unlock()
            
            if should_stop:
                self.logger.info(f"翻译被用户停止，已完成 {len(translated)}/{total} 条")
                self.finished.emit(False, translated, "翻译被用户停止")
                return
            
            self.logger.info(f"翻译完成！共翻译 {len(translated)} 条字幕")
            self.logger.info("=" * 60)
            
            self.progress_updated.emit("翻译完成！", 100)
            self.finished.emit(True, translated, "")
            
        except Exception as e:
            import traceback
            error_msg = str(e)
            self.logger.error(f"翻译失败: {error_msg}")
            self.logger.exception("翻译异常详情:")
            self.logger.info("=" * 60)
            self.finished.emit(False, [], error_msg)
    
    def stop(self):
        """停止翻译"""
        self._mutex.lock()
        self._stop_flag = True
        self._mutex.unlock()
        self.logger.info("收到停止翻译请求")

