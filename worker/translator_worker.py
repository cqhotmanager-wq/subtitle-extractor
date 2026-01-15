"""
翻译工作线程
在后台执行字幕翻译，避免阻塞UI
支持本地翻译（NLLB）和在线翻译（LLM）
"""
from PySide6.QtCore import QThread, Signal, QMutex
from typing import List
from core.subtitle import SubtitleItem
from core.translator import translate, SubtitleTranslator, local_translate_batch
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
            
            total = len(self.subtitles)
            
            # 根据翻译模式选择不同的翻译策略
            if self.translate_mode == "online":
                # 在线翻译：使用批量翻译提高速度
                self.logger.info("使用批量翻译模式（在线翻译）")
                translated = self._translate_batch_online()
            else:
                # 本地翻译：使用批量翻译提供上下文以提高准确度
                self.logger.info("使用批量翻译模式（本地翻译，带上下文）")
                translated = self._translate_batch_local()
            
            if len(translated) != total:
                self.logger.warning(f"翻译结果数量不匹配：期望 {total} 条，实际 {len(translated)} 条")
            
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
    
    def _translate_batch_online(self) -> List[SubtitleItem]:
        """批量翻译（在线翻译模式）"""
        translated = []
        total = len(self.subtitles)
        
        # 创建批量翻译器
        translator = SubtitleTranslator(
            api_key=self.api_key,
            base_url=self.base_url,
            model_name=self.model_name,
            temperature=self.temperature
        )
        
        # 批量大小：根据字幕数量动态调整
        # 如果字幕很多，使用较大的批次；如果很少，使用较小的批次
        if total > 100:
            batch_size = 20  # 大批次
        elif total > 50:
            batch_size = 15  # 中等批次
        else:
            batch_size = 10  # 小批次
        
        self.logger.info(f"批量翻译配置：总字幕数={total}，批次大小={batch_size}")
        
        # 分批翻译
        total_batches = (total + batch_size - 1) // batch_size
        
        for batch_idx in range(0, total, batch_size):
            # 检查是否被停止
            self._mutex.lock()
            should_stop = self._stop_flag
            self._mutex.unlock()
            
            if should_stop:
                self.logger.info(f"翻译被用户停止，已完成 {len(translated)}/{total} 条")
                self.progress_updated.emit(f"翻译已停止（已完成 {len(translated)}/{total} 条）", 
                                         20 + int(70 * (len(translated) / total)))
                # 返回已翻译的部分
                return translated
            
            batch = self.subtitles[batch_idx:batch_idx + batch_size]
            batch_num = batch_idx // batch_size + 1
            
            try:
                # 更新进度
                progress = 20 + int(70 * (batch_idx / total))
                self.progress_updated.emit(f"正在翻译第 {batch_num}/{total_batches} 批（{len(batch)} 条）...", progress)
                
                self.logger.info(f"开始翻译第 {batch_num}/{total_batches} 批（{len(batch)} 条字幕）")
                
                # 批量翻译：直接调用内部批量翻译方法，一次性翻译整批
                # 注意：这里直接调用 _translate_batch 私有方法，因为它正好符合我们的需求
                # 如果未来 SubtitleTranslator 的 API 变化，可能需要调整
                try:
                    # 使用反射调用私有方法（不推荐但可行）
                    # 或者我们可以修改 SubtitleTranslator 添加一个公共方法
                    # 这里先使用 translate 方法，但设置 batch_size 为批次大小
                    translated_batch = translator.translate(
                        subtitles=batch,
                        target_language=self.target_language,
                        batch_size=len(batch)  # 设置为批次大小，这样会一次性翻译整批
                    )
                except Exception as e:
                    # 如果批量翻译失败，尝试逐条翻译作为降级方案
                    self.logger.warning(f"批量翻译失败，降级为逐条翻译: {e}")
                    translated_batch = []
                    for seg in batch:
                        try:
                            translated_text = translate(
                                text=seg.text,
                                src_lang=self.src_language,
                                tgt_lang=self.target_language,
                                mode=self.translate_mode,
                                api_key=self.api_key,
                                base_url=self.base_url,
                                model_name=self.model_name,
                                temperature=self.temperature
                            )
                            translated_batch.append(SubtitleItem(
                                index=seg.index,
                                start=seg.start,
                                end=seg.end,
                                text=translated_text if translated_text else seg.text
                            ))
                        except Exception as e2:
                            self.logger.error(f"逐条翻译也失败: {e2}")
                            translated_batch.append(SubtitleItem(
                                index=seg.index,
                                start=seg.start,
                                end=seg.end,
                                text=seg.text
                            ))
                
                # 验证翻译结果
                if len(translated_batch) != len(batch):
                    self.logger.warning(f"第 {batch_num} 批翻译结果数量不匹配：期望 {len(batch)}，实际 {len(translated_batch)}")
                    # 如果数量不匹配，尝试逐条补充
                    for i, seg in enumerate(batch):
                        if i < len(translated_batch):
                            translated.append(translated_batch[i])
                        else:
                            self.logger.warning(f"第 {batch_num} 批第 {i+1} 条翻译缺失，使用原文")
                            translated.append(SubtitleItem(
                                index=seg.index,
                                start=seg.start,
                                end=seg.end,
                                text=seg.text
                            ))
                else:
                    translated.extend(translated_batch)
                
                self.logger.info(f"第 {batch_num}/{total_batches} 批翻译完成")
                
            except Exception as e:
                # 批量翻译失败，记录错误并使用原文
                self.logger.error(f"第 {batch_num} 批翻译失败: {e}")
                import traceback
                self.logger.exception(f"第 {batch_num} 批翻译异常详情:")
                self.logger.warning(f"第 {batch_num} 批翻译失败，使用原文")
                # 使用原文作为翻译结果
                for seg in batch:
                    translated.append(SubtitleItem(
                        index=seg.index,
                        start=seg.start,
                        end=seg.end,
                        text=seg.text
                    ))
        
        return translated
    
    def _translate_batch_local(self) -> List[SubtitleItem]:
        """批量翻译（本地翻译模式，带上下文以提高准确度）"""
        translated = []
        total = len(self.subtitles)
        
        # 检查是否被停止
        self._mutex.lock()
        should_stop = self._stop_flag
        self._mutex.unlock()
        
        if should_stop:
            self.logger.info("翻译被用户停止")
            return translated
        
        try:
            # 提取所有字幕文本
            texts = [subtitle.text for subtitle in self.subtitles]
            
            # 更新进度
            self.progress_updated.emit("正在批量翻译字幕（带上下文）...", 30)
            self.logger.info(f"开始批量翻译 {total} 条字幕（带上下文窗口）")
            
            # 使用批量翻译，上下文窗口大小为2（前后各2条）
            context_window = 2
            translated_texts = local_translate_batch(
                texts=texts,
                src_lang=self.src_language,
                tgt_lang=self.target_language,
                context_window=context_window
            )
            
            # 创建翻译后的字幕项
            for i, (subtitle, translated_text) in enumerate(zip(self.subtitles, translated_texts)):
                # 检查是否被停止
                self._mutex.lock()
                should_stop = self._stop_flag
                self._mutex.unlock()
                
                if should_stop:
                    self.logger.info(f"翻译被用户停止，已完成 {len(translated)}/{total} 条")
                    self.progress_updated.emit(f"翻译已停止（已完成 {len(translated)}/{total} 条）", 
                                             20 + int(70 * (len(translated) / total)))
                    # 返回已翻译的部分
                    break
                
                # 更新进度
                progress = 20 + int(70 * (i / total))
                self.progress_updated.emit(f"正在处理第 {i+1}/{total} 条...", progress)
                
                # 检查翻译结果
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
                
                if (i + 1) % 10 == 0:
                    self.logger.info(f"已处理 {i+1}/{total} 条字幕")
            
            self.logger.info(f"批量翻译完成，成功翻译 {len(translated)}/{total} 条")
            
        except Exception as e:
            # 批量翻译失败，降级为逐条翻译
            self.logger.error(f"批量翻译失败: {e}")
            import traceback
            self.logger.exception("批量翻译异常详情:")
            self.logger.warning("降级为逐条翻译模式")
            
            # 降级为逐条翻译
            for i, subtitle in enumerate(self.subtitles):
                # 检查是否被停止
                self._mutex.lock()
                should_stop = self._stop_flag
                self._mutex.unlock()
                
                if should_stop:
                    self.logger.info(f"翻译被用户停止，已完成 {len(translated)}/{total} 条")
                    self.progress_updated.emit(f"翻译已停止（已完成 {len(translated)}/{total} 条）", 
                                             20 + int(70 * (len(translated) / total)))
                    break
                
                try:
                    # 计算进度
                    progress = 20 + int(70 * (i / total))
                    self.progress_updated.emit(f"正在翻译第 {i+1}/{total} 条...", progress)
                    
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
                    
                    # 检查翻译结果
                    if not translated_text or not translated_text.strip():
                        translated_text = subtitle.text
                    
                    translated.append(SubtitleItem(
                        index=subtitle.index,
                        start=subtitle.start,
                        end=subtitle.end,
                        text=translated_text
                    ))
                    
                except Exception as e2:
                    self.logger.error(f"第 {i+1} 条翻译失败: {e2}")
                    translated.append(SubtitleItem(
                        index=subtitle.index,
                        start=subtitle.start,
                        end=subtitle.end,
                        text=subtitle.text
                    ))
        
        return translated
    
    def stop(self):
        """停止翻译"""
        self._mutex.lock()
        self._stop_flag = True
        self._mutex.unlock()
        self.logger.info("收到停止翻译请求")

