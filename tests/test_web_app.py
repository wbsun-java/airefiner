"""
Unit tests for Flask web routes and stateless request execution.
"""

from unittest.mock import Mock, patch

import pytest

pytest.importorskip("flask")

import prompts.refine_prompts  # noqa: F401 - ensure submodule is loaded for isolated patch() calls
from core.app_manager import ApplicationManager
from utils.error_handler import ProcessingError
from web.app import create_app


@pytest.fixture
def fake_manager():
    manager = ApplicationManager()
    manager._models = {
        "anthropic/Claude Sonnet 4": Mock(return_value="Polished output"),
        "openai/gpt-4o": Mock(return_value="GPT output"),
    }
    return manager


@pytest.fixture
def client(fake_manager):
    app = create_app(manager=fake_manager)
    app.config["TESTING"] = True
    return app.test_client()


class TestWebRoutes:
    def test_status_returns_models_and_tasks(self, client):
        res = client.get("/api/status")
        assert res.status_code == 200
        data = res.get_json()
        assert data["ok"] is True
        assert data["models"] == ["anthropic/Claude Sonnet 4", "openai/gpt-4o"]
        assert len(data["tasks"]) == 3

    def test_refine_executes_statelessly_without_mutating_cli_state(self, client, fake_manager):
        fake_manager.selected_model = "cli/original"
        fake_manager.selected_task = {"id": "refine_presentation", "name": "Presentation"}

        with patch("prompts.refine_prompts") as mock_prompts:
            mock_prompts.REFINE_TEXT_PROMPT = "Refine: {user_text}"
            res = client.post(
                "/api/refine",
                json={
                    "model": "openai/gpt-4o",
                    "task_key": "1",
                    "text": "rough draft",
                },
            )

        assert res.status_code == 200
        data = res.get_json()
        assert data["ok"] is True
        assert data["result"] == "GPT output"
        assert data["model"] == "openai/gpt-4o"
        # CLI state must remain untouched
        assert fake_manager.selected_model == "cli/original"
        assert fake_manager.selected_task == {"id": "refine_presentation", "name": "Presentation"}

    def test_refine_validation_errors(self, client):
        assert client.post("/api/refine", json={"task_key": "1", "text": "hi"}).status_code == 400
        assert client.post("/api/refine", json={"model": "openai/gpt-4o", "task_key": "9", "text": "hi"}).status_code == 400
        assert client.post("/api/refine", json={"model": "openai/gpt-4o", "task_key": "1", "text": "  "}).status_code == 400
        assert client.post("/api/refine", json={"model": "openai/missing", "task_key": "1", "text": "hi"}).status_code == 400

    def test_refine_returns_500_on_processing_error(self, client, fake_manager):
        with patch.object(
            fake_manager.task_processor,
            "execute_task",
            side_effect=ProcessingError("API failed", "refine"),
        ):
            res = client.post(
                "/api/refine",
                json={"model": "openai/gpt-4o", "task_key": "1", "text": "hello"},
            )

        assert res.status_code == 500
        data = res.get_json()
        assert data["ok"] is False
        assert "API failed" in data["error"]

    def test_refresh_delegates_to_manager_refresh_models(self, client, fake_manager):
        with patch.object(
            fake_manager, "refresh_models", return_value=["openai/gpt-4o"]
        ) as mock_refresh:
            res = client.post("/api/refresh")

        assert res.status_code == 200
        data = res.get_json()
        assert data == {"ok": True, "models": ["openai/gpt-4o"], "count": 1}
        mock_refresh.assert_called_once()

    def test_returns_503_when_initialization_failed(self):
        with patch("web.app.load_config", side_effect=ValueError("Missing API key")):
            app = create_app()
        test_client = app.test_client()

        res = test_client.get("/api/status")
        assert res.status_code == 503
        assert res.get_json()["ok"] is False
