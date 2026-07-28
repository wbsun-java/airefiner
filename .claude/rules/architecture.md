---
description: Application architecture and layer separation
---

The application has a strict 4-layer separation:

```
main.py (AIRefinerApp)
  └── ui/console_interface.py      # All user I/O — no business logic
  └── core/app_manager.py          # ApplicationManager + TaskProcessor — no I/O
        └── models/model_loader.py # Orchestrates provider loading
              └── models/*_provider.py  # One file per AI provider
```

**Startup flow:** `load_config()` → `app_manager.initialize()` → `model_loader.initialize_models()` → `get_model_definitions()` (fetches from all 4 providers in parallel via `ThreadPoolExecutor`) → main loop.

**Request flow:** UI collects text → `ApplicationManager.process_text()` → `TaskProcessor.execute_task()` → formats the task's prompt template with the input text → invokes the provider's `build_callable()`-produced `Callable[[str], str]`.
