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
        invalid_bodies = [
            {"task_key": "1", "text": "hi"},
            {"model": "openai/gpt-4o", "task_key": "9", "text": "hi"},
            {"model": "openai/gpt-4o", "task_key": 1, "text": "hi"},
            {"model": 123, "task_key": "1", "text": "hi"},
            {"model": "openai/gpt-4o", "task_key": "1", "text": "  "},
            {"model": "openai/missing", "task_key": "1", "text": "hi"},
            ["not", "a", "dict"],
        ]
        for body in invalid_bodies:
            assert client.post("/api/refine", json=body).status_code == 400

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

    def test_refresh_retries_startup_after_initialization_failure(self):
        with patch("web.app.load_config", side_effect=ValueError("Missing API key")):
            app = create_app()
        test_client = app.test_client()
        assert test_client.get("/api/status").status_code == 503

        def _init(self):
            self._models = {"openai/gpt-4o": Mock(return_value="ok")}
            return self._models, {}

        with patch("web.app.load_dotenv") as mock_dotenv, \
                patch("web.app.load_config"), \
                patch.object(ApplicationManager, "initialize", _init):
            res = test_client.post("/api/refresh")

        mock_dotenv.assert_called_once()
        assert mock_dotenv.call_args.kwargs.get("override") is True
        assert res.status_code == 200
        assert res.get_json() == {"ok": True, "models": ["openai/gpt-4o"], "count": 1}
        assert test_client.get("/api/status").status_code == 200

    def test_refresh_retry_still_failing_returns_503_with_hint(self):
        with patch("web.app.load_config", side_effect=ValueError("Missing API key")):
            app = create_app()
            res = app.test_client().post("/api/refresh")
        assert res.status_code == 503
        assert "Missing API key" in res.get_json()["error"]
        assert "/api/refresh" in res.get_json()["hint"]

    def test_chinese_output_is_returned_as_utf8(self, client, fake_manager):
        fake_manager._models["openai/gpt-4o"] = Mock(return_value="你好，世界")
        res = client.post("/api/refine", json={"model": "openai/gpt-4o", "task_key": "3", "text": "Hello"})
        assert res.status_code == 200
        assert "你好，世界".encode("utf-8") in res.data

    def test_oversized_request_is_rejected_with_json(self, client):
        res = client.post(
            "/api/refine",
            data=b"x" * (1024 * 1024 + 1),
            content_type="application/json",
        )
        assert res.status_code == 413
        assert res.is_json and res.get_json()["ok"] is False

    def test_api_404_and_405_return_json(self, client):
        res = client.get("/api/does-not-exist")
        assert res.status_code == 404
        assert res.is_json and res.get_json()["ok"] is False

        res = client.get("/api/refine")
        assert res.status_code == 405
        assert res.is_json and res.get_json()["ok"] is False

    def test_non_api_404_keeps_html(self, client):
        res = client.get("/no-such-page")
        assert res.status_code == 404
        assert not res.is_json

    def test_status_includes_provider_labels(self, client):
        providers = client.get("/api/status").get_json()["providers"]
        assert providers["xai"] == "xAI"
        assert providers["openai"] == "OpenAI"


class TestWebMainHostSafety:
    def test_default_host_is_loopback(self):
        import web_main
        with patch("sys.argv", ["web_main.py"]):
            assert web_main.parse_args().host == "127.0.0.1"

    def test_warns_for_network_host_and_debug(self, capsys):
        import web_main
        web_main.warn_if_unsafe("127.0.0.1", debug=True)
        assert capsys.readouterr().out == ""
        web_main.warn_if_unsafe("0.0.0.0", debug=True)
        out = capsys.readouterr().out
        assert "no authentication" in out
        assert "REMOTE CODE EXECUTION" in out
