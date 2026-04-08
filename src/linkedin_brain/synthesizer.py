"""AI synthesis focused on voice profiling with PII redaction."""

from __future__ import annotations

import copy
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from linkedin_brain.ai_client import (
    AIError,
    build_shared_client,
    generate,
    translate_to_english,
)
from linkedin_brain.parser import Post, Profile

VOICE_SYSTEM_PROMPT = """\
You are an expert writing style analyst.
Given all LinkedIn posts by one author, generate a voice profile in Markdown.

Output constraints:
- Do NOT include a document title (no "Voice profile", no H1/H2 title).
- Start directly with subsection headings
  using level 3 markdown headings ("###").
- Keep headings concise and focused.

Required sections:
1) Writing style
   - Average post length (word count)
   - Tone (e.g. direct, conversational, formal, casual)
   - Common structure patterns (e.g. problem -> insight -> conclusion)
   - Characteristic phrases and expressions (quote specific examples)
   - Topics they avoid or rarely mention
   - Use of emoji, hashtags, formatting
2) Topic fingerprint
   - Brief summary of what they write about most
     and from what angle/perspective.

Be specific and evidence-based. Cite actual phrases from the posts.
Write the whole output in English.
"""

VOICE_JSON_SYSTEM_PROMPT = """\
You are an expert writing-style analyst.
Return ONLY valid JSON (no markdown, no code fences).

Create a structured profile with this schema:
{
  "schema_version": "v1",
  "tone": {
    "primary": "<short label>",
    "secondary": ["<label>", "..."],
    "formality": <1-5>,
    "warmth": <1-5>,
    "assertiveness": <1-5>
  },
  "structure_patterns": [
    {
      "name": "<pattern name>",
      "frequency_estimate": "<low|medium|high>",
      "description": "<short description>",
      "example_post_indices": [0, 3]
    }
  ],
  "hooks": [
    {
      "pattern": "<short description>",
      "example_snippet": "<verbatim snippet>",
      "post_index": 0,
      "confidence": <0.0-1.0>
    }
  ],
  "cta_patterns": [
    {
      "type": "<question|link|imperative|soft_invite|none>",
      "example_snippet": "<verbatim snippet>",
      "post_index": 0
    }
  ],
  "lexical_patterns": {
    "signature_phrases": ["<phrase>"],
    "emoji_style": "<short description>",
    "sentence_length_bias": "<short description>",
    "formatting_bias": "<short description>"
  },
  "taboo_or_rare": {
    "avoided_topics": ["<topic>"],
    "stylistic_avoids": ["<pattern>"]
  },
  "topic_fingerprint": "<2-4 sentence summary>",
  "evidence": [
    {
      "claim": "<specific claim>",
      "post_indices": [0],
      "verbatim_quotes": ["<quote from posts>"]
    }
  ]
}

Rules:
- Keep all referenced post indices in range.
- Base every claim on provided posts only.
- Keep JSON concise and deterministic; no extra keys.
- Use English for all textual values.
"""


def build_voice_user_prompt(posts: list[Post]) -> str:
    """Build user prompt for voice profile generation."""
    lines = []
    for post in posts:
        lines.append(f"({post.date}) {post.content}")
    return "\n\n---\n\n".join(lines)


def build_voice_json_user_prompt(posts: list[Post]) -> str:
    """Build user prompt for machine-readable voice insights."""
    lines = []
    for i, post in enumerate(posts):
        lines.append(
            f"[{i}] Date: {post.date}\n"
            f"Content: {post.content}\n"
            f"Reactions: {post.reactions}\n"
            f"Comments: {post.comments}"
        )
    return "\n\n---\n\n".join(lines)


def _sanitize_url(url: str) -> str:
    try:
        split = urlsplit(url)
    except ValueError:
        return "[REDACTED_URL]"
    safe_pairs = [
        (k, v)
        for k, v in parse_qsl(split.query, keep_blank_values=True)
        if not k.lower().startswith(("utm_", "fbclid", "gclid"))
    ]
    query = urlencode(safe_pairs)
    return urlunsplit(
        (split.scheme, split.netloc, split.path, query, split.fragment)
    )


def _redact_pii_text(text: str) -> str:
    out = text
    out = re.sub(
        r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,}\b",
        "[REDACTED_EMAIL]",
        out,
    )
    out = re.sub(
        r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)",
        "[REDACTED_PHONE]",
        out,
    )

    def _replace_url(match: re.Match[str]) -> str:
        return _sanitize_url(match.group(0))

    out = re.sub(r"https?://[^\s)]+", _replace_url, out)
    out = re.sub(r"\bwww\.[^\s)]+", "[REDACTED_URL]", out)
    return out


def redact_posts_for_ai(posts: list[Post]) -> list[Post]:
    """Return redacted copy of posts safe for AI prompts."""
    redacted = copy.deepcopy(posts)
    for post in redacted:
        post.content = _redact_pii_text(post.content)
    return redacted


def _extract_json_payload(raw: str) -> str:
    match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
    return match.group(1) if match else raw.strip()


def parse_voice_json_response(raw: str) -> dict[str, Any] | None:
    """Parse structured voice response and ensure minimum schema contract."""
    if not raw.strip():
        return None
    payload = _extract_json_payload(raw)
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    if str(data.get("schema_version", "")).strip() != "v1":
        data["schema_version"] = "v1"
    return data


def build_deterministic_voice_metrics(posts: list[Post]) -> dict[str, Any]:
    """Compute deterministic metrics used by downstream agents."""
    if not posts:
        return {
            "posts_analyzed": 0,
            "avg_word_count": 0,
            "avg_char_count": 0,
            "hashtags_top": [],
            "emoji_count": 0,
        }

    words = [len(re.findall(r"\w+", p.content, re.UNICODE)) for p in posts]
    chars = [len(p.content) for p in posts]
    hashtag_counts: dict[str, int] = {}
    emoji_count = 0
    for post in posts:
        for tag in re.findall(r"#\w+", post.content):
            hashtag_counts[tag.lower()] = (
                hashtag_counts.get(tag.lower(), 0) + 1
            )
        emoji_count += len(
            re.findall(
                r"[^\w\s,.;:!?\"'(){}\[\]\-_/\\|@#$%^&*+=~`]",
                post.content,
            )
        )

    hashtags_top = sorted(
        hashtag_counts.items(),
        key=lambda item: (-item[1], item[0]),
    )[:10]
    return {
        "posts_analyzed": len(posts),
        "avg_word_count": round(sum(words) / len(words), 2),
        "avg_char_count": round(sum(chars) / len(chars), 2),
        "hashtags_top": [
            {"tag": tag, "count": count}
            for tag, count in hashtags_top
        ],
        "emoji_count": emoji_count,
    }


def normalize_profile_text_to_english(
    profile: Profile,
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
) -> Profile:
    """Translate rendered profile text fields to English.

    On failures, return original values without raising.
    """
    out = copy.deepcopy(profile)
    if provider != "ollama" and not str(api_key).strip():
        return out
    try:
        client = build_shared_client(provider, api_key, base_url)
    except AIError:
        return out

    for field_name in ("headline", "location", "about"):
        raw = str(getattr(out, field_name, "") or "").strip()
        if not raw:
            continue
        try:
            translated, _ = translate_to_english(
                provider,
                model,
                api_key,
                raw,
                base_url=base_url,
                client=client,
            )
        except AIError:
            continue
        setattr(out, field_name, translated)
    return out


def synthesize_voice_profile(
    posts: list[Post],
    provider: str,
    model: str,
    api_key: str,
    base_url: str | None = None,
    redact_pii: bool = True,
) -> tuple[str, dict[str, Any], int]:
    """Generate voice profile markdown + machine-readable insights."""
    if not posts:
        raise AIError("No posts available for voice synthesis.")
    ai_posts = redact_posts_for_ai(posts) if redact_pii else posts
    client = build_shared_client(provider, api_key, base_url)
    total_tokens = 0

    voice_prompt = build_voice_user_prompt(ai_posts)
    voice_md, tokens = generate(
        provider,
        model,
        api_key,
        VOICE_SYSTEM_PROMPT,
        voice_prompt,
        base_url=base_url,
        client=client,
    )
    total_tokens += tokens
    try:
        voice_md, extra_tokens = translate_to_english(
            provider,
            model,
            api_key,
            voice_md,
            base_url=base_url,
            client=client,
        )
        total_tokens += extra_tokens
    except AIError:
        pass

    voice_json_prompt = build_voice_json_user_prompt(ai_posts)
    raw_voice_json, tokens = generate(
        provider,
        model,
        api_key,
        VOICE_JSON_SYSTEM_PROMPT,
        voice_json_prompt,
        base_url=base_url,
        client=client,
    )
    total_tokens += tokens

    deterministic = build_deterministic_voice_metrics(ai_posts)
    parsed = parse_voice_json_response(raw_voice_json) or {
        "schema_version": "v1",
        "tone": {},
        "structure_patterns": [],
        "hooks": [],
        "cta_patterns": [],
        "lexical_patterns": {},
        "taboo_or_rare": {},
        "topic_fingerprint": "",
        "evidence": [],
    }
    meta = parsed.get("meta")
    if not isinstance(meta, dict):
        meta = {}
    meta["deterministic_metrics"] = deterministic
    parsed["meta"] = meta
    return voice_md, parsed, total_tokens
