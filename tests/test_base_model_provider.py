"""
Unit tests for BaseModelProvider shared helpers.
"""
from unittest.mock import patch, Mock
import pytest
from models.base_model_provider import BaseModelProvider
from models.anthropic_provider import AnthropicModelProvider
from models.xai_provider import XAIModelProvider


class ConcreteProvider(BaseModelProvider):
    """Minimal concrete provider for testing the base class."""

    provider_name = "testprovider"

    def _do_fetch_models(self):
        return [{"key": "p/m", "model_name": "m", "provider": self}]

    def get_fallback_models(self):
        return [{"key": "p/fallback", "model_name": "fallback", "provider": self}]

    def build_callable(self, model_id):
        return lambda prompt: "response"

    def _build_client(self):
        return Mock()


@pytest.fixture
def provider():
    return ConcreteProvider(api_key="test-key")


class TestFetchModelsTemplate:
    def test_returns_do_fetch_result_on_success(self, provider):
        result = provider.fetch_models()
        assert result == [{"key": "p/m", "model_name": "m", "provider": provider}]

    def test_falls_back_on_exception(self, provider):
        with patch.object(provider, '_do_fetch_models', side_effect=RuntimeError("API down")):
            result = provider.fetch_models()
        assert result == [{"key": "p/fallback", "model_name": "fallback", "provider": provider}]

    def test_logs_error_on_exception(self, provider):
        with patch('models.base_model_provider.error') as mock_error, \
             patch.object(provider, '_do_fetch_models', side_effect=RuntimeError("API down")):
            provider.fetch_models()
        mock_error.assert_called_once()
        assert "testprovider" in mock_error.call_args[0][0]


class TestBuildFallbackList:
    def test_returns_definitions_for_valid_ids(self, provider):
        with patch('models.base_model_provider.is_text_model', return_value=True):
            result = provider._build_fallback_list(["model-a", "model-b"])
        assert len(result) == 2
        assert result[0]["model_name"] == "model-a"
        assert result[1]["model_name"] == "model-b"

    def test_filters_non_text_models(self, provider):
        def fake_is_text(model_id, provider_name):
            return model_id != "model-b"

        with patch('models.base_model_provider.is_text_model', side_effect=fake_is_text):
            result = provider._build_fallback_list(["model-a", "model-b"])
        assert len(result) == 1
        assert result[0]["model_name"] == "model-a"

    def test_uses_provider_name_for_filtering(self, provider):
        captured = []

        def capture_call(model_id, provider_name):
            captured.append(provider_name)
            return True

        with patch('models.base_model_provider.is_text_model', side_effect=capture_call):
            provider._build_fallback_list(["m"])
        assert captured == ["testprovider"]


class TestProviderCallables:
    def test_xai_passes_default_temperature_to_chat_create(self):
        provider = XAIModelProvider(api_key="test-key")
        chat = Mock()
        chat.sample.return_value.content = "response"
        client = Mock()
        client.chat.create.return_value = chat

        with patch.object(provider, "_get_client", return_value=client):
            call = provider.build_callable("grok-test")
            result = call("prompt")

        assert result == "response"
        client.chat.create.assert_called_once_with(
            model="grok-test", temperature=provider.default_temperature
        )

    def test_anthropic_marks_truncated_response(self):
        provider = AnthropicModelProvider(api_key="test-key")
        message = Mock(
            content=[Mock(text="partial response")],
            stop_reason="max_tokens",
        )
        client = Mock()
        client.messages.create.return_value = message

        with patch.object(provider, "_get_client", return_value=client), \
             patch("models.anthropic_provider.warning") as mock_warning:
            call = provider.build_callable("claude-test")
            result = call("prompt")

        assert result.endswith("[Note: response was truncated at the token limit]")
        assert client.messages.create.call_args.kwargs["max_tokens"] == 4096
        mock_warning.assert_called_once()
