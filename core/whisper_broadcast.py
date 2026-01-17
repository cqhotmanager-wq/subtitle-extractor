"""
Whisper 广播级识别模块
使用 OpenAI Whisper 进行高精度语音识别，达到广播级字幕标准
"""
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
from pathlib import Path
import torch
import os
from core.model_manager import get_model_manager


@dataclass
class AlignedSegment:
    """对齐后的字幕片段（字级/词级时间）"""
    start: float      # 开始时间（秒）
    end: float       # 结束时间（秒）
    text: str        # 字幕文本
    words: List[Dict[str, Any]]  # 词级时间戳（可选）


class WhisperXEngine:
    """Whisper 识别引擎（广播级模式）"""
    
    def __init__(self, model_size: str = "large-v3", device: str = "auto",
                 language: Optional[str] = None, compute_type: str = "auto",
                 align_model: str = "WAV2VEC2_ASR_LARGE_LV60K_960H",
                 progress_callback: Optional[callable] = None):
        """
        初始化 Whisper 引擎
        
        Args:
            model_size: Whisper 模型大小 (tiny, base, small, medium, large, large-v2, large-v3, large-v3-turbo)
            device: 运行设备 (cuda, cpu, auto)
            language: 语言代码 (None=自动检测)
            compute_type: 计算类型（whisper库不使用此参数，保留以兼容接口）
            align_model: 对齐模型名称（whisper库不使用此参数，保留以兼容接口）
            progress_callback: 进度回调函数，接收 (message: str, percentage: int) 参数
        """
        self.model_size = model_size
        self.language = language
        self.compute_type = compute_type
        self.align_model = align_model
        self.progress_callback = progress_callback
        
        # 自动检测设备
        if device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
            # 如果指定了 CUDA 但系统不支持，自动降级为 CPU
            if self.device == "cuda" and not torch.cuda.is_available():
                print("警告: 系统不支持 CUDA，自动切换到 CPU 模式")
                self.device = "cpu"
        
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """加载 Whisper 模型"""
        try:
            import whisper
            import sys
            import io
            import os
            
            # 在打包后的应用中，确保 whisper 能找到 assets 文件
            is_frozen = getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')
            if is_frozen and hasattr(sys, '_MEIPASS'):
                # PyInstaller 临时目录
                meipass = Path(sys._MEIPASS)
                whisper_assets = meipass / 'whisper' / 'assets'
                if whisper_assets.exists():
                    # 确保 whisper 模块能找到 assets
                    # 通过设置 __file__ 属性或使用资源路径
                    try:
                        # 尝试设置 whisper 模块的路径
                        whisper_module_path = meipass / 'whisper'
                        if whisper_module_path.exists():
                            # 这应该已经通过 PyInstaller 正确设置了
                            pass
                    except Exception:
                        pass
            
            # 获取模型管理器
            model_manager = get_model_manager()
            
            # 检查模型是否已存在
            model_exists = model_manager.whisper_model_exists(self.model_size)
            if model_exists:
                msg = f"✓ 发现已存在的模型: {self.model_size}"
                print(msg)
                if self.progress_callback:
                    self.progress_callback(msg, -1)  # -1 表示不更新进度条
                print(f"  模型路径: {model_manager.get_whisper_model_path(self.model_size)}")
            else:
                msg = f"模型 {self.model_size} 不存在，正在下载，请稍候..."
                print(msg)
                if self.progress_callback:
                    self.progress_callback(msg, -1)  # -1 表示不更新进度条
                print(f"  保存到: {model_manager.get_whisper_dir()}")
            
            # 确保设备设置正确（防止 CUDA 不可用时仍尝试使用 CUDA）
            actual_device = self.device
            if actual_device == "cuda" and not torch.cuda.is_available():
                print("警告: CUDA 不可用，强制使用 CPU 加载模型")
                actual_device = "cpu"
                self.device = "cpu"  # 更新设备设置
            
            # 在打包后的 GUI 应用中，修复 tqdm 进度条以避免 stdout/stderr 问题
            # 检测是否是打包后的应用
            is_frozen = getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS')
            
            # 保存原始的 stdout/stderr
            original_stdout = sys.stdout
            original_stderr = sys.stderr
            
            # 临时修复 stdout/stderr 和 tqdm
            if is_frozen:
                # 如果 stdout/stderr 是 None，创建虚拟的写入对象
                if sys.stdout is None:
                    class DummyWriter:
                        def write(self, s):
                            pass
                        def flush(self):
                            pass
                    sys.stdout = DummyWriter()
                if sys.stderr is None:
                    class DummyWriter:
                        def write(self, s):
                            pass
                        def flush(self):
                            pass
                    sys.stderr = DummyWriter()
                
                # 如果提供了进度回调，使用自定义 tqdm 来显示进度
                if self.progress_callback:
                    try:
                        import tqdm
                        from tqdm import tqdm as original_tqdm
                        
                        # 保存原始的 tqdm
                        _original_tqdm = original_tqdm
                        progress_callback = self.progress_callback
                        model_size = self.model_size
                        
                        # 创建包装类
                        class ProgressTqdm:
                            def __init__(self, *args, **kwargs):
                                # 保存原始参数
                                self._total = kwargs.get('total', 100)
                                self._n = 0
                                self._desc = kwargs.get('desc', '')
                                self._unit_scale = kwargs.get('unit_scale', False)
                                
                                # 创建内部 tqdm（禁用显示）
                                kwargs['disable'] = True
                                kwargs['file'] = io.StringIO()  # 重定向到虚拟文件
                                self._tqdm = _original_tqdm(*args, **kwargs)
                                
                            def update(self, n=1):
                                result = self._tqdm.update(n)
                                self._n = self._tqdm.n
                                
                                # 更新进度
                                if self._total and self._total > 0:
                                    percentage = min(int((self._n / self._total) * 100), 95)
                                    if self._unit_scale:
                                        # 格式化文件大小
                                        current = self._format_size(self._n)
                                        total = self._format_size(self._total)
                                        message = f"正在下载模型 {model_size}... {current}/{total} ({percentage}%)"
                                    else:
                                        message = f"正在下载模型 {model_size}... {self._n}/{self._total} ({percentage}%)"
                                    progress_callback(message, -1)  # -1 表示不更新总体进度条
                                
                                return result
                            
                            def _format_size(self, size):
                                """格式化文件大小"""
                                for unit in ['B', 'KB', 'MB', 'GB']:
                                    if size < 1024.0:
                                        return f"{size:.1f} {unit}"
                                    size /= 1024.0
                                return f"{size:.1f} TB"
                            
                            def close(self):
                                return self._tqdm.close()
                            
                            def __enter__(self):
                                self._tqdm.__enter__()
                                return self
                            
                            def __exit__(self, *args):
                                return self._tqdm.__exit__(*args)
                            
                            def __iter__(self):
                                return iter(self._tqdm)
                            
                            def __next__(self):
                                return next(self._tqdm)
                            
                            # 代理其他属性和方法
                            def __getattr__(self, name):
                                return getattr(self._tqdm, name)
                        
                        # 替换 tqdm 函数
                        def patched_tqdm(*args, **kwargs):
                            desc = str(kwargs.get('desc', '')).lower()
                            # 检查是否是下载操作
                            if any(keyword in desc for keyword in ['download', 'downloading', 'fetching', 'model']):
                                return ProgressTqdm(*args, **kwargs)
                            else:
                                # 非下载操作，禁用显示
                                kwargs['disable'] = True
                                return _original_tqdm(*args, **kwargs)
                        
                        # 替换 tqdm 模块中的 tqdm
                        tqdm.tqdm = patched_tqdm
                        # 也替换直接导入的
                        import sys
                        if 'tqdm.tqdm' in sys.modules:
                            sys.modules['tqdm.tqdm'] = patched_tqdm
                        
                    except Exception as e:
                        # 如果失败，至少禁用默认的 tqdm
                        try:
                            import tqdm
                            from tqdm import tqdm as tqdm_module
                            original_tqdm_init = tqdm_module.__init__
                            def silent_tqdm_init(self, *args, **kwargs):
                                kwargs['disable'] = True
                                return original_tqdm_init(self, *args, **kwargs)
                            tqdm_module.__init__ = silent_tqdm_init
                        except:
                            pass
                else:
                    # 没有进度回调时，禁用 tqdm 的显示
                    try:
                        import tqdm
                        from tqdm import tqdm as tqdm_module
                        original_tqdm_init = tqdm_module.__init__
                        
                        def patched_tqdm_init(self, *args, **kwargs):
                            kwargs['disable'] = True  # 强制禁用进度条
                            return original_tqdm_init(self, *args, **kwargs)
                        
                        tqdm_module.__init__ = patched_tqdm_init
                    except (ImportError, AttributeError):
                        pass
            
            # 加载 Whisper 模型
            # 使用 download_root 参数指定模型下载目录
            # whisper.load_model 会自动处理设备选择，但如果模型检查点是在 CUDA 上保存的，
            # 而当前系统没有 CUDA，需要确保 map_location 正确设置
            try:
                self.model = whisper.load_model(
                    self.model_size,
                    device=actual_device,
                    download_root=str(model_manager.get_whisper_dir())
                )
            except RuntimeError as e:
                # 如果加载失败且错误与 CUDA 相关，尝试强制使用 CPU
                if "CUDA" in str(e) or "cuda" in str(e).lower():
                    if actual_device == "cuda":
                        print("警告: 模型加载失败，尝试使用 CPU 模式")
                        actual_device = "cpu"
                        self.device = "cpu"
                        self.model = whisper.load_model(
                            self.model_size,
                            device="cpu",
                            download_root=str(model_manager.get_whisper_dir())
                        )
                    else:
                        raise
                else:
                    raise
            finally:
                # 恢复 stdout/stderr（如果被修改了）
                if is_frozen:
                    sys.stdout = original_stdout
                    sys.stderr = original_stderr
            
            # 打印设备信息
            msg = f"✓ Whisper 模型已加载: {self.model_size}"
            print(msg)
            if self.progress_callback:
                self.progress_callback(msg, -1)  # -1 表示不更新总体进度条
            print(f"  设备: {self.device.upper()}")
            if self.device == "cuda" and torch.cuda.is_available():
                gpu_name = torch.cuda.get_device_name(0)
                gpu_memory = torch.cuda.get_device_properties(0).total_memory / (1024**3)
                print(f"  GPU: {gpu_name} ({gpu_memory:.1f} GB)")
            elif self.device == "cpu":
                print(f"  使用 CPU 模式（CUDA 不可用）")
            
        except ImportError:
            raise RuntimeError("未安装 whisper，请运行: pip install openai-whisper")
        except Exception as e:
            raise RuntimeError(f"加载 Whisper 模型失败: {e}")
    
    def _get_language_specific_options(self, language: Optional[str]) -> Dict[str, Any]:
        """
        根据语言获取特定的优化参数
        
        Args:
            language: 语言代码
            
        Returns:
            语言特定的参数字典
        """
        # 基础参数配置
        base_options = {
            "verbose": True,
            "beam_size": 5,
            "best_of": 5,
            "temperature": 0.0,  # 设为0以提高稳定性
            "patience": 1.0,
            "word_timestamps": False,  # 先设为False，如果需要词级时间戳再启用
            "condition_on_previous_text": False,  # 禁用上下文关联以防止循环
            "fp16": True if torch.cuda.is_available() and self.device == "cuda" else False,
            "suppress_tokens": [-1],
            "no_speech_threshold": 0.6,  # 无语音阈值，用于检测静音段
        }
        
        # 根据语言调整参数
        if language is None:
            # 自动检测模式，使用通用参数
            return base_options
        
        language = language.lower()
        
        # 中文优化参数
        if language in ["zh", "zh-cn", "zh-tw", "chinese"]:
            return {
                **base_options,
                "beam_size": 5,  # 中文保持标准beam size
                "best_of": 5,
                "temperature": 0.0,
                "patience": 1.0,
                "no_speech_threshold": 0.5,  # 中文可能需要更低的阈值以更好检测语音
            }
        
        # 日文优化参数
        elif language in ["ja", "japanese"]:
            return {
                **base_options,
                "beam_size": 5,
                "best_of": 5,
                "temperature": 0.0,
                "patience": 1.2,  # 日文可能需要稍高的patience
                "no_speech_threshold": 0.55,
            }
        
        # 韩文优化参数
        elif language in ["ko", "korean"]:
            return {
                **base_options,
                "beam_size": 5,
                "best_of": 5,
                "temperature": 0.0,
                "patience": 1.0,
                "no_speech_threshold": 0.58,
            }
        
        # 英文优化参数
        elif language in ["en", "english"]:
            return {
                **base_options,
                "beam_size": 5,
                "best_of": 5,
                "temperature": 0.0,
                "patience": 1.0,
                "no_speech_threshold": 0.6,  # 英文使用标准阈值
            }
        
        # 欧洲语言（法语、德语、西班牙语等）
        elif language in ["fr", "de", "es", "it", "pt", "ru", "french", "german", "spanish", "italian", "portuguese", "russian"]:
            return {
                **base_options,
                "beam_size": 5,
                "best_of": 5,
                "temperature": 0.0,
                "patience": 1.0,
                "no_speech_threshold": 0.6,
            }
        
        # 其他语言使用默认参数
        else:
            return base_options
    
    def transcribe(self, audio_path: str, initial_prompt: Optional[str] = None,
                   batch_size: int = 16, min_silence_duration_ms: int = 100,
                   min_speech_duration_ms: int = 250) -> List[AlignedSegment]:
        """
        转录音频
        
        Args:
            audio_path: 音频文件路径
            initial_prompt: 初始提示词
            batch_size: 批处理大小（whisper库不使用此参数，保留以兼容接口）
            min_silence_duration_ms: 最小静音时长（whisper库不使用此参数，保留以兼容接口）
            min_speech_duration_ms: 最小语音时长（whisper库不使用此参数，保留以兼容接口）
        
        Returns:
            字幕片段列表
        """
        if self.model is None:
            self._load_model()
        
        try:
            import whisper
            import numpy as np
            
            # 验证音频文件
            if not os.path.exists(audio_path):
                raise RuntimeError(f"音频文件不存在: {audio_path}")
            
            file_size = os.path.getsize(audio_path)
            if file_size < 1000:
                raise RuntimeError(f"音频文件大小异常: {file_size} 字节")
            
            print(f"开始识别音频: {audio_path}")
            
            # 获取语言特定的优化参数
            language_options = self._get_language_specific_options(self.language)
            
            # 构建 transcribe 选项
            transcribe_options = {
                "language": self.language,
                **language_options
            }
            
            # 添加初始提示词（如果提供）
            if initial_prompt:
                transcribe_options["initial_prompt"] = initial_prompt
            
            # 打印使用的参数信息
            detected_lang = self.language or "auto"
            print(f"识别参数:")
            print(f"  语言: {detected_lang}")
            print(f"  设备: {self.device.upper()}")
            print(f"  beam_size: {transcribe_options.get('beam_size')}")
            print(f"  best_of: {transcribe_options.get('best_of')}")
            print(f"  temperature: {transcribe_options.get('temperature')}")
            print(f"  patience: {transcribe_options.get('patience')}")
            print(f"  fp16: {transcribe_options.get('fp16')}")
            print(f"  no_speech_threshold: {transcribe_options.get('no_speech_threshold')}")
            if initial_prompt:
                print(f"  initial_prompt: {initial_prompt[:50]}..." if len(initial_prompt) > 50 else f"  initial_prompt: {initial_prompt}")
            
            # 执行识别
            result = self.model.transcribe(audio_path, **transcribe_options)
            
            # 检查识别结果
            segments = result.get("segments", [])
            if not segments:
                raise RuntimeError("未识别到任何语音内容")
            
            print(f"识别完成，共 {len(segments)} 个片段")
            
            # 获取音频时长
            import librosa
            try:
                audio_duration = librosa.get_duration(path=audio_path)
            except:
                # 如果 librosa 不可用，尝试从 segments 估算
                if segments:
                    audio_duration = segments[-1].get("end", 0)
                else:
                    audio_duration = 0
            
            print(f"音频时长: {audio_duration:.2f}秒")
            
            # 检查最后一段的时间
            if segments:
                last_segment = segments[-1]
                last_end = last_segment.get("end", 0)
                print(f"识别信息: 音频时长={audio_duration:.2f}秒, 最后一段结束时间={last_end:.2f}秒")
                
                if audio_duration > 0:
                    coverage = (last_end / audio_duration) * 100
                    print(f"识别覆盖率: {coverage:.1f}%")
                    
                    if last_end < audio_duration * 0.7:
                        print(f"⚠️ 警告: 识别可能不完整！")
                        print(f"   音频时长: {audio_duration:.2f}秒")
                        print(f"   最后识别到: {last_end:.2f}秒")
                        print(f"   覆盖率: {coverage:.1f}%")
                        print(f"   可能原因: 音频文件损坏、内存不足、或识别过程提前终止")
            
            # 检测语言（如果未指定）
            detected_language = result.get("language", "en")
            if self.language is None:
                self.language = detected_language
            
            # 转换为字幕片段列表，并进行智能分割
            aligned_segments = []
            print("\n识别结果:")
            for segment in segments:
                # 提取词级时间戳（如果可用）
                words = []
                if "words" in segment:
                    words = segment["words"]
                elif "word_timestamps" in segment:
                    words = segment["word_timestamps"]
                
                text = segment["text"].strip()
                if not text:  # 跳过空文本
                    continue
                start = segment["start"]
                end = segment["end"]
                
                # 格式化时间戳为 [HH:MM:SS.mmm --> HH:MM:SS.mmm] 格式
                start_str = self._format_timestamp(start)
                end_str = self._format_timestamp(end)
                print(f"[{start_str} --> {end_str}] {text}")
                
                # 智能分割：利用词级时间戳进行更精确的分割
                split_segments = self._split_segment_with_words(text, words, start, end)
                aligned_segments.extend(split_segments)
            
            print(f"\n共识别 {len(aligned_segments)} 个字幕片段\n")
            return aligned_segments
            
        except Exception as e:
            raise RuntimeError(f"Whisper 识别失败: {e}")
    
    def _split_segment_with_words(self, text: str, words: List[Dict[str, Any]], 
                                   start: float, end: float) -> List[AlignedSegment]:
        """
        利用词级时间戳智能分割segment
        
        Args:
            text: 文本内容
            words: 词级时间戳列表
            start: 开始时间（备用）
            end: 结束时间（备用）
        
        Returns:
            分割后的segment列表
        """
        if not text or not words:
            return [AlignedSegment(start=start, end=end, text=text, words=words)]
        
        # 通用句子结束标记（支持多语言）
        sentence_endings = ['。', '.', '?', '!', '？', '！', '…']
        
        # 检查是否包含多个句子
        has_multiple_sentences = sum(1 for mark in sentence_endings if mark in text) > 1
        
        # 如果文本很长（>60字符）或包含多个句子，尝试分割
        if (len(text) > 60 or has_multiple_sentences) and len(words) > 3:
            import re
            
            # 按句子结束标记分割文本
            split_pattern = r'([。.？！!？…]+)\s*'
            text_parts = re.split(split_pattern, text)
            
            if len(text_parts) > 1:
                sentences = []
                current_sentence = ""
                
                for i, part in enumerate(text_parts):
                    current_sentence += part
                    if part.strip() in sentence_endings or (i < len(text_parts) - 1 and text_parts[i+1].strip() in sentence_endings):
                        if current_sentence.strip():
                            sentences.append(current_sentence.strip())
                        current_sentence = ""
                
                if current_sentence.strip():
                    sentences.append(current_sentence.strip())
                
                # 如果成功分割成多个句子（2-10个）
                if len(sentences) >= 2 and len(sentences) <= 10:
                    # 利用词级时间戳找到每个句子的时间范围
                    split_segments = []
                    word_idx = 0
                    
                    for sentence in sentences:
                        if not sentence:
                            continue
                        
                        # 找到这个句子对应的词
                        sentence_words = []
                        sentence_start = None
                        sentence_end = None
                        
                        # 简单匹配：根据文本长度估算需要的词数
                        sentence_length = len(sentence)
                        total_length = len(text)
                        if total_length > 0:
                            # 估算这个句子占用的词数比例
                            estimated_word_count = int(len(words) * (sentence_length / total_length))
                            estimated_word_count = max(1, min(estimated_word_count, len(words) - word_idx))
                            
                            # 取对应数量的词
                            for i in range(word_idx, min(word_idx + estimated_word_count, len(words))):
                                word = words[i]
                                sentence_words.append(word)
                                if sentence_start is None and 'start' in word:
                                    sentence_start = word['start']
                                if 'end' in word:
                                    sentence_end = word['end']
                            
                            word_idx += estimated_word_count
                            
                            # 如果没有找到时间戳，使用平均分配
                            if sentence_start is None:
                                duration = end - start
                                time_per_sentence = duration / len(sentences)
                                sentence_start = start + len(split_segments) * time_per_sentence
                                sentence_end = sentence_start + time_per_sentence
                            
                            split_segments.append(AlignedSegment(
                                start=sentence_start,
                                end=sentence_end,
                                text=sentence,
                                words=sentence_words
                            ))
                    
                    if split_segments:
                        return split_segments
        
        # 不需要分割，返回原segment
        return [AlignedSegment(start=start, end=end, text=text, words=words)]
    
    def _format_timestamp(self, seconds: float) -> str:
        """
        格式化时间戳为 [HH:MM:SS.mmm] 格式
        
        Args:
            seconds: 秒数
            
        Returns:
            格式化的时间字符串，如 "00:00.000" 或 "01:23.456"
        """
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
        else:
            return f"{minutes:02d}:{secs:02d}.{millis:03d}"
    
    def get_model_info(self) -> Dict[str, Any]:
        """获取模型信息"""
        return {
            "model_size": self.model_size,
            "device": self.device,
            "compute_type": self.compute_type,
            "language": self.language or "auto",
            "align_model": self.align_model
        }

