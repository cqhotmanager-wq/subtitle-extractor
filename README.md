# 专业级桌面字幕提取工具

基于 OpenAI Whisper 的专业级桌面字幕提取工具，提供广播级字幕质量。

## ✨ 功能特性

- ✅ **多格式支持**: 支持 mp4 / mkv / avi 等常见视频格式
- ✅ **广播级识别引擎**: 使用 OpenAI Whisper 进行高精度语音识别
  - 支持多种模型大小（tiny/base/small/medium/large-v2/large-v3）
  - 自动语言检测或手动指定语言
  - GPU/CPU 自动切换
- ✅ **广播级时间轴优化**:
  - 不闪轴、不重叠、不碎句、不吃尾音
  - 自动修正首尾截断（padding）
  - 限制单条字幕最短/最长显示时间
  - 词级时间戳精度
- ✅ **可选处理模块**:
  - **人声分离**（Demucs）：适合背景音乐较大的视频，提升识别准确率
  - **VAD（语音活动检测）**：使用 silero-vad，参数已优化为宽松模式，防止切碎语音
- ✅ **字幕翻译功能**:
  - 支持本地翻译（NLLB 模型）
  - 支持在线翻译（LLM API，如 GPT）
- ✅ **专业级GUI界面**:
  - 任务步骤指示
  - 视频信息卡片
  - 实时进度显示
  - 日志输出
  - 字幕编辑器
- ✅ **后台线程处理**: 主线程永不卡死，界面响应流畅

## 📋 系统要求

### 必需组件
- **Python**: 3.9 或更高版本
- **ffmpeg**: 需安装并添加到系统 PATH
  - Windows: 下载并解压到系统目录，添加到 PATH
  - Linux: `sudo apt-get install ffmpeg`
  - macOS: `brew install ffmpeg`

### 可选组件
- **CUDA**: 用于 GPU 加速（推荐）
  - 支持 CUDA 11.8 / 12.1 / 13.0
  - 安装对应版本的 PyTorch（见安装说明）
  - 无 GPU 可使用 CPU 模式（速度较慢）

### 硬件建议
- **GPU**: NVIDIA GPU（推荐 6GB+ 显存，large-v3 模型需要约 10GB）
- **内存**: 8GB+ RAM（推荐 16GB）
- **存储**: 至少 10GB 可用空间（用于模型文件）

## 🚀 安装

### 1. 克隆或下载项目

```bash
cd subtitle-extractor
```

### 2. 创建虚拟环境（推荐）

**Windows:**
```bash
python -m venv .venv
.venv\Scripts\activate
```

**Linux/macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. 安装 PyTorch（GPU 版本，推荐 CUDA 13.0）

**重要**: PyTorch 需要单独安装，因为不同系统需要不同版本的 CUDA 支持。

```bash
pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu130
```

**其他 CUDA 版本**:
- CUDA 11.8: `pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118`
- CUDA 12.1: `pip3 install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121`
- CPU 版本: `pip install torch torchvision torchaudio`

### 4. 安装其他 Python 依赖

```bash
pip install -r requirements.txt
```

### 5. 安装 ffmpeg

**Windows:**
- 下载 ffmpeg: https://ffmpeg.org/download.html
- 解压并添加到系统 PATH

**Linux:**
```bash
sudo apt-get install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

## 🎮 运行

```bash
python main.py
```

## 📖 使用说明

### 基本流程

1. **启动程序**: 运行 `python main.py` 启动 GUI 界面

2. **选择视频文件**: 点击"选择视频文件"按钮，选择要处理的视频文件（支持 mp4 / mkv / avi 等格式）

3. **配置识别参数**:
   - **模型大小**: 
     - 推荐: `large-v2` 或 `large-v3`（精度最高，适合专业用途）
     - 快速处理: `medium` 或 `small`
     - 测试: `tiny` 或 `base`
   - **运行设备**: 
     - `auto`（自动检测，优先使用 GPU）
     - `cuda`（强制使用 GPU）
     - `cpu`（使用 CPU）
   - **语言**: 
     - `auto`（自动检测语言）
     - 或手动指定语言代码（如 `zh`、`en`、`ja` 等）

4. **可选处理模块**:
   - **人声分离**: 
     - 适合背景音乐较大的视频
     - 使用 Demucs 模型分离人声和背景音乐
     - 会显著增加处理时间
   - **VAD（语音活动检测）**: 
     - 使用 silero-vad 进行语音段检测
     - 默认关闭，参数已优化为宽松模式，防止切碎语音
     - 适合需要精确切分语音段的场景

5. **高级设置**:
   - **Initial Prompt**: 可选提示词，用于引导识别（如专业术语、人名等）
   - **最短时长**: 单条字幕最短显示时间（默认 0.8 秒）
   - **最长时长**: 单条字幕最长显示时间（默认 6.0 秒）

6. **开始处理**: 点击"开始处理"按钮，程序将：
   - 提取音频
   - （可选）人声分离
   - （可选）VAD 切分
   - Whisper 语音识别
   - 时间轴优化
   - 生成字幕文件

7. **查看和编辑字幕**: 
   - 处理完成后，可以在内置字幕编辑器中查看和编辑字幕
   - 支持翻译功能（需要配置 API 密钥）

8. **导出字幕**: 
   - SRT 文件将自动保存到视频文件同目录
   - 文件名格式: `视频文件名.srt`

### 识别引擎说明

#### 🎯 Whisper 广播级模式
- 使用 OpenAI Whisper 引擎
- 识别精度高
- 时间轴精度：词级时间戳
- 自动优化：合并碎句、修正时间轴
- 适合专业字幕制作

### 参数推荐

- **模型大小**: 
  - 推荐: large-v2 / large-v3（精度最高）
  - 快速处理: medium
- **最短时长**: 0.8 秒（默认，广播级标准）
- **最长时长**: 6.0 秒（默认，符合广播标准）
- **VAD 阈值**: 0.3（默认，较低值更宽松，防止切碎）

## 📁 项目结构

```
subtitle-extractor/
├── core/                 # 核心处理模块
│   ├── extractor.py     # ffmpeg 音频提取
│   ├── separator.py     # Demucs 人声分离
│   ├── vad.py           # silero-vad VAD
│   ├── whisper_broadcast.py # Whisper 引擎（广播级模式）
│   └── subtitle.py      # 字幕优化和输出
├── worker/              # 后台工作线程
│   └── processor.py    # 处理工作线程
├── ui/                  # GUI 界面
│   └── main_window.py  # 主窗口
├── main.py             # 程序入口
├── requirements.txt    # 依赖列表
└── README.md          # 说明文档
```

## 🔧 技术栈

- **GUI 框架**: PySide6 (Qt6)
- **语音识别**: OpenAI Whisper
- **人声分离**: Demucs (MDX-Net)
- **VAD**: silero-vad
- **音频处理**: ffmpeg
- **深度学习框架**: PyTorch
- **翻译**: 
  - 本地翻译: NLLB (Facebook)
  - 在线翻译: LangChain + OpenAI API（或其他兼容 API）

## ⚠️ 注意事项

### 首次运行
- **模型下载**: 所有模型会自动下载到项目根目录下的 `models/` 目录
  - Whisper 模型会自动下载（可能较大，large-v3 约 3GB，需等待）
  - Demucs 和 silero-vad 模型会通过 torch.hub 自动下载
  - 如果模型已存在，不会重复下载
- **模型存储位置**:
  - `models/whisper/` - Whisper 模型文件（.pt 格式）
  - `models/demucs/` - Demucs 模型文件
  - `models/vad/` - VAD 模型文件
  - `models/nllb/` - NLLB 翻译模型文件（如使用本地翻译）

### 性能建议
- **GPU 内存**: 
  - large-v3 模型需要约 10GB GPU 内存
  - large-v2 模型需要约 8GB GPU 内存
  - 如显存不足，可使用 medium（约 5GB）或 small（约 2GB）模型
- **处理时间**: 
  - GPU 模式: 约 0.5-1x 视频时长（取决于模型大小）
  - CPU 模式: 约 5-10x 视频时长（不推荐）
- **人声分离**: 会显著增加处理时间（约 2-3x）

### 文件管理
- **临时文件**: 处理过程中会生成临时音频文件，处理完成后自动清理
- **字幕文件**: SRT 文件保存在视频文件同目录，不会自动删除

## 🐛 故障排除

### ffmpeg 未找到
- 确保 ffmpeg 已安装并添加到系统 PATH
- Windows: 检查环境变量设置

### CUDA 不可用
- 检查是否安装了 CUDA 版本的 PyTorch
- 或使用 CPU 模式（device 选择 "cpu"）

### 模型下载失败
- 检查网络连接
- 可能需要配置代理或使用镜像源

### 内存不足
- 使用较小的模型（medium / small）
- 关闭人声分离功能
- 使用 CPU 模式

## 📝 许可证

本项目仅供学习和研究使用。

## 🙏 致谢

- [OpenAI Whisper](https://github.com/openai/whisper)
- [Demucs](https://github.com/facebookresearch/demucs)
- [silero-vad](https://github.com/snakers4/silero-vad)

