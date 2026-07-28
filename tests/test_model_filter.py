"""Unit tests for model filtering helpers."""

from config.constants import ModelFiltering
from models.model_filter import deduplicate_models, is_text_model, natural_sort_key


class TestDeduplicateModels:
    def test_base_model_replaces_dated_snapshots(self):
        models = ["gpt-4o", "gpt-4o-2024-05-13", "gpt-4o-2024-11-20"]

        assert deduplicate_models(models) == ["gpt-4o"]

    def test_latest_snapshot_is_kept_when_base_is_absent(self):
        models = ["gpt-4o-2024-05-13", "gpt-4o-2024-11-20"]

        assert deduplicate_models(models) == ["gpt-4o-2024-11-20"]

    def test_already_deduplicated_models_are_sorted(self):
        models = ["zeta-model", "alpha-model", "gpt-4o"]

        assert deduplicate_models(models) == sorted(models)


class TestNaturalSortKey:
    def test_numeric_segments_sort_numerically(self):
        models = ["gpt-oss-120b", "gpt-oss-20b"]

        assert sorted(models, key=natural_sort_key) == [
            "gpt-oss-20b",
            "gpt-oss-120b",
        ]


class TestIsTextModel:
    def test_non_text_keyword_is_excluded(self):
        keyword = ModelFiltering.NON_TEXT_KEYWORDS[0]

        assert is_text_model(f"example-{keyword}-model") is False

    def test_provider_specific_exclusion_is_excluded(self):
        excluded = ModelFiltering.PROVIDER_EXCLUSIONS["google"][0]

        assert is_text_model(f"gemini-{excluded}", "google") is False

    def test_normal_text_model_is_included(self):
        assert is_text_model("gpt-4o", "openai") is True
