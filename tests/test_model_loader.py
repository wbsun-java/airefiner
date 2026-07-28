"""Unit tests for model definition loading and initialization."""

from unittest.mock import Mock, patch

from models import model_loader


def _definition(provider, model_name):
    return {
        "key": f"{provider.provider_name}/{model_name}",
        "model_name": model_name,
        "provider": provider,
    }


class TestGetModelDefinitions:
    def test_fetches_models_from_every_registered_provider(self):
        providers = {}
        registry = {}
        api_keys = {}
        for name in ("one", "two", "three"):
            provider = Mock(provider_name=name)
            provider.fetch_models.return_value = [f"{name}-model"]
            providers[name] = provider
            registry[name] = Mock(return_value=provider)
            api_keys[name] = f"{name}-key"

        config = Mock()
        config.api_config.get_api_keys.return_value = api_keys
        with patch.object(model_loader, "_PROVIDER_REGISTRY", registry), \
             patch.object(model_loader, "get_config", return_value=config):
            result = model_loader.get_model_definitions()

        assert result == {
            "one": ["one-model"],
            "two": ["two-model"],
            "three": ["three-model"],
        }
        for name, provider in providers.items():
            registry[name].assert_called_once_with(api_key=f"{name}-key")
            provider.fetch_models.assert_called_once_with()

    def test_missing_api_key_uses_provider_fallback(self):
        provider = Mock()
        provider.get_fallback_models.return_value = ["fallback-model"]
        config = Mock()
        config.api_config.get_api_keys.return_value = {}

        with patch.object(model_loader, "_PROVIDER_REGISTRY", {"sample": Mock(return_value=provider)}), \
             patch.object(model_loader, "get_config", return_value=config):
            result = model_loader.get_model_definitions()

        assert result == {"sample": ["fallback-model"]}
        provider.get_fallback_models.assert_called_once_with()
        provider.fetch_models.assert_not_called()

    def test_provider_exception_is_skipped_without_affecting_others(self):
        good_provider = Mock()
        good_provider.fetch_models.return_value = ["good-model"]
        registry = {
            "broken": Mock(side_effect=RuntimeError("construction failed")),
            "good": Mock(return_value=good_provider),
        }
        config = Mock()
        config.api_config.get_api_keys.return_value = {
            "broken": "broken-key",
            "good": "good-key",
        }

        with patch.object(model_loader, "_PROVIDER_REGISTRY", registry), \
             patch.object(model_loader, "get_config", return_value=config):
            result = model_loader.get_model_definitions()

        assert result["broken"] == []
        assert result["good"] == ["good-model"]


class TestInitializeModels:
    def test_success_returns_populated_initialized_models(self):
        provider = Mock(provider_name="sample", api_key="key")
        call_one = Mock()
        call_two = Mock()
        provider.build_callable.side_effect = [call_one, call_two]
        definitions = {
            "sample": [
                _definition(provider, "model-one"),
                _definition(provider, "model-two"),
            ]
        }

        with patch.object(model_loader, "get_model_definitions", return_value=definitions):
            initialized, errors = model_loader.initialize_models()

        assert initialized == {
            "sample/model-one": call_one,
            "sample/model-two": call_two,
        }
        assert errors == {}

    def test_missing_api_key_records_error_for_each_model(self):
        provider = Mock(provider_name="sample", api_key="")
        definitions = {
            "sample": [
                _definition(provider, "model-one"),
                _definition(provider, "model-two"),
            ]
        }

        with patch.object(model_loader, "get_model_definitions", return_value=definitions):
            initialized, errors = model_loader.initialize_models()

        assert initialized == {}
        assert errors == {
            "sample/model-one": "Sample API Key not found.",
            "sample/model-two": "Sample API Key not found.",
        }
        provider.build_callable.assert_not_called()

    def test_build_error_does_not_abort_remaining_models_or_providers(self):
        first_provider = Mock(provider_name="first", api_key="key")
        second_provider = Mock(provider_name="second", api_key="key")
        first_callable = Mock()
        later_callable = Mock()
        other_callable = Mock()
        first_provider.build_callable.side_effect = [
            first_callable,
            RuntimeError("bad model"),
            later_callable,
        ]
        second_provider.build_callable.return_value = other_callable
        definitions = {
            "first": [
                _definition(first_provider, "one"),
                _definition(first_provider, "broken"),
                _definition(first_provider, "three"),
            ],
            "second": [_definition(second_provider, "other")],
        }

        with patch.object(model_loader, "get_model_definitions", return_value=definitions):
            initialized, errors = model_loader.initialize_models()

        assert initialized == {
            "first/one": first_callable,
            "first/three": later_callable,
            "second/other": other_callable,
        }
        assert errors == {
            "first/broken": "Failed to initialize first/broken: bad model"
        }
