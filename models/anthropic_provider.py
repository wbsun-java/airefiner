"""
Anthropic model provider - fetches and manages Anthropic Claude models.
"""

from typing import List, Dict, Any, Callable

from models.base_model_provider import BaseModelProvider
from models.model_filter import is_text_model, deduplicate_models
from utils.logger import info, warning

try:
    import anthropic as anthropic_sdk
except ImportError:
    anthropic_sdk = None


class AnthropicModelProvider(BaseModelProvider):
    provider_name = "anthropic"

    def _build_client(self):
        return anthropic_sdk.Anthropic(api_key=self.api_key)

    def build_callable(self, model_id: str) -> Callable[[str], str]:
        client = self._get_client()
        temperature = self.default_temperature

        def call(prompt: str) -> str:
            message = client.messages.create(
                model=model_id,
                max_tokens=4096,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}],
            )
            result = message.content[0].text
            if message.stop_reason == "max_tokens":
                warning("Anthropic response was truncated at the token limit")
                result += "\n\n[Note: response was truncated at the token limit]"
            return result

        return call

    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        if anthropic_sdk is None:
            raise ImportError("anthropic package not available")

        client = self._get_client()
        models_page = client.models.list()

        model_names = {}
        for model in models_page.data:
            model_id = model.id
            display_name = getattr(model, 'display_name', model_id) or model_id
            if model_id and is_text_model(model_id, 'anthropic') and "claude" in model_id.lower():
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
