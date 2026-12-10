# AIRefiner

A console and web tool for **refining, restructuring, and translating business writing** with models from OpenAI, Anthropic, Google Gemini, and xAI Grok, called through each provider's official SDK.

## Features

- **Three tasks**
  1. **Refine Text**: turns informal emails, messages, and articles into clear, professional writing without changing the facts.
  2. **Refine Presentation**: converts prose into short talking points for live delivery.
  3. **Auto-Translate**: detects the language and translates English → Simplified Chinese or Chinese → English. Any other language falls back to Refine Text.
- **Live model discovery**: lists text models from every provider you have a key for, in parallel. Image, audio, embedding, code, and similar models are filtered out, and dated snapshots are collapsed into one entry. If a provider's model list fails, a built-in fallback list is used.
- **Iterate in the CLI**: after a result you can improve it further (the output is fed back into the same task), enter new text with the same model and task, or go back to the menu. Improve is hidden after Auto-Translate, since re-running would translate the text back.
- **Web UI**: models grouped by provider, `Ctrl/Cmd+Enter` to submit, a timer and Cancel button while a request runs, formatted or raw output, and one-click copy of the raw text. Your last model, task, and view are remembered.
- **Resilience**: each model has a circuit breaker. After 3 transient failures (rate limits, 5xx, timeouts) it pauses that model for 60 seconds. Bad requests and out-of-credit errors don't count toward it and get their own clear messages.

## Quick start

Requires Python 3.11+ and an API key for at least one provider.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt   # or requirements.txt for runtime only
cp .env.example .env                  # then fill in the keys you have
python3 -m pytest tests/              # offline; no API keys needed
python3 main.py
```

`.env` accepts `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`, and `XAI_API_KEY`. Set only the ones you have; at least one is required.

## Usage

```bash
# Console (CLI) mode — Flask is not needed
python3 main.py

# Web UI at http://127.0.0.1:5000 (this machine only)
python3 web_main.py
python3 web_main.py --port 8080 --debug

# Expose on the network — prints a warning: the API has no authentication
python3 web_main.py --host 0.0.0.0
```

In the CLI, type your text line by line and finish with `done!!!` on its own line.

Logging goes to the console. Set `LOG_LEVEL` in the shell, not in `.env` (for example `LOG_LEVEL=DEBUG python3 main.py` shows the model-filter decisions).

### Web API

| Endpoint | Method | Body | Response |
| --- | --- | --- | --- |
| `/api/status` | `GET` | — | `{ok, models, tasks, providers}`, or `503` with a hint if startup failed |
| `/api/refresh` | `POST` | — | Re-fetches models and resets circuit breakers: `{ok, models, count}`. If startup had failed, retries it (reloading `.env`). |
| `/api/refine` | `POST` | `{"model": str, "task_key": "1"\|"2"\|"3", "text": str}` | `{ok, result, model, task}`; `400` for invalid input, `500` for processing errors |

All `/api/*` errors are JSON `{ok: false, error}`. Request bodies over 1 MiB get `413`.

## Project structure

```text
airefiner/
├── main.py              # CLI entry point
├── web_main.py          # Web server entry point (--host, --port, --debug)
├── config/              # Constants, filtering rules, task list, API-key loading
├── core/app_manager.py  # ApplicationManager + TaskProcessor (business logic, no I/O)
├── models/              # One provider adapter per SDK, model loader, model filter
├── prompts/             # Prompt templates
├── ui/                  # Console interface
├── utils/               # Errors + circuit breaker, logging, input, language detection
├── web/                 # Flask app, HTML template, vanilla JS and CSS
└── tests/               # Offline pytest suite
```

```text
main.py ── ui/console_interface.py        web_main.py ── web/app.py (Flask)
        └──────────────┬──────────────────────────────┘
             core/app_manager.py
             └── models/model_loader.py → models/*_provider.py
```

## Development

```bash
ruff check .                    # lint (config in pyproject.toml)
python3 -m pytest tests/        # full offline suite
python3 -m pytest tests/test_app_manager.py::TestTaskProcessor::test_execute_task_success
node --check web/static/app.js  # frontend syntax
```

CI (`.github/workflows/tests.yml`) runs these three checks on every push and pull request.

### Adding a provider

1. In `config/constants.py`, add the `ModelProvider` value, its `PROVIDER_LABELS` entry, and any `ModelFiltering.PROVIDER_EXCLUSIONS`.
2. Add the API key to `APIConfiguration` in `config/config_manager.py`.
3. Create `models/<provider>_provider.py`: subclass `BaseModelProvider`, set `provider_name`, and implement `_do_fetch_models()`, `get_fallback_models()`, and `build_callable(model_id) -> Callable[[str], str]`.
4. Register it in `_PROVIDER_REGISTRY` in `models/model_loader.py`, and add offline tests.

### Adding a task

1. Add a constant to `TaskConfiguration` in `config/constants.py` and an entry to `TASKS` in `config/config_manager.py`.
2. Add a prompt template with a `{user_text}` placeholder in `prompts/`, and wire it in `TaskProcessor.execute_task()`.
3. Add an icon and description to `TASK_META` in `web/static/app.js`.

## Troubleshooting

- **"Configuration validation failed"**: no API key is set, or a key is empty or shorter than 10 characters. Check `.env`.
- **A provider shows only a few models**: its model list failed and the fallback list is in use. The log line `Failed to fetch <provider> models` gives the reason.
- **Wrong translation direction**: detection is unreliable for very short text. Use a longer sample or the Refine task.
