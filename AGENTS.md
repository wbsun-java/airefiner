# Repository Guidelines

## Project Purpose
AIRefiner is a text-processing tool for business communication workflows with both console and web interfaces. It refines informal writing, reshapes content into presentation-ready material, and performs English/Chinese translation using OpenAI, Google Gemini, Anthropic Claude, and xAI Grok behind a shared application layer.

## Current Status
As of 2026-07-13, the project has two supported entry points: `main.py` for the CLI and `web_main.py` for the Flask web interface. Both use `ApplicationManager`, `TaskProcessor`, the same prompts, and native provider SDK adapters. The offline unit suite currently contains 66 tests.

Recent behavior that must be preserved:

- Google model discovery filters retired Gemini 1.0, 1.5, and 2.0 families even if Google still returns them. Current fallbacks include Gemini 3.5/3.1 and supported Gemini 2.5 models.
- The web API is stateless per refine request; it must not mutate CLI selection state.
- Web element visibility is controlled with the native `hidden` attribute and the shared `[hidden]` CSS rule. Do not mix it with inline `style.display`, which can leave successful output hidden after an earlier error.

## Project Structure & Module Organization
`main.py` is the CLI entry point and `web_main.py` starts the Flask app factory in `web/app.py`. Keep console interaction in `ui/`, web presentation in `web/templates/` and `web/static/`, business flow in `core/`, provider loading and filtering in `models/`, configuration in `config/`, prompt templates in `prompts/`, and shared helpers in `utils/`. Put tests in `tests/` and longer-form design notes in `docs/`.

```text
.
├── main.py          # CLI entry point
├── web_main.py      # Flask web entry point
├── config/          # Constants and configuration loading
├── core/            # Application orchestration and task execution
├── models/          # Provider adapters, model loading, filtering
├── prompts/         # Prompt templates for refine/translate tasks
├── ui/              # Console interaction layer
├── utils/           # Logging, errors, helpers, translation support
├── tests/           # Pytest unit tests
├── web/             # Flask routes, HTML templates, CSS, and vanilla JS
└── docs/            # Additional design and workflow notes
```

Follow the existing layer boundaries: UI should not hold business logic, and provider-specific behavior belongs in `models/*_provider.py`. Web requests call `manager.task_processor.execute_task(...)` directly using request-derived task IDs; do not mutate `manager.selected_model` or `manager.selected_task`, which are CLI session state.

## Build, Test, and Development Commands
Set up a local environment with `python3 -m venv .venv` and `source .venv/bin/activate`, then install dependencies with `pip install -r requirements.txt`.

- `python3 main.py`: run the console app locally.
- `python3 web_main.py`: run the Flask interface at `http://localhost:5000`.
- `python3 web_main.py --port 8080 --debug`: run web mode on a custom port with Flask debugging.
- `python3 -m pytest tests/`: run the full unit test suite.
- `python3 -m pytest tests/test_app_manager.py`: run one test file.
- `python3 -m pytest tests/test_app_manager.py::TestTaskProcessor::test_execute_task_success`: run one focused test.
- `node --check web/static/app.js`: validate frontend JavaScript syntax after web changes.

Use real API keys in `.env` only when intentionally exercising live providers.

## Coding Style & Naming Conventions
Use 4-space indentation and keep modules focused. Match the current Python style: `snake_case` for functions and variables, `CapWords` for classes, and short descriptive docstrings on public classes and fixtures. Prefer explicit imports and typed signatures where the surrounding code already uses them. Keep task IDs and provider names sourced from constants rather than hard-coded strings.

No formatter or linter config is committed today, so preserve the existing formatting and avoid introducing new tooling without discussion.

## Testing Guidelines
Testing uses `pytest` with discovery configured in `pytest.ini`. Name files `test_*.py`, classes `Test*`, and functions `test_*`. Default to unit tests; mark slower or live-provider coverage with existing markers such as `integration`, `slow`, and `api`. Add or update tests alongside behavior changes, especially around `ApplicationManager`, provider loading, and error-handling paths.

`tests/test_google_provider.py` is deliberately offline and patches the guarded `google.genai` import with a fake client. Keep provider discovery tests isolated from live APIs.

## Model Loading Notes
`models/model_loader.py` lazily imports providers from `_PROVIDER_REGISTRY`, fetches the four providers concurrently, and caches model definitions for one hour. `POST /api/refresh` clears that module-level cache before rebuilding the web manager's model map.

Providers implement `fetch_models()`, `get_fallback_models()`, and `build_callable()`. Model definitions contain `key`, `model_name`, and `provider`; initialized models are plain `Callable[[str], str]` functions.

`models/model_loader.py` currently contains historical merge-conflict and legacy-loader text inside the docstring of an earlier, shadowed `get_model_definitions()` declaration. The active implementation appears later in the file. Remove that dead section carefully when working on model loading; do not treat it as active code.

## Commit & Pull Request Guidelines
Recent history follows concise, prefix-based subjects such as `docs: ...`, `test: ...`, and `refactor: ...`. Keep commits narrowly scoped and written in imperative mood.

PRs should explain the behavior change, list the commands you ran, and note any config or API-key impact. Include terminal output snippets or screenshots only when a CLI flow or user-visible messaging changed.
