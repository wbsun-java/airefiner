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

    def test_mixed_chinese_with_english_terms_routes_zh_to_en(self):
        handler = TranslationHandler()
        # langdetect would be consulted only if the CJK check failed; make it say 'en'
        with patch("utils.translation_handler.detect", return_value="en") as mock_detect:
            prompt = handler.get_translation_prompt("请review一下这个proposal和budget，谢谢")
        assert prompt == TRANSLATE_ZH_TO_EN_PROMPT
        mock_detect.assert_not_called()

    def test_english_with_a_few_chinese_chars_uses_langdetect(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="en") as mock_detect:
            prompt = handler.get_translation_prompt(
                "Please send the quarterly report to the 北京 office by Friday."
            )
        assert prompt == TRANSLATE_EN_TO_ZH_PROMPT
        mock_detect.assert_called_once()

    def test_real_detection_is_deterministic(self):
        handler = TranslationHandler()
        results = {handler.detect_language("ok sure thanks")[0] for _ in range(10)}
        assert len(results) == 1

    def test_japanese_with_kanji_does_not_route_as_chinese(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="ja") as mock_detect:
            prompt = handler.get_translation_prompt("会議の資料を確認してください")
        assert prompt == REFINE_TEXT_PROMPT
        mock_detect.assert_called_once()

    def test_korean_with_hanja_does_not_route_as_chinese(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="ko") as mock_detect:
            prompt = handler.get_translation_prompt("한국어 會議 테스트")
        assert prompt == REFINE_TEXT_PROMPT
        mock_detect.assert_called_once()

    def test_non_latin_text_with_single_cjk_char_uses_langdetect(self):
        handler = TranslationHandler()
        with patch("utils.translation_handler.detect", return_value="ru") as mock_detect:
            prompt = handler.get_translation_prompt("Привет мир 一")
        assert prompt == REFINE_TEXT_PROMPT
        mock_detect.assert_called_once()
