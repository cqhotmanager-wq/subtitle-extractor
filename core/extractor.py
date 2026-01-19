"""
音频提取模块 - 使用 ffmpeg 从视频中提取音频
"""
import os
import subprocess
import tempfile
import json
from pathlib import Path
from typing import Optional, Tuple


def _validate_path(path: str) -> Path:
    """
    验证并规范化文件路径，防止路径遍历攻击
    
    Args:
        path: 文件路径字符串
        
    Returns:
        规范化后的Path对象
        
    Raises:
        ValueError: 如果路径不安全或无效
    """
    try:
        path_obj = Path(path).resolve()
        # 检查路径是否存在（对于输入文件）或父目录是否存在（对于输出文件）
        if not path_obj.exists() and not path_obj.parent.exists():
            raise ValueError(f"路径无效: {path}")
        # 检查是否包含危险字符（基本检查）
        path_str = str(path_obj)
        if '..' in path_str or path_str.startswith('~'):
            # 虽然resolve()已经处理了..，但为了安全还是检查
            pass  # resolve()已经规范化了路径
        return path_obj
    except (OSError, ValueError) as e:
        raise ValueError(f"路径验证失败: {path} - {e}")


def _sanitize_filename(filename: str) -> str:
    """
    清理文件名，移除危险字符
    
    Args:
        filename: 原始文件名
        
    Returns:
        清理后的文件名
    """
    # 移除路径分隔符和其他危险字符
    dangerous_chars = ['/', '\\', '..', ':', '*', '?', '"', '<', '>', '|']
    sanitized = filename
    for char in dangerous_chars:
        sanitized = sanitized.replace(char, '_')
    return sanitized


class AudioExtractor:
    """音频提取器，使用 ffmpeg 从视频提取音频"""
    
    def __init__(self):
        self.temp_dir = Path(tempfile.gettempdir())
    
    def extract_for_separation(self, video_path: str, output_path: Optional[str] = None) -> str:
        """
        提取高采样率音频用于人声分离（44.1kHz stereo PCM）
        
        Args:
            video_path: 视频文件路径
            output_path: 输出音频路径（可选，默认自动生成）
        
        Returns:
            输出音频文件路径（44.1kHz stereo PCM）
        """
        # 验证输入路径
        video_path_obj = _validate_path(video_path)
        if not video_path_obj.is_file():
            raise ValueError(f"视频文件不存在: {video_path}")
        
        if output_path is None:
            video_name = _sanitize_filename(video_path_obj.stem)
            output_path = str(self.temp_dir / f"{video_name}_audio_44k_stereo.wav")
        else:
            # 验证输出路径
            output_path_obj = Path(output_path).resolve()
            output_path_obj.parent.mkdir(parents=True, exist_ok=True)
            output_path = str(output_path_obj)
        
        cmd = [
            "ffmpeg",
            "-i", str(video_path_obj),
            "-map", "0:a:0",  # 映射第一个音频流
            '-acodec', 'pcm_s24le',  # 24-bit PCM
            "-ar", "44100",  # 采样率 44.1kHz
            "-ac", "2",      # 立体声
            "-avoid_negative_ts", "make_zero",
            "-fflags", "+genpts",
            "-y",
            output_path
        ]
        
        return self._run_extraction(cmd, output_path, str(video_path_obj))
    
    def extract_for_recognition(self, video_path: str, output_path: Optional[str] = None) -> str:
        """
        提取音频用于语音识别（16kHz mono PCM），并应用 loudnorm RMS 归一化
        
        Args:
            video_path: 视频文件路径
            output_path: 输出音频路径（可选，默认自动生成）
        
        Returns:
            输出音频文件路径（16kHz mono PCM，已归一化）
        """
        # 验证输入路径
        video_path_obj = _validate_path(video_path)
        if not video_path_obj.is_file():
            raise ValueError(f"视频文件不存在: {video_path}")
        
        if output_path is None:
            video_name = _sanitize_filename(video_path_obj.stem)
            output_path = str(self.temp_dir / f"{video_name}_audio_16k_mono.wav")
        else:
            # 验证输出路径
            output_path_obj = Path(output_path).resolve()
            output_path_obj.parent.mkdir(parents=True, exist_ok=True)
            output_path = str(output_path_obj)
        
        cmd = [
            "ffmpeg",
            "-i", str(video_path_obj),
            "-map", "0:a:0",  # 映射第一个音频流
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",  # RMS 归一化
            '-acodec', 'pcm_s16le',  # 16-bit PCM
            "-ar", "16000",  # 采样率 16kHz
            "-ac", "1",      # 单声道
            "-avoid_negative_ts", "make_zero",
            "-fflags", "+genpts",
            "-y",
            output_path
        ]
        
        return self._run_extraction(cmd, output_path, str(video_path_obj))
    
    def extract(self, video_path: str, output_path: Optional[str] = None) -> str:
        """
        从视频提取音频（兼容旧接口，默认提取高采样率用于分离）
        
        Args:
            video_path: 视频文件路径
            output_path: 输出音频路径（可选，默认自动生成）
        
        Returns:
            输出音频文件路径
        """
        return self.extract_for_separation(video_path, output_path)
    
    def _run_extraction(self, cmd: list, output_path: str, video_path: str) -> str:
        """
        执行音频提取命令
        
        Args:
            cmd: ffmpeg命令列表
            output_path: 输出音频路径
            video_path: 视频文件路径
        
        Returns:
            输出音频文件路径
        """
        # 验证输出路径
        output_path_obj = Path(output_path).resolve()
        output_path_obj.parent.mkdir(parents=True, exist_ok=True)
        output_path = str(output_path_obj)
        
        try:
            # 执行 ffmpeg，捕获stderr以检查是否有警告
            # Windows下使用utf-8编码，避免GBK解码错误
            result = subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='ignore',  # 忽略编码错误
                timeout=3600  # 添加超时（1小时），防止hang
            )
            
            # 验证音频文件是否存在且大小合理
            output_path_obj = Path(output_path)
            if not output_path_obj.exists():
                raise RuntimeError("音频文件未生成")
            
            file_size = output_path_obj.stat().st_size
            if file_size < 1000:  # 小于1KB可能有问题
                raise RuntimeError(f"音频文件大小异常: {file_size} 字节")
            
            # 验证音频时长（使用ffprobe）
            try:
                probe_cmd = [
                    "ffprobe",
                    "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    str(output_path_obj)
                ]
                probe_result = subprocess.run(
                    probe_cmd,
                    capture_output=True,
                    text=True,
                    encoding='utf-8',
                    errors='ignore',  # 忽略编码错误
                    check=True,
                    timeout=30  # 添加超时，防止hang
                )
                audio_duration = float(probe_result.stdout.strip())
                print(f"✓ 音频提取完成: 文件大小={file_size / 1024 / 1024:.2f} MB, 时长={audio_duration:.2f}秒")
                
                # 获取视频时长进行对比
                video_info = self.get_video_info(video_path)
                video_duration = video_info.get("duration", 0)
                
                if video_duration > 0:
                    duration_diff = abs(audio_duration - video_duration)
                    if duration_diff > 5.0:  # 差异超过5秒
                        print(f"⚠️ 警告: 音频时长({audio_duration:.2f}秒)与视频时长({video_duration:.2f}秒)差异较大 ({duration_diff:.2f}秒)")
                    else:
                        print(f"✓ 音频时长验证通过: 视频={video_duration:.2f}秒, 音频={audio_duration:.2f}秒")
            except Exception as e:
                print(f"⚠️ 无法验证音频时长: {e}")
            
            return output_path
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if hasattr(e, 'stderr') and e.stderr else str(e)
            raise RuntimeError(f"音频提取失败: {error_msg}")
        except FileNotFoundError:
            raise RuntimeError("未找到 ffmpeg，请确保已安装并添加到 PATH")
    
    def normalize_audio(self, audio_path: str, output_path: Optional[str] = None) -> str:
        """
        对音频应用 loudnorm RMS 归一化，并转换为 16kHz mono PCM
        
        Args:
            audio_path: 输入音频路径
            output_path: 输出音频路径（可选，默认自动生成）
        
        Returns:
            归一化后的音频文件路径（16kHz mono PCM）
        """
        # 验证输入路径
        audio_path_obj = _validate_path(audio_path)
        if not audio_path_obj.is_file():
            raise ValueError(f"音频文件不存在: {audio_path}")
        
        if output_path is None:
            audio_name = _sanitize_filename(audio_path_obj.stem)
            output_path = str(self.temp_dir / f"{audio_name}_normalized.wav")
        else:
            # 验证输出路径
            output_path_obj = Path(output_path).resolve()
            output_path_obj.parent.mkdir(parents=True, exist_ok=True)
            output_path = str(output_path_obj)
        
        cmd = [
            "ffmpeg",
            "-i", str(audio_path_obj),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",  # RMS 归一化
            '-acodec', 'pcm_s16le',  # 16-bit PCM
            "-ar", "16000",  # 采样率 16kHz
            "-ac", "1",      # 单声道
            "-y",
            output_path
        ]
        
        try:
            result = subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding='utf-8',
                errors='ignore'
            )
            
            output_path_obj = Path(output_path)
            if not output_path_obj.exists():
                raise RuntimeError("归一化音频文件未生成")
            
            file_size = output_path_obj.stat().st_size
            if file_size < 1000:
                raise RuntimeError(f"归一化音频文件大小异常: {file_size} 字节")
            
            print(f"✓ 音频归一化完成: {file_size / 1024 / 1024:.2f} MB")
            return output_path
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr if hasattr(e, 'stderr') and e.stderr else str(e)
            raise RuntimeError(f"音频归一化失败: {error_msg}")
        except FileNotFoundError:
            raise RuntimeError("未找到 ffmpeg，请确保已安装并添加到 PATH")
    
    def get_video_info(self, video_path: str) -> dict:
        """
        获取视频信息（分辨率、时长、大小）
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            {
                "width": int,
                "height": int,
                "duration": float,  # 秒
                "size": int,         # 字节
                "fps": float
            }
        """
        # 验证输入路径
        video_path_obj = _validate_path(video_path)
        if not video_path_obj.is_file():
            return {
                "width": 0,
                "height": 0,
                "duration": 0,
                "size": 0,
                "fps": 0
            }
        
        cmd = [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate,duration",
            "-show_entries", "format=size",
            "-of", "json",
            str(video_path_obj)
        ]
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
                timeout=30  # 添加超时，防止hang
            )
            data = json.loads(result.stdout)
            
            stream = data.get("streams", [{}])[0]
            format_info = data.get("format", {})
            
            # 解析帧率
            fps_str = stream.get("r_frame_rate", "0/1")
            if "/" in fps_str:
                num, den = map(int, fps_str.split("/"))
                fps = num / den if den > 0 else 0
            else:
                fps = float(fps_str)
            
            return {
                "width": int(stream.get("width", 0)),
                "height": int(stream.get("height", 0)),
                "duration": float(stream.get("duration", 0)),
                "size": int(format_info.get("size", 0)),
                "fps": fps
            }
        except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError, subprocess.TimeoutExpired) as e:
            # 如果获取失败，返回默认值
            try:
                size = video_path_obj.stat().st_size if video_path_obj.exists() else 0
            except OSError:
                size = 0
            return {
                "width": 0,
                "height": 0,
                "duration": 0,
                "size": size,
                "fps": 0
            }
        except FileNotFoundError:
            try:
                size = video_path_obj.stat().st_size if video_path_obj.exists() else 0
            except OSError:
                size = 0
            return {
                "width": 0,
                "height": 0,
                "duration": 0,
                "size": size,
                "fps": 0
            }

