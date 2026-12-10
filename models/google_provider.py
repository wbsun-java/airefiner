"""
Google Gemini model provider - fetches and manages Google AI models.
"""

import re
import threading
import time
from typing import Any, Callable, Dict, List

try:
    from google import genai
except ImportError:  # pragma: no cover - depends on the local optional dependency
    genai = None

from config.constants import GEMINI_THINKING_LEVEL, REQUEST_TIMEOUT_SECONDS
from models.base_model_provider import BaseModelProvider
from models.model_filter import deduplicate_models, is_text_model
from utils.logger import info, warning

# Google can continue returning shut-down model IDs from models.list(). Keep
# lifecycle filtering separate from capability filtering so retired text models
# are not presented as usable choices.
_RETIRED_MODEL_PREFIXES = (
    "gemini-1.0-",
    "gemini-1.5-",
    "gemini-2.0-",
)
# These IDs are redirected or no longer offered to new users. Discover their replacements by ID.
_SUPERSEDED_MODEL_IDS = {
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
    "gemini-4-argon",
}

_NON_RETRYABLE_STATUS_CODES = {400, 401, 403, 404}
_NON_RETRYABLE_KEYWORDS = ("api key", "unauthenticated", "permission", "invalid_argument")


# Gemini 3+ accepts thinking_level; refinement/translation need only shallow thinking.
_THINKING_LEVEL_FAMILY = re.compile(r'^gemini-([3-9]|\d{2})', re.IGNORECASE)


def supports_thinking_level(model_id: str) -> bool:
    return bool(_THINKING_LEVEL_FAMILY.match(model_id))


def _is_thinking_rejection(exc: Exception) -> bool:
    """True for a 400 error complaining about the thinking configuration."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return status == 400 and "thinking" in str(exc).lower()


def _is_available_model(model_id: str) -> bool:
    """Exclude retired families and superseded model IDs."""
    normalized = model_id.lower()
    return normalized not in _SUPERSEDED_MODEL_IDS and not normalized.startswith(_RETIRED_MODEL_PREFIXES)


def _is_retryable_error(exc: Exception) -> bool:
    """Return False for auth/client errors that will not succeed on retry."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status in _NON_RETRYABLE_STATUS_CODES:
        return False
    msg = str(exc).lower()
    return not any(keyword in msg for keyword in _NON_RETRYABLE_KEYWORDS)


class GoogleModelProvider(BaseModelProvider):

    def __init__(self, api_key: str, provider_name: str = "google"):
        super().__init__(api_key, provider_name)

    def _get_client(self, api_key: str = None):
        if genai is None:
            raise ImportError("google-genai package is not available")
        # HttpOptions.timeout is in milliseconds; a dict avoids depending on genai.types here.
        return self._get_or_create_client(
            lambda key: genai.Client(
                api_key=key, http_options={"timeout": REQUEST_TIMEOUT_SECONDS * 1000}
            ),
            api_key,
        )

    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        client = self._get_client(api_key)
        # Plain dict config (accepted by the SDK); mutable so a rejected thinking
        # setting can be dropped for this model.
        config: Dict[str, Any] = {}
        if supports_thinking_level(model_id):
            config["thinking_config"] = {"thinking_level": GEMINI_THINKING_LEVEL}
        else:
            config["temperature"] = self.default_temperature
        config_lock = threading.Lock()

        def call(prompt: str) -> str:
            with config_lock:
                call_config = dict(config)
            try:
                response = client.models.generate_content(
                    model=model_id, contents=prompt, config=call_config
                )
            except Exception as e:
                if "thinking_config" not in call_config or not _is_thinking_rejection(e):
                    raise
                warning(f"Google model '{model_id}' rejected thinking_level; retrying without it")
                with config_lock:
                    config.pop("thinking_config", None)
                    retry_config = dict(config)
                response = client.models.generate_content(
                    model=model_id, contents=prompt, config=retry_config
                )
            text = getattr(response, "text", None)
            if not text:
                raise RuntimeError(f"Google model '{model_id}' returned an empty response")
            candidates = getattr(response, "candidates", None) or []
            finish_reason = getattr(candidates[0], "finish_reason", None) if candidates else None
            if getattr(finish_reason, "name", finish_reason) == "MAX_TOKENS":
                text = self._mark_truncated(text, model_id)
            return text

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()

        max_retries = 3
        models = []
        for attempt in range(max_retries):
            try:
                models = list(client.models.list())
                break
            except Exception as e:
                if attempt == max_retries - 1 or not _is_retryable_error(e):
                    raise
                delay = 0.5 * (attempt + 1)
                warning(
                    f"Attempt {attempt + 1} failed to fetch Google models: {e}. Retrying in {delay}s..."
                )
                time.sleep(delay)

        model_ids = []
        for model in models:
            model_name = model.name.split('/')[-1] if '/' in model.name else model.name
            supported_actions = getattr(model, 'supported_actions', None)
            if (_is_available_model(model_name) and
                    model_name.lower().startswith("gemini-") and
                    is_text_model(model_name, 'google') and
                    (supported_actions is None or 'generateContent' in supported_actions)):
                model_ids.append(model_name)

        google_models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(google_models)} Google Gemini models dynamically")
        return google_models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list([
            "gemini-3.8-flash", "gemini-3.6-flash",
            "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
        ])
