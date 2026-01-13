"""
本地翻译模块 - 使用 HuggingFace NLLB 模型进行翻译
"""
import torch
from typing import Optional
from core.logger import get_logger
from core.model_manager import get_model_manager


# NLLB FLORES-200 语言码映射
NLLB_LANGUAGE_CODES = {
    "中文简体": "zho_Hans",
    "中文繁体": "zho_Hant",
    "日文": "jpn_Jpan",
    "韩文": "kor_Hang",
    "英文": "eng_Latn",
    "西班牙文": "spa_Latn",
    "葡萄牙文": "por_Latn",
    "意大利文": "ita_Latn",
    "法文": "fra_Latn",
    "德文": "deu_Latn",
    "俄文": "rus_Cyrl",
    "阿拉伯文": "arb_Arab",
    "印地文": "hin_Deva",
    "泰文": "tha_Thai",
    "越南文": "vie_Latn",
    "印尼文": "ind_Latn",
    "马来文": "zsm_Latn",
    "荷兰文": "nld_Latn",
    "波兰文": "pol_Latn",
    "土耳其文": "tur_Latn",
}

# 反向映射：从语言码到显示名称
NLLB_LANGUAGE_NAMES = {v: k for k, v in NLLB_LANGUAGE_CODES.items()}


class LocalTranslator:
    """本地翻译器，使用 NLLB 模型"""
    
    _model = None
    _tokenizer = None
    _device = None
    _dtype = None
    
    def __init__(self):
        """初始化本地翻译器"""
        self.logger = get_logger()
        self.model_name = "facebook/nllb-200-distilled-600M"
    
    def _get_device_and_dtype(self):
        """获取设备和数据类型"""
        if torch.cuda.is_available():
            device = torch.device("cuda")
            dtype = torch.float16
            self.logger.info(f"使用GPU: {torch.cuda.get_device_name(0)}")
        else:
            device = torch.device("cpu")
            dtype = torch.float32
            self.logger.info("使用CPU模式")
        return device, dtype
    
    def load_model(self) -> bool:
        """
        加载NLLB模型（单例模式，全局缓存）
        
        Returns:
            是否加载成功
        """
        # 如果已经加载，直接返回
        if LocalTranslator._model is not None and LocalTranslator._tokenizer is not None:
            self.logger.info("NLLB模型已加载，复用现有实例")
            return True
        
        try:
            self.logger.info("=" * 60)
            self.logger.info("开始加载NLLB本地翻译模型")
            self.logger.info(f"模型: {self.model_name}")
            
            from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
            
            # 获取设备和数据类型
            device, dtype = self._get_device_and_dtype()
            LocalTranslator._device = device
            LocalTranslator._dtype = dtype
            
            # 获取模型管理器，设置模型下载目录
            model_manager = get_model_manager()
            cache_dir = model_manager.get_models_dir() / "nllb"
            cache_dir.mkdir(parents=True, exist_ok=True)
            
            self.logger.info(f"模型缓存目录: {cache_dir}")
            self.logger.info("正在下载/加载模型（首次运行可能需要几分钟）...")
            
            # 加载tokenizer
            self.logger.info("加载tokenizer...")
            LocalTranslator._tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                cache_dir=str(cache_dir),
                trust_remote_code=True
            )
            
            # 加载模型
            self.logger.info("加载模型...")
            LocalTranslator._model = AutoModelForSeq2SeqLM.from_pretrained(
                self.model_name,
                cache_dir=str(cache_dir),
                trust_remote_code=True,
                torch_dtype=dtype
            )
            
            # 移动到设备
            LocalTranslator._model = LocalTranslator._model.to(device)
            LocalTranslator._model.eval()
            
            self.logger.info(f"✓ NLLB模型加载完成")
            self.logger.info(f"  设备: {device}")
            self.logger.info(f"  数据类型: {dtype}")
            self.logger.info("=" * 60)
            
            return True
            
        except ImportError as e:
            self.logger.error(f"未安装transformers库: {e}")
            self.logger.error("请运行: pip install transformers")
            return False
        except Exception as e:
            self.logger.error(f"加载NLLB模型失败: {e}")
            import traceback
            self.logger.exception("加载模型异常详情:")
            return False
    
    def translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        翻译文本
        
        Args:
            text: 要翻译的文本
            src_lang: 源语言（NLLB语言码，如 "zho_Hans"）
            tgt_lang: 目标语言（NLLB语言码，如 "eng_Latn"）
        
        Returns:
            翻译后的文本
        """
        if not text or not text.strip():
            return text
        
        # 确保模型已加载
        if LocalTranslator._model is None or LocalTranslator._tokenizer is None:
            if not self.load_model():
                raise RuntimeError("NLLB模型加载失败，无法进行本地翻译")
        
        try:
            # NLLB模型使用lang_code_to_id来获取语言码的token ID
            # 如果tokenizer有lang_code_to_id属性，使用它；否则尝试其他方法
            if hasattr(LocalTranslator._tokenizer, 'lang_code_to_id') and tgt_lang in LocalTranslator._tokenizer.lang_code_to_id:
                tgt_lang_id = LocalTranslator._tokenizer.lang_code_to_id[tgt_lang]
            else:
                # 备用方法：直接使用语言码作为token
                # NLLB的tokenizer应该支持语言码
                try:
                    tgt_lang_id = LocalTranslator._tokenizer.convert_tokens_to_ids(tgt_lang)
                except Exception:
                    # 如果都失败，抛出错误
                    raise ValueError(f"无法获取目标语言 '{tgt_lang}' 的token ID")
            
            # 编码输入文本
            inputs = LocalTranslator._tokenizer(
                text,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=512
            ).to(LocalTranslator._device)
            
            # 使用forced_bos_token_id指定目标语言
            with torch.no_grad():
                outputs = LocalTranslator._model.generate(
                    **inputs,
                    forced_bos_token_id=tgt_lang_id,
                    max_length=512,
                    num_beams=5,
                    early_stopping=True
                )
            
            # 解码翻译结果
            translated_text = LocalTranslator._tokenizer.decode(
                outputs[0],
                skip_special_tokens=True
            )
            
            return translated_text.strip()
            
        except Exception as e:
            self.logger.error(f"本地翻译失败: {e}")
            import traceback
            self.logger.exception("翻译异常详情:")
            raise RuntimeError(f"本地翻译失败: {e}")
    
    @staticmethod
    def get_supported_languages() -> dict:
        """获取支持的语言列表"""
        return NLLB_LANGUAGE_CODES.copy()
    
    @staticmethod
    def get_language_code(language_name: str) -> Optional[str]:
        """
        获取语言码
        
        Args:
            language_name: 语言名称（如 "中文简体"）
        
        Returns:
            语言码（如 "zho_Hans"），如果不存在返回None
        """
        return NLLB_LANGUAGE_CODES.get(language_name)
    
    @staticmethod
    def get_language_name(language_code: str) -> Optional[str]:
        """
        获取语言名称
        
        Args:
            language_code: 语言码（如 "zho_Hans"）
        
        Returns:
            语言名称（如 "中文简体"），如果不存在返回None
        """
        return NLLB_LANGUAGE_NAMES.get(language_code)

