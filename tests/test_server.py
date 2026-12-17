"""Tests for FastAPI chat server endpoints and citation parsing."""

from __future__ import annotations

from fastapi.testclient import TestClient

import server
from server import extract_citations


def test_extract_citations_parses_up_to_three_unique_urls():
    text = (
        "• Step 1\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/111-YouTube-App\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/111-YouTube-App\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/222-Split-Screen\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/333-Caching\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/444-Ignored\n"
    )
    citations = extract_citations(text)
    assert len(citations) == 3
    assert [c.url for c in citations] == [
        "https://support.optisigns.com/hc/en-us/articles/111-YouTube-App",
        "https://support.optisigns.com/hc/en-us/articles/222-Split-Screen",
        "https://support.optisigns.com/hc/en-us/articles/333-Caching",
    ]
    assert citations[0].title == "YouTube App"


def test_health_and_chat_local_kb(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    articles_dir = data_dir / "articles"
    articles_dir.mkdir(parents=True)
    (articles_dir / "101-youtube-app.md").write_text(
        "# How to Add a YouTube Video\n\n"
        "Article URL: https://support.optisigns.com/hc/en-us/articles/101-youtube-app\n"
        "Article ID: 101\n"
        "Last Updated: 2026-12-01T00:00:00Z\n\n"
        "---\n\n"
        "Go to Files/Assets -> Apps -> YouTube and paste your video URL.\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("DATA_DIR", str(data_dir))
    monkeypatch.setenv("API_KEY", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("DRY_RUN", "true")

    client = TestClient(server.app)

    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["status"] == "ok"
    assert health_data["mode"] == "local-kb"
    assert health_data["articles_count"] == 1

    chat_resp = client.post("/api/chat", json={"message": "How do I add a YouTube video?"})
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["mode"] == "local-kb"
    assert "YouTube" in chat_data["reply"]
    assert len(chat_data["citations"]) == 1
    assert chat_data["citations"][0]["url"].endswith("101-youtube-app")
