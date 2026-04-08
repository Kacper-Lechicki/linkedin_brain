"""Scraper runtime orchestration."""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from typing import Any, cast

from linkedin_brain.parser import Post, Profile
from linkedin_brain.scraper_activity import _is_session_scrape_error, _scrape_posts
from linkedin_brain.scraper_checkpoint import progress_from_checkpoint
from linkedin_brain.scraper_cookies import _extract_linkedin_cookies, _playwright_channel_for
from linkedin_brain.scraper_profile import _scrape_profile
from linkedin_brain.scraper_types import (
    SAFE_CHECKPOINT_EVERY_SCROLLS,
    SAFE_MAX_SCROLLS,
    SAFE_NO_NEW_LIMIT,
    UrlScrapeStats,
)

logger = logging.getLogger(__name__)


async def _ensure_chromium_installed() -> None:
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as playwright:
            path = playwright.chromium.executable_path
            if path:
                return
    except Exception as exc:
        logger.warning("playwright-chromium-check-failed error=%s", exc)

    logger.info("Downloading Chromium for Playwright (one-time)...")
    await asyncio.to_thread(
        subprocess.run,
        [sys.executable, "-m", "playwright", "install", "chromium"],
        check=True,
    )


async def scrape_linkedin(
    slug: str,
    cookies_browser: str,
    max_posts: int | None = None,
    profile_only: bool = False,
    max_scrolls: int = SAFE_MAX_SCROLLS,
    no_new_limit: int = SAFE_NO_NEW_LIMIT,
    checkpoint_every_scrolls: int = SAFE_CHECKPOINT_EVERY_SCROLLS,
    resume_checkpoint: dict[str, Any] | None = None,
    checkpoint_callback: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Profile, list[Post], list[UrlScrapeStats]]:
    from playwright.async_api import async_playwright

    await _ensure_chromium_installed()
    channel = _playwright_channel_for(cookies_browser)

    async def _run_with_cookies(
        cookies_payload: list[dict[str, str]],
    ) -> tuple[Profile, list[Post], list[UrlScrapeStats]]:
        async with async_playwright() as playwright:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if channel:
                launch_kwargs["channel"] = channel
            browser = await playwright.chromium.launch(**launch_kwargs)
            context = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 800},
            )
            await context.add_cookies(cast(Any, cookies_payload))
            page = await context.new_page()

            try:
                profile = await _scrape_profile(page, slug)
                posts: list[Post] = []
                scrape_stats: list[UrlScrapeStats] = []
                if not profile_only:
                    resume_progress = progress_from_checkpoint(resume_checkpoint)
                    posts, scrape_stats = await _scrape_posts(
                        page,
                        slug,
                        max_posts=max_posts,
                        max_scrolls=max_scrolls,
                        no_new_limit=no_new_limit,
                        checkpoint_every_scrolls=checkpoint_every_scrolls,
                        resume_progress=resume_progress,
                        progress_callback=checkpoint_callback,
                    )
                return profile, posts, scrape_stats
            finally:
                await context.close()
                await browser.close()

    primary_cookies = _extract_linkedin_cookies(cookies_browser)
    try:
        return await _run_with_cookies(primary_cookies)
    except Exception as exc:  # noqa: BLE001
        explicit_mode = os.getenv("LINKEDIN_BRAIN_COOKIE_MODE")
        if explicit_mode or not _is_session_scrape_error(exc):
            raise
        logger.warning(
            "session-retry-full-cookies reason=%s browser=%s",
            exc,
            cookies_browser,
        )
        full_cookies = _extract_linkedin_cookies(
            cookies_browser,
            cookie_mode="full",
        )
        if len(full_cookies) <= len(primary_cookies):
            raise
        return await _run_with_cookies(full_cookies)


def scrape_linkedin_sync(
    slug: str,
    cookies_browser: str,
    max_posts: int | None = None,
    profile_only: bool = False,
    max_scrolls: int = SAFE_MAX_SCROLLS,
    no_new_limit: int = SAFE_NO_NEW_LIMIT,
    checkpoint_every_scrolls: int = SAFE_CHECKPOINT_EVERY_SCROLLS,
    resume_checkpoint: dict[str, Any] | None = None,
    checkpoint_callback: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[Profile, list[Post], list[UrlScrapeStats]]:
    return asyncio.run(
        scrape_linkedin(
            slug,
            cookies_browser,
            max_posts=max_posts,
            profile_only=profile_only,
            max_scrolls=max_scrolls,
            no_new_limit=no_new_limit,
            checkpoint_every_scrolls=checkpoint_every_scrolls,
            resume_checkpoint=resume_checkpoint,
            checkpoint_callback=checkpoint_callback,
        )
    )
