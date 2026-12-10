"""
xAI model provider - fetches and manages xAI Grok models.
"""

from typing import Any, Callable, Dict, List

from xai_sdk import Client
from xai_sdk.chat import user as xai_user

from config.constants import REQUEST_TIMEOUT_SECONDS
from models.base_model_provider import BaseModelProvider
from models.model_filter import deduplicate_models, is_text_model
from utils.logger import info


class XAIModelProvider(BaseModelProvider):

    def __init__(self, api_key: str, provider_name: str = "xai"):
        super().__init__(api_key, provider_name)

    def _get_client(self, api_key: str = None) -> Client:
        return self._get_or_create_client(
            lambda key: Client(api_key=key, timeout=REQUEST_TIMEOUT_SECONDS), api_key
        )

    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        client = self._get_client(api_key)

        def call(prompt: str) -> str:
            chat = client.chat.create(model=model_id)
            chat.append(xai_user(prompt))
            response = chat.sample()
            content = getattr(response, "content", None)
            if not content:
                raise RuntimeError(f"xAI model '{model_id}' returned an empty response")
            if getattr(response, "finish_reason", None) in ("REASON_MAX_LEN", "REASON_MAX_CONTEXT"):
                content = self._mark_truncated(content, model_id)
            return content

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        language_models = client.models.list_language_models()
        model_ids = [
            m.name for m in language_models
            if m.name.lower().startswith("grok-") and is_text_model(m.name, 'xai')
        ]
        models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(models)} xAI models dynamically")
        return models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list([
            "grok-4.7", "grok-4.6",
            "grok-4.20-0309-reasoning", "grok-4.20-0309-non-reasoning",
        ])
