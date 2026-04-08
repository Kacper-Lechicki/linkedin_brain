"""Tests for core config I/O and validation."""

# pylint: disable=redefined-outer-name

import os
import stat

import pytest  # pylint: disable=import-error

import linkedin_brain.config_io as cfg_io
from linkedin_brain.config import (
    load_config,
    log_error,
    save_config,
    validate_config,
)


@pytest.fixture
def tmp_config_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg_io, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg_io, "CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(cfg_io, "ERROR_LOG", tmp_path / "errors.log")
    return tmp_path


class TestConfigIO:
    @pytest.mark.usefixtures("tmp_config_dir")
    def test_load_empty(self):
        assert load_config() == {}

    @pytest.mark.usefixtures("tmp_config_dir")
    def test_save_and_load(self):
        data = {
            "provider": "openai",
            "vault_path": "/tmp/vault",
            "linkedin_url": "https://linkedin.com/in/test",
        }
        save_config(data)
        loaded = load_config()
        assert loaded["provider"] == "openai"
        assert loaded["linkedin_url"] == "https://linkedin.com/in/test"

    @pytest.mark.usefixtures("tmp_config_dir")
    def test_permissions(self, tmp_config_dir):
        save_config({"provider": "openai"})
        config_file = tmp_config_dir / "config.json"
        mode = os.stat(config_file).st_mode
        assert mode & stat.S_IRWXG == 0
        assert mode & stat.S_IRWXO == 0

    @pytest.mark.usefixtures("tmp_config_dir")
    def test_log_error(self, tmp_config_dir):
        log_error("scrape/profile", "Timeout loading page")
        error_log = tmp_config_dir / "errors.log"
        assert error_log.exists()
        content = error_log.read_text()
        assert "scrape/profile" in content
        assert "Timeout" in content

    @pytest.mark.usefixtures("tmp_config_dir")
    def test_load_corrupt_json(self, tmp_config_dir):
        corrupt = tmp_config_dir / "config.json"
        corrupt.write_text("{ not json", encoding="utf-8")
        assert load_config() == {}
        backups = list(tmp_config_dir.glob("config.json.corrupt.*"))
        assert len(backups) == 1


class TestValidateConfig:
    def test_valid_openai(self):
        assert not validate_config({
            "provider": "openai",
            "model": "gpt-4o-mini",
            "api_key": "sk-test",
            "vault_path": "/tmp/v",
            "linkedin_url": "https://www.linkedin.com/in/johndoe",
        })

    def test_missing_api_key_for_openai(self):
        errs = validate_config({
            "provider": "openai",
            "model": "x",
            "vault_path": "/v",
            "api_key": "",
            "linkedin_url": "https://www.linkedin.com/in/johndoe",
        })
        assert any("API key" in err for err in errs)
