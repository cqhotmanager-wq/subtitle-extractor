"""
字幕处理模块
负责字幕时间轴优化、合并、格式化输出（SRT/ASS）
实现广播级字幕规范：不闪轴、不重叠、不碎句、不吃尾音
"""
from typing import List, Optional
from dataclasses import dataclass
from core.logger import get_logger



@dataclass
class SubtitleItem:
    """字幕条目"""
    index: int
    start: float  # 开始时间（秒）
    end: float    # 结束时间（秒）
    text: str     # 字幕文本


class SubtitleOptimizer:
    """字幕时间轴优化器（广播级标准）"""
    
    def __init__(self, min_duration: float = 0.8, max_duration: float = 6.0,
                 padding_start: float = 0.15, padding_end: float = 0.15,
                 merge_threshold: float = 0.1):
        """
        初始化优化器（广播级标准）
        
        Args:
            min_duration: 单条字幕最短显示时间（秒，广播级≥0.8秒）
            max_duration: 单条字幕最长显示时间（秒，广播级≤6秒）
            padding_start: 开始时间前移量（秒，防止吃首音，广播级约±0.15秒）
            padding_end: 结束时间后移量（秒，防止吃尾音，广播级约±0.15秒）
            merge_threshold: 合并阈值（秒，相邻字幕最小间隔≥0.1秒）
        """
        self.min_duration = min_duration
        self.max_duration = max_duration
        self.padding_start = padding_start
        self.padding_end = padding_end
        self.merge_threshold = merge_threshold
        self.logger = get_logger()
    
    def _safe_truncate_cjk(self, text: str, max_length: int) -> str:
        """
        安全截断CJK文本，确保不会截断到多字节字符中间
        注意：Python 3中字符串切片是按Unicode字符（码点）进行的，不会破坏字符
        但为了确保安全，这里添加额外的验证
        
        Args:
            text: 要截断的文本
            max_length: 最大长度（字符数）
        
        Returns:
            截断后的文本
        """
        if len(text) <= max_length:
            return text
        
        # Python 3中字符串切片是按Unicode字符进行的，不会破坏字符
        # 但为了确保安全，我们检查截断后的字符串
        truncated = text[:max_length]
        
        # 验证截断后的字符串是有效的Unicode字符串
        # 如果最后一个字符是代理对的一部分（surrogate pair），需要处理
        # 但Python 3内部使用UTF-16或UTF-32，字符串切片已经是安全的
        
        # 为了确保安全，检查字符串是否可以正常编码为UTF-8
        # 这可以捕获任何潜在的编码问题
        try:
            # 尝试编码为UTF-8，验证字符串完整性
            truncated.encode('utf-8', errors='strict')
            return truncated
        except (UnicodeEncodeError, UnicodeError):
            # 如果编码失败（理论上不应该发生），逐步缩短
            # 这种情况很少见，但为了安全起见保留此逻辑
            for i in range(max_length - 1, max(0, max_length - 10), -1):
                try:
                    test_truncated = text[:i]
                    test_truncated.encode('utf-8', errors='strict')
                    self.logger.warning(f"CJK截断调整: 从 {max_length} 调整为 {i} 字符")
                    return test_truncated
                except (UnicodeEncodeError, UnicodeError):
                    continue
            # 如果都失败，返回原始截断（理论上不应该发生）
            self.logger.warning(f"CJK截断警告: 无法安全截断，使用原始截断")
            return text[:max_length]
    
    def _remove_duplicates(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """
        移除重复字幕：过滤掉连续重复或高度相似的字幕
        
        Args:
            segments: 字幕片段列表
        
        Returns:
            去重后的字幕列表
        """
        if not segments:
            return []
        
        filtered = []
        prev_text = None
        prev_count = 0
        
        for seg in segments:
            # 清理文本（去除首尾空格）
            text = seg.text.strip()
            
            # 只过滤完全空白的文本，保留所有有内容的文本（即使只有标点）
            # 放宽过滤条件：只要文本不是完全空白就保留
            if not text or not text.strip():
                continue
            
            # 检查是否与前一条完全相同
            if text == prev_text:
                prev_count += 1
                # 如果连续重复超过5次，跳过（可能是噪音循环，提高阈值避免误过滤）
                if prev_count > 5:  # 从2提高到5
                    continue
                # 如果重复，合并时间范围
                if filtered:
                    filtered[-1].end = seg.end
                continue
            
            # 检查是否与前一条高度相似（更严格的阈值，避免过度合并）
            # 只有相似度极高（>0.98）且文本很短（<10字符）时才合并，避免误合并
            if prev_text and len(text) < 10 and len(prev_text) < 10:  # 从20降到10
                similarity = self._text_similarity(text, prev_text)
                if similarity > 0.98:  # 从0.95提高到0.98，更严格
                    # 高度相似，合并时间范围
                    if filtered:
                        filtered[-1].end = seg.end
                    continue
            
            # 新文本，添加
            prev_text = text
            prev_count = 1
            filtered.append(SubtitleItem(
                index=len(filtered) + 1,
                start=seg.start,
                end=seg.end,
                text=text
            ))
        
        return filtered
    
    def _remove_duplicates_loose(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """
        宽松的去重策略：只过滤完全重复的，不过滤相似内容
        """
        if not segments:
            return []
        
        filtered = []
        prev_text = None
        prev_count = 0
        
        for seg in segments:
            text = seg.text.strip()
            
            # 只过滤完全空白的文本
            if not text:
                continue
            
            # 只过滤完全相同的文本（连续重复超过10次才跳过）
            if text == prev_text:
                prev_count += 1
                # 如果连续重复超过10次，跳过（可能是噪音循环）
                if prev_count > 10:
                    continue
                # 如果重复，合并时间范围
                if filtered:
                    filtered[-1].end = seg.end
                continue
            
            # 新文本，添加
            prev_text = text
            prev_count = 1
            filtered.append(SubtitleItem(
                index=len(filtered) + 1,
                start=seg.start,
                end=seg.end,
                text=text
            ))
        
        return filtered
    
    def _remove_only_exact_duplicates(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """
        最宽松的去重策略：只过滤完全空白的和连续重复超过50次的
        几乎保留所有有效字幕
        """
        if not segments:
            return []
        
        filtered = []
        prev_text = None
        prev_count = 0
        
        for seg in segments:
            text = seg.text.strip()
            
            # 只过滤完全空白的文本
            if not text:
                continue
            
            # 只过滤连续重复超过50次的（非常宽松，几乎不过滤）
            if text == prev_text:
                prev_count += 1
                if prev_count > 50:  # 从20提高到50，更宽松
                    continue  # 只有连续重复超过50次才跳过
                # 即使重复，也保留（只合并时间范围，不跳过）
                if filtered:
                    filtered[-1].end = seg.end
                # 不添加重复的，只更新前一条的时间范围
                continue
            
            # 新文本，添加
            prev_text = text
            prev_count = 1
            filtered.append(SubtitleItem(
                index=len(filtered) + 1,
                start=seg.start,
                end=seg.end,
                text=text
            ))
        
        return filtered
    
    def _smart_split_segments(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """
        智能分句：将包含多个句子的字幕分开
        
        Args:
            segments: 字幕片段列表
        
        Returns:
            分句后的字幕列表
        """
        if not segments:
            return []
        
        split_segments = []
        
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            
            # 检查是否包含多个句子（通用多语言支持）
            # 支持：中文、日文、英文、韩文、法文、德文、西班牙文等
            sentence_endings = [
                '。', '.', '?', '!', '？', '！',  # 中日英
                '…', '…',  # 省略号
                '。', '．',  # 日文句号变体
            ]
            has_multiple_sentences = sum(1 for mark in sentence_endings if mark in text) > 1
            
            # 如果文本很长（>80字符）或包含多个句子，尝试按句子分割
            # 注意：识别阶段应该已经处理了，这里作为备用
            if len(text) > 80 or has_multiple_sentences:
                # 尝试按句号等分割（支持日文和中文）
                import re
                
                # 日文和中文的句子分割模式
                # 匹配：句号、问号、感叹号后跟空格或直接结尾
                # 也匹配日文常见的断句模式（如"。"、"？"等）
                split_pattern = r'([。.？！!？]+)\s*'
                parts = re.split(split_pattern, text)
                
                if len(parts) > 1:
                    # 有多个部分，尝试分开
                    sentences = []
                    current_sentence = ""
                    
                    for i, part in enumerate(parts):
                        current_sentence += part
                        # 如果遇到句子结束标记
                        if part.strip() in sentence_endings or (i < len(parts) - 1 and parts[i+1].strip() in sentence_endings):
                            sentence_text = current_sentence.strip()
                            # 只有当句子有实际内容（不只是标点）时才添加
                            text_without_punct = sentence_text.replace('。', '').replace('.', '').replace('？', '').replace('?', '').replace('！', '').replace('!', '').strip()
                            if sentence_text and len(text_without_punct) > 0:
                                sentences.append(sentence_text)
                            current_sentence = ""
                    
                    if current_sentence.strip():
                        sentence_text = current_sentence.strip()
                        text_without_punct = sentence_text.replace('。', '').replace('.', '').replace('？', '').replace('?', '').replace('！', '').replace('!', '').strip()
                        if len(text_without_punct) > 0:
                            sentences.append(sentence_text)
                    
                    # 如果成功分割成多个句子，且句子数量合理（2-8个）
                    # 过滤掉只有标点的句子
                    valid_sentences = [s for s in sentences if len(s.replace('。', '').replace('.', '').replace('？', '').replace('?', '').replace('！', '').replace('!', '').strip()) > 0]
                    
                    if len(valid_sentences) >= 2 and len(valid_sentences) <= 8:
                        # 平均分配时间
                        duration = seg.end - seg.start
                        time_per_sentence = duration / len(valid_sentences)
                        
                        for j, sentence in enumerate(valid_sentences):
                            if sentence and len(sentence.strip()) > 0:  # 跳过空句子
                                split_segments.append(SubtitleItem(
                                    index=len(split_segments) + 1,
                                    start=seg.start + j * time_per_sentence,
                                    end=seg.start + (j + 1) * time_per_sentence,
                                    text=sentence.strip()
                                ))
                        continue
                
                # 如果正则分割失败，尝试按空格和常见分隔符分割（通用处理）
                # 适用于英文、韩文等使用空格分隔的语言
                if ' ' in text and len(text.split()) > 4:
                    # 按空格分割，但只分割成2-3段
                    words = text.split()
                    if len(words) > 4:
                        # 尝试分成2段（避免过度分割）
                        mid_point = len(words) // 2
                        sentence1 = ' '.join(words[:mid_point])
                        sentence2 = ' '.join(words[mid_point:])
                        
                        if len(sentence1) > 15 and len(sentence2) > 15:
                            duration = seg.end - seg.start
                            split_segments.append(SubtitleItem(
                                index=len(split_segments) + 1,
                                start=seg.start,
                                end=seg.start + duration / 2,
                                text=sentence1
                            ))
                            split_segments.append(SubtitleItem(
                                index=len(split_segments) + 1,
                                start=seg.start + duration / 2,
                                end=seg.end,
                                text=sentence2
                            ))
                            continue
            
            # 不需要分割，直接添加
            split_segments.append(seg)
        
        return split_segments if split_segments else segments
    
    def _text_similarity(self, text1: str, text2: str) -> float:
        """
        计算两个文本的相似度（简单的字符匹配）
        
        Args:
            text1: 文本1
            text2: 文本2
        
        Returns:
            相似度 (0-1)
        """
        if not text1 or not text2:
            return 0.0
        
        # 完全匹配
        if text1 == text2:
            return 1.0
        
        # 简单的字符重叠度
        set1 = set(text1)
        set2 = set(text2)
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        
        if union == 0:
            return 0.0
        
        return intersection / union
    
    def truncate_long_subtitles_only(self, segments: List[SubtitleItem], 
                                     language: str = None) -> List[SubtitleItem]:
        """
        只截取过长的字幕，不做其他优化
        
        Args:
            segments: 原始字幕片段列表
            language: 语言代码（如 'zh', 'ja', 'ko', 'en' 等），用于确定截断长度
        
        Returns:
            截断后的字幕列表（保持原始时间戳）
        """
        if not segments:
            return []
        
        # 首先按开始时间排序，确保时间轴顺序正确
        segments = sorted(segments, key=lambda x: (x.start, x.end))
        
        # 根据语言类型截断过长字幕
        # 中文、日文、韩文：>100字符截断为100字符
        # 其他语言：>300字符截断为300字符
        cjk_languages = ['zh', 'ja', 'ko', 'zh-cn', 'zh-tw', 'zh-hans', 'zh-hant', 'japanese', 'chinese', 'korean']
        is_cjk = False
        detected_language = "未知"
        
        if language:
            language_lower = language.lower()
            is_cjk = any(lang in language_lower for lang in cjk_languages)
            detected_language = language
        
        max_length = 100 if is_cjk else 300
        lang_desc = "中文/日文/韩文" if is_cjk else "其他语言"
        
        self.logger.info(f"字幕长度限制: {lang_desc}，最大长度={max_length}字符（检测语言: {detected_language}）")
        
        truncated_count = 0
        truncated_examples = []
        
        result = []
        for seg in segments:
            # 创建副本，避免修改原始数据
            new_seg = SubtitleItem(
                index=seg.index,
                start=seg.start,
                end=seg.end,
                text=seg.text
            )
            
            text = seg.text.strip()
            original_length = len(text)
            if original_length > max_length:
                original_text = text
                
                # 对于CJK语言，使用安全截断方法确保不会破坏多字节字符
                if is_cjk:
                    new_seg.text = self._safe_truncate_cjk(text, max_length)
                else:
                    # 其他语言直接截断
                    new_seg.text = text[:max_length]
                
                truncated_count += 1
                
                # 记录前5个截断示例
                if len(truncated_examples) < 5:
                    truncated_examples.append({
                        'index': seg.index,
                        'original_length': original_length,
                        'truncated_length': len(new_seg.text),
                        'truncated_text': new_seg.text,
                        'original_preview': original_text[:50] + ('...' if len(original_text) > 50 else '')
                    })
            
            result.append(new_seg)
        
        if truncated_count > 0:
            self.logger.info(f"截断 {truncated_count} 条长度超过{max_length}字符的字幕（{lang_desc}）")
            if truncated_examples:
                self.logger.info("截断示例（前5条）:")
                for ex in truncated_examples:
                    self.logger.info(
                        f"  [{ex['index']}] 长度 {ex['original_length']} -> {ex['truncated_length']}: "
                        f"'{ex['original_preview']}' -> '{ex['truncated_text'][:50]}{'...' if len(ex['truncated_text']) > 50 else ''}'"
                    )
            print(f"截断 {truncated_count} 条长度超过{max_length}字符的字幕（{lang_desc}）")
        
        return result
    
    def optimize_segments(self, segments: List[SubtitleItem], 
                         total_duration: float, language: str = None) -> List[SubtitleItem]:
        """
        优化字幕时间轴
        
        1. 根据语言截断过长字幕（中文/日文/韩文>30字符，其他>300字符）
        2. 修正首尾截断（padding）
        3. 限制最短/最长显示时间
        4. 合并过短间隔
        5. 确保不重叠
        
        Args:
            segments: 原始字幕片段列表
            total_duration: 视频总时长（秒）
            language: 语言代码（如 'zh', 'ja', 'ko', 'en' 等），用于确定截断长度
        
        Returns:
            优化后的字幕列表
        """
        if not segments:
            return []
        
        # 首先按开始时间排序，确保时间轴顺序正确
        segments = sorted(segments, key=lambda x: (x.start, x.end))
        
        # 0. 根据语言类型截断过长字幕
        # 中文、日文、韩文：>100字符截断为100字符（注意双字节字符，要成对截取）
        # 其他语言：>300字符截断为300字符
        cjk_languages = ['zh', 'ja', 'ko', 'zh-cn', 'zh-tw', 'zh-hans', 'zh-hant', 'japanese', 'chinese', 'korean']
        is_cjk = False
        detected_language = "未知"
        
        if language:
            language_lower = language.lower()
            is_cjk = any(lang in language_lower for lang in cjk_languages)
            detected_language = language
        
        max_length = 100 if is_cjk else 300
        lang_desc = "中文/日文/韩文" if is_cjk else "其他语言"
        
        self.logger.info(f"字幕长度限制: {lang_desc}，最大长度={max_length}字符（检测语言: {detected_language}）")
        
        truncated_count = 0
        truncated_examples = []
        
        for seg in segments:
            text = seg.text.strip()
            original_length = len(text)
            if original_length > max_length:
                original_text = text
                
                # 对于CJK语言，使用安全截断方法确保不会破坏多字节字符
                if is_cjk:
                    seg.text = self._safe_truncate_cjk(text, max_length)
                else:
                    # 其他语言直接截断
                    seg.text = text[:max_length]
                
                truncated_count += 1
                
                # 记录前5个截断示例
                if len(truncated_examples) < 5:
                    truncated_examples.append({
                        'index': seg.index,
                        'original_length': original_length,
                        'truncated_length': len(seg.text),
                        'truncated_text': seg.text,
                        'original_preview': original_text[:50] + ('...' if len(original_text) > 50 else '')
                    })
        
        if truncated_count > 0:
            self.logger.info(f"截断 {truncated_count} 条长度超过{max_length}字符的字幕（{lang_desc}）")
            if truncated_examples:
                self.logger.info("截断示例（前5条）:")
                for ex in truncated_examples:
                    self.logger.info(
                        f"  [{ex['index']}] 长度 {ex['original_length']} -> {ex['truncated_length']}: "
                        f"'{ex['original_preview']}' -> '{ex['truncated_text'][:50]}{'...' if len(ex['truncated_text']) > 50 else ''}'"
                    )
            print(f"截断 {truncated_count} 条长度超过{max_length}字符的字幕（{lang_desc}）")
        
        if not segments:
            return []
        
        # 0.5. 智能分句：将包含多个句子的长字幕分开（作为备用，识别阶段已处理）
        # 只在识别阶段未正确处理时才使用
        # 注意：如果识别阶段已经分割得很好，这里可能不需要再次分割
        # segments = self._smart_split_segments(segments)  # 暂时禁用，避免过度分割
        
        optimized = []
        
        for i, seg in enumerate(segments):
            # 1. 保持原始时间戳，只做最小调整
            start = seg.start
            end = seg.end
            
            # 轻微调整防止吃首尾音（更保守的调整）
            start = max(0, start - self.padding_start)
            end = min(total_duration, end + self.padding_end)
            
            # 2. 确保最小显示时长（但尽量保持原始时间戳）
            duration = end - start
            if duration < self.min_duration:
                # 尽量保持开始时间，只扩展结束时间
                end = min(total_duration, start + self.min_duration)
                # 如果无法扩展结束时间，则调整开始时间
                if end >= total_duration:
                    start = max(0, end - self.min_duration)
            
            # 3. 限制最大显示时长和文本长度
            if duration > self.max_duration:
                # 保持开始时间，缩短结束时间
                end = start + self.max_duration
            
            # 检查文本长度，如果文本过长，即使间隔短也不合并
            text_length = len(seg.text)
            if text_length > 100:  # 文本过长，强制分开
                # 确保不合并长文本
                pass
            
            # 4. 检查与前一条的重叠（更精确的处理）
            if optimized:
                prev = optimized[-1]
                if start < prev.end:
                    # 有重叠，调整前一条的结束时间到当前开始时间之前
                    gap = 0.03  # 留30ms间隙
                    prev.end = max(prev.start + self.min_duration, start - gap)
                    # 如果前一条时长过短，考虑合并
                    if prev.end - prev.start < self.min_duration * 0.8:
                        # 合并到当前条，但保持原始时间范围
                        start = min(prev.start, start)
                        end = max(prev.end, end)
                        seg.text = prev.text + " " + seg.text
                        optimized.pop()
            
            # 5. 检查是否需要合并（更严格的合并条件）
            if optimized:
                prev = optimized[-1]
                gap = start - prev.end
                
                # 合并条件（非常严格，避免过度合并导致时间轴错乱）：
                # 1. 间隔极短（<0.03秒）
                # 2. 前一条文本很短（<20字符）且当前文本很短（<20字符）
                # 3. 前一条没有明显的句子结束标记（包括日语的"、"）
                # 4. 合并后的总长度不超过40字符（避免长句子合并）
                # 5. 前一条文本不是以句子结束标记结尾
                should_merge = False
                if 0 < gap < 0.03 and prev.text != seg.text:  # 间隔必须极短（<30ms）
                    prev_text_len = len(prev.text)
                    curr_text_len = len(seg.text)
                    combined_len = prev_text_len + curr_text_len + 1  # +1 for space
                    
                    # 检查是否有句子结束标记（包括日语的顿号"、"）
                    sentence_endings = ['。', '.', '?', '!', '？', '！', '…', '、']
                    prev_has_end = any(prev.text.rstrip().endswith(mark) for mark in sentence_endings)
                    curr_starts_with_end = any(seg.text.lstrip().startswith(mark) for mark in sentence_endings)
                    
                    # 非常严格的合并条件（避免时间轴错乱）：
                    # - 间隔极短（<20ms，而不是30ms）
                    # - 前一条文本很短（<15字符）且当前文本很短（<15字符）
                    # - 前一条没有明显的句子结束标记
                    # - 合并后总长度不超过30字符（避免长句子合并）
                    # - 当前文本不是以句子开始标记开头
                    if (prev_text_len < 15 and curr_text_len < 15 and 
                        combined_len < 30 and 
                        not prev_has_end and 
                        not curr_starts_with_end and
                        gap < 0.02):  # 从30ms降到20ms，更严格
                        should_merge = True
                
                if should_merge:
                    # 合并到前一条，保持时间范围
                    prev.end = max(prev.end, end)
                    prev.text = prev.text + " " + seg.text
                    continue
            
            # 检查文本是否有实际内容（不只是标点符号）
            text_without_punct = seg.text.replace('。', '').replace('.', '').replace('？', '').replace('?', '').replace('！', '').replace('!', '').replace('…', '').strip()
            if not text_without_punct:
                # 如果只有标点符号，尝试合并到前一条
                if optimized:
                    optimized[-1].end = end
                    continue
            
            # 创建新条目
            optimized.append(SubtitleItem(
                index=len(optimized) + 1,
                start=start,
                end=end,
                text=seg.text
            ))
        
        # 6. 最终检查：确保所有条目不重叠且符合时长要求
        # 再次按时间排序，确保顺序正确
        optimized = sorted(optimized, key=lambda x: (x.start, x.end))
        
        final = []
        
        for i, seg in enumerate(optimized):
            start = seg.start
            end = seg.end
            text = seg.text.strip()
            
            # 跳过空文本或只有标点符号的文本
            text_without_punct = text.replace('。', '').replace('.', '').replace('？', '').replace('?', '').replace('！', '').replace('!', '').replace('…', '').strip()
            if not text or not text_without_punct:
                # 如果只有标点，尝试合并到前一条
                if final:
                    final[-1].end = max(final[-1].end, end)
                continue
            
            # 确保不重叠（更精确的处理）
            if final:
                prev = final[-1]
                if start < prev.end:
                    # 如果重叠很小（<50ms），调整当前开始时间
                    if start < prev.end - 0.05:
                        start = prev.end + 0.03  # 留30ms间隙
                    else:
                        # 重叠很小，只微调
                        start = prev.end + 0.01
            
            # 确保最小时长（但尽量保持原始时间戳）
            duration = end - start
            if duration < self.min_duration:
                # 优先扩展结束时间
                new_end = start + self.min_duration
                if new_end <= total_duration:
                    end = new_end
                else:
                    # 无法扩展结束时间，调整开始时间
                    end = min(end, total_duration)
                    start = max(0, end - self.min_duration)
            
            # 确保不超过总时长
            if start >= total_duration:
                break
            
            end = min(end, total_duration)
            
            # 确保时长有效
            if end <= start:
                continue
            
            # 确保不超过最大时长
            if end - start > self.max_duration:
                end = start + self.max_duration
            
            final.append(SubtitleItem(
                index=len(final) + 1,
                start=start,
                end=end,
                text=text
            ))
        
        # 最终确保按时间排序
        final = sorted(final, key=lambda x: (x.start, x.end))
        
        # 重新分配索引，确保索引连续
        for i, seg in enumerate(final):
            seg.index = i + 1
        
        return final
    
    def merge_sentences(self, segments: List[SubtitleItem]) -> List[SubtitleItem]:
        """
        合并碎句：将过短的字幕合并成完整句子
        
        Args:
            segments: 字幕片段列表
        
        Returns:
            合并后的字幕列表
        """
        if not segments:
            return []
        
        # 首先按开始时间排序，确保时间轴顺序正确
        segments = sorted(segments, key=lambda x: (x.start, x.end))
        
        merged = []
        current_text = []
        current_start = segments[0].start
        current_end = segments[0].end
        
        for seg in segments:
            duration = seg.end - seg.start
            text_length = len(seg.text)
            
            # 如果当前字幕很短，尝试合并
            if duration < 1.0 or text_length < 10:
                current_text.append(seg.text)
                current_end = seg.end
            else:
                # 保存之前合并的内容
                if current_text:
                    merged.append(SubtitleItem(
                        index=len(merged) + 1,
                        start=current_start,
                        end=current_end,
                        text=" ".join(current_text)
                    ))
                    current_text = []
                
                # 添加当前字幕
                merged.append(SubtitleItem(
                    index=len(merged) + 1,
                    start=seg.start,
                    end=seg.end,
                    text=seg.text
                ))
                current_start = seg.start
                current_end = seg.end
        
        # 处理最后合并的内容
        if current_text:
            merged.append(SubtitleItem(
                index=len(merged) + 1,
                start=current_start,
                end=current_end,
                text=" ".join(current_text)
            ))
        
        result = merged if merged else segments
        
        # 最终确保按时间排序
        result = sorted(result, key=lambda x: (x.start, x.end))
        
        # 重新分配索引，确保索引连续
        for i, seg in enumerate(result):
            seg.index = i + 1
        
        return result


class SubtitleWriter:
    """字幕文件写入器"""
    
    @staticmethod
    def time_to_srt_timestamp(seconds: float) -> str:
        """将秒数转换为 SRT 时间戳格式 (HH:MM:SS,mmm)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
    
    @staticmethod
    def time_to_ass_timestamp(seconds: float) -> str:
        """将秒数转换为 ASS 时间戳格式 (H:MM:SS.mm)"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        centis = int((seconds % 1) * 100)
        return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"
    
    @staticmethod
    def write_srt(subtitles: List[SubtitleItem], output_path: str):
        """
        写入 SRT 字幕文件
        
        Args:
            subtitles: 字幕列表
            output_path: 输出文件路径
        """
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in subtitles:
                start_time = SubtitleWriter.time_to_srt_timestamp(item.start)
                end_time = SubtitleWriter.time_to_srt_timestamp(item.end)
                f.write(f"{item.index}\n")
                f.write(f"{start_time} --> {end_time}\n")
                f.write(f"{item.text}\n")
                f.write("\n")
    
    @staticmethod
    def write_ass(subtitles: List[SubtitleItem], output_path: str,
                 title: str = "Subtitle", style: str = "Default"):
        """
        写入 ASS 字幕文件
        
        Args:
            subtitles: 字幕列表
            output_path: 输出文件路径
            title: 字幕标题
            style: 样式名称
        """
        with open(output_path, 'w', encoding='utf-8') as f:
            # ASS 文件头
            f.write("[Script Info]\n")
            f.write(f"Title: {title}\n")
            f.write("ScriptType: v4.00+\n")
            f.write("\n")
            
            f.write("[V4+ Styles]\n")
            f.write("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n")
            f.write(f"Style: {style},Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,10,10,10,1\n")
            f.write("\n")
            
            f.write("[Events]\n")
            f.write("Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
            
            # 写入字幕条目
            for item in subtitles:
                start_time = SubtitleWriter.time_to_ass_timestamp(item.start)
                end_time = SubtitleWriter.time_to_ass_timestamp(item.end)
                # 转义特殊字符
                text = item.text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")
                f.write(f"Dialogue: 0,{start_time},{end_time},{style},,0,0,0,,{text}\n")

