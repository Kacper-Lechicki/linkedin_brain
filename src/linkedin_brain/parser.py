"""Data models and HTML cleaning for LinkedIn scraping."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta


def slugify(text: str) -> str:
    """Convert text to a filesystem-safe slug."""
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[-\s]+", "_", text)
    return text.strip("_")


def clean_html(html: str) -> str:
    """Strip HTML tags and collapse whitespace."""
    text = re.sub(r"<[^>]+>", "", html)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_reactions_text(text: str | None) -> int:
    """Extract numeric reaction count from text.

    Examples: '1,234' or '42 reactions'.
    """
    if not text:
        return 0
    numbers = re.findall(r"[\d,]+", text)
    if not numbers:
        return 0
    return int(numbers[0].replace(",", ""))


def parse_linkedin_relative_date(
    text: str | None,
    now: datetime | None = None,
) -> datetime | None:
    """Parse LinkedIn relative timestamps (PL/EN).

    Examples: '3 miesiące temu', '2 h', 'yesterday'.
    """
    if not text:
        return None
    now = now or datetime.now()
    s = clean_html(text).strip().lower()
    if not s:
        return None

    # Keep only the first segment before visibility / other metadata.
    if "•" in s:
        s = s.split("•", 1)[0].strip()

    if s in {"dziś", "dzisiaj", "today"}:
        return now
    if s in {"wczoraj", "yesterday"}:
        return now - timedelta(days=1)

    # Absolute formats (best effort):
    # - 2026-04-08
    # - 08-04-2026
    # - 8 Apr 2026 / 8 April 2026
    # - 8 kwi 2026 / 8 kwietnia 2026
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass

    month_map = {
        "jan": 1, "january": 1, "sty": 1, "stycznia": 1,
        "feb": 2, "february": 2, "lut": 2, "lutego": 2,
        "mar": 3, "march": 3, "marzec": 3, "marca": 3,
        "apr": 4, "april": 4, "kwi": 4, "kwiecien": 4, "kwietnia": 4,
        "may": 5, "maj": 5, "maja": 5,
        "jun": 6, "june": 6, "cze": 6, "czerwca": 6,
        "jul": 7, "july": 7, "lip": 7, "lipca": 7,
        "aug": 8, "august": 8, "sie": 8, "sierpnia": 8,
        "sep": 9, "sept": 9, "september": 9, "wrz": 9, "wrzesnia": 9,
        "oct": 10, "october": 10, "paz": 10, "pazdziernika": 10,
        "nov": 11, "november": 11, "lis": 11, "listopada": 11,
        "dec": 12, "december": 12, "gru": 12, "grudnia": 12,
    }
    absolute = re.search(r"^(\d{1,2})\s+([a-ząćęłńóśźż]+)\s+(\d{4})$", s)
    if absolute:
        day = int(absolute.group(1))
        month_token = absolute.group(2)
        month = month_map.get(month_token)
        year = int(absolute.group(3))
        if month:
            try:
                return datetime(year, month, day)
            except ValueError:
                pass

    m = re.search(r"(\d+)\s*([a-ząćęłńóśźż\.]+)", s)
    if not m:
        return None
    n = int(m.group(1))
    unit = m.group(2).strip(".")

    # Polish units (very common in LinkedIn PL locale)
    if unit.startswith(("sek", "sekund", "s")):
        return now - timedelta(seconds=n)
    if unit.startswith("min"):
        return now - timedelta(minutes=n)
    if unit.startswith(("h", "godz")):
        return now - timedelta(hours=n)
    if unit.startswith(("d", "dni", "dzie")):
        return now - timedelta(days=n)
    if unit.startswith(("tyg", "tygo", "tydz", "tydzie")):
        return now - timedelta(days=7 * n)
    if unit.startswith(("mies", "miesi")):
        return now - timedelta(days=30 * n)
    if unit.startswith(("rok", "lat", "lata")):
        return now - timedelta(days=365 * n)

    # English fallback
    if unit.startswith(("sec", "s")):
        return now - timedelta(seconds=n)
    if unit.startswith("min"):
        return now - timedelta(minutes=n)
    if unit.startswith(("hour", "hr", "h")):
        return now - timedelta(hours=n)
    if unit.startswith(("day", "d")):
        return now - timedelta(days=n)
    if unit.startswith(("week", "wk", "w")):
        return now - timedelta(days=7 * n)
    if unit.startswith(("month", "mo")):
        return now - timedelta(days=30 * n)
    if unit.startswith(("year", "yr", "y")):
        return now - timedelta(days=365 * n)

    return None


def stable_post_sort_key(
    post: Post,
    first_seen_idx: int,
    now: datetime | None = None,
) -> tuple[int, float, str, int]:
    """Return deterministic sort key for newest-first rendering.

    Parsed timestamps come first and are ordered newest -> oldest.
    Unparsed timestamps fall back to stable identifiers to avoid mixed order.
    """
    dt = parse_linkedin_relative_date(post.date, now=now)
    if dt is not None:
        # 0 means "parsed date available"; negative timestamp sorts descending.
        return (0, -dt.timestamp(), post.urn.strip(), first_seen_idx)

    stable_id = post.urn.strip() or post.first_line.lower()
    return (1, 0.0, stable_id, first_seen_idx)


def format_linkedin_date_for_output(
    text: str | None,
    now: datetime | None = None,
) -> str:
    """Format LinkedIn date label in English for final output."""
    if not text:
        return ""
    now = now or datetime.now()
    s = clean_html(text).strip().lower()
    if not s:
        return ""
    if "•" in s:
        s = s.split("•", 1)[0].strip()

    if s in {"dziś", "dzisiaj", "today"}:
        return "today"
    if s in {"wczoraj", "yesterday"}:
        return "yesterday"

    m = re.search(r"^(\d+)\s*([a-ząćęłńóśźż\.]+)", s)
    if m:
        n = int(m.group(1))
        unit = m.group(2).strip(".")

        def _plural(one: str, many: str) -> str:
            return one if n == 1 else many

        if unit.startswith(("sek", "sekund", "s", "sec")):
            return f"{n} {_plural('second', 'seconds')} ago"
        if unit.startswith("min"):
            return f"{n} {_plural('minute', 'minutes')} ago"
        if unit.startswith(("h", "godz", "hour", "hr")):
            return f"{n} {_plural('hour', 'hours')} ago"
        if unit.startswith(("d", "dni", "dzie", "day")):
            return f"{n} {_plural('day', 'days')} ago"
        if unit.startswith(("tyg", "tygo", "tydz", "tydzie", "week", "wk", "w")):
            return f"{n} {_plural('week', 'weeks')} ago"
        if unit.startswith(("mies", "miesi", "month", "mo")):
            return f"{n} {_plural('month', 'months')} ago"
        if unit.startswith(("rok", "lat", "lata", "year", "yr", "y")):
            return f"{n} {_plural('year', 'years')} ago"

    dt = parse_linkedin_relative_date(text, now=now)
    if dt is not None:
        return f"{dt.day} {dt.strftime('%b %Y')}"
    return clean_html(text).strip()


@dataclass
class Post:
    content: str
    date: str
    urn: str = ""
    reactions: int = 0
    comments: int = 0
    source: str = "ui_activity"

    @property
    def slug(self) -> str:
        return slugify(self.first_line)

    @property
    def first_line(self) -> str:
        """First line of the post, truncated to 80 chars."""
        line = self.content.split("\n")[0].strip()
        if len(line) > 80:
            return line[:77] + "..."
        return line


@dataclass
class Profile:
    name: str
    headline: str = ""
    location: str = ""
    about: str = ""
    slug: str = ""
    experience: list[str] = field(default_factory=list)
    education: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
