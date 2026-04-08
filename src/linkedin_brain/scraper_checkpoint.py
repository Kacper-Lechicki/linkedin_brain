"""Checkpoint serialization helpers for scraper resume."""

from __future__ import annotations

from typing import Any

from linkedin_brain.parser import Post
from linkedin_brain.scraper_types import ScrapeProgress, UrlScrapeStats


def checkpoint_payload_for_progress(
    slug: str,
    posts: list[Post],
    stats: list[UrlScrapeStats],
    completed_urls: list[str],
    status: str = "running",
) -> dict[str, Any]:
    return {
        "slug": slug,
        "status": status,
        "completed_urls": list(completed_urls),
        "posts": [
            {
                "content": p.content,
                "date": p.date,
                "urn": p.urn,
                "reactions": p.reactions,
                "comments": p.comments,
                "source": p.source,
            }
            for p in posts
        ],
        "url_stats": [
            {
                "url": s.url,
                "exit_reason": s.exit_reason,
                "scroll_count": s.scroll_count,
                "posts_collected": s.posts_collected,
                "no_new_streak": s.no_new_streak,
                "dom_stagnation": s.dom_stagnation,
                "height_stagnation": s.height_stagnation,
                "load_more_clicks": s.load_more_clicks,
                "load_more_misses": s.load_more_misses,
                "warning_count": s.warning_count,
                "transient_issue_count": s.transient_issue_count,
            }
            for s in stats
        ],
    }


def _dedupe_posts(posts: list[Post]) -> list[Post]:
    merged: list[Post] = []
    seen: set[str] = set()
    for post in posts:
        key = post.urn.strip() or f"{post.date}\n{post.content}".strip()
        if not key or key in seen:
            continue
        seen.add(key)
        merged.append(post)
    return merged


def progress_from_checkpoint(checkpoint: dict[str, Any] | None) -> ScrapeProgress:
    if not checkpoint:
        return ScrapeProgress(posts=[], stats=[], completed_urls=[])

    raw_posts = checkpoint.get("posts")
    raw_stats = checkpoint.get("url_stats")
    raw_urls = checkpoint.get("completed_urls")

    posts: list[Post] = []
    stats: list[UrlScrapeStats] = []
    completed_urls: list[str] = []

    if isinstance(raw_posts, list):
        for item in raw_posts:
            if not isinstance(item, dict):
                continue
            posts.append(Post(
                content=str(item.get("content", "")),
                date=str(item.get("date", "")),
                urn=str(item.get("urn", "")),
                reactions=int(item.get("reactions", 0) or 0),
                comments=int(item.get("comments", 0) or 0),
                source=str(item.get("source", "ui_activity")),
            ))
    if isinstance(raw_stats, list):
        for item in raw_stats:
            if not isinstance(item, dict):
                continue
            try:
                stats.append(UrlScrapeStats(
                    url=str(item.get("url", "")),
                    exit_reason=str(item.get("exit_reason", "unknown")),
                    scroll_count=int(item.get("scroll_count", 0) or 0),
                    posts_collected=int(item.get("posts_collected", 0) or 0),
                    no_new_streak=int(item.get("no_new_streak", 0) or 0),
                    dom_stagnation=int(item.get("dom_stagnation", 0) or 0),
                    height_stagnation=int(item.get("height_stagnation", 0) or 0),
                    load_more_clicks=int(item.get("load_more_clicks", 0) or 0),
                    load_more_misses=int(item.get("load_more_misses", 0) or 0),
                    warning_count=int(item.get("warning_count", 0) or 0),
                    transient_issue_count=int(item.get("transient_issue_count", 0) or 0),
                ))
            except Exception:
                continue
    if isinstance(raw_urls, list):
        completed_urls = [str(url) for url in raw_urls if str(url).strip()]
    if not completed_urls and stats:
        completed_urls = [s.url for s in stats if s.url]

    return ScrapeProgress(
        posts=_dedupe_posts(posts),
        stats=stats,
        completed_urls=completed_urls,
    )
