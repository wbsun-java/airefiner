"""
Unit tests for error handling system.
"""

from unittest.mock import patch

from utils.error_handler import (
    AIRefinerError,
    _get_user_friendly_message,
    handle_error,
)


class TestAIRefinerError:
    def test_defaults(self):
        error = AIRefinerError("Test error")

        assert str(error) == "Test error"
        assert error.message == "Test error"
        assert error.original_error is None

    def test_with_original_error(self):
        original = ValueError("Original error")
        error = AIRefinerError("Test error", original)

        assert error.original_error is original


class TestUserFriendlyMessage:
    def test_airefiner_error_returns_message_verbatim(self):
        error = AIRefinerError("Complete user-facing message")

        assert _get_user_friendly_message(error) == "Complete user-facing message"

    def test_rate_limit_status_code(self):
        result = _get_user_friendly_message(RuntimeError("HTTP 429"))

        assert "API rate limit or quota exceeded" in result

    def test_rate_limit_error_name(self):
        result = _get_user_friendly_message(RuntimeError("RATE_LIMIT_EXCEEDED"))

        assert "API rate limit or quota exceeded" in result

    def test_generic_fallback(self):
        result = _get_user_friendly_message(ValueError("Standard error"))

        assert result == "An unexpected error occurred: Standard error"

    def test_resource_exhausted(self):
        class FakeResourceExhausted(Exception):
            pass

        with patch("utils.error_handler.ResourceExhausted", FakeResourceExhausted):
            result = _get_user_friendly_message(FakeResourceExhausted())

        assert "Google API quota exceeded" in result


class TestHandleError:
    def test_airefiner_error_logs_at_error_level(self):
        error = AIRefinerError("Processing failed")

        with patch("utils.error_handler.log_error") as mock_error:
            result = handle_error(error, "test context")

        mock_error.assert_called_once_with("test context: Processing failed")
        assert result == "Processing failed"

    def test_other_exception_logs_at_warning_level(self):
        error = ValueError("Standard error")

        with patch("utils.error_handler.log_warning") as mock_warning:
            result = handle_error(error, "test context")

        mock_warning.assert_called_once_with("test context: Standard error")
        assert result == "An unexpected error occurred: Standard error"
