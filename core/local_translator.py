"""
本地翻译模块 - 使用 HuggingFace NLLB 模型进行翻译
"""
import re
import torch
from typing import Optional, List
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
    
    def translate_batch(self, texts: List[str], src_lang: str, tgt_lang: str, 
                       batch_size: int = 3) -> List[str]:
        """
        批量翻译文本列表，分段提交以提高准确度
        
        Args:
            texts: 要翻译的文本列表
            src_lang: 源语言（NLLB语言码，如 "zho_Hans"）
            tgt_lang: 目标语言（NLLB语言码，如 "eng_Latn"）
            batch_size: 每批处理的字幕数量（默认3条，提供上下文但不过多）
        
        Returns:
            翻译后的文本列表
        """
        if not texts:
            return []
        
        # 确保模型已加载
        if LocalTranslator._model is None or LocalTranslator._tokenizer is None:
            if not self.load_model():
                raise RuntimeError("NLLB模型加载失败，无法进行本地翻译")
        
        # 获取目标语言token ID
        try:
            if hasattr(LocalTranslator._tokenizer, 'lang_code_to_id') and tgt_lang in LocalTranslator._tokenizer.lang_code_to_id:
                tgt_lang_id = LocalTranslator._tokenizer.lang_code_to_id[tgt_lang]
            else:
                tgt_lang_id = LocalTranslator._tokenizer.convert_tokens_to_ids(tgt_lang)
        except Exception:
            raise ValueError(f"无法获取目标语言 '{tgt_lang}' 的token ID")
        
        translated_results = []
        total = len(texts)
        
        self.logger.info(f"开始分段批量翻译，共 {total} 条字幕，每批 {batch_size} 条")
        
        # 分段处理：每次处理 batch_size 条字幕
        # 每批内部有上下文，批与批之间不重叠，避免重复翻译
        i = 0
        batch_num = 0
        while i < total:
            batch_num += 1
            # 确定当前批次的结束位置
            end_idx = min(i + batch_size, total)
            batch_texts = texts[i:end_idx]
            
            # 过滤空文本，但保留空文本的位置信息
            valid_batch_texts = []
            valid_positions = []  # 记录有效文本在批次中的位置
            
            for j, t in enumerate(batch_texts):
                if t and t.strip():
                    valid_batch_texts.append(t.strip())
                    valid_positions.append(j)
            
            if not valid_batch_texts:
                # 如果整批都是空文本，直接添加空结果
                translated_results.extend([""] * len(batch_texts))
                i = end_idx
                continue
            
            try:
                # 将批次文本合并，用换行符分隔
                combined_text = "\n".join(valid_batch_texts)
                
                # 限制最大长度，避免超出模型限制
                max_length = 512  # 使用较小的长度，确保翻译质量
                if len(combined_text) > max_length:
                    # 如果文本太长，只处理前几条
                    truncated_texts = []
                    truncated_positions = []
                    current_length = 0
                    for idx, t in enumerate(valid_batch_texts):
                        if current_length + len(t) + 1 <= max_length:
                            truncated_texts.append(t)
                            truncated_positions.append(valid_positions[idx])
                            current_length += len(t) + 1
                        else:
                            break
                    if truncated_texts:
                        combined_text = "\n".join(truncated_texts)
                        valid_positions = truncated_positions
                    else:
                        # 如果第一条就太长，只取第一条
                        combined_text = valid_batch_texts[0][:max_length]
                        valid_positions = [valid_positions[0]]
                
                self.logger.debug(f"翻译批次 {batch_num}: 第 {i+1}-{end_idx} 条，共 {len(valid_batch_texts)} 条有效文本")
                
                # 编码输入文本
                inputs = LocalTranslator._tokenizer(
                    combined_text,
                    return_tensors="pt",
                    padding=True,
                    truncation=True,
                    max_length=max_length
                ).to(LocalTranslator._device)
                
                # 使用forced_bos_token_id指定目标语言
                with torch.no_grad():
                    outputs = LocalTranslator._model.generate(
                        **inputs,
                        forced_bos_token_id=tgt_lang_id,
                        max_length=max_length,
                        num_beams=5,
                        early_stopping=True
                    )
                
                # 解码翻译结果
                translated_combined = LocalTranslator._tokenizer.decode(
                    outputs[0],
                    skip_special_tokens=True
                ).strip()
                
                # 按行分割翻译结果（尝试多种方式）
                translated_lines = [line.strip() for line in translated_combined.split('\n') if line.strip()]
                
                # 如果行数不匹配，尝试其他分割方式
                expected_lines = len(valid_batch_texts)
                actual_lines = len(translated_lines)
                
                if actual_lines != expected_lines:
                    self.logger.debug(
                        f"批次 {batch_num}: 翻译结果行数不匹配 "
                        f"(期望 {expected_lines} 行，实际 {actual_lines} 行)"
                    )
                    
                    # 如果只有一行但期望多行，尝试按句号等分割
                    if actual_lines == 1 and expected_lines > 1:
                        # 尝试按句号、问号、感叹号分割
                        # 匹配句号、问号、感叹号后跟空格或换行
                        sentences = re.split(r'([.!?。！？]\s*)', translated_combined)
                        # 重新组合句子
                        new_lines = []
                        current_sentence = ""
                        for part in sentences:
                            current_sentence += part
                            if part.strip() and part.strip()[-1] in '.!?。！？':
                                new_lines.append(current_sentence.strip())
                                current_sentence = ""
                        if current_sentence.strip():
                            new_lines.append(current_sentence.strip())
                        
                        if len(new_lines) >= expected_lines:
                            translated_lines = new_lines[:expected_lines]
                            self.logger.debug(f"按句子分割成功，得到 {len(translated_lines)} 行")
                        elif len(new_lines) > 0:
                            # 如果分割后行数还是不够，至少使用分割的结果
                            translated_lines = new_lines
                            self.logger.debug(f"按句子分割得到 {len(translated_lines)} 行（少于期望）")
                    
                    # 如果行数多于期望，只取前N行
                    elif actual_lines > expected_lines:
                        translated_lines = translated_lines[:expected_lines]
                        self.logger.debug(f"翻译结果行数过多，只取前 {expected_lines} 行")
                
                # 将翻译结果映射回原始批次
                batch_results = [""] * len(batch_texts)
                
                # 如果翻译结果仍然不足，尝试逐条翻译缺失的部分
                if len(translated_lines) < len(valid_positions):
                    self.logger.warning(
                        f"批次 {batch_num}: 翻译结果不足 "
                        f"(期望 {len(valid_positions)} 条，实际 {len(translated_lines)} 条)，"
                        f"将逐条翻译缺失部分"
                    )
                    
                    # 先分配已有的翻译结果
                    for pos_idx, pos in enumerate(valid_positions):
                        if pos_idx < len(translated_lines):
                            batch_results[pos] = translated_lines[pos_idx]
                    
                    # 对缺失的部分逐条翻译
                    for pos_idx, pos in enumerate(valid_positions):
                        if pos_idx >= len(translated_lines):
                            try:
                                # 逐条翻译缺失的文本
                                single_text = batch_texts[pos]
                                single_inputs = LocalTranslator._tokenizer(
                                    single_text,
                                    return_tensors="pt",
                                    padding=True,
                                    truncation=True,
                                    max_length=max_length
                                ).to(LocalTranslator._device)
                                
                                with torch.no_grad():
                                    single_outputs = LocalTranslator._model.generate(
                                        **single_inputs,
                                        forced_bos_token_id=tgt_lang_id,
                                        max_length=max_length,
                                        num_beams=5,
                                        early_stopping=True
                                    )
                                
                                single_translated = LocalTranslator._tokenizer.decode(
                                    single_outputs[0],
                                    skip_special_tokens=True
                                ).strip()
                                
                                batch_results[pos] = single_translated
                                self.logger.debug(f"第 {i+pos+1} 条逐条翻译成功")
                                
                            except Exception as e:
                                self.logger.warning(f"第 {i+pos+1} 条逐条翻译失败: {e}，使用原文")
                                batch_results[pos] = batch_texts[pos]
                else:
                    # 翻译结果充足，正常分配
                    for pos_idx, pos in enumerate(valid_positions):
                        if pos_idx < len(translated_lines):
                            batch_results[pos] = translated_lines[pos_idx]
                        else:
                            # 理论上不应该到这里，但为了安全起见
                            self.logger.warning(f"第 {i+pos+1} 条翻译结果缺失，使用原文")
                            batch_results[pos] = batch_texts[pos]
                
                translated_results.extend(batch_results)
                
                # 记录进度
                if batch_num % 10 == 0:
                    self.logger.info(f"已处理 {end_idx}/{total} 条字幕 ({batch_num} 批)")
                
            except Exception as e:
                self.logger.error(f"批次 {batch_num} 翻译失败: {e}")
                import traceback
                self.logger.exception(f"批次翻译异常详情:")
                # 翻译失败，使用原文
                translated_results.extend(batch_texts)
            
            # 移动到下一批（不重叠）
            i = end_idx
        
        self.logger.info(f"分段批量翻译完成，成功翻译 {len(translated_results)}/{total} 条")
        return translated_results
    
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

