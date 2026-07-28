"""Unit tests for automatic translation direction selection."""

from unittest.mock import patch

import pytest

from config.constants import TaskConfiguration
from prompts.refine_prompts import REFINE_TEXT_PROMPT
from prompts.translate_prompts import (
    TRANSLATE_EN_TO_ZH_PROMPT,
    TRANSLATE_ZH_TO_EN_PROMPT,
)
from utils import translation_handler


class TestTranslationDirection:
    @pytest.mark.parametrize("language", ["zh", "zh-cn", "zh-tw"])
    def test_confident_chinese_uses_zh_to_en_prompt(self, language):
        text = "这是一个足够长的中文测试句子"

        with patch("utils.translation_handler.detect", return_value=language):
            direction = translation_handler._determine_translation_direction(text)
            prompt = translation_handler.get_translation_prompt(text)

        assert direction["task_id"] == TaskConfiguration.TRANSLATE_ZH_TO_EN
        assert prompt == TRANSLATE_ZH_TO_EN_PROMPT

    def test_confident_english_uses_en_to_zh_prompt(self):
        text = "the quick update is ready and it is clear"

        with patch("utils.translation_handler.detect", return_value="en"):
            direction = translation_handler._determine_translation_direction(text)
            prompt = translation_handler.get_translation_prompt(text)

        assert direction["task_id"] == TaskConfiguration.TRANSLATE_EN_TO_ZH
        assert prompt == TRANSLATE_EN_TO_ZH_PROMPT

    def test_unsupported_language_uses_refine_prompt(self):
        with patch("utils.translation_handler.detect", return_value="fr"):
            direction = translation_handler._determine_translation_direction("bonjour")
            prompt = translation_handler.get_translation_prompt("bonjour")

        assert direction["task_id"] == TaskConfiguration.REFINE
        assert prompt == REFINE_TEXT_PROMPT

    @pytest.mark.parametrize(("language", "text"), [("zh", "x"), ("en", "hi")])
    def test_low_confidence_supported_language_uses_refine_prompt(self, language, text):
        with patch("utils.translation_handler.detect", return_value=language):
            direction = translation_handler._determine_translation_direction(text)
            prompt = translation_handler.get_translation_prompt(text)

        assert direction["task_id"] == TaskConfiguration.REFINE
        assert prompt == REFINE_TEXT_PROMPT


class TestDetectLanguageFallbacks:
    def test_langdetect_exception_returns_unknown(self):
        detection_error = translation_handler.LangDetectError("failed", 0)

        with patch(
            "utils.translation_handler.detect",
            side_effect=detection_error,
        ):
            assert translation_handler._detect_language("some text") == ("unknown", 0.0)

    def test_generic_exception_returns_unknown(self):
        with patch(
            "utils.translation_handler.detect",
            side_effect=RuntimeError("unexpected"),
        ):
            assert translation_handler._detect_language("some text") == ("unknown", 0.0)
