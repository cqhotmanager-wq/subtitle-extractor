import torch
import torchaudio
import importlib.metadata


def get_version(package_name):
    """获取包的版本号"""
    try:
        return importlib.metadata.version(package_name)
    except:
        return "未知"


print("音频处理库版本检查")
print("=" * 50)

# PyTorch 相关
print(f"PyTorch: {torch.__version__}")
print(f"TorchAudio: {torchaudio.__version__}")
print(f"CUDA 可用: {torch.cuda.is_available()}")

# 其他音频库
libraries = ['openai-whisper', 'demucs', 'openunmix', 'pyannote-audio', 'speechbrain']

for lib in libraries:
    try:
        version = get_version(lib)
        print(f"{lib}: {version}")
    except:
        print(f"{lib}: 未安装")

# 验证 Whisper
print("\n验证 Whisper 功能:")
try:
    import whisper

    # 检查模型是否可用
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"✓ Whisper 可用，设备: {device}")

    # 测试加载一个小模型（可选，会下载模型）
    test_model = input("\n是否测试加载 Whisper 模型? (y/n): ")
    if test_model.lower() == 'y':
        print("正在加载 Whisper 基础模型...")
        model = whisper.load_model("base", device=device)
        print("✓ Whisper 模型加载成功")

except ImportError:
    print("✗ Whisper 未安装")
    print("安装命令: pip install openai-whisper")
except Exception as e:
    print(f"✗ Whisper 错误: {e}")