"""Markdown file generation for Obsidian vault."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from linkedin_brain.parser import (
    Post,
    Profile,
    format_linkedin_date_for_output,
    stable_post_sort_key,
)

BASE_DIR = "resources"


def _normalize_voice_markdown(voice_md: str) -> str:
    """Normalize AI voice markdown under one '## Voice profile' section."""
    lines = (voice_md or "").splitlines()
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return ""

    first = lines[i].strip()
    normalized_title = first.lower().lstrip("#").strip()
    if normalized_title in {
        "voice profile",
        "voice_profile",
        "writing style profile",
        "writing_style_profile",
    }:
        i += 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        lines = lines[i:]

    normalized: list[str] = []
    for raw_line in lines:
        line = raw_line.rstrip()
        match = re.match(r"^(#{1,6})(\s+.+)$", line)
        if not match:
            normalized.append(line)
            continue
        level = len(match.group(1))
        title = match.group(2)
        # Keep AI headings as subsections under renderer-owned
        # "## Voice profile".
        if level < 3:
            level = 3
        normalized.append("#" * level + title)
    return "\n".join(normalized).strip()


def _yaml_double_quoted(s: str) -> str:
    """YAML double-quoted string; escapes quotes, backslashes, newlines."""
    parts: list[str] = ['"']
    for ch in s:
        if ch == "\\":
            parts.append("\\\\")
        elif ch == '"':
            parts.append('\\"')
        elif ch == "\n":
            parts.append("\\n")
        elif ch == "\r":
            parts.append("\\r")
        else:
            parts.append(ch)
    parts.append('"')
    return "".join(parts)


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _render_posts(posts: list[Post]) -> list[str]:
    lines: list[str] = []
    now = datetime.now()
    for post in posts:
        title = post.first_line or "Post"
        when = format_linkedin_date_for_output(post.date, now=now)
        meta_bits = []
        if when:
            meta_bits.append(when)
        meta_bits.append(f"{post.reactions} reactions")
        meta_bits.append(f"{post.comments} comments")
        meta = " · ".join(meta_bits)

        lines.extend(
            [
                f"### {title}",
                f"*{meta}*",
                "",
                post.content,
                "",
                "---",
                "",
            ]
        )
    if lines:
        lines.pop()  # trailing blank line
    return lines


def render_brain(
    profile: Profile,
    posts: list[Post],
    voice_md: str,
    voice_insights: dict[str, Any] | None,
    vault_path: Path,
) -> None:
    """Render a single markdown file: identity, voice profile, posts."""
    base = vault_path / BASE_DIR
    _ensure_dir(base)

    # Sort newest -> oldest with deterministic fallback for unparsed dates.
    indexed_posts = list(enumerate(posts))
    now = datetime.now()
    sorted_posts = [
        post
        for idx, post in sorted(
            indexed_posts,
            key=lambda item: stable_post_sort_key(item[1], item[0], now=now),
        )
    ]

    lines: list[str] = [
        "---",
        f"updated: {date.today().isoformat()}",
        f"linkedin: https://www.linkedin.com/in/{profile.slug}",
        "---",
        "",
        "## Identity",
        f"**Name:** {profile.name}",
    ]
    if profile.headline:
        lines.append(f"**Headline:** {profile.headline}")
    if profile.location:
        lines.append(f"**Location:** {profile.location}")
    if profile.about:
        lines.extend(["", "**About:**", profile.about])

    voice_md = _normalize_voice_markdown(voice_md)
    if voice_md.strip():
        lines.extend(["", "## Voice profile", "", voice_md.strip(), ""])
        if voice_insights:
            lines.extend([
                "",
                "### Voice insights (machine-readable)",
                "",
                "```json",
                json.dumps(voice_insights, ensure_ascii=False, indent=2),
                "```",
                "",
            ])

    lines.extend([
        "",
        "## Posts",
        "",
        (
            "_Best effort: LinkedIn may limit how far history is exposed in the UI, "
            "so very old posts might not always be retrievable._"
        ),
        "",
    ])
    if sorted_posts:
        lines.extend(_render_posts(sorted_posts))
    else:
        lines.append("*No posts scraped.*")

    lines.append("")
    filepath = base / "linkedin_brain.md"
    filepath.write_text("\n".join(lines), encoding="utf-8")
