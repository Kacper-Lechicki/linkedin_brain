"""Cookie extraction and browser channel mapping."""

from __future__ import annotations

import os

import browser_cookie3  # type: ignore[import-untyped]

from linkedin_brain.scraper_types import LINKEDIN_DOMAIN, ScrapeError

BROWSER_LOADERS = {
    "chrome": browser_cookie3.chrome,
    "firefox": browser_cookie3.firefox,
    "safari": browser_cookie3.safari,
    "edge": browser_cookie3.edge,
    "brave": browser_cookie3.brave,
    "opera": browser_cookie3.opera,
}


def _extract_linkedin_cookies(
    browser: str,
    cookie_mode: str | None = None,
) -> list[dict[str, str]]:
    loader = BROWSER_LOADERS.get(browser)
    if loader is None:
        raise ScrapeError(
            f"Unsupported browser: {browser}. Use: {list(BROWSER_LOADERS)}"
        )
    try:
        jar = loader(domain_name=LINKEDIN_DOMAIN)
    except OSError as exc:
        raise ScrapeError(f"Failed to load cookies from {browser}: {exc}") from exc

    cookies = []
    has_li_at = False
    for cookie in jar:
        if cookie.name == "li_at":
            has_li_at = True
        cookies.append(
            {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain or ".linkedin.com",
                "path": cookie.path or "/",
            }
        )

    if not has_li_at:
        raise ScrapeError(
            f"No LinkedIn session cookie (li_at) found in {browser}. "
            "Please log in to LinkedIn in your browser first."
        )

    mode = (
        cookie_mode
        if cookie_mode is not None
        else os.getenv("LINKEDIN_BRAIN_COOKIE_MODE", "auth_only")
    ).lower()
    if mode not in {"auth_only", "full"}:
        raise ScrapeError("Invalid LINKEDIN_BRAIN_COOKIE_MODE. Use: auth_only or full.")
    if mode == "full":
        return cookies
    return [item for item in cookies if item["name"] == "li_at"]


def _playwright_channel_for(cookies_browser: str) -> str | None:
    mapping = {
        "chrome": "chrome",
        "edge": "msedge",
        "brave": "chrome",
        "opera": "chrome",
    }
    return mapping.get(cookies_browser)
