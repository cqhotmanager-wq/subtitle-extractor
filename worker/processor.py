"""
字幕处理工作线程
负责在后台执行所有处理任务，避免阻塞 GUI
"""
import os
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple
from PySide6.QtCore import QThread, Signal, QObject
import traceback

from core.extractor import AudioExtractor
from core.separator import VoiceSeparator
from core.vad import VADProcessor
from core.whisper_broadcast import WhisperXEngine, AlignedSegment
from core.subtitle import SubtitleOptimizer, SubtitleWriter, SubtitleItem
from core.logger import get_logger


class SubtitleProcessorWorker(QThread):
    """字幕处理工作线程"""
    
    # 信号定义
    progress_updated = Signal(str, int)  # (message, percentage)
    step_changed = Signal(str)  # step_name
    finished = Signal(bool, str, str)  # (success, message, output_path)
    error_occurred = Signal(str)  # error_message
    
    def __init__(self, config: Dict[str, Any]):
        """
        初始化工作线程
        
        Args:
            config: 配置字典，包含：
                - video_path: 视频文件路径
                - output_path: 输出字幕路径
                - mode: "broadcast" (固定为广播级模式)
                - model_size: 模型大小
                - device: 设备
                - language: 语言代码
                - enable_separation: 是否启用人声分离
                - enable_vad: 是否启用VAD
                - vad_threshold: VAD阈值
                - initial_prompt: 初始提示词
                - min_duration: 最短字幕时长
                - max_duration: 最长字幕时长
        """
        super().__init__()
        self.config = config
        self.temp_files = []  # 临时文件列表，用于清理
        self.logger = get_logger()
    
    def run(self):
        """执行处理任务"""
        try:
            # 步骤1：提取音频
            self.step_changed.emit("extracting")
            
            enable_separation = self.config.get("enable_separation", False)
            
            if enable_separation:
                # 如果启用人声分离：提取高采样率 stereo PCM 用于分离
                self.progress_updated.emit("正在提取音频（44.1kHz stereo，用于人声分离）...", 10)
                audio_path = self._extract_audio_for_separation()
            else:
                # 如果没有启用人声分离：直接提取 16kHz mono PCM 并归一化
                self.progress_updated.emit("正在提取音频（16kHz mono，已归一化）...", 10)
                audio_path = self._extract_audio_for_recognition()
            
            # 验证音频文件
            import os
            if os.path.exists(audio_path):
                file_size = os.path.getsize(audio_path)
                self.progress_updated.emit(f"音频提取完成，文件大小: {file_size / 1024 / 1024:.2f} MB", 15)
                self.logger.info(f"音频提取完成: {audio_path}, 大小: {file_size / 1024 / 1024:.2f} MB")
            else:
                raise RuntimeError("音频文件未生成")
            
            # 步骤2：人声分离（如果启用）
            if enable_separation:
                self.step_changed.emit("separating")
                self.progress_updated.emit("正在进行人声分离...", 20)
                self.logger.info("开始人声分离...")
                audio_path = self._separate_voice(audio_path)
                self.logger.info(f"人声分离完成: {audio_path}")
            
            # 步骤3：VAD处理（可选，用于后处理过滤）
            vad_segments = None
            if self.config.get("enable_vad", False):
                self.step_changed.emit("vad_processing")
                self.progress_updated.emit("正在进行VAD处理...", 30)
                vad_segments = self._process_vad(audio_path)
            
            # 步骤4：语音识别
            self.step_changed.emit("transcribing")
            self.progress_updated.emit("正在进行语音识别...", 40)
            
            # 获取视频时长用于验证
            from core.extractor import AudioExtractor
            extractor = AudioExtractor()
            video_info = extractor.get_video_info(self.config["video_path"])
            video_duration = video_info.get("duration", 0)
            
            segments = self._transcribe(audio_path)
            
            # 如果启用了VAD，使用VAD结果过滤识别结果
            if vad_segments is not None:
                segments = self._filter_by_vad(segments, vad_segments)
            
            # 验证识别结果
            if segments:
                last_segment = segments[-1]
                last_end = last_segment.end
                if video_duration > 0 and last_end < video_duration * 0.7:
                    self.progress_updated.emit(
                        f"警告: 识别可能不完整。视频时长: {video_duration:.1f}秒, 最后识别到: {last_end:.1f}秒", 
                        45
                    )
                    print(f"警告: 识别可能不完整。视频时长: {video_duration:.1f}秒, 最后识别到: {last_end:.1f}秒")
            else:
                raise RuntimeError("未识别到任何语音内容")
            
            # 步骤5：时间轴优化
            self.step_changed.emit("optimizing")
            self.progress_updated.emit("正在优化时间轴...", 80)
            optimized_segments = self._optimize_subtitles(segments)
            
            # 步骤6：输出字幕
            self.step_changed.emit("writing")
            self.progress_updated.emit("正在写入字幕文件...", 90)
            output_path = self._write_subtitles(optimized_segments)
            
            # 完成
            self.progress_updated.emit("处理完成！", 100)
            self.finished.emit(True, "处理成功", output_path)
            
        except Exception as e:
            error_msg = f"处理失败: {str(e)}\n{traceback.format_exc()}"
            self.error_occurred.emit(error_msg)
            self.finished.emit(False, error_msg, "")
        finally:
            # 清理临时文件
            self._cleanup()
    
    def _extract_audio_for_separation(self) -> str:
        """提取高采样率音频用于人声分离（44.1kHz stereo PCM）"""
        extractor = AudioExtractor()
        video_path = self.config["video_path"]
        audio_path = extractor.extract_for_separation(video_path)
        self.temp_files.append(audio_path)
        self.logger.info(f"提取音频用于分离: {audio_path} (44.1kHz stereo)")
        return audio_path
    
    def _extract_audio_for_recognition(self) -> str:
        """提取音频用于识别（16kHz mono PCM，已归一化）"""
        extractor = AudioExtractor()
        video_path = self.config["video_path"]
        audio_path = extractor.extract_for_recognition(video_path)
        self.temp_files.append(audio_path)
        self.logger.info(f"提取音频用于识别: {audio_path} (16kHz mono, 已归一化)")
        return audio_path
    
    def _separate_voice(self, audio_path: str) -> str:
        """人声分离（增强模块，失败时自动回退）"""
        separator = VoiceSeparator()
        separator.load_model()
        # 失败时返回None，自动回退到原始音频
        vocals_path = separator.separate(audio_path, fallback_on_error=True)
        
        if vocals_path is None:
            # 人声分离失败，记录警告并回退到原始音频
            self.progress_updated.emit("警告: 人声分离失败，使用原始音频", 20)
            return audio_path
        
        self.temp_files.append(vocals_path)
        return vocals_path
    
    def _process_vad(self, audio_path: str) -> Optional[List[Tuple[float, float]]]:
        """VAD处理，返回语音段的时间戳列表"""
        try:
            vad_threshold = self.config.get("vad_threshold", 0.3)
            vad_processor = VADProcessor(threshold=vad_threshold)
            vad_processor.load_model()
            segments = vad_processor.process(audio_path)
            self.progress_updated.emit(f"VAD处理完成，检测到 {len(segments)} 个语音段", 35)
            return segments
        except Exception as e:
            # VAD处理失败，记录警告但不中断流程
            self.progress_updated.emit(f"警告: VAD处理失败: {e}，继续处理", 35)
            print(f"警告: VAD处理失败: {e}")
            return None
    
    def _filter_by_vad(self, segments: List[SubtitleItem], 
                       vad_segments: List[Tuple[float, float]]) -> List[SubtitleItem]:
        """
        使用VAD结果过滤识别结果，只保留在VAD检测到的语音段内的字幕
        
        Args:
            segments: 识别结果字幕列表
            vad_segments: VAD检测到的语音段列表 [(start, end), ...]
        
        Returns:
            过滤后的字幕列表
        """
        if not vad_segments:
            self.logger.warning("VAD过滤: 没有VAD段，跳过过滤")
            return segments
        
        self.logger.info("=" * 60)
        self.logger.info("开始VAD过滤识别结果")
        self.logger.info(f"原始字幕数量: {len(segments)}")
        self.logger.info(f"VAD检测到的语音段数量: {len(vad_segments)}")
        
        # 打印VAD段信息
        for i, (vad_start, vad_end) in enumerate(vad_segments):
            duration = vad_end - vad_start
            self.logger.debug(f"VAD段 {i+1}: {vad_start:.2f}s - {vad_end:.2f}s (时长: {duration:.2f}s)")
        
        filtered = []
        removed_segments = []
        
        for seg in segments:
            # 检查字幕是否在任何一个VAD语音段内
            # 使用字幕的中点时间来判断
            seg_mid = (seg.start + seg.end) / 2
            seg_duration = seg.end - seg.start
            
            found = False
            matched_vad_index = -1
            
            for idx, (vad_start, vad_end) in enumerate(vad_segments):
                # 如果字幕的中点时间在VAD语音段内，保留该字幕
                if vad_start <= seg_mid <= vad_end:
                    filtered.append(seg)
                    found = True
                    matched_vad_index = idx
                    break
            
            if found:
                self.logger.debug(
                    f"保留字幕 [{seg.index}] {seg.start:.2f}s-{seg.end:.2f}s "
                    f"(中点: {seg_mid:.2f}s, 时长: {seg_duration:.2f}s): "
                    f"'{seg.text[:50]}{'...' if len(seg.text) > 50 else ''}' "
                    f"[匹配VAD段 {matched_vad_index+1}]"
                )
            else:
                removed_segments.append(seg)
                self.logger.debug(
                    f"移除字幕 [{seg.index}] {seg.start:.2f}s-{seg.end:.2f}s "
                    f"(中点: {seg_mid:.2f}s, 时长: {seg_duration:.2f}s): "
                    f"'{seg.text[:50]}{'...' if len(seg.text) > 50 else ''}' "
                    f"[不在任何VAD段内]"
                )
        
        filtered_count = len(filtered)
        original_count = len(segments)
        removed_count = len(removed_segments)
        
        self.logger.info(f"VAD过滤完成: {original_count} -> {filtered_count} (移除 {removed_count} 条)")
        
        # 打印被移除的字幕摘要
        if removed_segments:
            self.logger.info(f"被移除的字幕摘要（前10条）:")
            for i, seg in enumerate(removed_segments[:10]):
                self.logger.info(
                    f"  [{i+1}] {seg.start:.2f}s-{seg.end:.2f}s: "
                    f"'{seg.text[:50]}{'...' if len(seg.text) > 50 else ''}'"
                )
            if len(removed_segments) > 10:
                self.logger.info(f"  ... 还有 {len(removed_segments) - 10} 条被移除的字幕")
        
        self.logger.info("=" * 60)
        
        if filtered_count < original_count:
            self.progress_updated.emit(
                f"VAD过滤: {original_count} -> {filtered_count} (移除 {removed_count} 条)", 
                0
            )
            print(f"VAD过滤: {original_count} -> {filtered_count} (移除 {removed_count} 条非语音段字幕)")
        
        # 确保按时间排序
        filtered = sorted(filtered, key=lambda x: (x.start, x.end))
        
        # 重新分配索引，确保索引连续
        for i, seg in enumerate(filtered):
            seg.index = i + 1
        
        return filtered
    
    def _transcribe(self, audio_path: str) -> list:
        """语音识别"""
        model_size = self.config.get("model_size", "large-v2")
        device = self.config.get("device", "auto")
        language = self.config.get("language")
        initial_prompt = self.config.get("initial_prompt")
        
        # Whisper 模式（广播级）
        engine = WhisperXEngine(
            model_size=model_size,
            device=device,
            language=language,
            compute_type="auto"
        )
        segments = engine.transcribe(
            audio_path,
            initial_prompt=initial_prompt
        )
        # 转换为统一格式
        subtitle_items = [SubtitleItem(
            index=i+1,
            start=seg.start,
            end=seg.end,
            text=seg.text
        ) for i, seg in enumerate(segments)]
        
        # 按开始时间排序，确保时间轴顺序正确
        subtitle_items = sorted(subtitle_items, key=lambda x: (x.start, x.end))
        
        # 重新分配索引，确保索引连续
        for i, item in enumerate(subtitle_items):
            item.index = i + 1
        
        return subtitle_items
    
    def _optimize_subtitles(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """优化字幕时间轴"""
        # 获取视频时长
        extractor = AudioExtractor()
        video_info = extractor.get_video_info(self.config["video_path"])
        total_duration = video_info.get("duration", 0)
        
        # 在过滤前保存原始字幕到临时文件
        if segments:
            video_path = self.config.get("video_path", "")
            if video_path:
                video_dir = os.path.dirname(video_path)
                video_name = os.path.splitext(os.path.basename(video_path))[0]
                temp_srt_path = os.path.join(video_dir, f"{video_name}_原始字幕_过滤前.srt")
                try:
                    # 确保索引正确
                    for i, seg in enumerate(segments):
                        seg.index = i + 1
                    SubtitleWriter.write_srt(segments, temp_srt_path)
                    print(f"✓ 原始字幕已保存到临时文件: {temp_srt_path} (共 {len(segments)} 条)")
                    self.progress_updated.emit(f"原始字幕已保存: {temp_srt_path}", 0)
                except Exception as e:
                    print(f"警告: 保存原始字幕失败: {e}")
        
        # 广播级参数（Whisper模式使用更严格的参数）
        optimizer = SubtitleOptimizer(
            min_duration=self.config.get("min_duration", 0.8),  # 广播级≥0.8秒
            max_duration=self.config.get("max_duration", 6.0),   # 广播级≤6秒
            padding_start=0.15,  # 广播级约±0.15秒
            padding_end=0.15,
            merge_threshold=0.1  # 相邻字幕最小间隔≥0.1秒
        )
        
        # 合并碎句
        segments = optimizer.merge_sentences(segments)
        
        # 获取语言信息用于字幕截断
        language = self.config.get("language")
        
        # 优化时间轴
        optimized = optimizer.optimize_segments(segments, total_duration, language=language)
        return optimized
    
    def _write_subtitles(self, segments: List[SubtitleItem]) -> str:
        """写入字幕文件"""
        output_path = self.config.get("output_path")
        if not output_path:
            video_path = self.config["video_path"]
            video_name = Path(video_path).stem
            output_dir = os.path.dirname(video_path)
            output_path = os.path.join(output_dir, f"{video_name}.srt")
        
        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        # 写入SRT
        SubtitleWriter.write_srt(segments, output_path)
        
        return output_path
    
    def _cleanup(self):
        """清理临时文件"""
        for file_path in self.temp_files:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
            except Exception:
                pass  # 忽略删除失败

