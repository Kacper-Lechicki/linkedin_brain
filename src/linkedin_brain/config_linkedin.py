"""LinkedIn-specific URL helpers for config validation."""

from __future__ import annotations

import re
from urllib.parse import urlparse


def is_valid_linkedin_url(url: str) -> bool:
    """True if URL points to a LinkedIn profile."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host not in ("linkedin.com", "www.linkedin.com"):
        return False
    return bool(re.match(r"^/in/[a-zA-Z0-9_-]+/?$", parsed.path))


def extract_slug(url: str) -> str:
    """Extract the profile slug from a LinkedIn URL."""
    match = re.search(r"/in/([a-zA-Z0-9_-]+)", url)
    if not match:
        raise ValueError(f"Cannot extract slug from: {url}")
    return match.group(1)
