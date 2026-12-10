"""
Translation Handler - Automatic language detection and translation.
"""

import re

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

from config.constants import LanguageSupport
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
_CHINESE_CODES = {'zh', 'zh-cn', 'zh-tw'}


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

    def detect_language(self, text: str) -> str:
        """Return a langdetect-style language code ('en', 'zh-cn', ...) or 'unknown'."""
        clean_text = text.strip()
        if not clean_text:
            return 'unknown'

        # Chinese mixed with English terms is often mislabelled 'en' by langdetect;
        # a clear share of CJK characters (without Japanese Kana / Korean Hangul) is
        # a more reliable signal.
        if (not _KANA_OR_HANGUL.search(clean_text)
                and self._cjk_ratio(clean_text) >= LanguageSupport.CJK_RATIO_THRESHOLD):
            self.logger.info("Detected language: zh via CJK ratio")
            return 'zh'

        if not detect:
            return 'unknown'

        try:
            detected_lang = detect(clean_text)
        except LangDetectError as e:
            self.logger.warning(f"Language detection failed: {e}")
            return 'unknown'
        except Exception as e:
            self.logger.error(f"Unexpected error in language detection: {e}")
            return 'unknown'
        self.logger.info(f"Detected language: {detected_lang}")
        return detected_lang

    def get_translation_prompt(self, text: str) -> str:
        """Chinese -> English, English -> Simplified Chinese, anything else -> refinement."""
        lang = self.detect_language(text)
        if lang in _CHINESE_CODES:
            self.logger.info("Auto-translation: Chinese -> English")
            return TRANSLATE_ZH_TO_EN_PROMPT
        if lang == 'en':
            self.logger.info("Auto-translation: English -> Simplified Chinese")
            return TRANSLATE_EN_TO_ZH_PROMPT
        self.logger.warning(f"Unsupported language '{lang}', falling back to text refinement")
        return REFINE_TEXT_PROMPT
