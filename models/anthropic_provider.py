"""
Anthropic model provider - fetches and manages Anthropic Claude models.
"""

import threading
from typing import Any, Callable, Dict, List

import anthropic

from config.constants import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_MAX_TOKENS,
    MAX_RETRIES,
    REQUEST_TIMEOUT_SECONDS,
)
from models.base_model_provider import BaseModelProvider
from models.model_filter import deduplicate_models, is_text_model
from utils.logger import info, warning


def _is_effort_rejection(exc: Exception) -> bool:
    """True for a 400 saying the model does not support the effort setting."""
    if not isinstance(exc, anthropic.BadRequestError):
        return False
    message = str(exc).lower()
    return "effort" in message or "output_config" in message


class AnthropicModelProvider(BaseModelProvider):

    def __init__(self, api_key: str, provider_name: str = "anthropic"):
        super().__init__(api_key, provider_name)

    def _get_client(self, api_key: str = None) -> anthropic.Anthropic:
        return self._get_or_create_client(
            lambda key: anthropic.Anthropic(
                api_key=key, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=MAX_RETRIES
            ),
            api_key,
        )

    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        client = self._get_client(api_key)
        # Claude no longer accepts temperature/top_p/top_k; effort is the control.
        # Mutable: models without effort support (e.g. Haiku 4.5) get it dropped for good.
        optional: Dict[str, Any] = {"output_config": {"effort": ANTHROPIC_EFFORT}}
        optional_lock = threading.Lock()

        def _create(prompt: str, params: Dict[str, Any]):
            return client.messages.create(
                model=model_id,
                max_tokens=ANTHROPIC_MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
                **params,
            )

        def call(prompt: str) -> str:
            with optional_lock:
                params = dict(optional)
            try:
                message = _create(prompt, params)
            except Exception as e:
                if "output_config" not in params or not _is_effort_rejection(e):
                    raise
                warning(f"Anthropic model '{model_id}' rejected effort; retrying without it")
                with optional_lock:
                    optional.pop("output_config", None)
                    retry_params = dict(optional)
                message = _create(prompt, retry_params)
            # Thinking blocks carry no .text, so only the answer text is collected.
            text_parts = [
                block.text for block in (message.content or [])
                if getattr(block, "text", None)
            ]
            if not text_parts:
                raise RuntimeError(f"Anthropic model '{model_id}' returned an empty response")
            text = "\n".join(text_parts)
            if getattr(message, "stop_reason", None) == "max_tokens":
                text = self._mark_truncated(text, model_id)
            return text

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        models_page = client.models.list()

        model_names = {}
        for model in models_page.data:
            model_id = model.id
            display_name = getattr(model, 'display_name', model_id) or model_id
            if model_id and model_id.lower().startswith("claude-") and is_text_model(model_id, 'anthropic'):
                model_names[model_id] = display_name

        deduped = deduplicate_models(list(model_names.keys()))
        anthropic_models = [self.create_model_definition(m, model_names[m]) for m in deduped]
        info(f"Fetched {len(anthropic_models)} Anthropic Claude models dynamically")
        return anthropic_models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        fallback_models = [
            ("claude-opus-5-5", "Claude Opus 5.5"),
            ("claude-sonnet-5-5", "Claude Sonnet 5.5"),
            ("claude-haiku-5-5", "Claude Haiku 5.5"),
            ("claude-sonnet-4-6", "Claude Sonnet 4.6"),
            ("claude-haiku-4-5-20251001", "Claude Haiku 4.5"),
        ]
        return [
            self.create_model_definition(model_id, display_name)
            for model_id, display_name in fallback_models
            if is_text_model(model_id, 'anthropic')
        ]
