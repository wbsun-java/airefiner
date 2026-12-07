"""
Unit tests for model_loader orchestration, caching, and lazy provider loading.
"""

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from models import model_loader


@pytest.fixture(autouse=True)
def clean_model_cache():
    model_loader.clear_cache()
    yield
    model_loader.clear_cache()


def _fake_config(api_keys):
    return SimpleNamespace(api_config=SimpleNamespace(get_api_keys=lambda: api_keys))


class TestModelLoader:
    def test_skips_unconfigured_providers_without_importing(self):
        fake_provider = Mock()
        fake_provider.api_key = "sk-openai-1234567890"
        fake_provider.fetch_models.return_value = [
            {"key": "openai/gpt-4o", "model_name": "gpt-4o", "provider": fake_provider}
        ]
        fake_cls = Mock(return_value=fake_provider)

        with patch("models.model_loader.get_config", return_value=_fake_config({"openai": "sk-openai-1234567890"})), \
             patch("models.model_loader._get_provider_class", return_value=fake_cls) as mock_import:
            defs = model_loader.get_model_definitions()

        mock_import.assert_called_once_with("openai")
        assert list(defs.keys()) == ["openai"]
        assert len(defs["openai"]) == 1

    def test_uses_cache_until_clear_cache_called(self):
        fake_provider = Mock()
        fake_provider.api_key = "sk-openai-1234567890"
        fake_provider.fetch_models.return_value = [
            {"key": "openai/gpt-4o", "model_name": "gpt-4o", "provider": fake_provider}
        ]
        fake_cls = Mock(return_value=fake_provider)

        with patch("models.model_loader.get_config", return_value=_fake_config({"openai": "sk-openai-1234567890"})), \
             patch("models.model_loader._get_provider_class", return_value=fake_cls):
            first = model_loader.get_model_definitions()
            second = model_loader.get_model_definitions()
            assert first == second
            assert fake_provider.fetch_models.call_count == 1

            model_loader.clear_cache()
            model_loader.get_model_definitions()
            assert fake_provider.fetch_models.call_count == 2

    def test_initialize_models_builds_callables_and_records_errors(self):
        ok_callable = Mock(return_value="ok")
        provider = Mock()
        provider.api_key = "sk-test-1234567890"
        provider.build_callable.side_effect = [ok_callable, RuntimeError("boom")]

        defs = {
            "openai": [
                {"key": "openai/good", "model_name": "good", "provider": provider},
                {"key": "openai/bad", "model_name": "bad", "provider": provider},
            ]
        }

        with patch("models.model_loader.get_model_definitions", return_value=defs):
            models, errors = model_loader.initialize_models()

        assert models == {"openai/good": ok_callable}
        assert "openai/bad" in errors
        assert "boom" in errors["openai/bad"]
