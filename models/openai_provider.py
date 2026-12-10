"""
OpenAI model provider - fetches and manages OpenAI models.
"""

import re
import threading
from typing import Any, Callable, Dict, List

import openai
from openai import OpenAI

from config.constants import (
    DEFAULT_TEMPERATURE,
    MAX_RETRIES,
    OPENAI_REASONING_EFFORT,
    REQUEST_TIMEOUT_SECONDS,
)
from models.base_model_provider import BaseModelProvider
from models.model_filter import deduplicate_models, is_text_model
from utils.logger import info, warning

# Allowlist of general-purpose OpenAI chat/reasoning text model families.
_OPENAI_TEXT_FAMILY = re.compile(r'^(gpt-|chatgpt-|o\d)', re.IGNORECASE)

# Reasoning model families (o-series, GPT-5 and later) reject a custom
# `temperature` when reasoning is enabled, so it is omitted for them; instead they
# get a low `reasoning_effort` because refinement/translation need little reasoning.
_REASONING_FAMILY = re.compile(r'^(o\d|gpt-([5-9]|\d{2}))', re.IGNORECASE)


def is_reasoning_model(model_id: str) -> bool:
    return bool(_REASONING_FAMILY.match(model_id))


def _rejected_param(exc: Exception, params) -> str:
    """Name of the optional parameter a 400 error complains about, or ''."""
    if not isinstance(exc, openai.BadRequestError):
        return ""
    message = str(exc).lower()
    return next((name for name in params if name in message), "")


class OpenAIModelProvider(BaseModelProvider):
    provider_name = "openai"

    def _get_client(self) -> OpenAI:
        return self._get_or_create_client(
            lambda key: OpenAI(
                api_key=key, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=MAX_RETRIES
            )
        )

    def build_callable(self, model_id: str) -> Callable[[str], str]:
        client = self._get_client()
        # Optional tuning params for this model. Mutable: if the API rejects one
        # (model families the patterns do not know yet), it is dropped for good.
        optional: Dict[str, Any] = (
            {"reasoning_effort": OPENAI_REASONING_EFFORT}
            if is_reasoning_model(model_id)
            else {"temperature": DEFAULT_TEMPERATURE}
        )
        optional_lock = threading.Lock()

        def _create(prompt: str, params: Dict[str, Any]):
            return client.chat.completions.create(
                model=model_id,
                messages=[{"role": "user", "content": prompt}],
                **params,
            )

        def call(prompt: str) -> str:
            while True:
                with optional_lock:
                    params = dict(optional)
                try:
                    completion = _create(prompt, params)
                    break
                except Exception as e:
                    param = _rejected_param(e, list(params))
                    if not param:
                        raise
                    warning(f"OpenAI model '{model_id}' rejected '{param}'; retrying without it")
                    with optional_lock:
                        optional.pop(param, None)

            choice = completion.choices[0] if completion.choices else None
            content = choice.message.content if choice else None
            if not content:
                raise RuntimeError(f"OpenAI model '{model_id}' returned an empty response")
            if getattr(choice, "finish_reason", None) == "length":
                content = self._mark_truncated(content, model_id)
            return content

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        models = client.models.list()
        model_ids = [
            m.id for m in models.data
            if _OPENAI_TEXT_FAMILY.match(m.id) and is_text_model(m.id, self.provider_name)
        ]
        chat_models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(chat_models)} OpenAI chat models dynamically")
        return chat_models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list(
            ["gpt-6.2-sol", "gpt-5.5", "gpt-5.4-mini", "gpt-5-mini", "gpt-4.1"]
        )
