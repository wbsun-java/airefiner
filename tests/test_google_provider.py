"""Unit tests for Google Gemini model discovery."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from models.google_provider import GoogleModelProvider


class TestGoogleModelDiscovery:
    def test_filters_retired_models_returned_by_google(self):
        models = [
            SimpleNamespace(
                name="models/gemini-2.0-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-omni-1.2-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-nano-banana-2",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-2.5-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-2.5-pro",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-2.5-flash-lite",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.5-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.5-flash-lite",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.8-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-3.7-flash",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-4-argon",
                supported_actions=["generateContent"],
            ),
            SimpleNamespace(
                name="models/gemini-4-carbon",
                supported_actions=["generateContent"],
            ),
        ]
        client = Mock()
        client.models.list.return_value = models

        fake_genai = SimpleNamespace(Client=Mock(return_value=client))
        with patch("models.google_provider.genai", fake_genai):
            result = GoogleModelProvider("test-key")._do_fetch_models()

        assert [model["model_name"] for model in result] == [
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.5-pro",
            "gemini-3.5-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.7-flash",
            "gemini-3.8-flash",
            "gemini-4-argon",
            "gemini-4-carbon",
        ]

    def test_fallback_models_exclude_retired_generations(self):
        result = GoogleModelProvider("test-key").get_fallback_models()
        model_ids = [model["model_name"] for model in result]

        assert {"gemini-3.8-flash", "gemini-3.5-flash-lite"} <= set(model_ids)
        assert not {"gemini-2.5-flash", "gemini-2.5-pro", "gemini-3.5-flash"}.intersection(model_ids)
        assert not any(model_id.startswith("gemini-2.0-") for model_id in model_ids)
        assert not any(model_id.startswith("gemini-1.5-") for model_id in model_ids)

    def test_reuses_single_client_across_discovery_and_callables(self):
        client = Mock()
        client.models.list.return_value = [
            SimpleNamespace(name="models/gemini-3.5-flash-lite", supported_actions=["generateContent"]),
            SimpleNamespace(name="models/gemini-3.8-flash", supported_actions=["generateContent"]),
        ]
        fake_genai = SimpleNamespace(Client=Mock(return_value=client))

        with patch("models.google_provider.genai", fake_genai):
            provider = GoogleModelProvider("test-key")
            models = provider._do_fetch_models()
            for md in models:
                provider.build_callable(md["model_name"])

        assert fake_genai.Client.call_count == 1

    def test_does_not_retry_non_retryable_auth_error(self):
        class FakeAuthError(Exception):
            code = 401

        client = Mock()
        client.models.list.side_effect = FakeAuthError("API key not valid")
        fake_genai = SimpleNamespace(Client=Mock(return_value=client))

        with patch("models.google_provider.genai", fake_genai), \
             patch("models.google_provider.time.sleep") as mock_sleep:
            with pytest.raises(FakeAuthError):
                GoogleModelProvider("bad-key")._do_fetch_models()

        assert client.models.list.call_count == 1
        mock_sleep.assert_not_called()

    def test_build_callable_raises_on_empty_response(self):
        client = Mock()
        client.models.generate_content.return_value = SimpleNamespace(text="")
        fake_genai = SimpleNamespace(Client=Mock(return_value=client))

        with patch("models.google_provider.genai", fake_genai):
            call = GoogleModelProvider("test-key").build_callable("gemini-2.5-flash")
            with pytest.raises(RuntimeError, match="empty response"):
                call("hello")
