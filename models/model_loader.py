"""
Model loader - orchestrates dynamic fetching and initialization of AI models from multiple providers.
"""

import importlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List, Tuple

from config.config_manager import get_config
from config.constants import CACHE_DURATION_SECONDS
from utils.logger import info, warning, error

_model_cache: Dict[str, List[Dict[str, Any]]] = {}
_cache_timestamp: float = 0.0
_cache_lock = threading.Lock()

_PROVIDER_REGISTRY = {
    "openai": ("models.openai_provider", "OpenAIModelProvider"),
    "google": ("models.google_provider", "GoogleModelProvider"),
    "anthropic": ("models.anthropic_provider", "AnthropicModelProvider"),
    "xai": ("models.xai_provider", "XAIModelProvider"),
}


def _get_provider_class(provider_name: str):
    """Lazily import and return a provider class by name."""
    module_path, class_name = _PROVIDER_REGISTRY[provider_name]
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


def clear_cache() -> None:
    """Clear the cached model definitions so the next call re-fetches from providers."""
    global _model_cache, _cache_timestamp
    with _cache_lock:
        _model_cache = {}
        _cache_timestamp = 0.0


def get_model_definitions() -> Dict[str, List[Dict[str, Any]]]:
    """
    Fetch model definitions from all configured providers with 1-hour caching.
    Providers without an API key are skipped without importing their SDKs.
    Falls back to predefined models when an API discovery call fails.
    """
    global _model_cache, _cache_timestamp

    with _cache_lock:
        if _model_cache and (time.time() - _cache_timestamp) < CACHE_DURATION_SECONDS:
            info("📋 Using cached model definitions")
            return _model_cache

    config = get_config()
    api_keys = config.api_config.get_api_keys()

    configured_providers = [name for name in _PROVIDER_REGISTRY if api_keys.get(name)]
    for name in _PROVIDER_REGISTRY:
        if not api_keys.get(name):
            info(f"⚪ {name.capitalize()} API key not configured, skipping")

    if not configured_providers:
        return {}

    def _load_provider(provider_name: str) -> Tuple[str, List[Dict[str, Any]]]:
        api_key = api_keys[provider_name]
        try:
            provider_cls = _get_provider_class(provider_name)
            provider = provider_cls(api_key=api_key)
            return provider_name, provider.fetch_models()
        except Exception as e:
            error(f"❌ Failed to load {provider_name} provider: {e}")
            return provider_name, []

    model_definitions: Dict[str, List[Dict[str, Any]]] = {}
    with ThreadPoolExecutor(max_workers=len(configured_providers)) as executor:
        futures = {
            executor.submit(_load_provider, name): name
            for name in configured_providers
        }
        for future in as_completed(futures):
            provider_name, models = future.result()
            model_definitions[provider_name] = models

    with _cache_lock:
        _model_cache = model_definitions
        _cache_timestamp = time.time()

    info(f"💾 Model definitions cached for {CACHE_DURATION_SECONDS // 60} minutes")
    info(f"📊 Total models after filtering: {sum(len(m) for m in model_definitions.values())}")

    return model_definitions


def initialize_models() -> Tuple[Dict[str, Any], Dict[str, str]]:
    """
    Initialize all AI models from model definitions.
    Returns (initialized_models, initialization_errors).
    """
    initialized_models: Dict[str, Any] = {}
    initialization_errors: Dict[str, str] = {}

    info("\n--- Initializing Models (from models/model_loader.py) ---")

    for provider_name, model_list in get_model_definitions().items():
        if not model_list:
            continue

        # api_key was already stored on the provider during get_model_definitions()
        api_key = model_list[0]["provider"].api_key

        if not api_key:
            warning(
                f"\n⚪ {provider_name.capitalize()} API Key not found, "
                f"skipping {provider_name} models."
            )
            for md in model_list:
                initialization_errors[md["key"]] = (
                    f"{provider_name.capitalize()} API Key not found."
                )
            continue

        info(f"\n-- Initializing {provider_name.capitalize()} models --")
        for md in model_list:
            model_key = md["key"]
            provider = md["provider"]
            try:
                initialized_models[model_key] = provider.build_callable(
                    md["model_name"], api_key
                )
                info(f"✅ Initialized {model_key}")
            except Exception as e:
                err = f"Failed to initialize {model_key}: {e}"
                initialization_errors[model_key] = err
                error(f"❌ {err}")

    info("\n--- Model Initialization Complete ---")
    if initialization_errors:
        warning("Some models failed to initialize. They will not be available for selection.")

    return initialized_models, initialization_errors
