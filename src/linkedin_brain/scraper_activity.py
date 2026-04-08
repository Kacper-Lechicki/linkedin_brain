"""Activity feed scraping and merge logic."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from linkedin_brain.parser import Post, clean_html, parse_reactions_text
from linkedin_brain.scraper_checkpoint import checkpoint_payload_for_progress
from linkedin_brain.scraper_page_guard import (
    _raise_if_session_lost,
    _rate_limit,
    _safe_evaluate,
    _safe_query_selector_all,
)
from linkedin_brain.scraper_types import (
    SAFE_CHECKPOINT_EVERY_SCROLLS,
    SAFE_MAX_SCROLLS,
    SAFE_NO_NEW_LIMIT,
    ScrapeError,
    ScrapeProgress,
    UrlScrapeStats,
)
from linkedin_brain.scraper_urls import _build_activity_urls
from linkedin_brain.selectors import POSTS

logger = logging.getLogger(__name__)


def _post_key(post: Post) -> str:
    urn = post.urn.strip()
    if urn:
        return urn
    return f"{post.date}\n{post.content}".strip()


def _merge_unique_posts(chunks: list[list[Post]]) -> list[Post]:
    merged: list[Post] = []
    seen: set[str] = set()
    for chunk in chunks:
        for post in chunk:
            key = _post_key(post)
            if not key or key in seen:
                continue
            seen.add(key)
            merged.append(post)
    return merged


def _is_activity_auth_error(exc: Exception) -> bool:
    if not isinstance(exc, ScrapeError):
        return False
    text = str(exc).lower()
    return (
        "during activity-" in text
        and (
            "auth_redirect" in text
            or "auth_page_title" in text
            or "auth_page_body" in text
        )
    )


def _is_session_scrape_error(exc: Exception) -> bool:
    if not isinstance(exc, ScrapeError):
        return False
    text = str(exc).lower()
    return (
        "session seems expired or blocked" in text
        or "activity-auth-all-views" in text
    )


async def _wait_for_dom_progress(
    page: Any,
    selector: str,
    previous_count: int,
    previous_height: int,
    probes: int = 4,
    probe_delay_ms: int = 250,
) -> bool:
    """Wait briefly for DOM growth after scrolling."""
    for probe in range(probes):
        try:
            await page.wait_for_timeout(probe_delay_ms)
        except Exception:
            return False

        try:
            current_count = len(await _safe_query_selector_all(
                page,
                selector,
                context=f"dom-progress-count:{probe}",
            ))
        except Exception:
            current_count = previous_count

        try:
            current_height = int(await _safe_evaluate(
                page,
                "document.body.scrollHeight",
                context=f"dom-progress-height:{probe}",
            ))
        except Exception:
            current_height = previous_height

        if current_count > previous_count or current_height > previous_height:
            return True
    return False


async def _scrape_posts_from_url(
    page: Any,
    url: str,
    max_posts: int | None = None,
    max_scrolls: int = SAFE_MAX_SCROLLS,
    no_new_limit: int = SAFE_NO_NEW_LIMIT,
    checkpoint_every_scrolls: int = SAFE_CHECKPOINT_EVERY_SCROLLS,
    checkpoint_callback: Callable[[list[Post], UrlScrapeStats], None] | None = None,
) -> tuple[list[Post], UrlScrapeStats]:
    await page.goto(url, wait_until="domcontentloaded")
    await _raise_if_session_lost(page, f"activity-open:{url}")
    await _rate_limit(1.5)

    posts: list[Post] = []
    seen_urns: set[str] = set()
    no_new_count = 0
    scroll_count = 0
    dom_stagnation_count = 0
    height_stagnation_count = 0
    load_more_clicks = 0
    load_more_misses = 0
    reload_attempted = False
    transient_issue_count = 0
    warning_count = 0
    last_checkpoint_posts = 0

    async def _click_load_more() -> bool:
        nonlocal warning_count
        clicked = False
        for label in (
            "Pokaż więcej wyników",
            "Pokaż więcej",
            "Show more results",
            "Show more",
            "Load more",
        ):
            try:
                btn = await page.query_selector(f'button:has-text("{label}")')
                if btn:
                    await btn.click()
                    await page.wait_for_timeout(500)
                    clicked = True
            except Exception as exc:
                warning_count += 1
                logger.debug(
                    "activity-load-more-click url=%s label=%s error=%s",
                    url,
                    label,
                    exc,
                )
                continue
        return clicked

    exit_reason = "unknown"
    while True:
        containers = await _safe_query_selector_all(
            page,
            POSTS["container"],
            context=f"activity-containers:{url}",
        )
        new_found = False

        for container in containers:
            try:
                urn = (await container.get_attribute("data-urn")) or ""
                if urn and urn in seen_urns:
                    continue

                content_el = await container.query_selector(POSTS["content"])
                content = clean_html(await content_el.inner_text()) if content_el else ""
                if not content and not urn:
                    continue

                if urn:
                    seen_urns.add(urn)
                new_found = True
                reactions = 0
                comments = 0
                date_text = ""

                try:
                    r_el = await container.query_selector(POSTS["reactions"])
                    if r_el:
                        r_label = await r_el.get_attribute("aria-label") or ""
                        reactions = parse_reactions_text(r_label or await r_el.inner_text())
                except Exception:
                    pass

                try:
                    c_el = await container.query_selector(POSTS["comments"])
                    if c_el:
                        c_label = await c_el.get_attribute("aria-label") or ""
                        comments = parse_reactions_text(c_label or await c_el.inner_text())
                except Exception:
                    pass

                try:
                    d_el = await container.query_selector(POSTS["date"])
                    if d_el:
                        raw_date = clean_html(await d_el.inner_text())
                        date_text = raw_date.split("•", 1)[0].strip()
                except Exception:
                    pass

                posts.append(Post(
                    content=content or "(no text content scraped)",
                    date=date_text,
                    urn=urn,
                    reactions=reactions,
                    comments=comments,
                    source="ui_activity",
                ))
                if max_posts and len(posts) >= max_posts:
                    exit_reason = "max_posts"
                    break
            except Exception as exc:
                warning_count += 1
                logger.debug("activity-container-parse url=%s error=%s", url, exc)
                continue

        if exit_reason == "max_posts":
            break
        no_new_count = no_new_count + 1 if not new_found else 0
        if (
            no_new_count >= no_new_limit
            and dom_stagnation_count >= 3
            and height_stagnation_count >= 3
        ):
            if not reload_attempted:
                reload_attempted = True
                try:
                    await page.reload(wait_until="domcontentloaded")
                    await _rate_limit(1.5)
                    no_new_count = 0
                    dom_stagnation_count = 0
                    height_stagnation_count = 0
                    continue
                except Exception as exc:
                    warning_count += 1
                    logger.debug("activity-reload url=%s error=%s", url, exc)
            exit_reason = "no_new_streak"
            break

        scroll_count += 1
        if scroll_count >= max_scrolls:
            exit_reason = "max_scrolls"
            break

        prev_count = len(containers)
        try:
            prev_height = int(await _safe_evaluate(
                page, "document.body.scrollHeight", context=f"height-prev:{url}"
            ))
        except Exception as exc:
            prev_height = 0
            warning_count += 1
            logger.debug("activity-scroll-height-prev url=%s error=%s", url, exc)

        await _safe_evaluate(
            page,
            "window.scrollTo(0, document.body.scrollHeight)",
            context=f"activity-scroll-bottom:{url}",
        )
        has_progress = await _wait_for_dom_progress(
            page=page,
            selector=POSTS["container"],
            previous_count=prev_count,
            previous_height=prev_height,
        )
        if not has_progress:
            transient_issue_count += 1
            await _raise_if_session_lost(page, f"activity-loop:{url}")

        if await _click_load_more():
            load_more_clicks += 1
        else:
            load_more_misses += 1
        next_count = len(await _safe_query_selector_all(
            page, POSTS["container"], context=f"containers-next:{url}"
        ))
        if next_count > prev_count:
            no_new_count = 0
            dom_stagnation_count = 0
        else:
            dom_stagnation_count += 1

        try:
            next_height = int(await _safe_evaluate(
                page, "document.body.scrollHeight", context=f"height-next:{url}"
            ))
        except Exception as exc:
            next_height = prev_height
            warning_count += 1
            logger.debug("activity-scroll-height-next url=%s error=%s", url, exc)
        if next_height > prev_height:
            height_stagnation_count = 0
        else:
            height_stagnation_count += 1

        await _rate_limit(2.2 if scroll_count % 5 == 0 else 0.9)
        checkpoint_cb = checkpoint_callback
        should_checkpoint = (
            checkpoint_every_scrolls > 0
            and scroll_count % checkpoint_every_scrolls == 0
            and len(posts) > last_checkpoint_posts
        )
        if should_checkpoint and checkpoint_cb is not None:
            checkpoint_cb(
                list(posts),
                UrlScrapeStats(
                    url=url,
                    exit_reason="running",
                    scroll_count=scroll_count,
                    posts_collected=len(posts),
                    no_new_streak=no_new_count,
                    dom_stagnation=dom_stagnation_count,
                    height_stagnation=height_stagnation_count,
                    load_more_clicks=load_more_clicks,
                    load_more_misses=load_more_misses,
                    warning_count=warning_count,
                    transient_issue_count=transient_issue_count,
                ),
            )
            last_checkpoint_posts = len(posts)

    if exit_reason == "unknown":
        exit_reason = "completed"
    return posts, UrlScrapeStats(
        url=url,
        exit_reason=exit_reason,
        scroll_count=scroll_count,
        posts_collected=len(posts),
        no_new_streak=no_new_count,
        dom_stagnation=dom_stagnation_count,
        height_stagnation=height_stagnation_count,
        load_more_clicks=load_more_clicks,
        load_more_misses=load_more_misses,
        warning_count=warning_count,
        transient_issue_count=transient_issue_count,
    )


async def _scrape_posts(
    page: Any,
    slug: str,
    max_posts: int | None = None,
    max_scrolls: int = SAFE_MAX_SCROLLS,
    no_new_limit: int = SAFE_NO_NEW_LIMIT,
    checkpoint_every_scrolls: int = SAFE_CHECKPOINT_EVERY_SCROLLS,
    resume_progress: ScrapeProgress | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[list[Post], list[UrlScrapeStats]]:
    all_chunks: list[list[Post]] = []
    all_stats: list[UrlScrapeStats] = []
    completed_urls: list[str] = []
    auth_failures = 0

    if resume_progress:
        if resume_progress.posts:
            all_chunks.append(resume_progress.posts)
        all_stats.extend(resume_progress.stats)
        completed_urls.extend(resume_progress.completed_urls)

    for url in _build_activity_urls(slug):
        if url in completed_urls:
            continue

        def _checkpoint_inflight_posts(
            current_chunk: list[Post],
            current_stats: UrlScrapeStats,
        ) -> None:
            if not progress_callback:
                return
            progress_callback(
                checkpoint_payload_for_progress(
                    slug,
                    _merge_unique_posts(all_chunks + [current_chunk]),
                    all_stats + [current_stats],
                    completed_urls,
                    status="running",
                )
            )

        try:
            chunk, stats = await _scrape_posts_from_url(
                page,
                url,
                max_posts=None,
                max_scrolls=max_scrolls,
                no_new_limit=no_new_limit,
                checkpoint_every_scrolls=checkpoint_every_scrolls,
                checkpoint_callback=_checkpoint_inflight_posts,
            )
        except ScrapeError as exc:
            if not _is_activity_auth_error(exc):
                raise
            auth_failures += 1
            completed_urls.append(url)
            if progress_callback:
                progress_callback(
                    checkpoint_payload_for_progress(
                        slug,
                        _merge_unique_posts(all_chunks),
                        all_stats,
                        completed_urls,
                        status="running",
                    )
                )
            continue

        all_chunks.append(chunk)
        all_stats.append(stats)
        completed_urls.append(url)
        if progress_callback:
            progress_callback(
                checkpoint_payload_for_progress(
                    slug,
                    _merge_unique_posts(all_chunks),
                    all_stats,
                    completed_urls,
                    status="running",
                )
            )

    if auth_failures and not all_stats:
        raise ScrapeError(
            "LinkedIn session seems expired or blocked (activity-auth-all-views). "
            "Log in again in your browser and retry."
        )

    merged = _merge_unique_posts(all_chunks)
    if max_posts:
        merged = merged[:max_posts]
    return merged, all_stats
