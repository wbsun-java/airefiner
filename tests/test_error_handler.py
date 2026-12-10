"""
Unit tests for error handling system.
"""

import threading
import time
from unittest.mock import patch

import pytest

from utils.error_handler import (
    AIRefinerError,
    APIError,
    CircuitBreaker,
    ErrorHandler,
    ModelInitializationError,
    ProcessingError,
    handle_error,
    is_transient_error,
)


class TestCustomExceptions:
    """Test custom exception classes."""

    def test_airefiner_error_defaults(self):
        error = AIRefinerError("Test error")
        assert error.message == "Test error"
        assert error.original_error is None

    def test_airefiner_error_with_original(self):
        original = ValueError("Original error")
        error = AIRefinerError("Test error", original)
        assert error.original_error is original

    def test_model_initialization_error_has_model_key(self):
        error = ModelInitializationError("Init failed", "test-model")
        assert error.model_key == "test-model"

    def test_api_error_has_provider(self):
        error = APIError("API failed", "openai")
        assert error.provider == "openai"

    def test_processing_error_has_task_id(self):
        error = ProcessingError("Processing failed", "refine")
        assert error.task_id == "refine"


class TestErrorHandler:
    """Test ErrorHandler class."""

    @pytest.fixture
    def error_handler(self):
        return ErrorHandler()

    def test_handle_airefiner_error(self, error_handler):
        original = ValueError("Original")
        error = ModelInitializationError("Init failed", "gpt-4", original)

        with patch.object(error_handler.logger, 'error') as mock_error:
            result = error_handler.handle_error(error, "test context")
            mock_error.assert_called_once()
            assert "Failed to initialize model 'gpt-4': Init failed" in result

    def test_handle_standard_exception(self, error_handler):
        error = ValueError("Standard error")

        with patch.object(error_handler.logger, 'warning') as mock_warning:
            result = error_handler.handle_error(error, "test context")
            mock_warning.assert_called_once_with("test context: Standard error")
            assert "An unexpected error occurred: Standard error" in result

    def test_handle_error_without_context(self, error_handler):
        error = ProcessingError("Processing failed", "refine")

        with patch.object(error_handler.logger, 'error'):
            result = error_handler.handle_error(error)
            assert "Processing error in task 'refine': Processing failed" in result

    def test_get_user_friendly_message_model_error(self, error_handler):
        error = ModelInitializationError("Init failed", "gpt-4")
        result = error_handler._get_user_friendly_message(error)
        assert "Failed to initialize model 'gpt-4': Init failed" in result

    def test_get_user_friendly_message_api_error(self, error_handler):
        error = APIError("Rate limit exceeded", "openai")
        result = error_handler._get_user_friendly_message(error)
        assert "API error with openai: Rate limit exceeded" in result

    def test_get_user_friendly_message_processing_error(self, error_handler):
        error = ProcessingError("Model failed", "translate")
        result = error_handler._get_user_friendly_message(error)
        assert "Processing error in task 'translate': Model failed" in result

    def test_get_user_friendly_message_rate_limit_status_code(self, error_handler):
        class FakeRateLimitError(Exception):
            code = 429

        result = error_handler._get_user_friendly_message(FakeRateLimitError("Too many requests"))
        assert "rate limit or quota exceeded" in result.lower()

    def test_get_user_friendly_message_resource_exhausted(self, error_handler):
        result = error_handler._get_user_friendly_message(RuntimeError("RESOURCE_EXHAUSTED"))
        assert "rate limit or quota exceeded" in result.lower()

    def test_not_found_shows_provider_message_without_error_payload(self, error_handler):
        class FakeModelNotFound(Exception):
            code = 404
            message = "Gemini 4 Argon is no longer available to new users. Use Gemini 4 Carbon. "

        error = FakeModelNotFound("404 NOT_FOUND. {'error': {'code': 404}}")
        result = error_handler.handle_error(error)

        assert result == (
            "API request failed (404). Gemini 4 Argon is no longer available to new users. Use Gemini 4 Carbon."
        )
        assert is_transient_error(error) is False


class TestCircuitBreaker:
    """Test CircuitBreaker class."""

    def test_circuit_breaker_closed_state_success(self):
        breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=1.0)
        result = breaker.call(lambda: "success")
        assert result == "success"
        assert breaker.state == "closed"

    def test_circuit_breaker_opens_after_failures(self):
        breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=1.0)

        def failing_func():
            raise ValueError("Failure")

        with pytest.raises(ValueError):
            breaker.call(failing_func)
        assert breaker.state == "closed"

        with pytest.raises(ValueError):
            breaker.call(failing_func)
        assert breaker.state == "open"

    def test_circuit_breaker_open_state_fails_immediately(self):
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=1.0)

        def failing_func():
            raise ValueError("Failure")

        with pytest.raises(ValueError):
            breaker.call(failing_func)

        with pytest.raises(APIError, match="Circuit breaker is open"):
            breaker.call(failing_func)

    def test_circuit_breaker_half_open_state(self):
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)

        def failing_func():
            raise ValueError("Failure")

        with pytest.raises(ValueError):
            breaker.call(failing_func)
        assert breaker.state == "open"

        time.sleep(0.02)

        with pytest.raises(ValueError):
            breaker.call(failing_func)
        assert breaker.state == "open"

    def test_circuit_breaker_reset_after_success_in_half_open(self):
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)

        def failing_func():
            raise ValueError("Failure")

        with pytest.raises(ValueError):
            breaker.call(failing_func)

        time.sleep(0.02)

        result = breaker.call(lambda: "success")
        assert result == "success"
        assert breaker.state == "closed"
        assert breaker.failure_count == 0

    def test_circuit_breaker_resets_failure_count_on_closed_success(self):
        breaker = CircuitBreaker(failure_threshold=2, recovery_timeout=1.0)

        with pytest.raises(ValueError):
            breaker.call(lambda: (_ for _ in ()).throw(ValueError("transient")))
        assert breaker.failure_count == 1

        assert breaker.call(lambda: "ok") == "ok"
        assert breaker.failure_count == 0
        assert breaker.state == "closed"

        # Another isolated failure should not open the circuit
        with pytest.raises(ValueError):
            breaker.call(lambda: (_ for _ in ()).throw(ValueError("transient 2")))
        assert breaker.state == "closed"


class _HTTPError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class _GrpcStatus:
    def __init__(self, name):
        self.name = name


class _GrpcError(Exception):
    def __init__(self, name):
        super().__init__(name)
        self._status = _GrpcStatus(name)

    def code(self):
        return self._status


class TestIsTransientError:
    def test_permanent_http_client_errors(self):
        for status in (400, 401, 403, 404, 422):
            assert is_transient_error(_HTTPError(status)) is False

    def test_retryable_http_errors(self):
        for status in (408, 409, 429, 500, 503):
            assert is_transient_error(_HTTPError(status)) is True

    def test_grpc_codes(self):
        assert is_transient_error(_GrpcError("INVALID_ARGUMENT")) is False
        assert is_transient_error(_GrpcError("UNAUTHENTICATED")) is False
        assert is_transient_error(_GrpcError("UNAVAILABLE")) is True
        assert is_transient_error(_GrpcError("DEADLINE_EXCEEDED")) is True

    def test_unknown_errors_are_transient(self):
        assert is_transient_error(ValueError("boom")) is True
        assert is_transient_error(TimeoutError()) is True


class TestCircuitBreakerFailurePredicate:
    def test_permanent_errors_never_open_circuit(self):
        breaker = CircuitBreaker(failure_threshold=2, is_failure=is_transient_error)
        for _ in range(5):
            with pytest.raises(_HTTPError):
                breaker.call(lambda: (_ for _ in ()).throw(_HTTPError(400)))
        assert breaker.state == "closed"
        assert breaker.failure_count == 0

    def test_rate_limit_errors_open_circuit(self):
        breaker = CircuitBreaker(failure_threshold=2, is_failure=is_transient_error)
        for _ in range(2):
            with pytest.raises(_HTTPError):
                breaker.call(lambda: (_ for _ in ()).throw(_HTTPError(429)))
        assert breaker.state == "open"

    def test_half_open_allows_single_concurrent_probe(self):
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        with pytest.raises(ValueError):
            breaker.call(lambda: (_ for _ in ()).throw(ValueError("down")))
        time.sleep(0.02)

        probe_started = threading.Event()
        release_probe = threading.Event()

        def slow_probe():
            probe_started.set()
            release_probe.wait(2)
            return "recovered"

        results = {}
        t = threading.Thread(target=lambda: results.setdefault("probe", breaker.call(slow_probe)))
        t.start()
        assert probe_started.wait(2)

        with pytest.raises(APIError, match="Circuit breaker is open"):
            breaker.call(lambda: "concurrent")

        release_probe.set()
        t.join(2)
        assert results["probe"] == "recovered"
        assert breaker.state == "closed"
        assert breaker.call(lambda: "after") == "after"

    def test_half_open_probe_base_exception_does_not_deadlock(self):
        breaker = CircuitBreaker(failure_threshold=1, recovery_timeout=0.01)
        with pytest.raises(ValueError):
            breaker.call(lambda: (_ for _ in ()).throw(ValueError("down")))
        time.sleep(0.02)

        def interrupted_probe():
            raise KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            breaker.call(interrupted_probe)

        assert breaker.state == "half-open"
        assert breaker.call(lambda: "recovered") == "recovered"
        assert breaker.state == "closed"


class TestGlobalErrorHandler:
    """Test global error handling function."""

    def test_global_handle_error(self):
        error = ProcessingError("Test error", "refine")

        with patch('utils.error_handler._error_handler') as mock_handler:
            mock_handler.handle_error.return_value = "handled"
            result = handle_error(error, "test context")
            mock_handler.handle_error.assert_called_once_with(error, "test context")
            assert result == "handled"
