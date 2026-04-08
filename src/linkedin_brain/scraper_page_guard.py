"""Page safety helpers: navigation stabilization and session checks."""

from __future__ import annotations

import asyncio
import logging
import random
import re
from typing import Any

from linkedin_brain.parser import clean_html
from linkedin_brain.scraper_types import ScrapeError
from linkedin_brain.selectors import PROFILE

logger = logging.getLogger(__name__)


def _session_problem_reason(
    current_url: str | None,
    page_title: str | None,
    body_text: str | None,
) -> str | None:
    url = (current_url or "").lower()
    title = (page_title or "").lower()
    body = (body_text or "").lower()

    url_markers = ("/login", "/checkpoint/", "/challenge/", "/authwall", "/uas/login")
    title_markers = (
        "sign in",
        "log in",
        "zaloguj",
        "verify your identity",
        "security verification",
        "captcha",
        "challenge",
    )
    body_markers = (
        "verify your identity",
        "security verification",
        "captcha",
        "challenge",
        "session has expired",
        "sign in to linkedin",
        "log in to linkedin",
    )
    if any(marker in url for marker in url_markers):
        return "auth_redirect"
    if any(marker in title for marker in title_markers):
        return "auth_page_title"
    if any(marker in body for marker in body_markers):
        return "auth_page_body"
    return None


def _is_navigation_context_error(exc: Exception) -> bool:
    text = str(exc).lower()
    markers = (
        "execution context was destroyed",
        "cannot find context with specified id",
        "most likely because of a navigation",
        "target page, context or browser has been closed",
    )
    return any(marker in text for marker in markers)


async def _stabilize_after_navigation(page: Any) -> None:
    try:
        await page.wait_for_load_state("domcontentloaded", timeout=4000)
    except Exception:
        pass
    try:
        await page.wait_for_timeout(350)
    except Exception:
        pass


async def _safe_evaluate(
    page: Any,
    script: str,
    context: str,
    retries: int = 2,
) -> Any:
    attempt = 0
    while True:
        try:
            return await page.evaluate(script)
        except Exception as exc:
            if attempt >= retries or not _is_navigation_context_error(exc):
                raise
            logger.debug(
                "evaluate-retry context=%s attempt=%s error=%s",
                context,
                attempt + 1,
                exc,
            )
            attempt += 1
            await _stabilize_after_navigation(page)


async def _safe_query_selector_all(
    page: Any,
    selector: str,
    context: str,
    retries: int = 2,
) -> list[Any]:
    attempt = 0
    while True:
        try:
            return await page.query_selector_all(selector)
        except Exception as exc:
            if attempt >= retries or not _is_navigation_context_error(exc):
                raise
            logger.debug(
                "query-selector-retry context=%s attempt=%s error=%s",
                context,
                attempt + 1,
                exc,
            )
            attempt += 1
            await _stabilize_after_navigation(page)


async def _raise_if_session_lost(page: Any, context: str) -> None:
    current_url = ""
    page_title = ""
    body_text = ""
    try:
        current_url = str(getattr(page, "url", "") or "")
    except Exception:
        current_url = ""
    try:
        page_title = str(await page.title())
    except Exception:
        page_title = ""
    try:
        body_text = str(await _safe_evaluate(
            page,
            (
                "() => document.body ? "
                "(document.body.innerText || '').slice(0, 3000) : ''"
            ),
            context=f"session-check:{context}",
        ))
    except Exception:
        body_text = ""

    reason = _session_problem_reason(current_url, page_title, body_text)
    if reason:
        raise ScrapeError(
            "LinkedIn session seems expired or blocked "
            f"({reason}) during {context}. "
            "Log in again in your browser and retry."
        )


def _normalize_profile_name(candidate: str | None) -> str:
    text = clean_html(candidate or "").strip()
    if not text:
        return ""
    if "|" in text:
        text = text.split("|", 1)[0].strip()
    lowered = text.lower()
    blocked_markers = {
        "linkedin",
        "zaloguj",
        "log in",
        "sign in",
        "feed",
        "home",
        "notifications",
        "jobs",
        "messaging",
    }
    if any(marker in lowered for marker in blocked_markers):
        return ""
    if not re.search(r"[a-zA-Z]", text):
        return ""
    if len(text) > 120:
        return ""
    return text


async def _extract_profile_name(page: Any) -> str:
    try:
        el = await page.query_selector(PROFILE["name"])
        if el:
            name = _normalize_profile_name(await el.inner_text())
            if name:
                return name
    except Exception:
        pass
    try:
        candidate = await _safe_evaluate(page, """() => {
            const og = document.querySelector('meta[property="og:title"]')
                ?.getAttribute('content') || '';
            if (og) return og;
            const twitter = document.querySelector(
                'meta[name="twitter:title"]'
            )?.getAttribute('content') || '';
            if (twitter) return twitter;
            return document.title || '';
        }""", context="extract-profile-name")
        return _normalize_profile_name(candidate)
    except Exception:
        return ""


async def _rate_limit(base_seconds: float) -> None:
    delay = base_seconds * random.uniform(0.7, 1.3)
    await asyncio.sleep(delay)
