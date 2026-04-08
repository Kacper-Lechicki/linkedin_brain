"""Tests for CLI argument parsing and URL validation."""

import sys

from linkedin_brain.cli import _parse_cli_args
from linkedin_brain.config import is_valid_linkedin_url


class TestLinkedInUrlValidation:
    def test_valid_url(self):
        url = "https://www.linkedin.com/in/johndoe"
        assert (
            is_valid_linkedin_url(url) is True
        )

    def test_valid_url_trailing_slash(self):
        url = "https://www.linkedin.com/in/johndoe/"
        assert (
            is_valid_linkedin_url(url) is True
        )

    def test_http_rejected(self):
        url = "http://www.linkedin.com/in/johndoe"
        assert (
            is_valid_linkedin_url(url) is False
        )

    def test_wrong_host(self):
        assert is_valid_linkedin_url("https://evil.com/in/johndoe") is False

    def test_no_slug(self):
        assert is_valid_linkedin_url("https://www.linkedin.com/in/") is False

    def test_company_url_rejected(self):
        url = "https://www.linkedin.com/company/acme"
        assert (
            is_valid_linkedin_url(url) is False
        )


class TestCliArgs:
    def test_defaults_to_run_mode(self, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["linkedin-brain"])
        args = _parse_cli_args()
        assert args.mode == "run"
        assert args.purge_cache is False
        assert args.fresh is False

    def test_setup_field_argument(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "linkedin-brain",
                "setup",
                "--field",
                "model",
            ],
        )
        args = _parse_cli_args()
        assert args.mode == "setup"
        assert args.field == "model"

    def test_run_accepts_minimal_runtime_flags(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "linkedin-brain",
                "--cache-ttl-days",
                "14",
                "--purge-cache",
                "--fresh",
            ],
        )
        args = _parse_cli_args()
        assert args.mode == "run"
        assert args.cache_ttl_days == 14
        assert args.purge_cache is True
        assert args.fresh is True

    def test_run_accepts_scroll_tuning_flags(self, monkeypatch):
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "linkedin-brain",
                "--max-scrolls",
                "700",
                "--no-new-limit",
                "20",
                "--checkpoint-every-scrolls",
                "10",
            ],
        )
        args = _parse_cli_args()
        assert args.mode == "run"
        assert args.max_scrolls == 700
        assert args.no_new_limit == 20
        assert args.checkpoint_every_scrolls == 10
