"""Delta detection and state persistence for OptiBot sync."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from src.scraper import Article

REMOTE_FILENAME_RE = re.compile(r"^(?P<slug>.+)__(?P<article_id>\d+)__(?P<hash>[0-9a-f]{12})\.md$")


@dataclass(frozen=True)
class DeltaResult:
    """Partition of scraped articles into added, updated, and skipped."""

    added: list[Article]
    updated: list[Article]
    skipped: list[Article]


def empty_state() -> dict:
    return {
        "vector_store_id": None,
        "assistant_id": None,
        "articles": {},
    }


def load_state(state_file: Path) -> dict:
    """Load persisted sync state, or return an empty state structure."""
    if not state_file.exists():
        return empty_state()
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return empty_state()
        data.setdefault("vector_store_id", None)
        data.setdefault("assistant_id", None)
        data.setdefault("articles", {})
        return data
    except (json.JSONDecodeError, OSError):
        return empty_state()


def save_state(state_file: Path, state: dict) -> None:
    """Persist sync state atomically."""
    state_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = state_file.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")
    tmp_path.replace(state_file)


def encode_remote_filename(slug: str, article_id: int, content_hash: str) -> str:
    """Encode article ID and hash prefix into the OpenAI filename for stateless sync."""
    return f"{slug}__{article_id}__{content_hash[:12]}.md"


def parse_remote_filename(filename: str) -> tuple[str, str, str] | None:
    """Parse (slug, article_id, hash_prefix) from an encoded OpenAI filename."""
    match = REMOTE_FILENAME_RE.match(filename)
    if not match:
        return None
    return match.group("slug"), match.group("article_id"), match.group("hash")


def _hashes_match(current_hash: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    if len(stored_hash) == 12:
        return current_hash.startswith(stored_hash)
    return current_hash == stored_hash


def compute_delta(articles: list[Article], state: dict) -> DeltaResult:
    """Classify each article as added, updated, or skipped based on content_hash."""
    stored_articles: dict = state.get("articles", {})
    added: list[Article] = []
    updated: list[Article] = []
    skipped: list[Article] = []

    for article in articles:
        key = str(article.id)
        existing = stored_articles.get(key)
        if not existing:
            added.append(article)
        elif _hashes_match(article.content_hash, existing.get("content_hash", "")):
            skipped.append(article)
        else:
            updated.append(article)

    return DeltaResult(added=added, updated=updated, skipped=skipped)
