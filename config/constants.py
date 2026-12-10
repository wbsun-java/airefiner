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


# Human-readable provider labels shared by the CLI and the web UI.
PROVIDER_LABELS: Dict[str, str] = {
    ModelProvider.OPENAI.value: "OpenAI",
    ModelProvider.ANTHROPIC.value: "Anthropic",
    ModelProvider.GOOGLE.value: "Google",
    ModelProvider.XAI.value: "xAI",
}


def provider_label(name: str) -> str:
    """Display label for a provider key, e.g. 'xai' -> 'xAI'."""
    return PROVIDER_LABELS.get(name.lower(), name.capitalize())

# Input & generation configuration
MULTILINE_TERMINATOR = "done!!!"
DEFAULT_TEMPERATURE = 0.7
# Thinking tokens count against max_tokens on current Claude models (always-on
# thinking), so leave headroom; 16000 is the recommended non-streaming ceiling.
ANTHROPIC_MAX_TOKENS = 16000

# Provider HTTP/gRPC client configuration
# Long thinking/reasoning generations (up to ANTHROPIC_MAX_TOKENS) can take minutes.
REQUEST_TIMEOUT_SECONDS = 600
# No SDK-level retries: the SDKs retry timeouts too, which would double a 10-minute
# wait. Failed calls surface immediately; the user can resend, and the per-model
# circuit breaker tracks repeated transient failures.
MAX_RETRIES = 0

# Reasoning / thinking depth for refinement & translation (these tasks need little reasoning).
OPENAI_REASONING_EFFORT = "low"
GEMINI_THINKING_LEVEL = "LOW"
# Claude: output_config.effort (temperature/top_p/top_k are no longer accepted).
ANTHROPIC_EFFORT = "low"


class ModelFiltering:
    """Model filtering configuration — keeps only general text and translation models."""

    # Matched against whole ID words (split on - _ . : /). Keywords of 5+ chars also
    # match as a word prefix (e.g. 'health' -> 'healthcare'); shorter ones must match
    # a word exactly so 'pic' does not hit 'topic'. Hyphenated entries match
    # consecutive words (e.g. 'computer-use').
    NON_TEXT_KEYWORDS = [
        # Image / vision / visual generation ('image' prefix-matches 'imagen')
        'image', 'imagine', 'vision', 'dalle', 'dall-e', 'clip', 'vit',
        'img', 'visual', 'pic', 'photo', 'banana',
        # Video / omni-media / animation
        'video', 'vid', 'sora', 'veo', 'motion', 'animation', 'omni',
        # Audio / voice / speech / music / live / realtime
        'audio', 'tts', 'whisper', 'speech', 'voice', 'sound', 'music', 'lyria', 'orpheus',
        'realtime', 'real-time', 'live', 'transcribe', 'transcription', 'diarize',
        # Embeddings / retrieval / reranking ('embed' prefix-matches 'embedding')
        'embed', 'similarity', 'vector', 'retrieval', 'rerank',
        # Code / agents / computer-use / robotics ('agent' matches 'multi-agent' too)
        'code', 'codex', 'programming', 'dev', 'developer',
        'computer-use', 'agent', 'robot',
        # Domain-specialized vertical / research models (not general writing/translation)
        'health', 'medical', 'clinical', 'biomed', 'math', 'science', 'research',
        # Moderation / safety / guard ('guard' prefix-matches 'guardian')
        'moderation', 'safety', 'content-filter', 'toxic', 'guard',
        # Fine-tuning / legacy / search / edit
        'babbage', 'davinci', 'fine-tune', 'finetune', 'training', 'custom',
        'edit', 'search',
        # Non-EN/ZH regional specialized models
        'arabic', 'allam',
    ]

    PROVIDER_EXCLUSIONS: Dict[str, List[str]] = {
        ModelProvider.OPENAI.value: ['pro', 'instruct'],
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

    # Share of Chinese content (see TranslationHandler._cjk_ratio) at which text is
    # treated as Chinese without consulting langdetect.
    # Handles Chinese mixed with English terms, which langdetect often labels 'en'.
    CJK_RATIO_THRESHOLD = 0.5


class UIConfig:
    """User interface configuration."""
    MENU_SEPARATOR = "-" * 50

    SUCCESS_PREFIX = "✅"
    ERROR_PREFIX = "❌"
    WARNING_PREFIX = "⚠️"
    INFO_PREFIX = "ℹ️"
    LOADING_PREFIX = "⏳"
