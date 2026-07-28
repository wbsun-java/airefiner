# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Detailed guidance lives in `.claude/rules/` (auto-loaded alongside this file), split by topic:

- `commands.md` — how to run the app, run tests, single-test invocation
- `architecture.md` — the 4-layer separation and startup/request flow
- `design-patterns.md` — provider registry/contract, model keys, task IDs, filtering
- `configuration.md` — API keys, `TASKS` dict, `ModelProvider` enum sync
- `testing.md` — mocking conventions for `tests/test_app_manager.py`

Keep those files current rather than duplicating their content here — this file exists only as an entry point.
