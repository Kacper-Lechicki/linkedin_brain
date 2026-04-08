"""Shared scraper types and constants."""

from __future__ import annotations

from dataclasses import dataclass

from linkedin_brain.parser import Post

LINKEDIN_DOMAIN = ".linkedin.com"
SAFE_MAX_SCROLLS = 450
SAFE_NO_NEW_LIMIT = 14
SAFE_CHECKPOINT_EVERY_SCROLLS = 25
STABLE_EXIT_REASONS = {"no_new_streak", "completed"}


class ScrapeError(Exception):
    """Raised when scraping fails."""


@dataclass
class UrlScrapeStats:
    url: str
    exit_reason: str
    scroll_count: int
    posts_collected: int
    no_new_streak: int
    dom_stagnation: int
    height_stagnation: int
    load_more_clicks: int
    load_more_misses: int
    warning_count: int
    transient_issue_count: int = 0


@dataclass
class ScrapeProgress:
    posts: list[Post]
    stats: list[UrlScrapeStats]
    completed_urls: list[str]


def is_history_complete(stats: list[UrlScrapeStats]) -> bool:
    return bool(stats) and all(
        stat.exit_reason in STABLE_EXIT_REASONS for stat in stats
    )
