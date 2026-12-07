"""
Anthropic model provider - fetches and manages Anthropic Claude models.
"""

from typing import List, Dict, Any, Callable

import anthropic

from config.constants import ANTHROPIC_MAX_TOKENS
from models.base_model_provider import BaseModelProvider
from models.model_filter import is_text_model, deduplicate_models
from utils.logger import info


class AnthropicModelProvider(BaseModelProvider):

    def __init__(self, api_key: str, provider_name: str = "anthropic"):
        super().__init__(api_key, provider_name)

    def _get_client(self, api_key: str = None) -> anthropic.Anthropic:
        return self._get_or_create_client(
            lambda key: anthropic.Anthropic(api_key=key), api_key
        )

    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        client = self._get_client(api_key)
        temperature = self.default_temperature

        def call(prompt: str) -> str:
            message = client.messages.create(
                model=model_id,
                max_tokens=ANTHROPIC_MAX_TOKENS,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}],
            )
            text_parts = [
                block.text for block in (message.content or [])
                if getattr(block, "text", None) is not None
            ]
            if not text_parts:
                raise RuntimeError(f"Anthropic model '{model_id}' returned an empty response")
            return "\n".join(text_parts)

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
            ("claude-3-5-sonnet-20241022", "Claude Sonnet 3.5"),
            ("claude-3-7-sonnet-20250219", "Claude Sonnet 3.7"),
            ("claude-sonnet-4-20250514", "Claude Sonnet 4"),
            ("claude-opus-4-20250514", "Claude Opus 4"),
            ("claude-3-5-haiku-20241022", "Claude Haiku 3.5"),
        ]
        return [
            self.create_model_definition(model_id, display_name)
            for model_id, display_name in fallback_models
            if is_text_model(model_id, 'anthropic')
        ]
