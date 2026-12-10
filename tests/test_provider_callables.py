"""
Offline tests for provider callables: OpenAI temperature / reasoning-effort
handling, Anthropic effort, Gemini thinking level, output-truncation notices,
and that the kwargs sent to each SDK match the installed SDK's real signature.
"""

import inspect
import threading
from types import SimpleNamespace
from unittest.mock import Mock, patch

import anthropic
import openai
import pytest
from anthropic.resources.messages import Messages as AnthropicMessages
from openai.resources.chat.completions import Completions as OpenAICompletions

from models.anthropic_provider import AnthropicModelProvider
from models.base_model_provider import TRUNCATION_NOTICE
from models.google_provider import GoogleModelProvider
from models.openai_provider import OpenAIModelProvider, supports_temperature
from models.xai_provider import XAIModelProvider


def _completion(content="refined", finish_reason="stop"):
    return SimpleNamespace(choices=[
        SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish_reason)
    ])


def _openai_call(model_id, client):
    with patch("models.openai_provider.OpenAI", return_value=client):
        return OpenAIModelProvider("test-key").build_callable(model_id, "test-key")


def _bad_request(message):
    # Build without the SDK constructor so the test does not depend on the
    # SDK's internal HTTP library; only type and message matter here.
    err = openai.BadRequestError.__new__(openai.BadRequestError)
    Exception.__init__(err, message)
    err.status_code = 400
    return err


def _anthropic_bad_request(message):
    err = anthropic.BadRequestError.__new__(anthropic.BadRequestError)
    Exception.__init__(err, message)
    err.status_code = 400
    return err


def _anthropic_message(text="refined", stop_reason="end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(text=text)], stop_reason=stop_reason)


def _anthropic_call(model_id, client):
    with patch("models.anthropic_provider.anthropic.Anthropic", return_value=client):
        return AnthropicModelProvider("test-key").build_callable(model_id, "test-key")


def _assert_binds(sdk_method, kwargs):
    """Raise TypeError, like the real SDK would, if a kwarg is not in its signature."""
    inspect.signature(sdk_method).bind(None, **kwargs)


class TestSdkSignatures:
    """Plain Mocks accept any kwarg; these catch params a newer SDK removed."""

    def test_anthropic_kwargs_match_real_sdk(self):
        client = Mock()
        client.messages.create.return_value = _anthropic_message()
        _anthropic_call("claude-sonnet-5-5", client)("hi")
        _assert_binds(AnthropicMessages.create, client.messages.create.call_args.kwargs)

    @pytest.mark.parametrize("model_id", ["gpt-4.1", "gpt-5", "o3"])
    def test_openai_kwargs_match_real_sdk(self, model_id):
        client = Mock()
        client.chat.completions.create.return_value = _completion()
        _openai_call(model_id, client)("hi")
        _assert_binds(OpenAICompletions.create, client.chat.completions.create.call_args.kwargs)


class TestAnthropicEffort:
    def test_sends_low_effort_and_no_temperature(self):
        client = Mock()
        client.messages.create.return_value = _anthropic_message()
        _anthropic_call("claude-fable-5", client)("hi")
        kwargs = client.messages.create.call_args.kwargs
        assert kwargs["output_config"] == {"effort": "low"}
        assert "temperature" not in kwargs

    def test_ignores_thinking_blocks(self):
        client = Mock()
        client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking="hmm"), SimpleNamespace(text="out")],
            stop_reason="end_turn",
        )
        assert _anthropic_call("claude-fable-5", client)("hi") == "out"

    def test_retries_without_effort_when_rejected(self):
        client = Mock()
        client.messages.create.side_effect = [
            _anthropic_bad_request("output_config.effort: not supported for this model"),
            _anthropic_message("ok"),
        ]
        call = _anthropic_call("claude-haiku-4-5", client)
        assert call("hi") == "ok"
        assert "output_config" not in client.messages.create.call_args.kwargs
        # Dropped for good: the next call does not send it again.
        client.messages.create.side_effect = None
        client.messages.create.return_value = _anthropic_message("again")
        call("hi")
        assert client.messages.create.call_count == 3
        assert "output_config" not in client.messages.create.call_args.kwargs

    def test_other_bad_requests_are_not_retried(self):
        client = Mock()
        client.messages.create.side_effect = _anthropic_bad_request("prompt is too long")
        with pytest.raises(anthropic.BadRequestError):
            _anthropic_call("claude-fable-5", client)("hi")
        assert client.messages.create.call_count == 1


class TestOpenAITemperature:
    def test_supports_temperature_by_family(self):
        assert supports_temperature("gpt-4.1") is True
        assert supports_temperature("gpt-4o-mini") is True
        assert supports_temperature("o3") is False
        assert supports_temperature("o4-mini") is False
        assert supports_temperature("gpt-5-mini") is False
        assert supports_temperature("gpt-6.2-sol") is False
        assert supports_temperature("gpt-10") is False

    def test_reasoning_models_omit_temperature(self):
        client = Mock()
        client.chat.completions.create.return_value = _completion()
        for model_id in ("o3", "gpt-5"):
            _openai_call(model_id, client)("hi")
            assert "temperature" not in client.chat.completions.create.call_args.kwargs

    def test_classic_models_send_temperature(self):
        client = Mock()
        client.chat.completions.create.return_value = _completion()
        _openai_call("gpt-4.1", client)("hi")
        assert client.chat.completions.create.call_args.kwargs["temperature"] == 0.7

    def test_retries_once_without_temperature_when_rejected(self):
        client = Mock()
        client.chat.completions.create.side_effect = [
            _bad_request("Unsupported value: 'temperature' does not support 0.7"),
            _completion("ok"),
            _completion("again"),
        ]
        call = _openai_call("gpt-4.1-future", client)

        assert call("hi") == "ok"
        assert call("hi again") == "again"
        calls = client.chat.completions.create.call_args_list
        assert "temperature" in calls[0].kwargs
        assert "temperature" not in calls[1].kwargs
        assert "temperature" not in calls[2].kwargs

    def test_other_bad_requests_are_not_retried(self):
        client = Mock()
        client.chat.completions.create.side_effect = _bad_request("context length exceeded")
        call = _openai_call("gpt-4.1", client)
        with pytest.raises(openai.BadRequestError):
            call("hi")
        assert client.chat.completions.create.call_count == 1


class TestOpenAIReasoningEffort:
    def test_reasoning_models_get_low_reasoning_effort(self):
        client = Mock()
        client.chat.completions.create.return_value = _completion()
        _openai_call("gpt-5-mini", client)("hi")
        assert client.chat.completions.create.call_args.kwargs["reasoning_effort"] == "low"

    def test_classic_models_get_no_reasoning_effort(self):
        client = Mock()
        client.chat.completions.create.return_value = _completion()
        _openai_call("gpt-4.1", client)("hi")
        assert "reasoning_effort" not in client.chat.completions.create.call_args.kwargs

    def test_rejected_reasoning_effort_is_dropped(self):
        client = Mock()
        client.chat.completions.create.side_effect = [
            _bad_request("Unsupported value: 'reasoning_effort' does not support 'low'"),
            _completion("ok"),
        ]
        assert _openai_call("o3", client)("hi") == "ok"
        assert "reasoning_effort" not in client.chat.completions.create.call_args.kwargs


class _GoogleClientError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


def _google_call(model_id, client):
    fake_genai = SimpleNamespace(Client=Mock(return_value=client))
    with patch("models.google_provider.genai", fake_genai):
        return GoogleModelProvider("test-key").build_callable(model_id, "test-key")


class TestGeminiThinkingLevel:
    def test_gemini_3_plus_gets_low_thinking_level(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text="ok")
        _google_call("gemini-3.8-flash", client)("hi")
        config = client.models.generate_content.call_args.kwargs["config"]
        assert config["thinking_config"] == {"thinking_level": "LOW"}
        assert "temperature" not in config

    def test_gemini_2_5_gets_no_thinking_level(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text="ok")
        _google_call("gemini-2.5-flash-lite", client)("hi")
        config = client.models.generate_content.call_args.kwargs["config"]
        assert "thinking_config" not in config
        assert config["temperature"] == 0.7

    def test_rejected_thinking_level_is_dropped(self):
        client = Mock()
        client.models.generate_content.side_effect = [
            _GoogleClientError("thinking_level is not supported for this model"),
            SimpleNamespace(text="ok"),
            SimpleNamespace(text="again"),
        ]
        call = _google_call("gemini-4-neon", client)
        assert call("hi") == "ok"
        assert call("hi") == "again"
        assert "thinking_config" not in client.models.generate_content.call_args.kwargs["config"]

    def test_other_errors_are_not_retried(self):
        client = Mock()
        client.models.generate_content.side_effect = _GoogleClientError("quota", code=429)
        call = _google_call("gemini-3.5-flash", client)
        with pytest.raises(_GoogleClientError):
            call("hi")
        assert client.models.generate_content.call_count == 1


class TestTruncationNotice:
    def test_openai_length_finish_reason_marks_truncation(self):
        client = Mock()
        client.chat.completions.create.return_value = _completion("partial", "length")
        assert _openai_call("gpt-4.1", client)("hi") == "partial" + TRUNCATION_NOTICE

    def test_anthropic_max_tokens_marks_truncation(self):
        client = Mock()
        client.messages.create.return_value = _anthropic_message("partial", "max_tokens")
        assert _anthropic_call("claude-sonnet-5-5", client)("hi") == "partial" + TRUNCATION_NOTICE

    def test_anthropic_end_turn_is_unchanged(self):
        client = Mock()
        client.messages.create.return_value = _anthropic_message("complete", "end_turn")
        assert _anthropic_call("claude-sonnet-5-5", client)("hi") == "complete"

    def test_google_max_tokens_marks_truncation(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(
            text="partial",
            candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name="MAX_TOKENS"))],
        )
        assert _google_call("gemini-3.8-flash", client)("hi") == "partial" + TRUNCATION_NOTICE

    def test_xai_max_len_marks_truncation(self):
        chat = Mock()
        chat.sample.return_value = SimpleNamespace(content="partial", finish_reason="REASON_MAX_LEN")
        client = Mock()
        client.chat.create.return_value = chat
        with patch("models.xai_provider.Client", return_value=client):
            call = XAIModelProvider("test-key").build_callable("grok-4.7", "test-key")
        assert call("hi") == "partial" + TRUNCATION_NOTICE


class TestEmptyResponsesAndThreadSafety:
    def test_empty_string_responses_raise_across_providers(self):
        openai_client = Mock()
        openai_client.chat.completions.create.return_value = _completion("")
        with pytest.raises(RuntimeError, match="empty response"):
            _openai_call("gpt-4.1", openai_client)("hi")

        anthropic_client = Mock()
        anthropic_client.messages.create.return_value = _anthropic_message("")
        with pytest.raises(RuntimeError, match="empty response"):
            _anthropic_call("claude-sonnet-5-5", anthropic_client)("hi")

        xai_chat = Mock()
        xai_chat.sample.return_value = SimpleNamespace(content="", finish_reason="REASON_STOP")
        xai_client = Mock()
        xai_client.chat.create.return_value = xai_chat
        with patch("models.xai_provider.Client", return_value=xai_client):
            xai_call = XAIModelProvider("test-key").build_callable("grok-4.7", "test-key")
        with pytest.raises(RuntimeError, match="empty response"):
            xai_call("hi")

    def test_concurrent_param_rejection_never_raises_key_error(self):
        barrier = threading.Barrier(2)

        def _openai_side_effect(**kwargs):
            if "temperature" in kwargs:
                barrier.wait(timeout=2)
                raise _bad_request("Unsupported value: 'temperature'")
            return _completion("ok")

        client = Mock()
        client.chat.completions.create.side_effect = _openai_side_effect
        call = _openai_call("gpt-4.1-future", client)

        results = []
        errors = []

        def worker():
            try:
                results.append(call("hi"))
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(2)

        assert errors == []
        assert results == ["ok", "ok"]

    def test_concurrent_anthropic_and_google_param_rejection_never_raises_key_error(self):
        barrier_a = threading.Barrier(2)

        def _anthropic_side_effect(**kwargs):
            if "output_config" in kwargs:
                barrier_a.wait(timeout=2)
                raise _anthropic_bad_request("output_config.effort unsupported")
            return _anthropic_message("ok")

        anthropic_client = Mock()
        anthropic_client.messages.create.side_effect = _anthropic_side_effect
        anthropic_call = _anthropic_call("claude-haiku-4-5", anthropic_client)

        barrier_g = threading.Barrier(2)

        def _google_side_effect(**kwargs):
            if "thinking_config" in kwargs.get("config", {}):
                barrier_g.wait(timeout=2)
                raise _GoogleClientError("thinking_level unsupported")
            return SimpleNamespace(text="ok")

        google_client = Mock()
        google_client.models.generate_content.side_effect = _google_side_effect
        google_call = _google_call("gemini-4-neon", google_client)

        for call in (anthropic_call, google_call):
            results, errors = [], []

            def worker(fn=call, out=results, err=errors):
                try:
                    out.append(fn("hi"))
                except Exception as exc:
                    err.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(2)

            assert errors == []
            assert results == ["ok", "ok"]
