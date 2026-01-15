"""
字幕翻译模块 - 使用 LangChain 调用大模型进行翻译
支持本地翻译（NLLB）和在线翻译（LLM）
"""
import os
from typing import List, Optional

from core.subtitle import SubtitleItem
from core.logger import get_logger
from core.local_translator import LocalTranslator, NLLB_LANGUAGE_CODES

# 全局 translator 实例缓存，避免重复初始化 LLM
_translator_cache = {}
_local_translator_instance = None


class SubtitleTranslator:
    """字幕翻译器，使用 LangChain 调用大模型"""
    
    def __init__(self, api_key: str = "", base_url: str = "", 
                 model_name: str = "gpt-3.5-turbo", temperature: float = 0.3):
        """
        初始化翻译器
        
        Args:
            api_key: API密钥
            base_url: API基础URL（如OpenAI兼容接口）
            model_name: 模型名称
            temperature: 温度参数（0-1）
        """
        self.logger = get_logger()
        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name
        self.temperature = temperature
        self.llm = None
    
    def _load_config(self, config_path: str = "config.json"):
        """从配置文件加载设置（已废弃，使用ConfigManager）"""
        # 保留此方法以兼容旧代码，但实际使用ConfigManager
        try:
            from core.config_manager import get_config_manager
            config_manager = get_config_manager()
            llm_config = config_manager.get_llm_config()
            self.api_key = llm_config.get("api_key", self.api_key)
            self.base_url = llm_config.get("base_url", self.base_url)
            self.model_name = llm_config.get("model_name", self.model_name)
            self.temperature = llm_config.get("temperature", self.temperature)
        except Exception as e:
            print(f"加载配置失败: {e}")
    
    def _save_config(self, config_path: str = "config.json"):
        """保存配置到文件（已废弃，使用ConfigManager）"""
        # 保留此方法以兼容旧代码，但实际使用ConfigManager
        try:
            from core.config_manager import get_config_manager
            config_manager = get_config_manager()
            config_manager.set_llm_config(
                api_key=self.api_key,
                base_url=self.base_url,
                model_name=self.model_name,
                temperature=self.temperature
            )
        except Exception as e:
            print(f"保存配置失败: {e}")
    
    def _init_llm(self):
        """初始化LangChain LLM"""
        try:
            from langchain_openai import ChatOpenAI
            from langchain_core.messages import HumanMessage, SystemMessage
            
            self.logger.info("=" * 60)
            self.logger.info("开始初始化LLM")
            self.logger.info(f"  模型名称: {self.model_name}")
            self.logger.info(f"  温度参数: {self.temperature}")
            self.logger.info(f"  Base URL: {self.base_url if self.base_url else '默认OpenAI API'}")
            self.logger.info(f"  API Key: {'已设置' if self.api_key else '未设置'}")
            
            # 设置环境变量
            if self.api_key:
                os.environ["OPENAI_API_KEY"] = self.api_key
                self.logger.debug("已设置 OPENAI_API_KEY 环境变量")
            
            # 创建LLM实例
            # 新版本langchain-openai使用model而不是model_name
            # 使用base_url和api_key参数
            llm_kwargs = {
                "model": self.model_name,  # 新版本使用model参数
                "temperature": self.temperature,
            }
            
            if self.base_url:
                # 自定义API地址
                llm_kwargs["base_url"] = self.base_url
                llm_kwargs["api_key"] = self.api_key
                self.logger.info(f"  使用自定义API地址: {self.base_url}")
            elif self.api_key:
                # 如果提供了API key但没有base_url，使用默认OpenAI API
                llm_kwargs["api_key"] = self.api_key
                self.logger.info("  使用默认OpenAI API")
            else:
                self.logger.warning("  警告: 未提供API密钥")
            
            self.logger.debug(f"LLM参数: {llm_kwargs}")
            self.llm = ChatOpenAI(**llm_kwargs)
            self.logger.info("LLM初始化成功")
            self.logger.info("=" * 60)
            
            return True
        except ImportError as e:
            self.logger.error(f"导入错误: {e}")
            raise RuntimeError(f"未安装 langchain，请运行: pip install langchain>=1.0.0 langchain-openai>=0.1.0 langchain-core>=0.2.0\n错误详情: {e}")
        except Exception as e:
            self.logger.error(f"初始化LLM失败: {e}")
            import traceback
            self.logger.exception("初始化LLM异常详情:")
            raise RuntimeError(f"初始化LLM失败: {e}")
    
    def translate(self, subtitles: List[SubtitleItem], target_language: str = "中文",
                  batch_size: int = 10) -> List[SubtitleItem]:
        """
        翻译字幕列表
        
        Args:
            subtitles: 字幕列表
            target_language: 目标语言
            batch_size: 批处理大小（合并多条字幕一起翻译）
        
        Returns:
            翻译后的字幕列表（时间轴不变）
        """
        if not subtitles:
            self.logger.warning("翻译失败: 字幕列表为空")
            return []
        
        # 初始化LLM
        if self.llm is None:
            self.logger.info("正在初始化LLM...")
            self._init_llm()
            self.logger.info("LLM初始化完成")
        
        # 批处理翻译
        total_batches = (len(subtitles) + batch_size - 1) // batch_size
        self.logger.info(f"开始批处理翻译，共 {len(subtitles)} 条字幕，分 {total_batches} 批处理")
        
        translated = []
        for i in range(0, len(subtitles), batch_size):
            batch_num = i // batch_size + 1
            batch = subtitles[i:i+batch_size]
            self.logger.info(f"正在翻译第 {batch_num}/{total_batches} 批（{len(batch)} 条字幕）...")
            translated_batch = self._translate_batch(batch, target_language)
            translated.extend(translated_batch)
            self.logger.info(f"第 {batch_num}/{total_batches} 批翻译完成")
        
        self.logger.info(f"所有批次翻译完成，共翻译 {len(translated)} 条字幕")
        return translated
    
    def _translate_batch(self, batch: List[SubtitleItem], target_language: str) -> List[SubtitleItem]:
        """翻译一批字幕"""
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            
            # 构建翻译提示
            texts = [seg.text for seg in batch]
            text_block = "\n".join([f"{i+1}. {text}" for i, text in enumerate(texts)])
            
            system_prompt = f"""你是一名专业的字幕翻译员。请将以下字幕翻译成{target_language}。
要求：
1. 保持字幕的原始语气和风格
2. 翻译要自然流畅，符合目标语言习惯
3. 保持编号格式
4. 只返回翻译结果，不要添加其他说明"""
            
            user_prompt = f"请翻译以下字幕：\n\n{text_block}"
            
            self.logger.debug(f"发送翻译请求，批次大小: {len(batch)}")
            
            # 调用LLM
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]
            response = self.llm.invoke(messages)
            
            self.logger.debug(f"收到翻译响应")
            
            # 解析翻译结果
            translated_text = response.content.strip()
            translated_lines = translated_text.split('\n')
            
            self.logger.debug(f"解析翻译结果，原始响应行数: {len(translated_lines)}, 期望行数: {len(batch)}")
            
            # 创建翻译后的字幕
            translated_items = []
            for i, seg in enumerate(batch):
                # 尝试从翻译结果中提取对应行的文本
                if i < len(translated_lines):
                    # 移除编号（如 "1. "）
                    translated_text = translated_lines[i].strip()
                    if translated_text and (translated_text[0].isdigit() or translated_text.startswith('.')):
                        translated_text = translated_text.split('.', 1)[-1].strip()
                else:
                    # 如果翻译结果不足，使用原文
                    translated_text = seg.text
                    self.logger.warning(f"翻译结果行数不足（第{i+1}条），使用原文: {seg.text}")
                
                translated_items.append(SubtitleItem(
                    index=seg.index,
                    start=seg.start,
                    end=seg.end,
                    text=translated_text
                ))
            
            self.logger.debug(f"批次翻译完成，成功翻译 {len(translated_items)} 条字幕")
            return translated_items
            
        except Exception as e:
            # 翻译失败，返回原文
            self.logger.error(f"翻译失败: {e}，返回原文")
            self.logger.exception("翻译异常详情:")
            return batch
    
    def translate_text(self, text: str, target_language: str = "中文") -> str:
        """
        翻译单段文本（在线翻译）
        
        Args:
            text: 要翻译的文本
            target_language: 目标语言
        
        Returns:
            翻译后的文本
        """
        if not text:
            return text
        
        # 初始化LLM
        if self.llm is None:
            self._init_llm()
        
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            
            system_prompt = f"""你是一名专业的电影译制人员。首先对原语言的电影字幕进行修复，修正语法错误，剔除不规范的语句，剔除不符合上下文的语句，然后请将以下电影字幕翻译成{target_language}。
要求翻译自然流畅，符合目标语言习惯，要掌握对话的上下文语义。"""
            
            user_prompt = f"请翻译：{text}"
            
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]
            response = self.llm.invoke(messages)
            return response.content.strip()
            
        except Exception as e:
            print(f"翻译失败: {e}")
            return text
    
    def online_translate(self, text: str, src_lang: str, tgt_lang: str) -> str:
        """
        在线翻译（使用LLM）
        
        Args:
            text: 要翻译的文本
            src_lang: 源语言（显示名称，如 "中文简体"）
            tgt_lang: 目标语言（显示名称，如 "英文"）
        
        Returns:
            翻译后的文本
        """
        if not text or not text.strip():
            self.logger.debug("文本为空，直接返回")
            return text
        
        self.logger.debug(f"开始在线翻译")
        self.logger.debug(f"  源语言: {src_lang}")
        self.logger.debug(f"  目标语言: {tgt_lang}")
        self.logger.debug(f"  原文: {text[:100]}{'...' if len(text) > 100 else ''}")
        
        # 初始化LLM
        if self.llm is None:
            self.logger.info("LLM未初始化，开始初始化...")
            self._init_llm()
        else:
            self.logger.debug("LLM已初始化，复用现有实例")
        
        try:
            from langchain_core.messages import HumanMessage
            
            # 构建翻译提示（只输出翻译结果，不添加解释）
            prompt = f"请将以下文本从 {src_lang} 翻译为 {tgt_lang}，只输出翻译结果：\n{text}"
            self.logger.debug(f"翻译提示: {prompt[:200]}{'...' if len(prompt) > 200 else ''}")
            
            messages = [HumanMessage(content=prompt)]
            self.logger.debug("正在调用LLM...")
            response = self.llm.invoke(messages)
            self.logger.debug("LLM调用成功")
            
            if not hasattr(response, 'content'):
                self.logger.error(f"LLM响应格式异常: {type(response)}")
                self.logger.error(f"响应内容: {response}")
                raise RuntimeError(f"LLM响应格式异常: 缺少content属性")
            
            translated_text = response.content.strip()
            self.logger.debug(f"原始响应: {translated_text[:200]}{'...' if len(translated_text) > 200 else ''}")
            
            # 清理可能的额外说明
            # 如果响应包含"翻译结果："等前缀，移除它们
            prefixes = ["翻译结果：", "翻译：", "Translation:", "Translated text:"]
            for prefix in prefixes:
                if translated_text.startswith(prefix):
                    translated_text = translated_text[len(prefix):].strip()
                    self.logger.debug(f"移除前缀 '{prefix}'")
            
            self.logger.debug(f"翻译结果: {translated_text[:100]}{'...' if len(translated_text) > 100 else ''}")
            self.logger.info(f"翻译成功: {text[:50]}... -> {translated_text[:50]}...")
            
            return translated_text
            
        except Exception as e:
            self.logger.error(f"在线翻译失败: {e}")
            import traceback
            self.logger.exception("在线翻译异常详情:")
            self.logger.error(f"  原文: {text}")
            self.logger.error(f"  源语言: {src_lang}")
            self.logger.error(f"  目标语言: {tgt_lang}")
            raise RuntimeError(f"在线翻译失败: {e}")


def local_translate(text: str, src_lang: str, tgt_lang: str) -> str:
    """
    本地翻译（使用NLLB模型）
    
    Args:
        text: 要翻译的文本
        src_lang: 源语言（显示名称，如 "中文简体"）
        tgt_lang: 目标语言（显示名称，如 "英文"）
    
    Returns:
        翻译后的文本
    """
    # 使用全局实例避免重复创建
    global _local_translator_instance
    if _local_translator_instance is None:
        _local_translator_instance = LocalTranslator()
    
    translator = _local_translator_instance
    
    # 获取语言码
    src_code = LocalTranslator.get_language_code(src_lang)
    tgt_code = LocalTranslator.get_language_code(tgt_lang)
    
    if not src_code:
        raise ValueError(f"不支持的源语言: {src_lang}")
    if not tgt_code:
        raise ValueError(f"不支持的目标语言: {tgt_lang}")
    
    return translator.translate(text, src_code, tgt_code)


def local_translate_batch(texts: List[str], src_lang: str, tgt_lang: str, 
                         context_window: int = 2) -> List[str]:
    """
    本地批量翻译（使用NLLB模型，提供上下文以提高准确度）
    
    Args:
        texts: 要翻译的文本列表
        src_lang: 源语言（显示名称，如 "中文简体"）
        tgt_lang: 目标语言（显示名称，如 "英文"）
        context_window: 上下文窗口大小（前后各包含几条字幕作为上下文）
    
    Returns:
        翻译后的文本列表
    """
    # 使用全局实例避免重复创建
    global _local_translator_instance
    if _local_translator_instance is None:
        _local_translator_instance = LocalTranslator()
    
    translator = _local_translator_instance
    
    # 获取语言码
    src_code = LocalTranslator.get_language_code(src_lang)
    tgt_code = LocalTranslator.get_language_code(tgt_lang)
    
    if not src_code:
        raise ValueError(f"不支持的源语言: {src_lang}")
    if not tgt_code:
        raise ValueError(f"不支持的目标语言: {tgt_lang}")
    
    return translator.translate_batch(texts, src_code, tgt_code, context_window)


def online_translate(text: str, src_lang: str, tgt_lang: str,
                    api_key: str = "", base_url: str = "",
                    model_name: str = "gpt-3.5-turbo", temperature: float = 0.3) -> str:
    """
    在线翻译（使用LLM）
    
    Args:
        text: 要翻译的文本
        src_lang: 源语言（显示名称，如 "中文简体"）
        tgt_lang: 目标语言（显示名称，如 "英文"）
        api_key: API密钥
        base_url: API基础URL
        model_name: 模型名称
        temperature: 温度参数
    
    Returns:
        翻译后的文本
    """
    logger = get_logger()
    logger.debug(f"online_translate 函数调用")
    logger.debug(f"  参数: src_lang={src_lang}, tgt_lang={tgt_lang}, model={model_name}")
    logger.debug(f"  base_url={base_url}, api_key={'已设置' if api_key else '未设置'}")
    
    # 使用缓存避免重复创建 translator 实例
    cache_key = (api_key, base_url, model_name, temperature)
    if cache_key not in _translator_cache:
        logger.debug("创建新的 translator 实例")
        _translator_cache[cache_key] = SubtitleTranslator(
            api_key=api_key,
            base_url=base_url,
            model_name=model_name,
            temperature=temperature
        )
    else:
        logger.debug("复用缓存的 translator 实例")
    
    translator = _translator_cache[cache_key]
    try:
        result = translator.online_translate(text, src_lang, tgt_lang)
        logger.debug(f"online_translate 返回结果: {result[:100] if result else 'None'}")
        return result
    except Exception as e:
        logger.error(f"online_translate 函数内部异常: {e}")
        raise


def translate(text: str, src_lang: str, tgt_lang: str, mode: str = "online",
              api_key: str = "", base_url: str = "",
              model_name: str = "gpt-3.5-turbo", temperature: float = 0.3) -> str:
    """
    统一翻译接口
    
    Args:
        text: 要翻译的文本
        src_lang: 源语言（显示名称，如 "中文简体"）
        tgt_lang: 目标语言（显示名称，如 "英文"）
        mode: 翻译模式，"local" 或 "online"
        api_key: API密钥（仅在线翻译需要）
        base_url: API基础URL（仅在线翻译需要）
        model_name: 模型名称（仅在线翻译需要）
        temperature: 温度参数（仅在线翻译需要）
    
    Returns:
        翻译后的文本
    
    Raises:
        RuntimeError: 翻译失败时抛出异常
    """
    logger = get_logger()
    logger.debug(f"translate 函数调用")
    logger.debug(f"  模式: {mode}")
    logger.debug(f"  源语言: {src_lang}, 目标语言: {tgt_lang}")
    logger.debug(f"  文本长度: {len(text)} 字符")
    logger.debug(f"  文本预览: {text[:100]}{'...' if len(text) > 100 else ''}")
    
    if mode == "local":
        try:
            return local_translate(text, src_lang, tgt_lang)
        except Exception as e:
            # 本地翻译失败，尝试降级到在线翻译
            logger = get_logger()
            logger.warning(f"本地翻译失败，尝试降级到在线翻译: {e}")
            
            # 如果没有提供API密钥，尝试从配置管理器获取
            if not api_key:
                try:
                    from core.config_manager import get_config_manager
                    config_manager = get_config_manager()
                    llm_config = config_manager.get_llm_config()
                    api_key = llm_config.get("api_key", "")
                    base_url = llm_config.get("base_url", base_url)
                    model_name = llm_config.get("model_name", model_name)
                    temperature = llm_config.get("temperature", temperature)
                    logger.info("从配置管理器获取LLM配置用于降级翻译")
                except Exception as config_error:
                    logger.warning(f"无法从配置管理器获取LLM配置: {config_error}")
            
            if api_key:
                try:
                    return online_translate(text, src_lang, tgt_lang, api_key, base_url, model_name, temperature)
                except Exception as e2:
                    raise RuntimeError(f"本地翻译失败，在线翻译也失败: {e2}")
            else:
                raise RuntimeError(f"本地翻译失败，且未配置在线翻译API密钥: {e}")
    elif mode == "online":
        logger.debug("使用在线翻译模式")
        if not api_key:
            logger.error("在线翻译需要配置API密钥，但未提供")
            raise RuntimeError("在线翻译需要配置API密钥")
        logger.debug(f"调用 online_translate，参数: api_key={'已设置' if api_key else '未设置'}, base_url={base_url}, model={model_name}")
        try:
            result = online_translate(text, src_lang, tgt_lang, api_key, base_url, model_name, temperature)
            logger.debug(f"translate 函数返回结果: {result[:100] if result else 'None'}")
            return result
        except Exception as e:
            logger.error(f"translate 函数中 online_translate 调用失败: {e}")
            raise
    else:
        logger.error(f"不支持的翻译模式: {mode}")
        raise ValueError(f"不支持的翻译模式: {mode}，必须是 'local' 或 'online'")

