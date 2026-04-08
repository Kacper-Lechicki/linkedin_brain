"""LinkedIn URL builders for scraper flows."""

from __future__ import annotations


def _build_profile_url(slug: str) -> str:
    return f"https://www.linkedin.com/in/{slug}/"


def _build_activity_urls(slug: str) -> list[str]:
    return [
        f"https://www.linkedin.com/in/{slug}/recent-activity/all/",
        f"https://www.linkedin.com/in/{slug}/recent-activity/posts/",
        f"https://www.linkedin.com/in/{slug}/recent-activity/shares/",
        f"https://www.linkedin.com/in/{slug}/recent-activity/",
    ]


def _build_details_url(slug: str, section: str) -> str:
    return f"https://www.linkedin.com/in/{slug}/details/{section}/"
