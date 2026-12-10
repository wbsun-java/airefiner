# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Run the CLI application
python3 main.py

# Run the web interface (Flask, http://127.0.0.1:5000 — loopback by default; --host 0.0.0.0 to expose)
python3 web_main.py
python3 web_main.py --port 8080 --debug

# Install runtime + dev dependencies (pytest, ruff — not in requirements.txt)
uv pip install -r requirements-dev.txt

# Lint (config in pyproject.toml; CI runs ruff + pytest + node --check)
ruff check .

# Run all unit tests
python3 -m pytest tests/

# Run a single test file
python3 -m pytest tests/test_app_manager.py

# Run a single test
python3 -m pytest tests/test_app_manager.py::TestTaskProcessor::test_execute_task_success
```

Live provider calls require real API keys in `.env` and are not part of the default unit suite. Flask is only needed for web mode, not the CLI.

## Architecture

Two entry points share the same core; all business logic lives below the entry-point layer:

```text
main.py (AIRefinerApp, CLI)      web_main.py → web/app.py (Flask app factory)
  └── ui/console_interface.py      └── web/templates + web/static (vanilla JS UI)
  └────────────┬────────────────────────────┘
        core/app_manager.py        # ApplicationManager + TaskProcessor — no I/O
        └── models/model_loader.py # Orchestrates provider loading and initialization
              └── models/*_provider.py  # One file per AI provider
```

**Startup flow:** `load_config()` → `app_manager.initialize()` → `model_loader.initialize_models()` → `get_model_definitions()` (fetches from all configured providers in parallel via `ThreadPoolExecutor`; no cache) → main loop (CLI) or Flask routes (web).

**Request flow:** UI collects text → `ApplicationManager.process_text()` → `TaskProcessor.execute_task()` → formats the task prompt with `{user_text}` → invokes the model `Callable[[str], str]` through the model's `CircuitBreaker`.

**Web API** (`web/app.py`): `GET /api/status` (models + tasks), `POST /api/refresh` (re-fetches models; retries startup if it had failed), `POST /api/refine` (`{model, task_key, text}`). The web layer is stateless: it calls `manager.task_processor.execute_task(model, text, task_id)` directly and must NOT mutate `manager.selected_model` / `manager.selected_task` — those are CLI session state.

## Key Design Patterns

**Provider registry pattern** (`models/model_loader.py`): `_PROVIDER_REGISTRY` maps provider names to `(module_path, class_name)` tuples. Providers are lazily imported via `importlib`. Adding a new provider means adding one entry here and a new `*_provider.py` file.

**Provider contract** (`models/base_model_provider.py`): Every provider implements `fetch_models()`, `get_fallback_models()`, and `build_callable(model_id, api_key) -> Callable[[str], str]`. The `create_model_definition()` base method produces the standardized dict (`key`, `model_name`, `provider`) consumed by `initialize_models()`.

**No model cache** (`models/model_loader.py`): `get_model_definitions()` fetches from all configured providers in parallel every time it is called — once at startup and on each `/api/refresh`. (A former in-memory cache was removed because it never got a hit.)

**Provider labels**: `PROVIDER_LABELS` / `provider_label()` in `config/constants.py` are the single source of display names (`xAI`, `OpenAI`, …); the CLI uses them and `/api/status` sends them to the web UI.

**Model keys** follow the format `"{provider}/{display_name}"` (e.g. `"anthropic/Claude Sonnet 4"`). These are the keys used throughout `ApplicationManager._models`.

**Task IDs** are constants on `TaskConfiguration` in `config/constants.py`. Always use the constant (e.g. `TaskConfiguration.REFINE_PRESENTATION`), never raw strings — the prompt map in `TaskProcessor.execute_task()` uses these as dict keys.

**xAI uses the native `xai-sdk`**: `models/xai_provider.py` uses `client.models.list_language_models()` for model listing and the chat builder pattern (`client.chat.create` → `chat.append(user(...))` → `chat.sample()`) for inference.

**SDK imports**: `anthropic`, `openai`, and `xai_sdk` are imported unconditionally at module level. `google.genai` is the exception — it uses a guarded import (`genai = None` on `ImportError`) with an explicit check in `_get_client()`. Keep this asymmetry.

**Google model lifecycle filtering** (`models/google_provider.py`): `_RETIRED_MODEL_PREFIXES` (`gemini-1.0-`, `gemini-1.5-`, `gemini-2.0-`) drops shut-down model families that Google's `models.list()` still returns. This is deliberately separate from capability filtering in `model_filter.py`.

**Model filtering** (`models/model_filter.py`): `is_text_model()` applies the `ModelFiltering.NON_TEXT_KEYWORDS` blocklist and per-provider `ModelFiltering.PROVIDER_EXCLUSIONS` using **whole-word** matching (ID split on `- _ . : /`; keywords of 5+ chars also match a word prefix). Add a test for every new keyword. `deduplicate_models()` drops dated snapshot IDs — trailing (`gpt-4o-2024-11-20`) or inline (`grok-4.20-0309-reasoning`) — when a base ID exists. `clean_display_name()` strips dates from the UI display name only; `model_name` keeps the real API ID.

**Circuit breaker** (`utils/error_handler.py`): Each model key gets its own `CircuitBreaker` instance in `TaskProcessor`, built with `is_failure=is_transient_error`, so permanent errors (4xx except 408/409/429, or gRPC invalid-argument/auth codes) and out-of-credit errors (`is_billing_error()`: 402, or "no credits"/"credits are depleted"/`insufficient_quota`, even when sent as a 429) never count; billing errors also get their own user message instead of "rate limit, wait and try again". After 3 counted failures it opens for 60 seconds, raising `APIError` instead of calling the model, then allows exactly one half-open probe.

**Model tuning params**: OpenAI non-reasoning models get `temperature`; reasoning families (`is_reasoning_model()`: `o\d*`, `gpt-5`+) get `reasoning_effort="low"` instead. Gemini 3+ gets `thinking_level="LOW"`. Anthropic gets `output_config={"effort": "low"}` and never `temperature` (removed in anthropic SDK 2.x and rejected by the API). If the API returns a 400 naming one of these params, the callable drops it and retries. `tests/test_provider_callables.py` binds the sent kwargs to the real SDK signatures, so a removed SDK parameter fails the tests. Every provider SDK client gets `REQUEST_TIMEOUT_SECONDS` from `config/constants.py`.

## Configuration

API keys are loaded from `.env` via `python-dotenv`. Supported variables: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, `XAI_API_KEY`. At least one must be set.

`config/config_manager.py` holds the `TASKS` dict (maps menu numbers `"1"–"3"` to task dicts). This must stay in sync with `TaskConfiguration` constants in `config/constants.py`.

## Test Mocking Notes

Tests in `tests/test_app_manager.py` patch `prompts.refine_prompts` at its source module path (not at `core.app_manager.*`). This works because `execute_task()` uses a deferred import. Do not move that import to module level — it breaks the patches.

Model objects in `_models` are `Callable[[str], str]`. In tests, use `Mock(return_value="some text")` as the model — the mock is called with the fully-formatted prompt string.
