---
description: Common commands for running the app and tests
---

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
