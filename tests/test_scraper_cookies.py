"""Tests for scraper cookie and channel handling."""

from http.cookiejar import Cookie
from unittest.mock import patch

import pytest  # pylint: disable=import-error

from linkedin_brain.scraper_cookies import _extract_linkedin_cookies, _playwright_channel_for
from linkedin_brain.scraper_types import ScrapeError


def _make_cookie(name: str, value: str, domain: str = ".linkedin.com") -> Cookie:
    return Cookie(
        version=0, name=name, value=value, port=None, port_specified=False,
        domain=domain, domain_specified=True, domain_initial_dot=True,
        path="/", path_specified=True, secure=True, expires=None,
        discard=True, comment=None, comment_url=None, rest={},
    )


class TestExtractCookies:
    def test_extracts_li_at(self):
        jar = [_make_cookie("li_at", "token123"), _make_cookie("JSESSIONID", "sess")]
        with patch(
            "linkedin_brain.scraper_cookies.BROWSER_LOADERS",
            {"chrome": lambda domain_name: jar},
        ):
            cookies = _extract_linkedin_cookies("chrome")
        assert [c["name"] for c in cookies] == ["li_at"]

    def test_raises_without_li_at(self):
        jar = [_make_cookie("JSESSIONID", "sess")]
        with patch(
            "linkedin_brain.scraper_cookies.BROWSER_LOADERS",
            {"chrome": lambda domain_name: jar},
        ):
            with pytest.raises(ScrapeError, match="li_at"):
                _extract_linkedin_cookies("chrome")

    def test_invalid_cookie_mode(self):
        jar = [_make_cookie("li_at", "token123")]
        with patch(
            "linkedin_brain.scraper_cookies.BROWSER_LOADERS",
            {"chrome": lambda domain_name: jar},
        ):
            with pytest.raises(ScrapeError, match="Invalid LINKEDIN_BRAIN_COOKIE_MODE"):
                _extract_linkedin_cookies("chrome", cookie_mode="weird")


class TestPlaywrightChannelMapping:
    def test_channel_mapping(self):
        assert _playwright_channel_for("chrome") == "chrome"
        assert _playwright_channel_for("edge") == "msedge"
        assert _playwright_channel_for("brave") == "chrome"
        assert _playwright_channel_for("opera") == "chrome"
        assert _playwright_channel_for("firefox") is None
