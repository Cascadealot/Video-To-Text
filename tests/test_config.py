"""Tests for configuration and state management."""

import json
from pathlib import Path

import pytest

from vtt import config


@pytest.fixture(autouse=True)
def isolated_vtt_dir(tmp_path, monkeypatch):
    """Redirect VTT_DIR to a temp directory for each test."""
    monkeypatch.setattr(config, "VTT_DIR", tmp_path / ".vtt")
    return tmp_path / ".vtt"


class TestConfig:
    def test_defaults(self):
        cfg = config.get_config()
        assert cfg["prefix"] == "VTT"
        assert cfg["model"] == "small"
        assert cfg["start_number"] == 10

    def test_set_and_get(self):
        config.set_config("prefix", "AI")
        cfg = config.get_config()
        assert cfg["prefix"] == "AI"

    def test_set_preserves_other_keys(self):
        config.set_config("prefix", "AI")
        config.set_config("model", "medium")
        cfg = config.get_config()
        assert cfg["prefix"] == "AI"
        assert cfg["model"] == "medium"

    def test_start_number_is_int(self):
        config.set_config("start_number", "42")
        cfg = config.get_config()
        assert cfg["start_number"] == 42
        assert isinstance(cfg["start_number"], int)


class TestCounter:
    def test_initial_counter(self):
        assert config.get_counter() == 10

    def test_increment(self):
        val = config.increment_counter()
        assert val == 10
        assert config.get_counter() == 11

    def test_multiple_increments(self):
        config.increment_counter()  # 10
        config.increment_counter()  # 11
        val = config.increment_counter()  # 12
        assert val == 12
        assert config.get_counter() == 13


class TestHistory:
    def test_empty_history(self):
        assert config.get_history() == set()

    def test_add_and_check(self):
        config.add_to_history("abc123")
        assert config.is_already_transcribed("abc123")
        assert not config.is_already_transcribed("xyz789")

    def test_no_duplicates(self):
        config.add_to_history("abc123")
        config.add_to_history("abc123")
        assert len(config.get_history()) == 1


class TestSearches:
    def test_empty_searches(self):
        assert config.get_searches() == []

    def test_add_search(self):
        entry = config.add_search("query", "AI agents")
        assert entry["id"] == 1
        assert entry["type"] == "query"
        assert entry["value"] == "AI agents"

    def test_multiple_searches(self):
        config.add_search("query", "AI agents")
        config.add_search("channel", "@techchannel")
        searches = config.get_searches()
        assert len(searches) == 2
        assert searches[1]["id"] == 2

    def test_remove_search(self):
        config.add_search("query", "AI agents")
        config.add_search("channel", "@techchannel")
        assert config.remove_search(1)
        searches = config.get_searches()
        assert len(searches) == 1
        assert searches[0]["type"] == "channel"

    def test_remove_nonexistent(self):
        assert not config.remove_search(999)
