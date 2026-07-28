"""Unit tests for provider-specific SDK adapters."""

from types import SimpleNamespace
from unittest.mock import Mock, call, patch

import pytest

from models.anthropic_provider import AnthropicModelProvider
from models.google_provider import GoogleModelProvider
from models.openai_provider import OpenAIModelProvider
from models.xai_provider import XAIModelProvider


class TestProviderCallables:
    def test_openai_callable_passes_model_prompt_and_temperature(self):
        provider = OpenAIModelProvider(api_key="test-key")
        response = Mock()
        response.choices = [Mock(message=Mock(content="openai response"))]
        client = Mock()
        client.chat.completions.create.return_value = response

        with patch.object(provider, "_get_client", return_value=client):
            result = provider.build_callable("gpt-test")("test prompt")

        assert result == "openai response"
        client.chat.completions.create.assert_called_once_with(
            model="gpt-test",
            temperature=provider.default_temperature,
            messages=[{"role": "user", "content": "test prompt"}],
        )

    def test_google_callable_passes_model_prompt_and_temperature(self):
        provider = GoogleModelProvider(api_key="test-key")
        client = Mock()
        client.models.generate_content.return_value.text = "google response"

        with patch.object(provider, "_get_client", return_value=client):
            result = provider.build_callable("gemini-test")("test prompt")

        assert result == "google response"
        kwargs = client.models.generate_content.call_args.kwargs
        assert kwargs["model"] == "gemini-test"
        assert kwargs["contents"] == "test prompt"
        assert kwargs["config"].temperature == provider.default_temperature

    def test_anthropic_callable_passes_model_prompt_and_temperature(self):
        provider = AnthropicModelProvider(api_key="test-key")
        client = Mock()
        client.messages.create.return_value = Mock(
            content=[Mock(text="anthropic response")],
            stop_reason="end_turn",
        )

        with patch.object(provider, "_get_client", return_value=client):
            result = provider.build_callable("claude-test")("test prompt")

        assert result == "anthropic response"
        client.messages.create.assert_called_once_with(
            model="claude-test",
            max_tokens=4096,
            temperature=provider.default_temperature,
            messages=[{"role": "user", "content": "test prompt"}],
        )

    def test_xai_callable_passes_model_prompt_and_temperature(self):
        provider = XAIModelProvider(api_key="test-key")
        chat = Mock()
        chat.sample.return_value.content = "xai response"
        client = Mock()
        client.chat.create.return_value = chat

        with patch.object(provider, "_get_client", return_value=client), \
             patch("models.xai_provider.xai_user", return_value="user message") as mock_user:
            result = provider.build_callable("grok-test")("test prompt")

        assert result == "xai response"
        client.chat.create.assert_called_once_with(
            model="grok-test", temperature=provider.default_temperature
        )
        mock_user.assert_called_once_with("test prompt")
        chat.append.assert_called_once_with("user message")


class TestFetchModels:
    def test_openai_filters_and_deduplicates_models(self):
        provider = OpenAIModelProvider(api_key="test-key")
        client = Mock()
        client.models.list.return_value.data = [
            SimpleNamespace(id="gpt-4o"),
            SimpleNamespace(id="gpt-4o-2024-11-20"),
            SimpleNamespace(id="whisper-audio"),
        ]

        with patch.object(provider, "_get_client", return_value=client):
            result = provider._do_fetch_models()

        assert [model["model_name"] for model in result] == ["gpt-4o"]

    def test_anthropic_filters_and_deduplicates_models(self):
        provider = AnthropicModelProvider(api_key="test-key")
        client = Mock()
        client.models.list.return_value.data = [
            SimpleNamespace(id="claude-sonnet", display_name="Claude Sonnet"),
            SimpleNamespace(
                id="claude-sonnet-2024-11-20",
                display_name="Claude Sonnet Snapshot",
            ),
            SimpleNamespace(id="embedding-model", display_name="Embedding"),
        ]

        with patch.object(provider, "_get_client", return_value=client):
            result = provider._do_fetch_models()

        assert [model["model_name"] for model in result] == ["claude-sonnet"]
        assert result[0]["key"] == "anthropic/Claude Sonnet"

    def test_google_filters_and_deduplicates_models(self):
        provider = GoogleModelProvider(api_key="test-key")
        client = Mock()
        client.models.list.return_value = [
            SimpleNamespace(
                name="models/gemini-pro",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-pro-2024-11-20",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-image",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(name="models/gemini-no-generate", supported_actions=["embed"]),
        ]

        with patch.object(provider, "_get_client", return_value=client):
            result = provider._do_fetch_models()

        assert [model["model_name"] for model in result] == ["gemini-pro"]

    def test_xai_filters_and_deduplicates_models(self):
        provider = XAIModelProvider(api_key="test-key")
        client = Mock()
        client.models.list_language_models.return_value = [
            SimpleNamespace(name="grok-3"),
            SimpleNamespace(name="grok-3-2024-11-20"),
            SimpleNamespace(name="grok-image"),
        ]

        with patch.object(provider, "_get_client", return_value=client):
            result = provider._do_fetch_models()

        assert [model["model_name"] for model in result] == ["grok-3"]

    def test_google_retries_then_raises_after_repeated_failures(self):
        provider = GoogleModelProvider(api_key="test-key")
        client = Mock()
        client.models.list.side_effect = RuntimeError("API unavailable")

        with patch.object(provider, "_get_client", return_value=client), \
             patch("models.google_provider.time.sleep") as mock_sleep:
            with pytest.raises(RuntimeError, match="API unavailable"):
                provider._do_fetch_models()

        assert client.models.list.call_count == 3
        assert mock_sleep.call_args_list == [call(2), call(2)]


class TestFallbackModels:
    @pytest.mark.parametrize(
        ("provider_class", "expected"),
        [
            (
                OpenAIModelProvider,
                ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"],
            ),
            (
                AnthropicModelProvider,
                [
                    "claude-3-5-sonnet-20241022",
                    "claude-3-7-sonnet-20250219",
                    "claude-sonnet-4-20250514",
                    "claude-opus-4-20250514",
                    "claude-3-5-haiku-20241022",
                ],
            ),
            (
                GoogleModelProvider,
                [
                    "gemini-3.5-flash",
                    "gemini-3.1-flash-lite",
                    "gemini-3.1-pro-preview",
                    "gemini-2.5-flash",
                    "gemini-2.5-pro",
                ],
            ),
            (XAIModelProvider, ["grok-4-0709", "grok-3", "grok-3-mini"]),
        ],
    )
    def test_returns_expected_static_models(self, provider_class, expected):
        provider = provider_class(api_key="test-key")

        result = provider.get_fallback_models()

        assert [model["model_name"] for model in result] == expected
