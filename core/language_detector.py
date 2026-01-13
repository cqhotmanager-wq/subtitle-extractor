"""
语言检测模块
自动检测字幕文本的语言类型
"""
import re
from typing import Optional
from core.logger import get_logger
from core.local_translator import NLLB_LANGUAGE_CODES


class LanguageDetector:
    """语言检测器"""
    
    # 语言特征模式
    CJK_PATTERNS = {
        "中文简体": re.compile(r'[\u4e00-\u9fff]'),  # 中文字符
        "中文繁体": re.compile(r'[\u4e00-\u9fff]'),  # 中文字符（简繁需要更复杂的检测）
        "日文": re.compile(r'[\u3040-\u309f\u30a0-\u30ff]'),  # 平假名和片假名
        "韩文": re.compile(r'[\uac00-\ud7af]'),  # 韩文字符
    }
    
    # 常见语言的关键词（用于辅助检测）
    LANGUAGE_KEYWORDS = {
        "英文": ["the", "and", "is", "are", "was", "were", "this", "that", "with", "from"],
        "西班牙文": ["el", "la", "de", "que", "y", "en", "un", "es", "se", "no"],
        "葡萄牙文": ["o", "a", "de", "que", "e", "do", "da", "em", "um", "uma"],
        "意大利文": ["il", "la", "di", "che", "e", "un", "una", "in", "per", "con"],
        "法文": ["le", "de", "et", "à", "un", "il", "être", "et", "en", "avoir"],
        "德文": ["der", "die", "und", "in", "den", "von", "zu", "das", "mit", "sich"],
        "俄文": ["и", "в", "не", "что", "он", "на", "я", "с", "со", "как"],
    }
    
    def __init__(self):
        self.logger = get_logger()
    
    def detect_from_text(self, text: str) -> Optional[str]:
        """
        从文本检测语言
        
        Args:
            text: 要检测的文本
        
        Returns:
            检测到的语言名称（NLLB语言名称），如果无法检测返回None
        """
        if not text or not text.strip():
            return None
        
        # 统计各种字符类型的数量
        cjk_counts = {}
        for lang_name, pattern in self.CJK_PATTERNS.items():
            matches = pattern.findall(text)
            cjk_counts[lang_name] = len(matches)
        
        # 检测CJK语言
        total_cjk_chars = sum(cjk_counts.values())
        if total_cjk_chars > 0:
            # 如果CJK字符占比超过30%，认为是CJK语言
            cjk_ratio = total_cjk_chars / len(text)
            if cjk_ratio > 0.3:
                # 找出最多的CJK字符类型
                max_lang = max(cjk_counts.items(), key=lambda x: x[1])
                if max_lang[1] > 0:
                    detected_lang = max_lang[0]
                    self.logger.info(f"检测到CJK语言: {detected_lang} (CJK字符数: {max_lang[1]}, 占比: {cjk_ratio:.2%})")
                    return detected_lang
        
        # 检测其他语言（基于关键词）
        text_lower = text.lower()
        lang_scores = {}
        
        for lang_name, keywords in self.LANGUAGE_KEYWORDS.items():
            score = sum(1 for keyword in keywords if keyword in text_lower)
            if score > 0:
                lang_scores[lang_name] = score
        
        if lang_scores:
            # 找出得分最高的语言
            max_lang = max(lang_scores.items(), key=lambda x: x[1])
            # 如果关键词匹配数超过阈值，认为是该语言
            if max_lang[1] >= 2:  # 至少匹配2个关键词
                detected_lang = max_lang[0]
                self.logger.info(f"检测到语言: {detected_lang} (关键词匹配数: {max_lang[1]})")
                return detected_lang
        
        # 如果无法检测，返回None
        self.logger.warning(f"无法检测文本语言，文本预览: {text[:50]}...")
        return None
    
    def detect_from_subtitles(self, subtitles: list) -> Optional[str]:
        """
        从字幕列表检测语言（使用前几条字幕）
        
        Args:
            subtitles: 字幕列表（SubtitleItem对象或包含text字段的对象）
        
        Returns:
            检测到的语言名称（NLLB语言名称），如果无法检测返回None
        """
        if not subtitles:
            return None
        
        # 收集前10条字幕的文本
        sample_texts = []
        for subtitle in subtitles[:10]:
            if hasattr(subtitle, 'text'):
                text = subtitle.text
            elif isinstance(subtitle, dict):
                text = subtitle.get('text', '')
            else:
                text = str(subtitle)
            
            if text and text.strip():
                sample_texts.append(text.strip())
        
        if not sample_texts:
            return None
        
        # 合并文本进行检测
        combined_text = ' '.join(sample_texts)
        
        return self.detect_from_text(combined_text)
    
    @staticmethod
    def map_to_nllb_language(detected_lang_code: Optional[str]) -> Optional[str]:
        """
        将检测到的语言代码映射到NLLB语言名称
        
        Args:
            detected_lang_code: 检测到的语言代码（如 "zh", "en", "ja"）
        
        Returns:
            NLLB语言名称（如 "中文简体", "英文", "日文"），如果无法映射返回None
        """
        if not detected_lang_code:
            return None
        
        lang_code_lower = detected_lang_code.lower()
        
        # 映射表：从常见语言代码到NLLB语言名称
        lang_code_map = {
            "zh": "中文简体",
            "zh-cn": "中文简体",
            "zh-hans": "中文简体",
            "zh-tw": "中文繁体",
            "zh-hant": "中文繁体",
            "chinese": "中文简体",
            "ja": "日文",
            "japanese": "日文",
            "ko": "韩文",
            "korean": "韩文",
            "en": "英文",
            "english": "英文",
            "es": "西班牙文",
            "spanish": "西班牙文",
            "pt": "葡萄牙文",
            "portuguese": "葡萄牙文",
            "it": "意大利文",
            "italian": "意大利文",
            "fr": "法文",
            "french": "法文",
            "de": "德文",
            "german": "德文",
            "ru": "俄文",
            "russian": "俄文",
        }
        
        # 直接匹配
        if lang_code_lower in lang_code_map:
            return lang_code_map[lang_code_lower]
        
        # 部分匹配
        for code, lang_name in lang_code_map.items():
            if code in lang_code_lower or lang_code_lower in code:
                return lang_name
        
        return None

