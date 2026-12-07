"""
Unit tests for TranslationHandler language detection and prompt routing.
"""

from unittest.mock import patch

from prompts.refine_prompts import REFINE_TEXT_PROMPT
from prompts.translate_prompts import TRANSLATE_EN_TO_ZH_PROMPT, TRANSLATE_ZH_TO_EN_PROMPT
from utils.translation_handler import TranslationHandler


class TestTranslationHandler:
    def test_english_routes_to_en_to_zh_prompt(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="en"):
            prompt = handler.get_translation_prompt("Please review the attached proposal.")
        assert prompt == TRANSLATE_EN_TO_ZH_PROMPT

    def test_chinese_routes_to_zh_to_en_prompt(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="zh-cn"):
            prompt = handler.get_translation_prompt("请查收附件中的项目方案。")
        assert prompt == TRANSLATE_ZH_TO_EN_PROMPT

    def test_unsupported_language_falls_back_to_refine_prompt(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="fr"):
            prompt = handler.get_translation_prompt("Bonjour le monde")
        assert prompt == REFINE_TEXT_PROMPT

    def test_empty_text_returns_unknown_and_falls_back(self):
        handler = TranslationHandler()
        lang, confidence = handler.detect_language("   ")
        assert lang == "unknown"
        assert confidence == 0.0
        assert handler.get_translation_prompt("   ") == REFINE_TEXT_PROMPT

    def test_confidence_stays_bounded(self):
        handler = TranslationHandler()
        score = handler._calculate_confidence(
            "the and to of a in is it you that " * 20, "en"
        )
        assert 0.7 <= score <= 1.0
