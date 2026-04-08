"""Profile scraping flow."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from linkedin_brain.parser import Profile, clean_html
from linkedin_brain.scraper_page_guard import (
    _extract_profile_name,
    _raise_if_session_lost,
    _rate_limit,
    _safe_evaluate,
)
from linkedin_brain.scraper_types import ScrapeError
from linkedin_brain.scraper_urls import _build_details_url, _build_profile_url
from linkedin_brain.selectors import PROFILE, PROFILE_DETAILS

logger = logging.getLogger(__name__)


async def _scrape_profile(page: Any, slug: str) -> Profile:
    url = _build_profile_url(slug)
    await page.goto(url, wait_until="domcontentloaded")
    await _raise_if_session_lost(page, "profile-page-open")
    await _rate_limit(3.0)

    for _ in range(8):
        await _safe_evaluate(
            page,
            "window.scrollTo(0, document.body.scrollHeight)",
            context="profile-scroll-down",
        )
        await _rate_limit(1.5)
    await _safe_evaluate(page, "window.scrollTo(0, 0)", context="profile-scroll-up")
    await asyncio.sleep(1)

    name = ""
    headline = ""
    location = ""
    about = ""
    experience: list[str] = []
    education: list[str] = []
    skills: list[str] = []
    warning_count = 0

    try:
        name = await _extract_profile_name(page)
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=name slug=%s error=%s", slug, exc)

    try:
        el = await page.query_selector(PROFILE["headline"])
        if el:
            headline = clean_html(await el.inner_text())
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=headline slug=%s error=%s", slug, exc)

    try:
        loc_text = await _safe_evaluate(page, """() => {
            const link = document.querySelector(
                'section[componentkey*="Topcard"] '
                + 'a[href*="overlay/contact-info"]'
            );
            if (!link) return '';
            const container = link.closest('div');
            if (!container) return '';
            const p = container.querySelector('p');
            return p ? p.textContent.trim() : '';
        }""", context="profile-location")
        if loc_text:
            location = clean_html(loc_text)
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=location slug=%s error=%s", slug, exc)

    try:
        el = await page.query_selector(PROFILE["about"])
        if el:
            about = clean_html(await el.inner_text())
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=about slug=%s error=%s", slug, exc)

    try:
        items = await page.query_selector_all(PROFILE["experience_item"])
        for item in items[:20]:
            text = clean_html(await item.inner_text())
            if text:
                experience.append(text)
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=experience slug=%s error=%s", slug, exc)

    try:
        items = await page.query_selector_all(PROFILE["education_item"])
        for item in items[:20]:
            text = clean_html(await item.inner_text())
            if text:
                education.append(text)
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=education slug=%s error=%s", slug, exc)

    try:
        items = await page.query_selector_all(PROFILE["skill_item"])
        for item in items[:30]:
            text = clean_html(await item.inner_text())
            if text:
                skills.append(text)
    except Exception as exc:
        warning_count += 1
        logger.warning("profile-parse field=skills slug=%s error=%s", slug, exc)

    async def scrape_details_list(section: str, limit: int) -> list[str]:
        nonlocal warning_count
        detail_url = _build_details_url(slug, section)
        try:
            await page.goto(detail_url, wait_until="domcontentloaded")
            await _raise_if_session_lost(page, f"profile-details-{section}")
            await _rate_limit(2.5)
            for _ in range(6):
                await _safe_evaluate(
                    page,
                    "window.scrollTo(0, document.body.scrollHeight)",
                    context=f"profile-details-scroll:{section}",
                )
                await _rate_limit(1.2)

            items = await page.query_selector_all(PROFILE_DETAILS["list_item"])
            out: list[str] = []
            for item in items:
                text = clean_html(await item.inner_text())
                if not text or text in out:
                    continue
                out.append(text)
                if len(out) >= limit:
                    break
            return out
        except Exception as exc:
            warning_count += 1
            logger.warning(
                "profile-details-parse section=%s slug=%s error=%s",
                section,
                slug,
                exc,
            )
            return []

    if not experience:
        experience = await scrape_details_list("experience", limit=20)
    if not education:
        education = await scrape_details_list("education", limit=20)
    if not skills:
        skills = await scrape_details_list("skills", limit=30)

    if not name:
        raise ScrapeError(
            "Could not extract profile name. LinkedIn may have changed "
            "their HTML structure or your session may have expired."
        )

    logger.info(
        "profile-summary slug=%s name_ok=%s experience=%s education=%s skills=%s warnings=%s",
        slug,
        bool(name),
        len(experience),
        len(education),
        len(skills),
        warning_count,
    )
    return Profile(
        name=name,
        headline=headline,
        location=location,
        about=about,
        slug=slug,
        experience=experience,
        education=education,
        skills=skills,
    )
