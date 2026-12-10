"""
AIRefiner Web Server
====================
Flask-based web interface for AIRefiner.
Reuses the core business logic from core.app_manager.

Run via:  python web_main.py   (from the project root)
CLI mode: python main.py
"""

import os
import threading
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from config.config_manager import TASKS, load_config
from config.constants import PROVIDER_LABELS
from core.app_manager import ApplicationManager
from utils.error_handler import ProcessingError

# Project root (one level above web/), used to locate .env.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Upper bound for request bodies; Flask answers larger ones with 413 automatically.
MAX_REQUEST_BYTES = 1 * 1024 * 1024


def create_app(manager: Optional[ApplicationManager] = None) -> Flask:
    template_dir = os.path.join(os.path.dirname(__file__), 'templates')
    static_dir = os.path.join(os.path.dirname(__file__), 'static')

    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    app.json.ensure_ascii = False  # Return Chinese as UTF-8, not \uXXXX escapes
    app.config['MAX_CONTENT_LENGTH'] = MAX_REQUEST_BYTES

    # Mutable holder so a failed startup can be retried later via /api/refresh.
    state: Dict[str, Any] = {'manager': manager, 'init_error': None}
    state_lock = threading.Lock()

    def _try_initialize(reload_env: bool = False) -> bool:
        """(Re)run startup: load .env + config and initialize models. Returns success."""
        load_dotenv(dotenv_path=os.path.join(PROJECT_ROOT, '.env'), override=reload_env)
        try:
            load_config()
            new_manager = ApplicationManager()
            new_manager.initialize()
        except Exception as exc:
            state['init_error'] = str(exc)
            return False
        state['manager'] = new_manager
        state['init_error'] = None
        return True

    def _unavailable():
        return jsonify({
            'ok': False,
            'error': state['init_error'],
            'hint': 'Fix the configuration or network, then POST /api/refresh to retry startup.',
        }), 503

    if manager is None:
        _try_initialize()

    @app.errorhandler(HTTPException)
    def _http_error(e: HTTPException):
        """Return JSON (not Flask's HTML page) for API errors such as 404/405/413."""
        if request.path.startswith('/api/'):
            return jsonify({'ok': False, 'error': e.description}), e.code
        return e

    @app.route('/')
    def index():
        return render_template('index.html')

    @app.route('/api/status')
    def api_status():
        """Health check — returns available models and tasks."""
        manager = state['manager']
        if manager is None:
            return _unavailable()

        models = manager.get_available_models()
        tasks = [
            {'key': k, 'id': v['id'], 'name': v['name']}
            for k, v in TASKS.items()
        ]
        return jsonify({
            'ok': True, 'models': models, 'tasks': tasks, 'providers': PROVIDER_LABELS,
        })

    @app.route('/api/refresh', methods=['POST'])
    def api_refresh():
        """
        Re-fetch models from all configured providers.
        If startup previously failed, retry the whole startup (reloading .env) instead.
        """
        with state_lock:
            manager = state['manager']
            if manager is None:
                if not _try_initialize(reload_env=True):
                    return _unavailable()
                models_list = state['manager'].get_available_models()
                return jsonify({'ok': True, 'models': models_list, 'count': len(models_list)})
        try:
            models_list = manager.refresh_models()
            return jsonify({'ok': True, 'models': models_list, 'count': len(models_list)})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500

    @app.route('/api/refine', methods=['POST'])
    def api_refine():
        """
        Process text through the selected model and task.

        Body (JSON):
            model   : str  — model key, e.g. "anthropic/Claude Sonnet 4"
            task_key: str  — task key "1", "2", or "3"
            text    : str  — text to process
        """
        manager = state['manager']
        if manager is None:
            return _unavailable()

        data = request.get_json(force=True, silent=True)
        if not isinstance(data, dict):
            return jsonify({'ok': False, 'error': 'Request body must be a JSON object'}), 400

        raw_model = data.get('model')
        raw_task_key = data.get('task_key')
        raw_text = data.get('text')

        if not isinstance(raw_model, str) or not raw_model.strip():
            return jsonify({'ok': False, 'error': 'model is required'}), 400
        if not isinstance(raw_task_key, str) or raw_task_key.strip() not in TASKS:
            return jsonify({'ok': False, 'error': f'task_key must be one of {list(TASKS.keys())}'}), 400
        if not isinstance(raw_text, str) or not raw_text.strip():
            return jsonify({'ok': False, 'error': 'text is required'}), 400

        model = raw_model.strip()
        task_key = raw_task_key.strip()
        text = raw_text.strip()

        available = manager.get_available_models()
        if model not in available:
            return jsonify({'ok': False, 'error': f'Unknown model: {model}'}), 400

        # Stateless execution: derive task_id from request and call TaskProcessor directly.
        # Never mutate manager.selected_task / manager.selected_model (CLI session state).
        task = TASKS[task_key]
        task_id = task['id']

        try:
            result = manager.task_processor.execute_task(model, text, task_id)
            return jsonify({'ok': True, 'result': result, 'model': model, 'task': task['name']})
        except ProcessingError as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
        except Exception as e:
            return jsonify({'ok': False, 'error': f'Unexpected error: {e}'}), 500

    return app
