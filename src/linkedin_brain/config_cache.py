"""Post cache and checkpoint persistence."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from linkedin_brain.config_io import (
    CONFIG_DIR,
    chmod_private_dir,
    chmod_private_file,
)

CACHE_DIR = CONFIG_DIR / "cache"
CHECKPOINT_DIR = CONFIG_DIR / "checkpoints"
CACHE_DEFAULT_TTL_DAYS = 30


def _ensure_cache_dir() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    chmod_private_dir(CACHE_DIR)


def _ensure_checkpoint_dir() -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    chmod_private_dir(CHECKPOINT_DIR)


def _checkpoint_file(slug: str) -> Path:
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", slug)
    return CHECKPOINT_DIR / f"{safe_slug}.json"


def save_post_cache(slug: str, posts: list[dict[str, Any]]) -> None:
    _ensure_cache_dir()
    cache_file = CACHE_DIR / f"{slug}.json"
    payload = {"created_at": int(time.time()), "posts": posts}
    cache_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    chmod_private_file(cache_file)


def purge_post_cache(slug: str | None = None) -> int:
    if not CACHE_DIR.exists():
        return 0
    if slug:
        target = CACHE_DIR / f"{slug}.json"
        if not target.exists():
            return 0
        try:
            target.unlink()
            return 1
        except OSError:
            return 0
    removed = 0
    for file_path in CACHE_DIR.glob("*.json"):
        try:
            file_path.unlink()
            removed += 1
        except OSError:
            continue
    return removed


def cleanup_expired_post_cache(ttl_days: int) -> int:
    if not CACHE_DIR.exists():
        return 0
    removed = 0
    now_s = time.time()
    for file_path in CACHE_DIR.glob("*.json"):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(data, dict):
            continue
        created_at = data.get("created_at")
        if not isinstance(created_at, int):
            continue
        if now_s - created_at > ttl_days * 86400:
            try:
                file_path.unlink()
                removed += 1
            except OSError:
                continue
    return removed


def save_sync_checkpoint(slug: str, checkpoint: dict[str, Any]) -> None:
    _ensure_checkpoint_dir()
    path = _checkpoint_file(slug)
    payload = dict(checkpoint)
    payload["updated_at"] = int(time.time())
    if "created_at" not in payload:
        payload["created_at"] = payload["updated_at"]
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    chmod_private_file(path)


def load_sync_checkpoint(slug: str) -> dict[str, Any] | None:
    path = _checkpoint_file(slug)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("slug") != slug:
        return None
    return data


def clear_sync_checkpoint(slug: str) -> bool:
    path = _checkpoint_file(slug)
    if not path.exists():
        return False
    try:
        path.unlink()
        return True
    except OSError:
        return False
