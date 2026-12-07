# AIRefiner — Project Overview & Architecture Guide

## 1. Project Purpose

**AIRefiner** is a Python-based, multi-provider AI text-processing application built for business communication workflows. It provides a unified core engine behind two user interfaces—an interactive **CLI** and a **Flask web UI**—allowing users to process text across four major LLM providers (**OpenAI**, **Anthropic**, **Google Gemini**, and **xAI Grok**) using their official native SDKs.

### Core Capabilities

1. **Text Refinement (`refine`)**: Polishes informal emails, messages, articles, and business documents for clarity, grammar, and professional tone while preserving original facts and intent.
2. **Presentation Enhancement (`refine_presentation`)**: Converts prose into concise, high-impact verbal talking points and bullet structures suited for live delivery.
3. **Intelligent Auto-Translation (`auto_translate`)**: Detects the input language automatically (via `langdetect`) and translates bidirectionally between English and Chinese:
   - English → Simplified Chinese
   - Chinese (Simplified/Traditional) → English
   - Unsupported or unrecognized languages → falls back gracefully to **Text Refinement**
4. **Iterative Improvement (CLI)**: Allows users to feed a previous successful output directly back into the same task for another refinement pass.
5. **Multi-Provider Resilience**: Dynamically discovers text-capable models from all configured providers in parallel, deduplicates dated snapshots, falls back to curated model lists when discovery fails, and protects inference calls with per-model circuit breakers.

---

## 2. Architecture Overview

AIRefiner follows a layered architecture where presentation (CLI and Web) is decoupled from business orchestration, provider adapters, prompt templates, and configuration.

```text
┌──────────────────────────────┐    ┌────────────────────────────────────────┐
│  CLI Entry Point             │    │  Web Entry Point                       │
│  main.py (AIRefinerApp)      │    │  web_main.py → web/app.py (Flask)      │
│  └── ui/console_interface.py │    │  └── web/templates/index.html          │
│      utils/input_helpers.py  │    │      web/static/{app.js,style.css}     │
└──────────────┬───────────────┘    └───────────────────┬────────────────────┘
               │ (stateful CLI session)                 │ (stateless per request)
               └───────────────────┬────────────────────┘
                                   ▼
                ┌──────────────────────────────────────┐
                │  Business Logic Layer                │
                │  core/app_manager.py                 │
                │  • ApplicationManager                │
                │  • TaskProcessor                     │
                └──────────┬────────────────┬──────────┘
                           │                │
         ┌─────────────────┘                └─────────────────┐
         ▼                                                    ▼
┌─────────────────────────────────────────┐   ┌───────────────────────────────┐
│  Provider & Model Layer                 │   │  Prompts & Utilities          │
│  models/model_loader.py (cache/parallel)│   │  prompts/refine_prompts.py    │
│  models/base_model_provider.py (ABC)    │   │  prompts/translate_prompts.py │
│  models/model_filter.py (filter/dedup)  │   │  utils/translation_handler.py │
│  models/{openai,anthropic,google,xai}_  │   │  utils/error_handler.py       │
│         provider.py                     │   │  utils/logger.py              │
└─────────────────────────────────────────┘   └───────────────────────────────┘
                                   ▲
                                   │
                ┌──────────────────────────────────────┐
                │  Configuration Layer                 │
                │  config/constants.py                 │
                │  config/config_manager.py (.env)     │
                └──────────────────────────────────────┘
```

### Startup Flow

1. Environment variables are loaded from `.env` via `python-dotenv`.
2. `config.config_manager.load_config()` reads and validates API keys (at least one valid key required).
3. `ApplicationManager.initialize()` calls `models.model_loader.initialize_models()`.
4. `get_model_definitions()` lazily imports registered providers and fetches available models concurrently via `ThreadPoolExecutor`, caching definitions in memory for 1 hour (`CACHE_DURATION_SECONDS = 3600`).
5. Each discovered model definition is converted into a plain `Callable[[str], str]` via `provider.build_callable(model_id, api_key)` and stored in `ApplicationManager._models` under the key `"{provider}/{display_name}"`.
6. Control enters either `AIRefinerApp._main_loop()` (CLI) or Flask request serving (Web).

### Request Execution Flow

- **CLI path**: `AIRefinerApp` collects selections and multi-line text through `ConsoleInterface`, then calls `ApplicationManager.process_text(text_input)`. `ApplicationManager` tracks CLI session state (`selected_model`, `selected_task`, `last_result`, `last_result_task_id`, `last_result_is_error`) and delegates execution to `TaskProcessor.execute_task(...)`.
- **Web path**: `POST /api/refine` validates `{model, task_key, text}`, resolves `task_id` from `TASKS[task_key]`, and calls `manager.task_processor.execute_task(model, text, task_id)` directly. Web requests are **stateless** and must never mutate `manager.selected_model` or `manager.selected_task`.
- **Inside `TaskProcessor.execute_task()`**:
  1. Looks up or creates a `CircuitBreaker` dedicated to `model_key`.
  2. Retrieves the model `Callable[[str], str]`.
  3. Selects the prompt template (`TranslationHandler.get_translation_prompt()` for `auto_translate`, or `prompts/refine_prompts.py` for refine tasks).
  4. Formats the prompt with `{user_text}`.
  5. Executes `circuit_breaker.call(model_callable, formatted_prompt)` and returns the resulting string, converting failures into `ProcessingError` with user-friendly messages.

---

## 3. Repository Structure

```text
airefiner/
├── main.py                         # CLI entry point (AIRefinerApp)
├── web_main.py                     # Flask web server entry point (--host, --port, --debug)
├── requirements.txt                # Runtime dependencies (official SDKs, dotenv, langdetect, flask)
├── pytest.ini                      # Pytest discovery, output flags, and custom markers
├── README.md                       # Quick-start user documentation
├── PROJECT.md                      # This project overview and architecture guide
├── AGENTS.md                       # Repository guidelines for AI coding agents
├── CLAUDE.md                       # Claude Code repository reference
├── .env                            # User-created API keys (not committed)
│
├── config/                         # Configuration and shared constants
│   ├── constants.py                # Enums, cache/temp defaults, model filter rules, task IDs, UI prefixes
│   └── config_manager.py           # TASKS menu map, APIConfiguration, ApplicationConfiguration, validation
│
├── core/                           # UI-agnostic business logic
│   └── app_manager.py              # ApplicationManager (state/lifecycle) and TaskProcessor (execution)
│
├── models/                         # Provider adapters, model discovery, caching, and filtering
│   ├── model_loader.py             # _PROVIDER_REGISTRY, parallel loading, 1-hour cache, callable initialization
│   ├── base_model_provider.py      # BaseModelProvider ABC and shared fallback/definition helpers
│   ├── model_filter.py             # is_text_model(), deduplicate_models(), natural_sort_key()
│   ├── openai_provider.py          # OpenAI (GPT) adapter via openai SDK
│   ├── anthropic_provider.py       # Anthropic (Claude) adapter via anthropic SDK
│   ├── google_provider.py          # Google (Gemini) adapter via google-genai SDK + retired-model filter
│   └── xai_provider.py             # xAI (Grok) adapter via native xai-sdk
│
├── prompts/                        # Prompt templates formatted with {user_text}
│   ├── refine_prompts.py           # REFINE_TEXT_PROMPT and REFINE_PRESENTATION_PROMPT
│   └── translate_prompts.py        # TRANSLATE_EN_TO_ZH_PROMPT and TRANSLATE_ZH_TO_EN_PROMPT
│
├── ui/                             # Terminal presentation layer (no business logic)
│   └── console_interface.py        # Grouped model menu, task menu, status/result rendering, prompts
│
├── utils/                          # Cross-cutting helpers
│   ├── error_handler.py            # Custom exception hierarchy, ErrorHandler, CircuitBreaker
│   ├── translation_handler.py      # Language detection, confidence scoring, translation routing
│   ├── input_helpers.py            # Multi-line console input terminated by "done!!!" or EOF
│   └── logger.py                   # Colored console logger with Windows emoji-to-ASCII fallback
│
├── web/                            # Flask web interface
│   ├── app.py                      # Flask app factory and JSON API routes
│   ├── templates/
│   │   └── index.html              # Single-page web UI markup
│   └── static/
│       ├── app.js                  # Vanilla JS frontend (state, API calls, provider badges, copy)
│       ├── style.css               # UI styling (including shared [hidden] visibility rules)
│       └── logo.jpg                # Brand logo asset
│
├── tests/                          # Offline pytest unit test suite (96 tests)
│   ├── conftest.py                 # Shared fixtures and test helpers
│   ├── test_app_manager.py         # ApplicationManager & TaskProcessor tests (26 tests)
│   ├── test_base_model_provider.py # BaseModelProvider & client caching tests (8 tests)
│   ├── test_config_manager.py      # API key loading & validation tests (16 tests)
│   ├── test_error_handler.py       # ErrorHandler & CircuitBreaker tests (20 tests)
│   ├── test_google_provider.py     # Offline Google provider discovery & lifecycle tests (5 tests)
│   ├── test_model_filter.py        # Text filtering, deduplication, and natural sort tests (7 tests)
│   ├── test_model_loader.py        # Lazy provider loading, cache, and init tests (3 tests)
│   ├── test_translation_handler.py # Language detection & fallback routing tests (5 tests)
│   └── test_web_app.py             # Flask route, refresh, and statelessness tests (6 tests)
│
└── docs/                           # Historical design specs and implementation plans
    └── superpowers/
        ├── plans/                  # Optimization and LangChain-removal plans
        └── specs/                  # LangChain-removal design spec
```

---

## 4. Key Components in Detail

### 4.1 Configuration (`config/`)

- **`config/constants.py`** defines all canonical constants:
  - `ModelProvider` enum: `openai`, `anthropic`, `google`, `xai`.
  - `TaskConfiguration`: `REFINE = "refine"`, `REFINE_PRESENTATION = "refine_presentation"`, `TRANSLATE_EN_TO_ZH = "en_to_zh"`, `TRANSLATE_ZH_TO_EN = "zh_to_en"`, `AUTO_TRANSLATE = "auto_translate"`.
  - Runtime defaults: `CACHE_DURATION_SECONDS = 3600`, `DEFAULT_TEMPERATURE = 0.7`, `MULTILINE_TERMINATOR = "done!!!"`.
  - `ModelFiltering`: global `NON_TEXT_KEYWORDS` blocklist (image, audio, video, embedding, code, moderation, realtime, etc.) and `PROVIDER_EXCLUSIONS`.
  - `LanguageSupport`: Unicode Chinese character range (`0x4e00`–`0x9fff`), common English words, and confidence-scoring constants.
  - `UIConfig`: CLI separators and status emoji prefixes.
- **`config/config_manager.py`**:
  - Defines `TASKS`, mapping keys `"1"`, `"2"`, `"3"` to task IDs and display names (shared by both CLI menus and Web UI task cards).
  - Loads `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, and `XAI_API_KEY` into `APIConfiguration`.
  - Validates that at least one API key is present, non-empty, and at least 10 characters long.

### 4.2 Provider & Model Layer (`models/`)

All providers inherit from `BaseModelProvider` (`models/base_model_provider.py`) and implement:
- `_do_fetch_models()` — fetches and filters live model IDs (wrapped by `fetch_models()`, which catches failures and returns `get_fallback_models()`).
- `get_fallback_models()` — returns curated fallback definitions when discovery fails or an API key is absent.
- `build_callable(model_id, api_key) -> Callable[[str], str]` — returns a closure executing a prompt string and returning plain text.

Model definitions follow the uniform structure:
```python
{"key": f"{provider_name}/{display_name}", "model_name": model_id, "provider": self}
```

| Provider | SDK Package | Discovery Call | Inference Call | Fallback Models | Provider-Specific Notes |
| --- | --- | --- | --- | --- | --- |
| **OpenAI** | `openai` | `client.models.list()` | `client.chat.completions.create()` | `gpt-4o`, `gpt-4o-mini`, `gpt-4-turbo`, `gpt-3.5-turbo` | Standard `temperature=0.7`. |
| **Anthropic** | `anthropic` | `client.models.list()` | `client.messages.create(max_tokens=4096)` | Claude Sonnet 3.5 / 3.7 / 4, Opus 4, Haiku 3.5 | Uses API `display_name` in model key (e.g., `anthropic/Claude Sonnet 4`); extracts all text content blocks safely. |
| **Google** | `google-genai` | `client.models.list()` (up to 3 retries on transient errors) | `client.models.generate_content()` | `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-3.1-pro-preview`, `gemini-2.5-flash`, `gemini-2.5-pro` | Guarded import (`genai = None` on `ImportError`); filters retired `gemini-1.0-`, `gemini-1.5-`, and `gemini-2.0-` families; skips retrying auth/client errors. |
| **xAI** | `xai-sdk` | `client.models.list_language_models()` | `client.chat.create()` → `append(user(...))` → `sample()` | `grok-4-0709`, `grok-3`, `grok-3-mini` | Uses native `xai-sdk` chat builder instead of OpenAI-compatible HTTP shim. |

**Filtering & Deduplication (`models/model_filter.py`)**:
- `is_text_model(model_id, provider)` excludes non-text models matching `ModelFiltering.NON_TEXT_KEYWORDS` or `ModelFiltering.PROVIDER_EXCLUSIONS`.
- `deduplicate_models(model_ids)` strips dated snapshot IDs (`-YYYY-MM-DD` or `-MMDD`, optionally with `-preview`) when an undated base model ID exists; otherwise retains the latest snapshot.
- `natural_sort_key(text)` sorts numeric version segments numerically (e.g., `gpt-oss-20b` before `gpt-oss-120b`).

### 4.3 Web Interface & API (`web/`)

`web_main.py` starts the Flask app built by `create_app()` in `web/app.py`. The app initializes a shared `ApplicationManager` once at startup (capturing any initialization error to return HTTP `503` gracefully rather than crashing).

| Endpoint | Method | Request Body | Response / Behavior |
| --- | --- | --- | --- |
| `/` | `GET` | — | Renders `web/templates/index.html`. |
| `/api/status` | `GET` | — | Returns `{ok, models, tasks}` (or `503` if startup failed). |
| `/api/refresh` | `POST` | — | Calls `manager.refresh_models()` to clear the 1-hour cache, re-fetch models, reset circuit breakers, and return `{ok, models, count}`. |
| `/api/refine` | `POST` | `{"model": str, "task_key": "1"\|"2"\|"3", "text": str}` | Validates inputs (`400` on invalid), runs `manager.task_processor.execute_task(...)` statelessly, returns `{ok, result, model, task}` (or `500` on processing error). |

**Frontend (`web/static/app.js` & `web/templates/index.html`)**:
- Pure vanilla JavaScript with zero frontend build dependencies.
- Groups models by provider in `<optgroup>`, displays clickable provider badges that jump to that provider's models, supports `Ctrl/Cmd+Enter` submission, live character counting, and clipboard copy with fallback.
- Visibility of banners, spinners, and output sections is controlled exclusively via the native HTML `hidden` attribute paired with CSS `[hidden]` rules (never mixed with inline `style.display`).

### 4.4 Error Handling, Circuit Breaker & Logging (`utils/`)

- **Exception Hierarchy (`utils/error_handler.py`)**:
  - `AIRefinerError` (base) → `ModelInitializationError`, `APIError`, `ProcessingError`.
- **`ErrorHandler`**: Logs technical context and maps exceptions (including HTTP `429` / `rate_limit_exceeded` and Google `ResourceExhausted`) to clean user-facing messages.
- **`CircuitBreaker`**: One instance per `model_key` inside `TaskProcessor`.
  - States: `closed` → opens after **3 consecutive failures** (`failure_threshold=3`) → stays `open` for **60 seconds** (`recovery_timeout=60.0`), immediately raising `APIError` → transitions to `half-open` to allow a probe call → resets to `closed` on success.
- **Logging (`utils/logger.py`)**: Console-only (`sys.stdout`) logger named `airefiner` with ANSI color levels and automatic emoji-to-ASCII replacement on Windows (`os.name == 'nt'`).

---

## 5. Setup & Running

### Prerequisites

- Python 3.8+
- At least one API key from OpenAI, Anthropic, Google AI, or xAI

### Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the repository root with any combination of keys you have access to:

```env
OPENAI_API_KEY=your_openai_key_here
ANTHROPIC_API_KEY=your_anthropic_key_here
GOOGLE_API_KEY=your_google_key_here
XAI_API_KEY=your_xai_key_here
```

### Running the Application

```bash
# CLI mode (Flask is not required)
python3 main.py

# Web mode (default: http://localhost:5000)
python3 web_main.py

# Web mode with custom host/port/debug
python3 web_main.py --host 0.0.0.0 --port 8080 --debug
```

---

## 6. Testing & Verification

The project uses `pytest` (configured in `pytest.ini`) for an entirely **offline** unit test suite (no live API calls required).

### Test Suite Breakdown (96 Tests)

| Test File | Tests | Focus |
| --- | --- | --- |
| `tests/test_app_manager.py` | 26 | `ApplicationManager` state transitions, `refresh_models()`, natural sorting, and `TaskProcessor` execution |
| `tests/test_error_handler.py` | 20 | Custom exceptions, rate-limit/quota messaging, and thread-safe `CircuitBreaker` state machine |
| `tests/test_config_manager.py` | 16 | Environment variable loading, API key validation rules, and `get_config()` lifecycle |
| `tests/test_base_model_provider.py` | 8 | `BaseModelProvider` fallback behavior, model definitions, and cached SDK client reuse |
| `tests/test_model_filter.py` | 7 | Text-model keyword/provider filtering, snapshot deduplication, and natural sort key |
| `tests/test_web_app.py` | 6 | Flask routes (`/api/status`, `/api/refine`, `/api/refresh`), validation, error responses, and CLI state isolation |
| `tests/test_google_provider.py` | 5 | Offline Google discovery, retired Gemini filtering, client reuse, auth error fast-fail, and empty-response guard |
| `tests/test_translation_handler.py` | 5 | EN ↔ ZH detection, unsupported/empty fallback to refine, and confidence bounds |
| `tests/test_model_loader.py` | 3 | Skipping unconfigured providers, 1-hour cache + `clear_cache()`, and callable initialization errors |

### Verification Commands

```bash
# Run full offline unit test suite
python3 -m pytest tests/

# Run a single test file
python3 -m pytest tests/test_app_manager.py

# Run a single test case
python3 -m pytest tests/test_app_manager.py::TestTaskProcessor::test_execute_task_success

# Validate web frontend JavaScript syntax
node --check web/static/app.js
```

---

## 7. Extending AIRefiner & Maintenance Notes

### Adding a New AI Provider

1. Add the provider enum value to `ModelProvider` (and any provider-specific exclusions to `ModelFiltering.PROVIDER_EXCLUSIONS`) in `config/constants.py`.
2. Add its API key field and env var lookup to `APIConfiguration` in `config/config_manager.py`.
3. Create `models/<provider>_provider.py` subclassing `BaseModelProvider` and implementing `_do_fetch_models()`, `get_fallback_models()`, and `build_callable()`.
4. Register the `(module_path, class_name)` entry in `_PROVIDER_REGISTRY` in `models/model_loader.py`.
5. Add offline unit tests under `tests/`.

### Adding a New Task

1. Add a constant to `TaskConfiguration` in `config/constants.py`.
2. Add the menu/API entry to `TASKS` in `config/config_manager.py`.
3. Define the `{user_text}` prompt template in `prompts/` and wire it in `TaskProcessor.execute_task()` (`core/app_manager.py`).
4. Add UI icon/description metadata to `TASK_META` in `web/static/app.js`.

### Important Codebase Caveats

- **Deferred prompt import in `TaskProcessor.execute_task()`**: `from prompts import refine_prompts` is intentionally imported inside `execute_task()` so tests can patch `prompts.refine_prompts.*` directly. Moving it to module level breaks existing test patches.
- **Guarded `google.genai` import**: Unlike `openai`, `anthropic`, and `xai_sdk`, `google.genai` uses a guarded `try/except ImportError` (`genai = None`) in `models/google_provider.py` so offline tests can patch it cleanly even when optional dependencies differ.
- **Stateless Web API**: `web/app.py` must continue calling `manager.task_processor.execute_task(...)` directly without mutating `manager.selected_model` or `manager.selected_task`.
- **Shared SDK Client Caching**: `BaseModelProvider._get_or_create_client()` caches a single SDK client per provider instance (keyed by API key) across discovery and all model callables to minimize startup overhead and enable connection pooling.
