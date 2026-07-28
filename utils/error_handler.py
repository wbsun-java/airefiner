"""
Centralized error handling for the AIRefiner project.
"""

from typing import Optional

from utils.logger import error as log_error, warning as log_warning, debug as log_debug

try:
    from google.api_core.exceptions import ResourceExhausted
except ImportError:
    ResourceExhausted = None


class AIRefinerError(Exception):
    """Application error whose message is already a complete, user-facing description."""

    def __init__(self, message: str, original_error: Optional[Exception] = None):
        super().__init__(message)
        self.message = message
        self.original_error = original_error


def _get_user_friendly_message(error: Exception) -> str:
    if isinstance(error, AIRefinerError):
        return error.message

    if ResourceExhausted and isinstance(error, ResourceExhausted):
        return "Google API quota exceeded. Please wait and try again, or select a different model."

    if "429" in str(error) or "rate_limit_exceeded" in str(error).lower():
        return "API rate limit or quota exceeded. Please wait and try again, or select a different model."

    return f"An unexpected error occurred: {str(error)}"


def handle_error(error: Exception, context: str = "") -> str:
    log_message = f"{context}: {error}" if context else str(error)

    if isinstance(error, AIRefinerError):
        log_error(log_message)
        if error.original_error:
            log_debug("Original exception:", exc_info=error.original_error)
    else:
        log_warning(log_message)

    return _get_user_friendly_message(error)
