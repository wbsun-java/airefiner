"""
Centralized error handling for the AIRefiner project.
"""

import threading
import time
from typing import Any, Callable, Optional

from utils.logger import LoggerMixin


class AIRefinerError(Exception):
    """Base exception class for AIRefiner application."""

    def __init__(self, message: str, original_error: Optional[Exception] = None):
        super().__init__(message)
        self.message = message
        self.original_error = original_error


class ModelInitializationError(AIRefinerError):
    """Raised when model initialization fails."""

    def __init__(self, message: str, model_key: str, original_error: Optional[Exception] = None):
        super().__init__(message, original_error)
        self.model_key = model_key


class APIError(AIRefinerError):
    """Raised when API calls fail."""

    def __init__(self, message: str, provider: str, original_error: Optional[Exception] = None):
        super().__init__(message, original_error)
        self.provider = provider


class ProcessingError(AIRefinerError):
    """Raised when text processing fails."""

    def __init__(self, message: str, task_id: str, original_error: Optional[Exception] = None):
        super().__init__(message, original_error)
        self.task_id = task_id


class ErrorHandler(LoggerMixin):
    """Centralized error handling with logging."""

    def handle_error(self, error: Exception, context: str = "") -> str:
        log_message = f"{context}: {error}" if context else str(error)

        if isinstance(error, AIRefinerError):
            self.logger.error(log_message)
            if error.original_error:
                self.logger.debug("Original exception:", exc_info=error.original_error)
        else:
            self.logger.warning(log_message)

        return self._get_user_friendly_message(error)

    def _get_user_friendly_message(self, error: Exception) -> str:
        if isinstance(error, ProcessingError):
            return f"Processing error in task '{error.task_id}': {error.message}"
        elif isinstance(error, ModelInitializationError):
            return f"Failed to initialize model '{error.model_key}': {error.message}"
        elif isinstance(error, APIError):
            return f"API error with {error.provider}: {error.message}"

        if is_billing_error(error):
            return ("Your account for this provider is out of credits. "
                    "Add API credits or select a model from another configured provider.")

        status_code = getattr(error, "status_code", None) or getattr(error, "code", None)
        if status_code == 404:
            message = getattr(error, "message", None) or str(error)
            return f"API request failed (404). {str(message).strip()}"

        error_lower = str(error).lower()
        if (status_code == 429 or "429" in error_lower or
                "rate_limit_exceeded" in error_lower or
                "resource_exhausted" in error_lower):
            return "API rate limit or quota exceeded. Please wait and try again, or select a different model."

        return f"An unexpected error occurred: {str(error)}"


# Client-side HTTP statuses that will not succeed on retry (429/408/409 are retryable).
_RETRYABLE_CLIENT_STATUSES = {408, 409, 429}
# gRPC status names (xai-sdk) that indicate a permanent request/auth problem.
_PERMANENT_GRPC_CODES = {
    "INVALID_ARGUMENT", "NOT_FOUND", "PERMISSION_DENIED",
    "UNAUTHENTICATED", "FAILED_PRECONDITION",
}


_BILLING_ERROR_CODES = ("credit_balance_exhausted", "insufficient_quota")
# Some provider errors expose only an HTTP status and a message.
_BILLING_MARKERS = (
    "no credits", "credits are depleted", "credit balance is too low",
)


def is_billing_error(error: Exception) -> bool:
    """True when the provider refused because the account is out of credit.

    Some providers send this as a 429 (OpenAI) or RESOURCE_EXHAUSTED (Google),
    which look like rate limits, but waiting will never fix it.
    """
    code = getattr(error, "code", None)
    if (getattr(error, "status_code", None) == 402
            or code == 402
            or (isinstance(code, str) and code.lower() in _BILLING_ERROR_CODES)):
        return True
    message = str(error).lower()
    return any(marker in message for marker in (*_BILLING_ERROR_CODES, *_BILLING_MARKERS))


def is_transient_error(error: Exception) -> bool:
    """
    Return True for failures that indicate the model/service is unhealthy
    (rate limits, 5xx, timeouts, connection errors, unknown errors) and False for
    permanent request errors (bad parameters, auth, unknown model) that retrying
    or waiting will not fix, including an out-of-credit account (see
    ``is_billing_error``). Used to decide what counts toward a CircuitBreaker.
    """
    if is_billing_error(error):
        return False

    code = getattr(error, "status_code", None)
    if code is None:
        code = getattr(error, "code", None)

    if callable(code):  # grpc.RpcError exposes code() returning a StatusCode enum
        try:
            status = code()
        except Exception:
            return True
        return getattr(status, "name", str(status)) not in _PERMANENT_GRPC_CODES

    if isinstance(code, int) and 400 <= code < 500:
        return code in _RETRYABLE_CLIENT_STATUSES

    return True


class CircuitBreaker(LoggerMixin):
    """
    Thread-safe circuit breaker for failing operations.

    Only exceptions for which ``is_failure(exc)`` is True count toward opening the
    circuit; all exceptions still propagate to the caller. After ``recovery_timeout``
    a single probe call is allowed (half-open); concurrent callers are rejected until
    that probe succeeds (-> closed) or fails (-> open).
    """

    STATE_CLOSED = "closed"
    STATE_OPEN = "open"
    STATE_HALF_OPEN = "half-open"

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 60.0,
        name: str = "operation",
        is_failure: Optional[Callable[[Exception], bool]] = None,
    ):
        super().__init__()
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.name = name
        self.is_failure = is_failure or (lambda e: True)
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None
        self.state = self.STATE_CLOSED
        self._probe_in_flight = False
        self._lock = threading.Lock()

    def _open_error(self) -> "APIError":
        return APIError(
            f"Circuit breaker is open for '{self.name}'. "
            "The model has failed repeatedly and is temporarily unavailable.",
            self.name
        )

    def call(self, func: Callable, *args, **kwargs) -> Any:
        is_probe = False
        with self._lock:
            current_time = time.time()

            if (self.state == self.STATE_OPEN and self.last_failure_time and
                    current_time - self.last_failure_time > self.recovery_timeout):
                self.state = self.STATE_HALF_OPEN
                self.logger.info(f"Circuit breaker for '{self.name}' entering half-open state")

            if self.state == self.STATE_OPEN:
                raise self._open_error()

            if self.state == self.STATE_HALF_OPEN:
                if self._probe_in_flight:
                    raise self._open_error()
                self._probe_in_flight = True
                is_probe = True

        try:
            result = func(*args, **kwargs)
        except Exception as e:
            with self._lock:
                if is_probe:
                    self._probe_in_flight = False
                if self.is_failure(e):
                    self.failure_count += 1
                    self.last_failure_time = time.time()
                    if self.failure_count >= self.failure_threshold or is_probe:
                        self.state = self.STATE_OPEN
                        self.logger.error(
                            f"Circuit breaker opened for '{self.name}' after {self.failure_count} failures"
                        )
                # A permanent (non-failure) error during a probe says nothing about
                # service health: state stays half-open so the next call probes again.
            raise
        except BaseException:
            if is_probe:
                with self._lock:
                    self._probe_in_flight = False
            raise

        with self._lock:
            if is_probe:
                self._probe_in_flight = False
            if self.state == self.STATE_HALF_OPEN:
                self.state = self.STATE_CLOSED
                self.logger.info(f"Circuit breaker for '{self.name}' reset to closed state")
            self.failure_count = 0

        return result


_error_handler = ErrorHandler()


def handle_error(error: Exception, context: str = "") -> str:
    return _error_handler.handle_error(error, context)
