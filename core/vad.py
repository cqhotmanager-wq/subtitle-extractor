"""
VAD (Voice Activity Detection) 模块 - 使用 silero-vad 进行语音活动检测
参数设计为"慢、长、松"，防止切碎语音
"""
import torch
import os
from typing import List, Tuple
from pathlib import Path
from core.model_manager import get_model_manager


class VADProcessor:
    """VAD 处理器，使用 silero-vad 模型"""
    
    def __init__(self, threshold: float = 0.3, min_speech_duration_ms: int = 250, 
                 min_silence_duration_ms: int = 100, speech_pad_ms: int = 400):
        """
        初始化 VAD 处理器
        
        Args:
            threshold: 语音检测阈值（默认 0.3，较低值更宽松）
            min_speech_duration_ms: 最小语音时长（毫秒，默认 250ms，防止切碎）
            min_silence_duration_ms: 最小静音时长（毫秒，默认 100ms）
            speech_pad_ms: 语音前后填充（毫秒，默认 400ms，防止吃尾音）
        """
        self.threshold = threshold
        self.min_speech_duration_ms = min_speech_duration_ms
        self.min_silence_duration_ms = min_silence_duration_ms
        self.speech_pad_ms = speech_pad_ms
        
        self.model = None
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.sample_rate = 16000  # Whisper 标准采样率
    
    def load_model(self):
        """加载 silero-vad 模型"""
        if self.model is None:
            try:
                # 获取模型管理器
                model_manager = get_model_manager()
                
                # 设置 TORCH_HOME 环境变量以指定模型下载目录
                # silero-vad 使用 torch.hub，会从 TORCH_HOME 加载模型
                original_torch_home = os.environ.get("TORCH_HOME")
                os.environ["TORCH_HOME"] = str(model_manager.get_vad_dir())
                
                try:
                    print(f"加载 VAD 模型 (silero-vad)")
                    print(f"  模型目录: {model_manager.get_vad_dir()}")
                    
                    model, utils = torch.hub.load(
                        repo_or_dir='snakers4/silero-vad',
                        model='silero_vad',
                        force_reload=False,  # 如果模型已存在则不重新下载
                        onnx=False,
                        trust_repo=True
                    )
                    self.model = model.to(self.device)
                    self.model.eval()
                    # utils[0] 是 get_speech_timestamps 函数
                    self.get_speech_timestamps = utils[0]
                    
                    print(f"✓ VAD 模型已加载")
                finally:
                    # 恢复原始 TORCH_HOME（如果存在）
                    if original_torch_home is not None:
                        os.environ["TORCH_HOME"] = original_torch_home
                    elif "TORCH_HOME" in os.environ:
                        del os.environ["TORCH_HOME"]
                        
            except Exception as e:
                raise RuntimeError(f"加载 silero-vad 模型失败: {e}")
    
    def process(self, audio_path: str) -> List[Tuple[float, float]]:
        """
        处理音频，返回语音段的时间戳列表
        
        Args:
            audio_path: 音频文件路径
        
        Returns:
            [(start_time, end_time), ...] 时间戳列表（秒）
        """
        if self.model is None:
            self.load_model()
        
        try:
            import torchaudio
            
            # 加载音频
            waveform, sample_rate = torchaudio.load(audio_path)
            
            # 转换为单声道
            if waveform.shape[0] > 1:
                waveform = torch.mean(waveform, dim=0, keepdim=True)
            
            # 重采样到 16kHz（如果需要）
            if sample_rate != self.sample_rate:
                resampler = torchaudio.transforms.Resample(
                    sample_rate, self.sample_rate
                )
                waveform = resampler(waveform)
            
            # 转换为 numpy
            audio_np = waveform.squeeze().numpy()
            
            # 使用 silero-vad 检测语音段
            speech_timestamps = self.get_speech_timestamps(
                torch.from_numpy(audio_np).to(self.device),
                self.model,
                threshold=self.threshold,
                min_speech_duration_ms=self.min_speech_duration_ms,
                min_silence_duration_ms=self.min_silence_duration_ms,
                speech_pad_ms=self.speech_pad_ms,
                return_seconds=True
            )
            
            # 转换为列表格式
            segments = [(ts['start'], ts['end']) for ts in speech_timestamps]
            
            return segments
            
        except Exception as e:
            raise RuntimeError(f"VAD 处理失败: {e}")
    
    def split_audio_by_vad(self, audio_path: str, output_dir: str) -> List[str]:
        """
        根据 VAD 结果切分音频文件
        
        Args:
            audio_path: 输入音频路径
            output_dir: 输出目录
        
        Returns:
            切分后的音频文件路径列表
        """
        segments = self.process(audio_path)
        
        if not segments:
            # 如果没有检测到语音段，返回原文件
            return [audio_path]
        
        try:
            import torchaudio
            import os
            
            # 加载完整音频
            waveform, sample_rate = torchaudio.load(audio_path)
            if waveform.shape[0] > 1:
                waveform = torch.mean(waveform, dim=0, keepdim=True)
            
            # 重采样（如果需要）
            if sample_rate != self.sample_rate:
                resampler = torchaudio.transforms.Resample(
                    sample_rate, self.sample_rate
                )
                waveform = resampler(waveform)
            
            output_files = []
            audio_name = Path(audio_path).stem
            
            for i, (start, end) in enumerate(segments):
                start_sample = int(start * self.sample_rate)
                end_sample = int(end * self.sample_rate)
                
                # 提取片段
                segment_waveform = waveform[:, start_sample:end_sample]
                
                # 保存
                output_path = os.path.join(
                    output_dir, 
                    f"{audio_name}_segment_{i:04d}.wav"
                )
                torchaudio.save(output_path, segment_waveform, self.sample_rate)
                output_files.append(output_path)
            
            return output_files
            
        except Exception as e:
            raise RuntimeError(f"音频切分失败: {e}")

