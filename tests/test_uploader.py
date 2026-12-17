"""Tests for OpenAI Vector Store uploader and chunk estimation."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.config import OPTIBOT_SYSTEM_PROMPT, Config
from src.delta import DeltaResult, empty_state
from src.scraper import Article
from src.uploader import OpenAIVectorStoreUploader, estimate_chunks


def _test_config(tmp_path: Path) -> Config:
    return Config(
        api_key="sk-test",
        openai_model="gpt-5.4",
        vector_store_id=None,
        assistant_id=None,
        ensure_assistant=True,
        zendesk_base_url="https://support.optisigns.com",
        zendesk_locale="en-us",
        max_articles=0,
        chunk_size_tokens=800,
        chunk_overlap_tokens=200,
        data_dir=tmp_path,
        articles_dir=tmp_path / "articles",
        state_file=tmp_path / "state.json",
        last_run_file=tmp_path / "last_run.json",
        dry_run=False,
    )


def _article(article_id: int, text: str = "Hello world") -> Article:
    return Article(
        id=article_id,
        title=f"Article {article_id}",
        html_url=f"https://support.optisigns.com/hc/en-us/articles/{article_id}",
        updated_at="2026-12-01T00:00:00Z",
        slug=f"{article_id}-article",
        markdown=text,
        content_hash=f"{article_id:064x}",
    )


def test_estimate_chunks():
    assert estimate_chunks("", 800, 200) == 0
    assert estimate_chunks("Short text.", 800, 200) == 1
    long_text = "word " * 1500
    assert estimate_chunks(long_text, 800, 200) >= 2


def test_sync_delta_uploads_only_added_and_updated_and_deletes_old(tmp_path):
    mock_client = MagicMock()
    mock_client.files.create.side_effect = [
        SimpleNamespace(id="file-new-1"),
        SimpleNamespace(id="file-upd-2"),
    ]

    uploader = OpenAIVectorStoreUploader(_test_config(tmp_path), client=mock_client)
    state = empty_state()
    state["articles"] = {
        "2": {"openai_file_id": "file-old-2", "content_hash": "old"},
        "3": {"openai_file_id": "file-skip-3", "content_hash": "same"},
    }

    delta = DeltaResult(
        added=[_article(1)],
        updated=[_article(2)],
        skipped=[_article(3)],
    )

    stats = uploader.sync_delta("vs_abc", delta, state)

    assert stats.files_embedded == 2
    assert stats.chunks_embedded == 2
    mock_client.vector_stores.files.delete.assert_called_once_with(
        vector_store_id="vs_abc", file_id="file-old-2"
    )
    mock_client.files.delete.assert_called_once_with("file-old-2")
    assert mock_client.files.create.call_count == 2

    mock_client.vector_stores.file_batches.create_and_poll.assert_called_once_with(
        vector_store_id="vs_abc",
        file_ids=["file-new-1", "file-upd-2"],
        chunking_strategy={
            "type": "static",
            "static": {
                "max_chunk_size_tokens": 800,
                "chunk_overlap_tokens": 200,
            },
        },
    )
    assert state["articles"]["1"]["openai_file_id"] == "file-new-1"
    assert state["articles"]["2"]["openai_file_id"] == "file-upd-2"


def test_hydrate_state_from_vector_store(tmp_path):
    mock_client = MagicMock()
    mock_client.files.list.return_value = [
        SimpleNamespace(id="file-10", filename="10-guide__10__abcdef123456.md")
    ]
    mock_client.vector_stores.files.list.return_value = [
        SimpleNamespace(id="file-10")
    ]

    uploader = OpenAIVectorStoreUploader(_test_config(tmp_path), client=mock_client)
    state = empty_state()
    uploader.hydrate_state_from_vector_store("vs_abc", state)

    assert "10" in state["articles"]
    assert state["articles"]["10"]["content_hash"] == "abcdef123456"
    assert state["articles"]["10"]["openai_file_id"] == "file-10"


def test_ensure_assistant_uses_verbatim_system_prompt(tmp_path):
    mock_client = MagicMock()
    mock_client.beta.assistants.create.return_value = SimpleNamespace(id="asst_999")

    uploader = OpenAIVectorStoreUploader(_test_config(tmp_path), client=mock_client)
    assistant_id = uploader.ensure_assistant("vs_abc", None)

    assert assistant_id == "asst_999"
    call_kwargs = mock_client.beta.assistants.create.call_args.kwargs
    assert call_kwargs["instructions"] == OPTIBOT_SYSTEM_PROMPT
    assert call_kwargs["tool_resources"] == {
        "file_search": {"vector_store_ids": ["vs_abc"]}
    }
