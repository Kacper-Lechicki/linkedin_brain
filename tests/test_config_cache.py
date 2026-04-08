"""Tests for cache and checkpoint persistence."""

# pylint: disable=redefined-outer-name

import os
import stat

import pytest  # pylint: disable=import-error

import linkedin_brain.config_cache as cfg_cache
from linkedin_brain.config import (
    cleanup_expired_post_cache,
    clear_sync_checkpoint,
    load_sync_checkpoint,
    purge_post_cache,
    save_post_cache,
    save_sync_checkpoint,
)


@pytest.fixture
def tmp_cache_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg_cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(cfg_cache, "CHECKPOINT_DIR", tmp_path / "checkpoints")
    return tmp_path


class TestPostCache:
    @pytest.mark.usefixtures("tmp_cache_dirs")
    def test_save_cache_creates_secure_directory(self, tmp_cache_dirs):
        save_post_cache(
            "johndoe",
            [{"content": "Hello", "date": "2026-03-15"}],
        )
        cache_dir = tmp_cache_dirs / "cache"
        assert cache_dir.exists()
        dmode = os.stat(cache_dir).st_mode
        assert dmode & stat.S_IRWXG == 0
        assert dmode & stat.S_IRWXO == 0

    @pytest.mark.usefixtures("tmp_cache_dirs")
    def test_purge_post_cache(self):
        save_post_cache("john", [{"content": "A", "date": "x"}])
        save_post_cache("jane", [{"content": "B", "date": "y"}])
        removed = purge_post_cache()
        assert removed == 2

    @pytest.mark.usefixtures("tmp_cache_dirs")
    def test_cleanup_expired_post_cache_keeps_fresh(self):
        save_post_cache("john", [{"content": "A", "date": "x"}])
        removed = cleanup_expired_post_cache(ttl_days=365)
        assert removed == 0


class TestCheckpoint:
    @pytest.mark.usefixtures("tmp_cache_dirs")
    def test_save_and_load_checkpoint(self):
        payload = {
            "slug": "john",
            "status": "running",
            "completed_urls": ["u1"],
            "posts": [{"content": "A", "date": "x"}],
            "url_stats": [],
        }
        save_sync_checkpoint("john", payload)
        loaded = load_sync_checkpoint("john")
        assert loaded is not None
        assert loaded["slug"] == "john"
        assert loaded["status"] == "running"
        assert loaded["completed_urls"] == ["u1"]

    @pytest.mark.usefixtures("tmp_cache_dirs")
    def test_clear_checkpoint(self):
        save_sync_checkpoint(
            "john",
            {
                "slug": "john",
                "status": "running",
                "posts": [],
                "url_stats": [],
            },
        )
        assert clear_sync_checkpoint("john") is True
        assert load_sync_checkpoint("john") is None
