---
description: Key design patterns used in this codebase
---

**Provider registry pattern** (`models/model_loader.py`): `_PROVIDER_REGISTRY` maps provider names to `(module_path, class_name)` tuples. Providers are lazily imported via `importlib`. Adding a new provider means adding one entry here and a new `*_provider.py` file.

**Provider contract** (`models/base_model_provider.py`): Every provider implements `fetch_models()`, `get_fallback_models()`, and `build_callable(model_id, api_key) -> Callable[[str], str]`. The `create_model_definition()` base method produces the standardized dict (`key`, `model_name`, `provider`) consumed by `initialize_models()`.

**Model definition cache** (`models/model_loader.py`): `get_model_definitions()` caches results in module-level `_model_cache` for `CACHE_DURATION_SECONDS` (1 hour, defined in `config/constants.py`). The web `/api/refresh` endpoint force-clears this cache to re-fetch from provider APIs.

**Model keys** follow the format `"{provider}/{display_name}"` (e.g. `"anthropic/Claude Sonnet 4"`). These are the keys used throughout `ApplicationManager._models`.

**Task IDs** are constants on `TaskConfiguration` in `config/constants.py`. Always use the constant (e.g. `TaskConfiguration.REFINE_PRESENTATION`), never raw strings — the prompt map in `TaskProcessor.execute_task()` uses these as dict keys.

**xAI uses the native `xai-sdk` for everything**: `models/xai_provider.py` uses `client.models.list_language_models()` (gRPC) for model listing and the chat builder pattern (`client.chat.create` → `chat.append(user(...))` → `chat.sample()`) for inference.

**SDK imports**: `anthropic`, `openai`, and `xai_sdk` are imported unconditionally at module level. `google.genai` is the exception — it uses a guarded import (`genai = None` on `ImportError`) with explicit checks in `build_callable()` and `_do_fetch_models()`. Keep this asymmetry.

**Google model lifecycle filtering** (`models/google_provider.py`): `_RETIRED_MODEL_PREFIXES` (`gemini-1.0-`, `gemini-1.5-`, `gemini-2.0-`) drops shut-down model families that Google's `models.list()` still returns. This is deliberately separate from capability filtering in `model_filter.py`.

**Model filtering** (`models/model_filter.py`): `is_text_model()` applies keyword blocklist from `ModelFiltering.NON_TEXT_KEYWORDS` and per-provider exclusions from `ModelFiltering.PROVIDER_EXCLUSIONS`. `deduplicate_models()` drops dated snapshot IDs (e.g. `gpt-4o-2024-11-20`) when a base ID (e.g. `gpt-4o`) exists.

**Circuit breaker** (`utils/error_handler.py`): Each model key gets its own `CircuitBreaker` instance in `TaskProcessor`. After 3 failures it opens for 60 seconds, raising `APIError` instead of calling the model.
