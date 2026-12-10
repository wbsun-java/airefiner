"""
Centralized configuration management with validation for AIRefiner.
"""

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config.constants import ModelProvider, TaskConfiguration
from utils.logger import error as log_error
from utils.logger import info

# Hardcoded tasks - these don't change at runtime
TASKS: Dict[str, Dict[str, Any]] = {
    "1": {"id": TaskConfiguration.REFINE, "name": "Refine Text (Email, Article, etc.)"},
    "2": {"id": TaskConfiguration.REFINE_PRESENTATION, "name": "Refine Presentation (Summarize Article)"},
    "3": {"id": TaskConfiguration.AUTO_TRANSLATE, "name": "Auto-Translate (Detect Language & Translate)"},
}


@dataclass
class APIConfiguration:
    """Configuration for API keys and related settings."""

    openai_key: Optional[str] = None
    anthropic_key: Optional[str] = None
    google_key: Optional[str] = None
    xai_key: Optional[str] = None

    @classmethod
    def from_environment(cls) -> 'APIConfiguration':
        return cls(
            openai_key=os.getenv('OPENAI_API_KEY'),
            anthropic_key=os.getenv('ANTHROPIC_API_KEY'),
            google_key=os.getenv('GOOGLE_API_KEY'),
            xai_key=os.getenv('XAI_API_KEY'),
        )

    def get_api_keys(self) -> Dict[str, str]:
        keys = {
            ModelProvider.OPENAI.value: self.openai_key,
            ModelProvider.ANTHROPIC.value: self.anthropic_key,
            ModelProvider.GOOGLE.value: self.google_key,
            ModelProvider.XAI.value: self.xai_key,
        }
        return {k: v for k, v in keys.items() if v is not None}

    def validate(self) -> List[str]:
        errors = []
        available_keys = self.get_api_keys()
        if not available_keys:
            errors.append("At least one API key must be provided")

        for provider, key in available_keys.items():
            if not key.strip():
                errors.append(f"{provider} API key is empty")
            elif len(key) < 10:
                errors.append(f"{provider} API key appears to be too short")

        return errors


# Module-level config state
_config: Optional[APIConfiguration] = None


def load_config() -> APIConfiguration:
    global _config
    info("Loading application configuration...")

    config = APIConfiguration.from_environment()

    errors = config.validate()
    if errors:
        error_msg = "Configuration validation failed:\n" + "\n".join(f"- {e}" for e in errors)
        log_error(error_msg)
        raise ValueError(error_msg)

    _config = config
    info("Configuration loaded and validated successfully")

    info(f"Available API providers: {', '.join(config.get_api_keys())}")

    return config


def get_config() -> APIConfiguration:
    if _config is None:
        raise RuntimeError("Configuration not loaded. Call load_config() first.")
    return _config
