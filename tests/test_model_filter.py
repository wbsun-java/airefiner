"""
Unit tests for model filtering, snapshot deduplication, and natural sorting.
"""

from models.model_filter import clean_display_name, deduplicate_models, is_text_model, natural_sort_key


class TestIsTextModel:
    def test_accepts_text_models(self):
        assert is_text_model("gpt-4o", "openai") is True
        assert is_text_model("gpt-4.1-mini", "openai") is True
        assert is_text_model("gpt-5", "openai") is True
        assert is_text_model("o3-mini", "openai") is True
        assert is_text_model("chatgpt-4o-latest", "openai") is True
        assert is_text_model("claude-sonnet-4-20250514", "anthropic") is True
        assert is_text_model("claude-opus-4-6", "anthropic") is True
        assert is_text_model("gemini-2.5-pro", "google") is True
        assert is_text_model("gemini-3.5-flash", "google") is True
        assert is_text_model("grok-3", "xai") is True
        assert is_text_model("grok-4-0709", "xai") is True
        assert is_text_model("grok-4.20-0309-non-reasoning", "xai") is True
        assert is_text_model("grok-4.20-0309-reasoning", "xai") is True

    def test_rejects_non_text_keywords(self):
        # Image / vision / visual generation
        assert is_text_model("dall-e-3", "openai") is False
        assert is_text_model("gpt-image-1", "openai") is False
        assert is_text_model("gemini-nano-banana-2", "google") is False
        assert is_text_model("imagen-4.0-generate", "google") is False
        assert is_text_model("grok-imagine-image", "xai") is False
        assert is_text_model("grok-2-vision-1212", "xai") is False
        # Video / omni-media
        assert is_text_model("sora-2", "openai") is False
        assert is_text_model("veo-video-1", "google") is False
        assert is_text_model("gemini-omni-1.2-flash", "google") is False
        # Audio / voice / live / realtime
        assert is_text_model("whisper-1", "openai") is False
        assert is_text_model("gpt-4o-realtime-preview", "openai") is False
        assert is_text_model("gpt-live-1", "openai") is False
        assert is_text_model("gpt-live-1.1", "openai") is False
        assert is_text_model("gpt-4o-transcribe-diarize", "openai") is False
        assert is_text_model("gemini-2.5-flash-live", "google") is False
        assert is_text_model("gemini-2.5-flash-preview-tts", "google") is False
        assert is_text_model("lyria-realtime-exp", "google") is False
        # Embeddings / healthcare / computer-use / code
        assert is_text_model("text-embedding-3-large", "openai") is False
        assert is_text_model("gpt-6.2-astra-healthcare", "openai") is False
        assert is_text_model("gpt-6.2-sol-healthcare", "openai") is False
        assert is_text_model("biomedical-clinical-1", "openai") is False
        assert is_text_model("computer-use-preview", "openai") is False
        assert is_text_model("grok-4.20-multi-agent-0309", "xai") is False
        assert is_text_model("gpt-5-codex", "openai") is False

    def test_rejects_provider_specific_exclusions(self):
        assert is_text_model("o1-pro", "openai") is False
        assert is_text_model("o3-pro", "openai") is False
        assert is_text_model("gpt-5-pro", "openai") is False
        assert is_text_model("gpt-3.5-turbo-instruct", "openai") is False
        assert is_text_model("gemini-2.5-pro", "google") is True
        assert is_text_model("gemini-computer-use-preview", "google") is False
        assert is_text_model("text-bison-001", "google") is False

    def test_short_keywords_do_not_match_inside_other_words(self):
        # 'pic' / 'edit' / 'vit' / 'dev' / 'pro' must match whole words only
        assert is_text_model("gpt-5-topic", "openai") is True
        assert is_text_model("gpt-5-credit", "openai") is True
        assert is_text_model("claude-vital", "anthropic") is True
        assert is_text_model("gpt-5-devday", "openai") is True
        assert is_text_model("gpt-5-promo", "openai") is True

    def test_long_keywords_match_word_prefixes(self):
        assert is_text_model("gemini-robotics-er-1.5-preview", "google") is False
        assert is_text_model("model-healthcare-1", "openai") is False
        assert is_text_model("text-embedding-3-small", "openai") is False

    def test_multi_word_keywords_require_consecutive_words(self):
        assert is_text_model("gpt-computer-use", "openai") is False
        assert is_text_model("gpt-use-computer", "openai") is True


class TestDeduplicateModels:
    def test_drops_dated_snapshots_when_base_exists(self):
        models = ["gpt-4o", "gpt-4o-2024-05-13", "gpt-4o-2024-11-20"]
        assert deduplicate_models(models) == ["gpt-4o"]

    def test_keeps_latest_snapshot_when_no_base_exists(self):
        models = ["claude-sonnet-4-20250101", "claude-sonnet-4-20250514"]
        assert deduplicate_models(models) == ["claude-sonnet-4-20250514"]

    def test_handles_mmdd_and_preview_suffixes(self):
        models = ["gpt-4", "gpt-4-0125-preview", "grok-4-0709"]
        assert deduplicate_models(models) == ["gpt-4", "grok-4-0709"]

    def test_deduplicates_inline_dated_variants_separately(self):
        models = [
            "grok-4.20-non-reasoning",
            "grok-4.20-0309-non-reasoning",
            "grok-4.20-0309-reasoning",
            "grok-4.20-0415-reasoning",
        ]
        assert deduplicate_models(models) == [
            "grok-4.20-0415-reasoning",
            "grok-4.20-non-reasoning",
        ]


class TestCleanDisplayName:
    def test_strips_inline_and_trailing_timestamps(self):
        assert clean_display_name("grok-4.20-0309-non-reasoning") == "grok-4.20-non-reasoning"
        assert clean_display_name("grok-4.20-0309-reasoning") == "grok-4.20-reasoning"
        assert clean_display_name("grok-4-0709") == "grok-4"
        assert clean_display_name("gpt-4o-2024-11-20") == "gpt-4o"
        assert clean_display_name("claude-sonnet-4-20250514") == "claude-sonnet-4"
        assert clean_display_name("gemini-2.5-flash-preview-05-20") == "gemini-2.5-flash-preview"

    def test_preserves_non_date_numbers(self):
        assert clean_display_name("gpt-4o") == "gpt-4o"
        assert clean_display_name("gemini-2.5-pro") == "gemini-2.5-pro"
        assert clean_display_name("llama3-70b-8192") == "llama3-70b-8192"
        assert clean_display_name("claude-opus-4-6") == "claude-opus-4-6"


class TestNaturalSortKey:
    def test_orders_numeric_segments_numerically(self):
        names = ["gpt-oss-120b", "gpt-oss-20b", "llama-3.10", "llama-3.2"]
        assert sorted(names, key=natural_sort_key) == [
            "gpt-oss-20b",
            "gpt-oss-120b",
            "llama-3.2",
            "llama-3.10",
        ]
