---
description: Application architecture and layer separation
---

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
