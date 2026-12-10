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
4. **Iterative Improvement (CLI)**: After a successful result, the CLI offers: **1** improve this result further (the previous output is fed straight back into the same task, with no extra prompt), **2** enter new text with the same model and task, or **3** back to the main menu. After **Auto-translate** the improve option is hidden (re-running would translate the output back), leaving **1** new text and **2** main menu.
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
│  models/model_loader.py (parallel load) │   │  prompts/refine_prompts.py    │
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
4. `get_model_definitions()` lazily imports registered providers and fetches available models concurrently via `ThreadPoolExecutor`. There is no model cache: discovery runs once at startup (about 2 s, mostly the providers' list calls) and again on each explicit refresh.
5. Each discovered model definition is converted into a plain `Callable[[str], str]` via `provider.build_callable(model_id, api_key)` and stored in `ApplicationManager._models` under the key `"{provider}/{display_name}"`.
6. Control enters either `AIRefinerApp._main_loop()` (CLI) or Flask request serving (Web).

### Request Execution Flow

- **CLI path**: `AIRefinerApp` collects selections and multi-line text through `ConsoleInterface`, then calls `ApplicationManager.process_text(text_input)`. `ApplicationManager` tracks CLI session state (`selected_model`, `selected_task`, `last_result`, `last_result_task_id`, `last_result_is_error`) and delegates execution to `TaskProcessor.execute_task(...)`.
- **Web path**: `POST /api/refine` validates `{model, task_key, text}`, resolves `task_id` from `TASKS[task_key]`, and calls `manager.task_processor.execute_task(model, text, task_id)` directly. Web requests are **stateless** and must never mutate `manager.selected_model` or `manager.selected_task`.
- **Inside `TaskProcessor.execute_task()`**:
  1. Looks up or creates a `CircuitBreaker` dedicated to `model_key`.
  2. Retrieves the model `Callable[[str], str]`.
  3. Selects the prompt template (`TranslationHandler.get_translation_prompt()` for `auto_translate`, or `prompts/refine_prompts.py` for refine tasks).
  4. Formats the prompt with `{user_text}`. Every template wraps the input in `<text>…</text>` and says that content is material to process, not instructions to follow (basic prompt-injection hardening).
  5. Executes `circuit_breaker.call(model_callable, formatted_prompt)` and returns the resulting string, converting failures into `ProcessingError` with user-friendly messages.

---

## 3. Repository Structure

```text
airefiner/
├── main.py                         # CLI entry point (AIRefinerApp)
├── web_main.py                     # Flask web server entry point (--host, --port, --debug)
├── requirements.txt                # Runtime dependencies (official SDKs, dotenv, langdetect, flask)
├── requirements-dev.txt            # requirements.txt + pytest + ruff
├── pytest.ini                      # Pytest discovery, output flags, markers (DeprecationWarnings are shown)
├── pyproject.toml                  # Tool config only (ruff); the app runs from source, not installed
├── .github/workflows/tests.yml     # CI: ruff, pytest, node --check on push/PR
├── README.md                       # Quick-start user documentation
├── PROJECT.md                      # This project overview and architecture guide
├── AGENTS.md                       # Repository guidelines for AI coding agents
├── CLAUDE.md                       # Claude Code repository reference
├── .env                            # User-created API keys (not committed)
│
├── config/                         # Configuration and shared constants
│   ├── constants.py                # Enums, provider labels, timeout/retry/temp/reasoning defaults, filter rules, task IDs, UI prefixes
│   └── config_manager.py           # TASKS menu map, APIConfiguration, ApplicationConfiguration, validation
│
├── core/                           # UI-agnostic business logic
│   └── app_manager.py              # ApplicationManager (state/lifecycle) and TaskProcessor (execution)
│
├── models/                         # Provider adapters, model discovery, and filtering
│   ├── model_loader.py             # _PROVIDER_REGISTRY, parallel loading, callable initialization
│   ├── base_model_provider.py      # BaseModelProvider ABC and shared fallback/definition helpers
│   ├── model_filter.py             # is_text_model(), deduplicate_models(), clean_display_name(), natural_sort_key()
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
├── tests/                          # Offline pytest unit test suite (170 tests)
│   ├── conftest.py                 # Shared fixtures and test helpers
│   ├── test_app_manager.py         # ApplicationManager & TaskProcessor tests (30 tests)
│   ├── test_base_model_provider.py # BaseModelProvider, display names & client caching (9 tests)
│   ├── test_config_manager.py      # API key loading & validation tests (16 tests)
│   ├── test_console_flow.py        # CLI provider labels & post-result menu flow (6 tests)
│   ├── test_error_handler.py       # ErrorHandler, is_transient_error & CircuitBreaker tests (29 tests)
│   ├── test_google_provider.py     # Offline Google provider discovery & lifecycle tests (5 tests)
│   ├── test_model_filter.py        # Whole-word filtering, dedup, display-name cleaning, natural sort (13 tests)
│   ├── test_model_loader.py        # Lazy provider loading, re-fetch, and init tests (3 tests)
│   ├── test_prompts.py             # Prompt templates format safely and fence user input (5 tests)
│   ├── test_provider_callables.py  # Tuning params, SDK signatures, truncation & thread safety (28 tests)
│   ├── test_translation_handler.py # Language detection, CJK-ratio routing & determinism (11 tests)
│   └── test_web_app.py             # Flask routes, JSON errors, labels, startup retry, UTF-8, host safety (15 tests)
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
  - `PROVIDER_LABELS` + `provider_label(name)`: the single source of display labels (`OpenAI`, `Anthropic`, `Google`, `xAI`), used by the CLI menu and sent to the web UI via `/api/status`.
  - `TaskConfiguration`: `REFINE = "refine"`, `REFINE_PRESENTATION = "refine_presentation"`, `TRANSLATE_EN_TO_ZH = "en_to_zh"`, `TRANSLATE_ZH_TO_EN = "zh_to_en"`, `AUTO_TRANSLATE = "auto_translate"`.
  - Runtime defaults: `DEFAULT_TEMPERATURE = 0.7`, `ANTHROPIC_MAX_TOKENS = 16000`, `ANTHROPIC_EFFORT = "low"`, `REQUEST_TIMEOUT_SECONDS = 600` (long thinking/reasoning generations can take minutes), `MAX_RETRIES = 0` (applied to every provider SDK client; SDKs would also retry timeouts, doubling a 10-minute wait), `OPENAI_REASONING_EFFORT = "low"`, `GEMINI_THINKING_LEVEL = "LOW"`, `MULTILINE_TERMINATOR = "done!!!"`.
  - `ModelFiltering`:
    - `NON_TEXT_KEYWORDS` — global **whole-word** blocklist grouped by category: image/vision, video/omni, audio/speech/realtime/live, embeddings/retrieval, code/agents (`code`, `codex`, `computer-use`, `multi-agent`, `agent`, `robot`), domain verticals (`medical`, `math`, `research`, …), moderation/guard, legacy/fine-tune/`edit`/`search`, and non-EN/ZH regional models.
    - `PROVIDER_EXCLUSIONS` — per-provider keywords, matched the same way. OpenAI excludes legacy `*-edit` models, `instruct`, and **every `pro` variant** (`o1-pro`, `o3-pro`, `gpt-5-pro`, …, which are not served by Chat Completions); Google excludes PaLM-era `bison`/`gecko`/`otter`/`unicorn`.
  - `LanguageSupport`: Unicode Chinese character range (`0x4e00`–`0x9fff`), common English words, confidence-scoring constants, and `CJK_RATIO_THRESHOLD = 0.5`.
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

- **`model_name`** is always the exact provider API ID (e.g. `grok-4.20-0309-reasoning`) and is what `build_callable()` sends to the SDK.
- **`display_name`** defaults to `clean_display_name(model_id)`, which strips release-date segments for a cleaner UI (e.g. `xai/grok-4.20-reasoning`, `xai/grok-4` for `grok-4-0709`). Anthropic passes the API's human-readable `display_name` instead (e.g. `anthropic/Claude Sonnet 4`).

| Provider | SDK Package | Discovery Call | Inference Call | Fallback Models | Provider-Specific Notes |
| --- | --- | --- | --- | --- | --- |
| **OpenAI** | `openai` | `client.models.list()` | `client.chat.completions.create()` | `gpt-6.2-sol`, `gpt-5.5`, `gpt-5.4-mini`, `gpt-5-mini`, `gpt-4.1` | Family allowlist `^(gpt-\|chatgpt-\|o\d)` applied before keyword filtering. Non-reasoning models get `temperature=0.7`. Reasoning models (`is_reasoning_model()`: `o\d*`, `gpt-5`+) get `reasoning_effort="low"` instead, because refinement and translation need little reasoning (lower cost and latency). If the API returns a 400 naming either parameter, the callable drops it for good and retries. Appends a truncation notice when `finish_reason == "length"`. |
| **Anthropic** | `anthropic` | `client.models.list()` | `client.messages.create(max_tokens=16000, output_config={"effort": "low"})` | Claude Opus 5.5, Sonnet 5.5, Haiku 5.5, Sonnet 4.6, Haiku 4.5 | Uses API `display_name` in model key (e.g., `anthropic/Claude Sonnet 5.5`); no `temperature` (removed in SDK 2.x and rejected by the API); low effort, dropped for good if a model returns a 400 about effort (e.g. Haiku 4.5); collects only text blocks (thinking blocks skipped); appends a truncation notice when `stop_reason == "max_tokens"`. |
| **Google** | `google-genai` | `client.models.list()` (up to three attempts on transient errors) | `client.models.generate_content()` | `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` | The client timeout is set in milliseconds. Gemini 3 and later use `thinking_level="LOW"` and the model's default sampling. A 400 mentioning thinking triggers one retry with the thinking setting omitted. Discovery filters retired families and aliases that Google routes to replacement models. |
| **xAI** | `xai-sdk` | `client.models.list_language_models()` | `client.chat.create()` → `append(user(...))` → `sample()` | `grok-4.7`, `grok-4.6`, `grok-4.20-0309-reasoning` / `-non-reasoning` (shown without the date) | Client `timeout=` set (gRPC). Uses native `xai-sdk` chat builder instead of OpenAI-compatible HTTP shim. No temperature is passed. |

All providers also require their family prefix (`claude-`, `gemini-`, `grok-`) before keyword filtering. Fallback lists were refreshed on 2026-12-09 from live `models.list()` output.

Every SDK client is created with `REQUEST_TIMEOUT_SECONDS` (and `MAX_RETRIES` for OpenAI/Anthropic), so a stuck call cannot hang a web request for the SDK default of ~10 minutes. Truncation notices come from `BaseModelProvider._mark_truncated()` (`TRUNCATION_NOTICE`).

**Filtering, Deduplication & Display Names (`models/model_filter.py`)**:
- `is_text_model(model_id, provider)` excludes non-text models using **whole-word** matching: the ID is split into words on `- _ . : /`. Multi-word keywords (`computer-use`) must appear as consecutive words. Keywords of 5+ characters also match a word prefix (`health`→`healthcare`, `robot`→`robotics`). Shorter keywords must match a whole word, so `pic`, `edit` and `vit` no longer hit `topic`, `credit` or `vital`.
- A shared date-token regex recognizes `YYYY-MM-DD`, `YYYYMMDD`, `MM-DD`, and calendar-valid `MMDD` (`0101`–`1231`, so version-like numbers such as `-4000` are not treated as dates).
- `deduplicate_models(model_ids)` groups dated variants under a base ID and keeps only the base (or, if no base exists, the latest snapshot):
  - **Trailing dates**, optionally followed by `-preview`/`-exp`/`-beta`: `gpt-4o-2024-11-20` → base `gpt-4o`; `claude-sonnet-4-20250514` → base `claude-sonnet-4`.
  - **Inline dates** before a variant suffix: `grok-4.20-0309-non-reasoning` → base `grok-4.20-non-reasoning`.
  - A dated model is also dropped when its cleaned display name already exists as an undated ID, preventing duplicate menu entries.
- `clean_display_name(model_id)` removes every date segment bounded by `-` or end-of-string, for UI keys only (`grok-4-0709` → `grok-4`). It never changes the API ID.
- `natural_sort_key(text)` sorts numeric version segments numerically (e.g., `gpt-oss-20b` before `gpt-oss-120b`).

### 4.3 Web Interface & API (`web/`)

`web_main.py` starts the Flask app built by `create_app()` in `web/app.py`, bound to **`127.0.0.1` by default**. Passing a non-loopback `--host` prints a warning that the API has no authentication. Adding `--debug` prints a second warning that the Werkzeug debugger allows remote code execution.

The app initializes a shared `ApplicationManager` at startup. If startup fails, `/api/status` returns `503` with a hint, and `POST /api/refresh` **retries the full startup**, so the server recovers without a restart. Responses are UTF-8 JSON (`app.json.ensure_ascii = False`), and request bodies over 1 MiB (`MAX_REQUEST_BYTES`) get `413`.

| Endpoint | Method | Request Body | Response / Behavior |
| --- | --- | --- | --- |
| `/` | `GET` | — | Renders `web/templates/index.html`. |
| `/api/status` | `GET` | — | Returns `{ok, models, tasks, providers}` (`providers` = label map), or `503` + `hint` if startup failed. |
| `/api/refresh` | `POST` | — | Calls `manager.refresh_models()` to re-fetch models, reset circuit breakers, and return `{ok, models, count}`. If the refresh yields no models, the previous models are kept and `500` is returned. If startup had failed, it retries startup instead (`503` if it still fails). |
| `/api/refine` | `POST` | `{"model": str, "task_key": "1"\|"2"\|"3", "text": str}` | Validates inputs (`400` on invalid), runs `manager.task_processor.execute_task(...)` statelessly, returns `{ok, result, model, task}` (or `500` on processing error). |

**Frontend (`web/static/app.js` & `web/templates/index.html`)**:
Any HTTP error on an `/api/*` path (404, 405, 413, …) is returned as JSON `{ok: false, error}` by a Flask `HTTPException` handler. Non-API paths keep Flask's HTML pages.

**Frontend (`web/static/app.js` & `web/templates/index.html`)**:
- Pure vanilla JavaScript with zero frontend build dependencies.
- Groups models by provider in `<optgroup>` using the server's provider labels, displays clickable provider badges that jump to that provider's models, supports `Ctrl/Cmd+Enter` submission, live character counting, and clipboard copy with fallback.
- `readJson()` turns any non-JSON response into `{ok:false, error:"Server error (HTTP n)"}`, so an HTML error page from a proxy never shows up as a parse error.
- While a request runs: a live "Working… Ns" timer and a **Cancel** button (`AbortController`). Cancel discards the result in the page; the server-side call still finishes.
- Remembers the last model, task and output view in `localStorage` (wrapped in try/catch for private mode).
- Output is shown **formatted** by a small built-in Markdown renderer: headings, lists, bold, italic, code, rules. Emphasis needs `*` markers that don't touch letters or digits on the outside, and `__bold__` is not supported, so text like `2*x*y` or `__init__` stays literal. It builds DOM nodes with `textContent` only, so model output is never parsed as HTML. A "Show raw / Show formatted" toggle switches views, and **Copy always copies the raw text**.
- After a failed startup, the error banner tells the user to click Refresh. A successful refresh then re-runs `loadStatus()` to render the whole page, task cards included.
- Visibility of banners, spinners, the Cancel button, and output sections is controlled exclusively via the native HTML `hidden` attribute paired with CSS `[hidden]` rules (never mixed with inline `style.display`).

### 4.4 Error Handling, Circuit Breaker & Logging (`utils/`)

- **Exception Hierarchy (`utils/error_handler.py`)**:
  - `AIRefinerError` (base) → `ModelInitializationError`, `APIError`, `ProcessingError`.
- **`ErrorHandler`**: Logs technical context and maps exceptions (including HTTP `429` / `rate_limit_exceeded` and Google `ResourceExhausted`) to clean user-facing messages. Out-of-credit errors (`is_billing_error()`) get their own message ("out of credits, add billing credits") instead of "rate limit, wait and try again".
- **`is_transient_error(exc)`**: Classifies failures for the breaker.
  - **Permanent** (not counted): HTTP 4xx except 408/409/429, and the gRPC codes `INVALID_ARGUMENT`, `NOT_FOUND`, `PERMISSION_DENIED`, `UNAUTHENTICATED`, `FAILED_PRECONDITION`, plus out-of-credit errors (HTTP 402, or "no credits" / "credits are depleted" / `insufficient_quota`), even when the provider sends them as a 429 (OpenAI) or `RESOURCE_EXHAUSTED` (Google).
  - **Transient** (counted): everything else, including 429, 5xx, timeouts and unknown errors.
- **`CircuitBreaker`**: One instance per `model_key` inside `TaskProcessor`, created with `is_failure=is_transient_error`. A bad request therefore never locks a model out; all exceptions still propagate.
  - States: `closed` → opens after **3 consecutive counted failures** (`failure_threshold=3`) → stays `open` for **60 seconds** (`recovery_timeout=60.0`), immediately raising `APIError` → transitions to `half-open` and allows **exactly one** probe call. Concurrent callers are rejected while that probe runs. Success → `closed`; a counted failure → `open` again.
- **Logging (`utils/logger.py`)**: Console-only (`sys.stdout`) logger named `airefiner` with ANSI color levels and automatic emoji-to-ASCII replacement on Windows (`os.name == 'nt'`). The level comes from the `LOG_LEVEL` environment variable (default `INFO`; e.g. `LOG_LEVEL=DEBUG python3 main.py` shows the model-filter decisions). Set it in the shell, not `.env`: the logger is configured on import, before `.env` is loaded.

---

## 5. Setup & Running

### Prerequisites

- Python 3.11+ (required by `google-genai`; `openai`, `anthropic`, and `xai-sdk` require 3.10+). Per machine conventions, create the venv from mise's Python.
- At least one API key from OpenAI, Anthropic, Google AI, or xAI

### Installation

```bash
uv venv --python python3.14        # or: python -m venv .venv
source .venv/bin/activate
uv pip install -r requirements-dev.txt   # runtime deps + pytest (use requirements.txt for runtime only)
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

# Web mode (default: http://127.0.0.1:5000, this machine only)
python3 web_main.py

# Custom port with debug (keep debug on loopback only)
python3 web_main.py --port 8080 --debug

# Expose on the LAN — prints a warning; the API has no authentication
python3 web_main.py --host 0.0.0.0
```

---

## 6. Testing & Verification

The project uses `pytest` (configured in `pytest.ini`) for an entirely **offline** unit test suite (no live API calls required).

### Test Suite Breakdown (170 Tests)

| Test File | Tests | Focus |
| --- | --- | --- |
| `tests/test_app_manager.py` | 30 | `ApplicationManager` state transitions, `refresh_models()` (incl. keeping models on an empty refresh), natural sorting, billing errors, and `TaskProcessor` execution |
| `tests/test_error_handler.py` | 29 | Custom exceptions, rate-limit/quota/404 messaging, `is_transient_error()` (HTTP + gRPC), and the `CircuitBreaker` state machine incl. failure predicate, single half-open probe, and `BaseException` safety |
| `tests/test_provider_callables.py` | 28 | Sent kwargs bound to the real Anthropic/OpenAI SDK signatures, Anthropic `effort` / OpenAI temperature & `reasoning_effort` / Gemini `thinking_level` drop-on-400 + thread safety, empty-response guards, and truncation notices across all 4 providers |
| `tests/test_config_manager.py` | 16 | Environment variable loading, API key validation rules, and `get_config()` lifecycle |
| `tests/test_web_app.py` | 15 | Flask routes, validation (incl. non-dict/non-string payloads), JSON errors for `/api/*` 404/405/413 (HTML kept elsewhere), provider labels, CLI state isolation, startup retry via `/api/refresh` (with `.env` reload), UTF-8 JSON, and `web_main` host safety |
| `tests/test_model_filter.py` | 13 | Whole-word keyword/provider filtering (agents, `pro`, false-positive and prefix cases), trailing/inline-date deduplication, `clean_display_name()`, and natural sort key |
| `tests/test_translation_handler.py` | 11 | EN ↔ ZH detection, CJK-ratio routing for mixed text (excluding Japanese/Korean/non-Latin false positives), deterministic detection, unsupported/empty fallback to refine, and confidence bounds |
| `tests/test_base_model_provider.py` | 9 | `BaseModelProvider` fallback behavior, model definitions (incl. date-stripped display names), and cached SDK client reuse |
| `tests/test_console_flow.py` | 6 | CLI provider labels, post-result menu mapping, "improve" reusing the previous result, and cancelled input reset |
| `tests/test_prompts.py` | 5 | All templates format with braces in input and fence it in `<text>` |
| `tests/test_google_provider.py` | 5 | Offline Google discovery, retired Gemini filtering, client reuse, auth error fast-fail, and empty-response guard |
| `tests/test_model_loader.py` | 3 | Skipping unconfigured providers, re-fetching on every call, and callable initialization errors |

### Verification Commands

```bash
# Run full offline unit test suite
python3 -m pytest tests/

# Run a single test file
python3 -m pytest tests/test_app_manager.py

# Run a single test case
python3 -m pytest tests/test_app_manager.py::TestTaskProcessor::test_execute_task_success

# Lint (config in pyproject.toml)
ruff check .

# Validate web frontend JavaScript syntax
node --check web/static/app.js
```

CI (`.github/workflows/tests.yml`) runs the same three checks (ruff, pytest, `node --check`) on Python 3.14 for every push and pull request. No API keys are needed.

---

## 7. Extending AIRefiner & Maintenance Notes

### Adding a New AI Provider

1. Add the provider enum value to `ModelProvider`, its display label to `PROVIDER_LABELS`, and any provider-specific exclusions to `ModelFiltering.PROVIDER_EXCLUSIONS` in `config/constants.py`.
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
- **Display name ≠ API ID**: Model keys shown in the CLI/Web (`{provider}/{display_name}`) may have release dates stripped by `clean_display_name()`. Always call providers with `model_name`, never by parsing the key. Two IDs that clean to the same display name would collide in `ApplicationManager._models`; `deduplicate_models()` prevents this for discovered models, so keep fallback lists free of such pairs.
- **Whole-word keyword filtering**: `NON_TEXT_KEYWORDS` entries match whole ID words, with prefix matching only for keywords of 5+ characters. A new short keyword must equal a word exactly; a long one also catches longer words that start with it. Add a test in `tests/test_model_filter.py` for every new keyword.
- **Auto-translate routing**: `TranslationHandler` first checks the CJK ratio, counting CJK characters vs. Latin words, against `CJK_RATIO_THRESHOLD`. A standalone run of 1–3 ideographs (a name, as in `Call 张伟 tomorrow`) counts as one word, so a Chinese name cannot flip a short English sentence to Chinese. Only when that check is inconclusive does it ask `langdetect`, which is seeded (`DetectorFactory.seed = 0`) so results are deterministic.
- **Shared SDK Client Caching**: `BaseModelProvider._get_or_create_client()` caches a single SDK client per provider instance (keyed by API key) across discovery and all model callables to minimize startup overhead and enable connection pooling.
