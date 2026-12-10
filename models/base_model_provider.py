"""
Base classes for model providers to eliminate code duplication.
"""

import threading
from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional

from config.constants import DEFAULT_TEMPERATURE
from models.model_filter import clean_display_name, is_text_model
from utils.logger import LoggerMixin, error, info, warning

TRUNCATION_NOTICE = "\n\n[Output truncated: model token limit reached]"


class BaseModelProvider(ABC, LoggerMixin):
    """
    Base class for all model providers.
    """

    def __init__(self, api_key: str, provider_name: str):
        self.api_key = api_key
        self.provider_name = provider_name
        self.default_temperature = DEFAULT_TEMPERATURE
        self._client: Any = None
        self._client_api_key: Optional[str] = None
        self._client_lock = threading.Lock()

    def _get_or_create_client(
        self, factory: Callable[[str], Any], api_key: Optional[str] = None
    ) -> Any:
        """Return a cached SDK client for this provider, creating it once per API key."""
        key = api_key if api_key is not None else self.api_key
        if self._client is None or self._client_api_key != key:
            with self._client_lock:
                if self._client is None or self._client_api_key != key:
                    self._client = factory(key)
                    self._client_api_key = key
        return self._client

    def fetch_models(self) -> List[Dict[str, Any]]:
        """Fetch models, falling back to get_fallback_models() on any error."""
        try:
            return self._do_fetch_models()
        except Exception as e:
            error(f"Failed to fetch {self.provider_name} models: {e}")
            info(f"Falling back to predefined {self.provider_name} models")
            return self.get_fallback_models()

    @abstractmethod
    def _do_fetch_models(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def get_fallback_models(self) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def build_callable(self, model_id: str, api_key: str) -> Callable[[str], str]:
        pass

    def _mark_truncated(self, text: str, model_id: str) -> str:
        """Log and append a visible notice when a response hit the output token limit."""
        warning(f"{self.provider_name} model '{model_id}' stopped at the output token limit; result is truncated")
        return text + TRUNCATION_NOTICE

    def _build_fallback_list(self, model_ids: List[str]) -> List[Dict[str, Any]]:
        """Build model definitions from a list of IDs, filtering non-text models."""
        return [
            self.create_model_definition(m)
            for m in model_ids
            if is_text_model(m, self.provider_name)
        ]

    def create_model_definition(
        self, model_id: str, display_name: Optional[str] = None
    ) -> Dict[str, Any]:
        if display_name is None:
            display_name = clean_display_name(model_id)
        return {
            "key": f"{self.provider_name}/{display_name}",
            "model_name": model_id,
            "provider": self,
        }
