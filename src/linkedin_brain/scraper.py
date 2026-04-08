"""Public scraper API with stable runtime entrypoints only."""

from linkedin_brain.scraper_run import scrape_linkedin, scrape_linkedin_sync
from linkedin_brain.scraper_types import (
    SAFE_MAX_SCROLLS,
    SAFE_NO_NEW_LIMIT,
    ScrapeError,
    ScrapeProgress,
    UrlScrapeStats,
    is_history_complete,
)

__all__ = [
    "SAFE_MAX_SCROLLS",
    "SAFE_NO_NEW_LIMIT",
    "ScrapeError",
    "ScrapeProgress",
    "UrlScrapeStats",
    "is_history_complete",
    "scrape_linkedin",
    "scrape_linkedin_sync",
]
