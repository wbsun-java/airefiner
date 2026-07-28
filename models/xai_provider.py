"""
xAI model provider - fetches and manages xAI Grok models.
"""

from typing import List, Dict, Any, Callable

from xai_sdk import Client
from xai_sdk.chat import user as xai_user

from models.base_model_provider import BaseModelProvider
from models.model_filter import is_text_model, deduplicate_models
from utils.logger import info


class XAIModelProvider(BaseModelProvider):
    provider_name = "xai"

    def _build_client(self):
        return Client(api_key=self.api_key)

    def build_callable(self, model_id: str) -> Callable[[str], str]:
        client = self._get_client()
        temperature = self.default_temperature

        def call(prompt: str) -> str:
            chat = client.chat.create(model=model_id, temperature=temperature)
            chat.append(xai_user(prompt))
            response = chat.sample()
            return response.content

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        language_models = client.models.list_language_models()
        model_ids = [
            m.name for m in language_models
            if is_text_model(m.name, 'xai')
        ]
        models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(models)} xAI models dynamically")
        return models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list(["grok-4-0709", "grok-3", "grok-3-mini"])
