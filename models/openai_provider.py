"""
OpenAI model provider - fetches and manages OpenAI models.
"""

from typing import List, Dict, Any, Callable

from openai import OpenAI

from models.base_model_provider import BaseModelProvider
from models.model_filter import is_text_model, deduplicate_models
from utils.logger import info


class OpenAIModelProvider(BaseModelProvider):
    provider_name = "openai"

    def _build_client(self):
        return OpenAI(api_key=self.api_key)

    def build_callable(self, model_id: str) -> Callable[[str], str]:
        client = self._get_client()
        temperature = self.default_temperature

        def call(prompt: str) -> str:
            completion = client.chat.completions.create(
                model=model_id,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}],
            )
            return completion.choices[0].message.content

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        models = client.models.list()
        model_ids = [m.id for m in models.data if is_text_model(m.id, 'openai')]
        chat_models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(chat_models)} OpenAI chat models dynamically")
        return chat_models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list(
            ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"]
        )
