"""
Tests for CLI console grouping labels and the post-result menu flow.
"""

from unittest.mock import Mock, patch

import pytest

from main import AIRefinerApp
from ui.console_interface import ConsoleInterface


class TestProviderGrouping:
    def test_groups_use_shared_provider_labels(self):
        grouped = ConsoleInterface()._group_models_by_provider(
            ["xai/grok-4.7", "openai/gpt-5", "anthropic/Claude Opus 5.5"]
        )
        assert list(grouped.keys()) == ["Anthropic", "OpenAI", "xAI"]


@pytest.mark.parametrize("menu_input", ["0", EOFError], ids=["exit-choice", "closed-input"])
def test_exit_from_model_menu(menu_input):
    app = AIRefinerApp()
    app.app_manager._models = {"openai/gpt-5": Mock()}

    with patch("builtins.input", side_effect=[menu_input, KeyboardInterrupt]) as mock_input:
        app._main_loop()

    mock_input.assert_called_once_with("Enter choice: ")
    app.app_manager._models["openai/gpt-5"].assert_not_called()


class TestRefineChoice:
    def test_choice_mapping(self):
        ui = ConsoleInterface()
        for typed, expected in [("1", "improve"), ("2", "new"), ("3", "menu"), ("", "menu"), ("x", "menu")]:
            with patch("builtins.input", return_value=typed):
                assert ui.get_refine_choice() == expected


class TestImproveFlow:
    def _app_with_result(self):
        app = AIRefinerApp()
        app.app_manager.selected_model = "openai/gpt-5"
        app.app_manager.selected_task = {"id": "refine", "name": "Refine Text"}
        app.app_manager.last_result = "first draft"
        app.app_manager.last_result_task_id = "refine"
        app.app_manager.process_text = Mock(return_value="second draft")
        return app

    def test_improve_reuses_previous_result_without_asking_again(self):
        app = self._app_with_result()
        with patch("builtins.input", return_value="1") as mock_input:
            assert app._handle_post_processing() is True
        assert mock_input.call_count == 1  # only the options menu

        with patch("builtins.input") as mock_input, patch("builtins.print"):
            app._handle_text_processing()
        mock_input.assert_not_called()
        app.app_manager.process_text.assert_called_once_with("first draft")

    def test_new_text_keeps_selection_and_prompts_for_input(self):
        app = self._app_with_result()
        with patch("builtins.input", return_value="2"):
            assert app._handle_post_processing() is True

        with patch("ui.console_interface.input_helpers.get_multiline_input", return_value="fresh text"), \
                patch("builtins.print"):
            app._handle_text_processing()
        app.app_manager.process_text.assert_called_once_with("fresh text")

    def test_menu_choice_resets(self):
        app = self._app_with_result()
        with patch("builtins.input", return_value="3"):
            assert app._handle_post_processing() is False

    def test_cancelled_new_text_returns_false_without_processing(self):
        app = self._app_with_result()
        with patch("builtins.input", return_value="2"):
            assert app._handle_post_processing() is True

        with patch("ui.console_interface.input_helpers.get_multiline_input", return_value=""):
            assert app._handle_text_processing() is False
        app.app_manager.process_text.assert_not_called()
