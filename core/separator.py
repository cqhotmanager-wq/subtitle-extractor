"""
人声分离模块 - 使用 Demucs 进行人声分离
支持失败时自动回退到原始音频
"""
import os
import torch
from pathlib import Path
from typing import Optional
from core.channel_fix import ensure_stereo
from core.model_manager import get_model_manager


class VoiceSeparator:
    """人声分离器，使用 Demucs 模型"""
    
    def __init__(self, model_name: str = "htdemucs", force_cpu: bool = False):
        """
        初始化人声分离器
        
        Args:
            model_name: Demucs 模型名称，默认 "htdemucs"
            force_cpu: 强制使用CPU（用于显存不足的情况）
        """
        self.model_name = model_name
        self.model = None
        self.force_cpu = force_cpu
        if force_cpu:
            self.device = "cpu"
        else:
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
    
    def load_model(self):
        """加载 Demucs 模型"""
        if self.model is None:
            try:
                from demucs.pretrained import get_model
                
                # 获取模型管理器
                model_manager = get_model_manager()
                
                # Demucs 使用 torch.hub，通过设置环境变量来指定下载目录
                # 注意：Demucs 的模型缓存机制比较复杂，主要通过 TORCH_HOME 控制
                # 检查模型是否已存在（Demucs 模型存储在特定子目录中）
                demucs_model_dir = model_manager.get_demucs_dir() / "checkpoints"
                demucs_model_dir.mkdir(parents=True, exist_ok=True)
                
                # 临时设置 TORCH_HOME 环境变量
                original_torch_home = os.environ.get("TORCH_HOME")
                os.environ["TORCH_HOME"] = str(model_manager.get_demucs_dir())
                
                try:
                    # 检查模型文件是否存在（Demucs 模型文件命名格式可能不同）
                    # 由于 Demucs 内部使用复杂的缓存机制，我们主要依赖其自动检测
                    print(f"加载 Demucs 模型: {self.model_name}")
                    print(f"  模型目录: {model_manager.get_demucs_dir()}")
                    
                    self.model = get_model(self.model_name)
                    self.model.to(self.device)
                    self.model.eval()
                    
                    print(f"✓ Demucs 模型已加载: {self.model_name}")
                finally:
                    # 恢复原始 TORCH_HOME（如果存在）
                    if original_torch_home is not None:
                        os.environ["TORCH_HOME"] = original_torch_home
                    elif "TORCH_HOME" in os.environ:
                        # 如果原来没有设置，删除我们设置的
                        del os.environ["TORCH_HOME"]
                
            except ImportError:
                raise RuntimeError("未安装 demucs，请运行: pip install demucs")
            except Exception as e:
                raise RuntimeError(f"加载 Demucs 模型失败: {e}")
    
    def _check_gpu_memory(self) -> bool:
        """检查GPU显存是否足够"""
        if not torch.cuda.is_available() or self.force_cpu:
            return False
        
        try:
            # 获取GPU显存信息
            total_memory = torch.cuda.get_device_properties(0).total_memory / (1024**3)  # GB
            allocated_memory = torch.cuda.memory_allocated(0) / (1024**3)  # GB
            free_memory = total_memory - allocated_memory
            
            # 如果总显存小于4GB或可用显存小于3GB，建议使用CPU
            # Demucs模型通常需要至少4-6GB显存
            if total_memory < 4.0:
                return False
            return free_memory >= 3.0
        except Exception as e:
            RuntimeError(f"demucs出现错误: {e}")
            return False
    
    def separate(self, audio_path: str, output_dir: Optional[str] = None, 
                 fallback_on_error: bool = True) -> Optional[str]:
        """
        分离人声（增强模块，失败时自动回退）
        
        Args:
            audio_path: 输入音频路径
            output_dir: 输出目录（可选）
            fallback_on_error: 失败时是否回退到原始音频（默认True）
        
        Returns:
            分离后的人声音频路径，失败时返回None（如果fallback_on_error=True）
        """
        if self.model is None:
            self.load_model()
        
        if output_dir is None:
            output_dir = os.path.dirname(audio_path)
        
        try:
            import shutil
            import torchaudio
            from demucs.apply import apply_model
            
            # 检查GPU显存，如果不足则切换到CPU
            if self.device == "cuda" and not self._check_gpu_memory():
                if fallback_on_error:
                    return None  # 回退到原始音频
                print("警告: GPU显存不足，切换到CPU模式")
                self.device = "cpu"
                # 将模型移到CPU
                if self.model is not None:
                    self.model = self.model.cpu()
                # 清理GPU缓存
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            
            # 使用channel_fix模块确保立体声
            temp_stereo_path = os.path.join(output_dir, "temp_stereo.wav")
            try:
                ensure_stereo(audio_path, temp_stereo_path)
                audio_path = temp_stereo_path
            except Exception as e:
                if fallback_on_error:
                    return None
                raise RuntimeError(f"声道转换失败: {e}")
            
            # 加载音频
            wav, sr = torchaudio.load(audio_path)
            
            # 确保采样率为模型所需（通常为 44100）
            original_sr = sr
            if sr != 44100:
                resampler = torchaudio.transforms.Resample(sr, 44100)
                wav = resampler(wav)
                sr = 44100
            
            # 转换为模型输入格式 (batch, channels, samples)
            wav = wav.unsqueeze(0).to(self.device)
            
            # 执行分离，如果GPU内存不足则自动切换到CPU
            try:
                with torch.no_grad():
                    sources = apply_model(self.model, wav, device=self.device)
            except RuntimeError as e:
                if "out of memory" in str(e).lower() and self.device == "cuda":
                    # 如果GPU内存不足，切换到CPU
                    print("警告: GPU显存不足，切换到CPU模式")
                    self.device = "cpu"
                    self.model = self.model.cpu()
                    wav = wav.cpu()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                    # 在CPU上重新处理
                    with torch.no_grad():
                        sources = apply_model(self.model, wav, device=self.device)
                else:
                    raise
            
            # sources shape: (batch, sources, channels, samples)
            # 提取人声（通常是第 3 个源，索引为 3）
            # Demucs 顺序: [drums, bass, other, vocals]
            vocals = sources[0, 3].cpu()  # 取第一个batch，vocals源，shape: (channels, samples)
            
            # 清理GPU缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            
            # 确保vocals是2D (channels, samples)
            # 如果vocals是立体声，转换为单声道（归一化步骤会处理，但这里先转换以节省空间）
            if vocals.dim() == 3:
                # 如果是3D，取第一个batch
                vocals = vocals[0]
            elif vocals.dim() == 1:
                # 如果是1D，添加通道维度
                vocals = vocals.unsqueeze(0)
            
            # 如果是立体声，转换为单声道（取平均值）
            # 注意：归一化步骤会最终转换为 mono，但这里先转换可以减小临时文件大小
            if vocals.shape[0] > 1:
                vocals = torch.mean(vocals, dim=0, keepdim=True)
            
            # 保存临时人声音频（保持原始采样率 44.1kHz，归一化步骤会转换为 16kHz）
            # torchaudio.save期望2D: channels x samples
            audio_name = Path(audio_path).stem
            temp_vocals_path = os.path.join(output_dir, f"{audio_name}_vocals_temp.wav")
            torchaudio.save(temp_vocals_path, vocals, sr)  # 保持 44.1kHz，归一化时会转换
            
            # 使用 ffmpeg 进行归一化并转换为最终格式（16kHz mono PCM）
            from core.extractor import AudioExtractor
            extractor = AudioExtractor()
            final_path = os.path.join(output_dir, f"{audio_name}_vocals.wav")
            final_path = extractor.normalize_audio(temp_vocals_path, final_path)
            
            # 清理临时文件
            if os.path.exists(temp_vocals_path):
                try:
                    os.remove(temp_vocals_path)
                except:
                    pass
            
            return final_path
                
        except Exception as e:
            # 清理GPU缓存
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            
            # 清理临时文件
            temp_stereo_path = os.path.join(os.path.dirname(audio_path), "temp_stereo.wav")
            if os.path.exists(temp_stereo_path):
                try:
                    os.remove(temp_stereo_path)
                except:
                    pass
            
            # 如果允许回退，返回None而不是抛出异常
            if fallback_on_error:
                return None
            raise RuntimeError(f"人声分离失败: {e}")

