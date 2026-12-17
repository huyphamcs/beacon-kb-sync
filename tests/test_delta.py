"""Tests for delta detection and state persistence."""

from __future__ import annotations

from src.delta import (
    compute_delta,
    empty_state,
    encode_remote_filename,
    load_state,
    parse_remote_filename,
    save_state,
)
from src.scraper import Article


def _make_article(article_id: int, content_hash: str) -> Article:
    return Article(
        id=article_id,
        title=f"Title {article_id}",
        html_url=f"https://support.optisigns.com/hc/en-us/articles/{article_id}",
        updated_at="2026-12-01T00:00:00Z",
        slug=f"{article_id}-title",
        markdown=f"# Title {article_id}\n",
        content_hash=content_hash,
    )


def test_compute_delta_added_updated_skipped():
    a1 = _make_article(1, "aaaa" * 16)
    a2 = _make_article(2, "bbbb" * 16)
    a3 = _make_article(3, "cccc" * 16)

    state = empty_state()
    state["articles"] = {
        "1": {"content_hash": "aaaa" * 16},
        "2": {"content_hash": "old_hash_value_0000"},
    }

    delta = compute_delta([a1, a2, a3], state)
    assert [a.id for a in delta.skipped] == [1]
    assert [a.id for a in delta.updated] == [2]
    assert [a.id for a in delta.added] == [3]


def test_compute_delta_matches_12_char_hydrated_hash():
    full_hash = "0123456789abcdef" * 4
    a1 = _make_article(10, full_hash)
    state = empty_state()
    state["articles"] = {"10": {"content_hash": full_hash[:12]}}

    delta = compute_delta([a1], state)
    assert [a.id for a in delta.skipped] == [10]
    assert delta.added == []
    assert delta.updated == []


def test_remote_filename_roundtrip():
    full_hash = "abcdef1234567890" * 4
    encoded = encode_remote_filename("42-youtube", 42, full_hash)
    assert encoded == "42-youtube__42__abcdef123456.md"
    assert parse_remote_filename(encoded) == ("42-youtube", "42", "abcdef123456")
    assert parse_remote_filename("unrecognized.md") is None


def test_load_and_save_state(tmp_path):
    state_file = tmp_path / "state.json"
    assert load_state(state_file) == empty_state()

    state = empty_state()
    state["vector_store_id"] = "vs_123"
    save_state(state_file, state)

    loaded = load_state(state_file)
    assert loaded["vector_store_id"] == "vs_123"
