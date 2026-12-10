"""
Unit tests for configuration manager.
"""

import os
from unittest.mock import patch

import pytest

from config.config_manager import (
    TASKS,
    APIConfiguration,
    get_config,
    load_config,
)
from config.constants import ModelProvider, TaskConfiguration


class TestAPIConfiguration:
    """Test cases for APIConfiguration."""

    def test_from_environment_with_all_keys(self):
        with patch.dict(os.environ, {
            'OPENAI_API_KEY': 'sk-test-openai',
            'ANTHROPIC_API_KEY': 'sk-test-anthropic',
            'GOOGLE_API_KEY': 'test-google',
            'XAI_API_KEY': 'xai-test'
        }):
            config = APIConfiguration.from_environment()
            assert config.openai_key == 'sk-test-openai'
            assert config.anthropic_key == 'sk-test-anthropic'
            assert config.google_key == 'test-google'
            assert config.xai_key == 'xai-test'

    def test_from_environment_with_partial_keys(self):
        with patch.dict(os.environ, {
            'OPENAI_API_KEY': 'sk-test-openai',
            'GOOGLE_API_KEY': 'test-google'
        }, clear=True):
            config = APIConfiguration.from_environment()
            assert config.openai_key == 'sk-test-openai'
            assert config.google_key == 'test-google'
            assert config.anthropic_key is None

    def test_get_api_keys_filters_none_values(self):
        config = APIConfiguration(openai_key='sk-test', google_key='test-google')
        keys = config.get_api_keys()
        assert ModelProvider.OPENAI.value in keys
        assert ModelProvider.GOOGLE.value in keys
        assert ModelProvider.ANTHROPIC.value not in keys

    def test_validate_with_valid_keys(self):
        config = APIConfiguration(openai_key='sk-test-openai-key-1234567890')
        assert len(config.validate()) == 0

    def test_validate_with_no_keys(self):
        config = APIConfiguration()
        errors = config.validate()
        assert 'At least one API key must be provided' in errors

    def test_validate_with_short_keys(self):
        config = APIConfiguration(openai_key='short')
        errors = config.validate()
        assert any('too short' in e for e in errors)

    def test_validate_with_empty_keys(self):
        config = APIConfiguration(openai_key='   ')
        errors = config.validate()
        assert any('empty' in e for e in errors)


class TestTasks:
    def test_tasks_cover_every_task_configuration_id(self):
        task_ids = {t["id"] for t in TASKS.values()}
        assert task_ids == {
            TaskConfiguration.REFINE,
            TaskConfiguration.REFINE_PRESENTATION,
            TaskConfiguration.AUTO_TRANSLATE,
        }
        assert list(TASKS) == ["1", "2", "3"]


class TestLoadConfig:
    """Test load_config and get_config functions."""

    def test_load_config_success(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'sk-test-openai-key-1234567890'}):
            config = load_config()
            assert config.openai_key == 'sk-test-openai-key-1234567890'
            assert config.validate() == []

    def test_load_config_validation_error(self):
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="Configuration validation failed"):
                load_config()

    def test_get_config_not_loaded(self):
        import config.config_manager as cm
        old = cm._config
        cm._config = None
        try:
            with pytest.raises(RuntimeError, match="Configuration not loaded"):
                get_config()
        finally:
            cm._config = old

    def test_get_config_after_load(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'sk-test-openai-key-1234567890'}):
            loaded = load_config()
            retrieved = get_config()
            assert retrieved is loaded
