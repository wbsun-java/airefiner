"""
Configuration constants and enums for the AIRefiner project.
"""

from enum import Enum
from typing import Dict, List


class ModelProvider(Enum):
    """Supported AI model providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    XAI = "xai"


# Cache configuration
CACHE_DURATION_SECONDS = 3600  # 1 hour

# Input & generation configuration
MULTILINE_TERMINATOR = "done!!!"
DEFAULT_TEMPERATURE = 0.7
ANTHROPIC_MAX_TOKENS = 4096


class ModelFiltering:
    """Model filtering configuration — keeps only general text and translation models."""

    NON_TEXT_KEYWORDS = [
        # Image / vision / visual generation
        'image', 'imagen', 'imagine', 'vision', 'dalle', 'dall-e', 'clip', 'vit',
        'img', 'visual', 'pic', 'photo', 'banana',
        # Video / omni-media / animation
        'video', 'vid', 'sora', 'veo', 'motion', 'animation', 'omni',
        # Audio / voice / speech / music / live / realtime
        'audio', 'tts', 'whisper', 'speech', 'voice', 'sound', 'music', 'lyria', 'orpheus',
        'realtime', 'real-time', '-live', 'live-', 'transcribe', 'transcription', 'diarize',
        # Embeddings / retrieval / reranking
        'embed', 'embedding', 'similarity', 'vector', 'retrieval', 'rerank',
        # Code / agents / computer-use / robotics
        'code', 'codex', 'programming', 'dev', 'developer',
        'computer-use', 'multi-agent', '-agent', 'agent-', 'robot',
        # Domain-specialized vertical / research models (not general writing/translation)
        'health', 'medical', 'clinical', 'biomed', 'math', 'science', 'research',
        # Moderation / safety / guard
        'moderation', 'safety', 'content-filter', 'toxic', 'guard', 'guardian',
        # Fine-tuning / legacy / search / edit
        'babbage', 'davinci', 'fine-tune', 'finetune', 'training', 'custom',
        'edit', 'search',
        # Non-EN/ZH regional specialized models
        'arabic', 'allam',
    ]

    PROVIDER_EXCLUSIONS: Dict[str, List[str]] = {
        ModelProvider.OPENAI.value: [
            'davinci-edit', 'curie-edit', 'babbage-edit', 'ada-edit',
            '-pro', 'instruct',
        ],
        ModelProvider.GOOGLE.value: ['bison', 'gecko', 'otter', 'unicorn'],
        ModelProvider.ANTHROPIC.value: [],
        ModelProvider.XAI.value: [],
    }


class TaskConfiguration:
    """Task configuration constants."""
    REFINE = "refine"
    REFINE_PRESENTATION = "refine_presentation"
    TRANSLATE_EN_TO_ZH = "en_to_zh"
    TRANSLATE_ZH_TO_EN = "zh_to_en"
    AUTO_TRANSLATE = "auto_translate"


class LanguageSupport:
    """Language support configuration."""

    CHINESE_UNICODE_RANGE = (0x4e00, 0x9fff)

    COMMON_ENGLISH_WORDS = [
        'the', 'and', 'to', 'of', 'a', 'in', 'is', 'it', 'you', 'that'
    ]

    # Language detection tuning
    BASE_CONFIDENCE = 0.7
    MAX_LENGTH_BONUS = 0.2
    MAX_PATTERN_BONUS = 0.1
    LENGTH_DIVISOR = 100


class UIConfig:
    """User interface configuration."""
    MENU_SEPARATOR = "-" * 50

    SUCCESS_PREFIX = "✅"
    ERROR_PREFIX = "❌"
    WARNING_PREFIX = "⚠️"
    INFO_PREFIX = "ℹ️"
    LOADING_PREFIX = "⏳"
