"""
Translation Handler - Automatic language detection and translation.
"""

import re
from typing import Any, Dict

try:
    from langdetect import DetectorFactory, detect
    from langdetect.lang_detect_exception import LangDetectException

    # langdetect is non-deterministic unless seeded; fix it so identical input
    # always routes the same way.
    DetectorFactory.seed = 0
    LangDetectError = LangDetectException
except ImportError:
    detect = None
    LangDetectError = Exception

from config.constants import LanguageSupport, TaskConfiguration
from prompts.refine_prompts import REFINE_TEXT_PROMPT
from prompts.translate_prompts import TRANSLATE_EN_TO_ZH_PROMPT, TRANSLATE_ZH_TO_EN_PROMPT
from utils.logger import LoggerMixin

# Non-CJK alphabetic/script words (Latin, Cyrillic, Arabic, etc.) used as the
# denominator alongside CJK ideographs so mixed-script text isn't misread as Chinese.
_NON_CJK_WORD = re.compile(r'[^\W\d_\u4e00-\u9fff]+')
# A standalone run of 1-3 CJK ideographs (not touching letters, digits or other
# ideographs), e.g. the name in "Call 张伟 tomorrow". It counts as one word, not one
# unit per character, so a Chinese name cannot tip a short English sentence to 'zh'.
_STANDALONE_CJK_RUN = re.compile(r'(?<!\w)[\u4e00-\u9fff]{1,3}(?!\w)')
# Japanese Kana and Korean Hangul: text containing these is not Chinese even when it
# also includes shared Kanji/Hanja code points in 0x4E00–0x9FFF.
_KANA_OR_HANGUL = re.compile(r'[\u3040-\u30ff\uac00-\ud7af]')


class TranslationHandler(LoggerMixin):
    """Handles automatic language detection and translation between English and Chinese."""

    @staticmethod
    def _cjk_ratio(text: str) -> float:
        """
        Share of Chinese content. Each CJK ideograph and each non-CJK word counts as
        one unit (a Chinese character carries roughly a word's worth of meaning),
        except that a standalone run of 1-3 ideographs (typically a name, as in
        "Call 张伟 tomorrow") counts as a single unit.
        """
        low, high = LanguageSupport.CHINESE_UNICODE_RANGE
        cjk = sum(1 for c in text if low <= ord(c) <= high)
        for run in _STANDALONE_CJK_RUN.findall(text):
            cjk -= len(run) - 1
        non_cjk_words = len(_NON_CJK_WORD.findall(text))
        total = cjk + non_cjk_words
        return cjk / total if total else 0.0

    def detect_language(self, text: str) -> tuple:
        clean_text = text.strip()
        if not clean_text:
            return 'unknown', 0.0

        # Chinese mixed with English terms is often mislabelled 'en' by langdetect;
        # a clear share of CJK characters (without Japanese Kana / Korean Hangul) is
        # a more reliable signal.
        if (not _KANA_OR_HANGUL.search(clean_text)
                and self._cjk_ratio(clean_text) >= LanguageSupport.CJK_RATIO_THRESHOLD):
            confidence = self._calculate_confidence(clean_text, 'zh')
            self.logger.info(f"Detected language: zh via CJK ratio (confidence: {confidence:.2f})")
            return 'zh', confidence

        if not detect:
            return 'unknown', 0.0

        try:
            detected_lang = detect(clean_text)
            confidence = self._calculate_confidence(clean_text, detected_lang)
            self.logger.info(f"Detected language: {detected_lang} (confidence: {confidence:.2f})")
            return detected_lang, confidence
        except LangDetectError as e:
            self.logger.warning(f"Language detection failed: {e}")
            return 'unknown', 0.0
        except Exception as e:
            self.logger.error(f"Unexpected error in language detection: {e}")
            return 'unknown', 0.0

    def _calculate_confidence(self, text: str, detected_lang: str) -> float:
        base_confidence = LanguageSupport.BASE_CONFIDENCE
        length_bonus = min(len(text) / LanguageSupport.LENGTH_DIVISOR, LanguageSupport.MAX_LENGTH_BONUS)
        pattern_bonus = 0.0

        if detected_lang in ['zh', 'zh-cn', 'zh-tw']:
            chinese_range = LanguageSupport.CHINESE_UNICODE_RANGE
            chinese_chars = sum(1 for c in text if chinese_range[0] <= ord(c) <= chinese_range[1])
            pattern_bonus = min(chinese_chars / len(text), LanguageSupport.MAX_PATTERN_BONUS)
        elif detected_lang == 'en':
            text_words = set(text.lower().split())
            english_words = set(LanguageSupport.COMMON_ENGLISH_WORDS)
            match_count = len(text_words.intersection(english_words))
            pattern_bonus = min(match_count / 10, LanguageSupport.MAX_PATTERN_BONUS)

        return min(base_confidence + length_bonus + pattern_bonus, 1.0)

    def _determine_translation_direction(self, text: str) -> Dict[str, Any]:
        detected_lang, confidence = self.detect_language(text)

        if detected_lang in ['zh', 'zh-cn', 'zh-tw']:
            self.logger.info("Auto-translation: Chinese -> English")
            return {
                'source_language': 'Chinese',
                'target_language': 'English',
                'task_id': TaskConfiguration.TRANSLATE_ZH_TO_EN,
                'prompt': TRANSLATE_ZH_TO_EN_PROMPT,
            }
        elif detected_lang == 'en':
            self.logger.info("Auto-translation: English -> Simplified Chinese")
            return {
                'source_language': 'English',
                'target_language': 'Simplified Chinese',
                'task_id': TaskConfiguration.TRANSLATE_EN_TO_ZH,
                'prompt': TRANSLATE_EN_TO_ZH_PROMPT,
            }
        else:
            self.logger.warning(f"Unsupported language '{detected_lang}', falling back to text refinement")
            return {
                'source_language': f'Unknown ({detected_lang})',
                'target_language': 'Refined Text',
                'task_id': TaskConfiguration.REFINE,
                'prompt': REFINE_TEXT_PROMPT,
            }

    def get_translation_prompt(self, text: str) -> str:
        direction = self._determine_translation_direction(text)
        self.logger.info(
            f"Translation: {direction['source_language']} -> {direction['target_language']}, "
            f"task: {direction['task_id']}"
        )
        return direction['prompt']
