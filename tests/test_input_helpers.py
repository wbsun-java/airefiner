"""Unit tests for multiline console input."""

from unittest.mock import patch

from config.constants import MULTILINE_TERMINATOR
from utils.input_helpers import get_multiline_input


class TestGetMultilineInput:
    def test_joins_lines_until_terminator_and_strips_result(self):
        with patch(
            "builtins.input",
            side_effect=["  first line", "second line  ", MULTILINE_TERMINATOR],
        ):
            result = get_multiline_input("Enter text")

        assert result == "first line\nsecond line"

    def test_terminator_matching_is_case_insensitive(self):
        with patch(
            "builtins.input",
            side_effect=["one line", MULTILINE_TERMINATOR.upper(), "ignored"],
        ):
            result = get_multiline_input("Enter text")

        assert result == "one line"

    def test_eof_returns_lines_collected_so_far(self):
        with patch("builtins.input", side_effect=["first", "second", EOFError]):
            result = get_multiline_input("Enter text")

        assert result == "first\nsecond"
