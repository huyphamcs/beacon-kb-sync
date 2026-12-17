"""Tests for Zendesk Help Center scraper and HTML-to-Markdown cleaning."""

from __future__ import annotations

from unittest.mock import MagicMock

from src.scraper import (
    clean_html_to_markdown,
    fetch_articles,
    make_slug,
    render_article_markdown,
    save_articles,
)


def test_clean_html_preserves_structure_and_strips_noise():
    html = """
    <header><nav>Top Nav</nav></header>
    <div class="sidebar-nav">Sidebar</div>
    <div class="ad-banner">Buy Now!</div>
    <script>alert('xss')</script>
    <h2><span>Adding a YouTube Video</span></h2>
    <p>Follow <a href="/hc/en-us/articles/123">this guide</a> to embed videos.</p>
    <pre><code>{"app": "youtube", "autoplay": true}</code></pre>
    <footer>Copyright</footer>
    """
    md = clean_html_to_markdown(html)

    assert "## Adding a YouTube Video" in md
    assert "[this guide](/hc/en-us/articles/123)" in md
    assert '{"app": "youtube", "autoplay": true}' in md
    assert "```" in md
    assert "Top Nav" not in md
    assert "Sidebar" not in md
    assert "Buy Now!" not in md
    assert "alert" not in md
    assert "Copyright" not in md


def test_clean_html_does_not_strip_valid_classes_containing_ad():
    html = '<div class="upload-header"><p>Keep this content</p></div>'
    md = clean_html_to_markdown(html)
    assert "Keep this content" in md


def test_make_slug_from_html_url_and_fallback():
    article = {
        "id": 12345,
        "title": "How to Add a YouTube Video?",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/12345-How-to-Add-a-YouTube-Video",
    }
    assert make_slug(article) == "12345-how-to-add-a-youtube-video"

    fallback = {"id": 999, "title": "Hello, World! (v2)", "html_url": ""}
    assert make_slug(fallback) == "999-hello-world-v2"


def test_render_article_markdown_and_save(tmp_path):
    raw = {
        "id": 42,
        "title": "YouTube App Guide",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/42-YouTube-App-Guide",
        "updated_at": "2026-12-01T00:00:00Z",
        "body": "<h3>Step 1</h3><p>Paste URL.</p>",
    }
    article = render_article_markdown(raw)
    assert article.slug == "42-youtube-app-guide"
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/42-YouTube-App-Guide" in article.markdown
    assert "### Step 1" in article.markdown
    assert len(article.content_hash) == 64

    paths = save_articles([article], tmp_path)
    assert len(paths) == 1
    assert paths[0].name == "42-youtube-app-guide.md"
    assert paths[0].read_text(encoding="utf-8") == article.markdown


def test_fetch_articles_paginates_and_filters_drafts():
    page1 = MagicMock()
    page1.json.return_value = {
        "articles": [
            {"id": 1, "draft": False, "body": "<p>Valid 1</p>"},
            {"id": 2, "draft": True, "body": "<p>Draft</p>"},
            {"id": 3, "draft": False, "body": "   "},
        ],
        "next_page": "https://support.optisigns.com/api/v2/help_center/en-us/articles.json?page=2",
    }
    page2 = MagicMock()
    page2.json.return_value = {
        "articles": [
            {"id": 4, "draft": False, "body": "<p>Valid 2</p>"},
        ],
        "next_page": None,
    }
    session = MagicMock()
    session.get.side_effect = [page1, page2]

    results = fetch_articles("https://support.optisigns.com", session=session)
    assert [a["id"] for a in results] == [1, 4]
