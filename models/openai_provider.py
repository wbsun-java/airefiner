"""
OpenAI model provider - fetches and manages OpenAI models.
"""

import re
from typing import List, Dict, Any, Callable

from openai import OpenAI

from models.base_model_provider import BaseModelProvider
from models.model_filter import is_text_model, deduplicate_models
from utils.logger import info

# Allowlist of general-purpose OpenAI chat/reasoning text model families.
_OPENAI_TEXT_FAMILY = re.compile(r'^(gpt-|chatgpt-|o\d)', re.IGNORECASE)


class OpenAIModelProvider(BaseModelProvider):

    def __init__(self, api_key: str, provider_name: str = "openai"):
        super().__init__(api_key, provider_name)

    def _get_client(self, api_key: str = None) -> OpenAI:
        return self._get_or_create_client(lambda key: OpenAI(api_key=key), api_key)

    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        client = self._get_client(api_key)
        temperature = self.default_temperature

        def call(prompt: str) -> str:
            completion = client.chat.completions.create(
                model=model_id,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}],
            )
            content = completion.choices[0].message.content if completion.choices else None
            if content is None:
                raise RuntimeError(f"OpenAI model '{model_id}' returned an empty response")
            return content

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        client = self._get_client()
        models = client.models.list()
        model_ids = [
            m.id for m in models.data
            if _OPENAI_TEXT_FAMILY.match(m.id) and is_text_model(m.id, 'openai')
        ]
        chat_models = [self.create_model_definition(m) for m in deduplicate_models(model_ids)]
        info(f"Fetched {len(chat_models)} OpenAI chat models dynamically")
        return chat_models

    def get_fallback_models(self) -> List[Dict[str, Any]]:
        return self._build_fallback_list(
            ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo", "gpt-3.5-turbo"]
        )
