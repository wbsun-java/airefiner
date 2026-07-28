"""Unit tests for the console interface selection helpers."""

from unittest.mock import patch

import pytest

from ui.console_interface import ConsoleInterface


@pytest.fixture
def console():
    return ConsoleInterface()


class TestGroupModelsByProvider:
    def test_groups_and_sorts_provider_and_model_names(self, console):
        available = [
            "xai/grok-120",
            "openai/gpt-4o",
            "anthropic/claude-sonnet-4",
            "xai/grok-20",
        ]

        grouped = console._group_models_by_provider(available)

        assert list(grouped) == ["Anthropic", "Openai", "xAI"]
        assert grouped["xAI"] == [
            ("xai/grok-20", "grok-20"),
            ("xai/grok-120", "grok-120"),
        ]


class TestSelectModel:
    def test_valid_number_returns_matching_model_key(self, console):
        with patch("builtins.input", return_value="2"):
            result = console.select_model(["openai/gpt-4o", "xai/grok-3"])

        assert result == "xai/grok-3"

    def test_zero_returns_exit(self, console):
        with patch("builtins.input", return_value="0"):
            assert console.select_model(["openai/gpt-4o"]) == "exit"

    def test_invalid_choice_returns_none(self, console):
        with patch("builtins.input", return_value="99"):
            assert console.select_model(["openai/gpt-4o"]) is None


class TestSelectTask:
    @pytest.fixture
    def tasks(self):
        return {
            "1": {"id": "refine", "name": "Refine"},
            "2": {"id": "translate", "name": "Translate"},
        }

    def test_valid_choice_returns_task_dict(self, console, tasks):
        with patch("builtins.input", return_value="2"):
            assert console.select_task(tasks) == tasks["2"]

    def test_zero_returns_none(self, console, tasks):
        with patch("builtins.input", return_value="0"):
            assert console.select_task(tasks) is None

    def test_invalid_choice_returns_none(self, console, tasks):
        with patch("builtins.input", return_value="x"):
            assert console.select_task(tasks) is None


class TestGetRefineChoice:
    @pytest.mark.parametrize(
        ("choice", "expected"),
        [("1", True), ("2", False), ("", False)],
    )
    def test_expected_choices_do_not_warn(self, console, choice, expected):
        with patch("builtins.input", return_value=choice), \
             patch.object(console, "display_status") as mock_status:
            result = console.get_refine_choice()

        assert result is expected
        mock_status.assert_not_called()

    def test_invalid_choice_warns_and_returns_false(self, console):
        with patch("builtins.input", return_value="x"), \
             patch.object(console, "display_status") as mock_status:
            result = console.get_refine_choice()

        assert result is False
        mock_status.assert_called_once_with(
            "Invalid choice, returning to main menu.", "warning"
        )
