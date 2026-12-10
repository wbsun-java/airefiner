---
description: Key design patterns used in this codebase
---

**Provider registry pattern** (`models/model_loader.py`): `_PROVIDER_REGISTRY` maps provider names to `(module_path, class_name)` tuples. Providers are lazily imported via `importlib`. Adding a new provider means adding one entry here and a new `*_provider.py` file.

**Provider contract** (`models/base_model_provider.py`): Every provider implements `fetch_models()`, `get_fallback_models()`, and `build_callable(model_id, api_key) -> Callable[[str], str]`. The `create_model_definition()` base method produces the standardized dict (`key`, `model_name`, `provider`) consumed by `initialize_models()`.

**No model cache** (`models/model_loader.py`): `get_model_definitions()` fetches from all configured providers in parallel every time it is called — once at startup and on each `/api/refresh`. (A former in-memory cache was removed because it never got a hit.)

**Provider labels**: `PROVIDER_LABELS` / `provider_label()` in `config/constants.py` are the single source of display names (`xAI`, `OpenAI`, …); the CLI uses them and `/api/status` sends them to the web UI.

**Model keys** follow the format `"{provider}/{display_name}"` (e.g. `"anthropic/Claude Sonnet 4"`). These are the keys used throughout `ApplicationManager._models`.

**Task IDs** are constants on `TaskConfiguration` in `config/constants.py`. Always use the constant (e.g. `TaskConfiguration.REFINE_PRESENTATION`), never raw strings — the prompt map in `TaskProcessor.execute_task()` uses these as dict keys.

**xAI uses the native `xai-sdk` for everything**: `models/xai_provider.py` uses `client.models.list_language_models()` (gRPC) for model listing and the chat builder pattern (`client.chat.create` → `chat.append(user(...))` → `chat.sample()`) for inference.

**SDK imports**: `anthropic`, `openai`, and `xai_sdk` are imported unconditionally at module level. `google.genai` is the exception — it uses a guarded import (`genai = None` on `ImportError`) with an explicit check in `_get_client()`. Keep this asymmetry.

**Google model lifecycle filtering** (`models/google_provider.py`): `_RETIRED_MODEL_PREFIXES` (`gemini-1.0-`, `gemini-1.5-`, `gemini-2.0-`) drops shut-down model families that Google's `models.list()` still returns. This is deliberately separate from capability filtering in `model_filter.py`.

**Model filtering** (`models/model_filter.py`): `is_text_model()` applies the `ModelFiltering.NON_TEXT_KEYWORDS` blocklist and per-provider `ModelFiltering.PROVIDER_EXCLUSIONS` using **whole-word** matching (ID split on `- _ . : /`; keywords of 5+ chars also match a word prefix). Add a test for every new keyword. `deduplicate_models()` drops dated snapshot IDs — trailing (`gpt-4o-2024-11-20`) or inline (`grok-4.20-0309-reasoning`) — when a base ID exists. `clean_display_name()` strips dates from the UI display name only; `model_name` keeps the real API ID.

**Circuit breaker** (`utils/error_handler.py`): Each model key gets its own `CircuitBreaker` instance in `TaskProcessor`, built with `is_failure=is_transient_error`, so permanent errors (4xx except 408/409/429, or gRPC invalid-argument/auth codes) and out-of-credit errors (`is_billing_error()`: 402, or "no credits"/"credits are depleted"/`insufficient_quota`, even when sent as a 429) never count; billing errors also get their own user message instead of "rate limit, wait and try again". After 3 counted failures it opens for 60 seconds, raising `APIError` instead of calling the model, then allows exactly one half-open probe.

**Model tuning params**: OpenAI non-reasoning models get `temperature`; reasoning families (`is_reasoning_model()`: `o\d*`, `gpt-5`+) get `reasoning_effort="low"` instead. Gemini 3+ gets `thinking_level="LOW"`. Anthropic gets `output_config={"effort": "low"}` and never `temperature` (removed in anthropic SDK 2.x and rejected by the API). If the API returns a 400 naming one of these params, the callable drops it and retries. `tests/test_provider_callables.py` binds the sent kwargs to the real SDK signatures, so a removed SDK parameter fails the tests. Every provider SDK client gets `REQUEST_TIMEOUT_SECONDS` from `config/constants.py`.
