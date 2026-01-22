"""
声道检测与修复模块
自动检测音频声道数，并在需要时进行转换
"""

import torch
import torchaudio
from typing import Optional


def detect_channels(audio_path: str) -> int:
    """
    检测音频文件的声道数
    
    Args:
        audio_path: 音频文件路径
    
    Returns:
        声道数 (1=mono, 2=stereo, etc.)
    """
    try:
        wav, _ = torchaudio.load(audio_path)
        return wav.shape[0]  # (channels, samples)
    except Exception as e:
        raise RuntimeError(f"无法检测音频声道数: {e}")


def ensure_stereo(audio_path: str, output_path: Optional[str] = None) -> str:
    """
    确保音频为立体声（2声道）
    如果输入为单声道，自动转换为立体声（复制通道）
    
    Args:
        audio_path: 输入音频路径
        output_path: 输出音频路径（可选，默认覆盖原文件）
    
    Returns:
        输出音频文件路径
    """
    if output_path is None:
        output_path = audio_path
    
    try:
        # 加载音频
        wav, sr = torchaudio.load(audio_path)
        
        # 检测声道数
        channels = wav.shape[0]
        
        if channels == 1:
            # 单声道，复制为立体声
            wav = wav.repeat(2, 1)
        elif channels > 2:
            # 多声道，转换为立体声（取前两个声道或混合）
            wav = wav[:2]
        # channels == 2 时无需处理
        
        # 保存音频
        torchaudio.save(output_path, wav, sr)
        return output_path
        
    except Exception as e:
        raise RuntimeError(f"声道转换失败: {e}")


def ensure_mono(audio_path: str, output_path: Optional[str] = None) -> str:
    """
    确保音频为单声道（1声道）
    如果输入为多声道，转换为单声道（取平均值）
    
    Args:
        audio_path: 输入音频路径
        output_path: 输出音频路径（可选，默认覆盖原文件）
    
    Returns:
        输出音频文件路径
    """
    if output_path is None:
        output_path = audio_path
    
    try:
        # 加载音频
        wav, sr = torchaudio.load(audio_path)
        
        # 检测声道数
        channels = wav.shape[0]
        
        if channels > 1:
            # 多声道，转换为单声道（取平均值）
            wav = torch.mean(wav, dim=0, keepdim=True)
        # channels == 1 时无需处理
        
        # 保存音频
        torchaudio.save(output_path, wav, sr)
        return output_path
        
    except Exception as e:
        raise RuntimeError(f"声道转换失败: {e}")


def convert_audio_format(
    audio_path: str,
    target_channels: int,
    target_sample_rate: int = 16000,
    output_path: Optional[str] = None
) -> str:
    """
    转换音频格式（声道数和采样率）
    
    Args:
        audio_path: 输入音频路径
        target_channels: 目标声道数 (1=mono, 2=stereo)
        target_sample_rate: 目标采样率（默认16kHz）
        output_path: 输出音频路径（可选）
    
    Returns:
        输出音频文件路径
    """
    if output_path is None:
        import os
        base, ext = os.path.splitext(audio_path)
        output_path = f"{base}_converted{ext}"
    
    try:
        # 加载音频
        wav, sr = torchaudio.load(audio_path)
        
        # 转换声道
        current_channels = wav.shape[0]
        if current_channels != target_channels:
            if target_channels == 1:
                # 转为单声道
                wav = torch.mean(wav, dim=0, keepdim=True)
            elif target_channels == 2:
                # 转为立体声
                if current_channels == 1:
                    wav = wav.repeat(2, 1)
                else:
                    wav = wav[:2]
        
        # 转换采样率
        if sr != target_sample_rate:
            resampler = torchaudio.transforms.Resample(sr, target_sample_rate)
            wav = resampler(wav)
            sr = target_sample_rate
        
        # 保存音频
        torchaudio.save(output_path, wav, sr)
        return output_path
        
    except Exception as e:
        raise RuntimeError(f"音频格式转换失败: {e}")

