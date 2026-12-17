"""Zendesk Help Center scraper and HTML-to-Markdown normalizer."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import markdownify
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

NOISE_TAGS = ("script", "style", "nav", "aside", "footer", "header", "noscript", "svg", "form")
NOISE_ATTR_PATTERN = re.compile(
    r"(?:^|[-_\s])(ad|ads|advertisement|cookie|cookies|sidebar|breadcrumb|breadcrumbs)(?:$|[-_\s])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Article:
    """Normalized Help Center article ready for storage and embedding."""

    id: int
    title: str
    html_url: str
    updated_at: str
    slug: str
    markdown: str
    content_hash: str


def _build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=0.5,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(
        {
            "User-Agent": "OptiBot-Sync/1.0 (+https://support.optisigns.com)",
            "Accept": "application/json",
        }
    )
    return session


def fetch_articles(
    base_url: str,
    locale: str = "en-us",
    max_articles: int = 0,
    session: requests.Session | None = None,
) -> list[dict]:
    """Fetch published, non-empty articles from Zendesk Help Center API."""
    client = session or _build_session()
    url: str | None = (
        f"{base_url.rstrip('/')}/api/v2/help_center/{locale}/articles.json?per_page=100"
    )
    articles: list[dict] = []

    while url:
        logger.debug("Fetching Zendesk articles page: %s", url)
        resp = client.get(url, timeout=30)
        resp.raise_for_status()
        payload = resp.json()

        for raw in payload.get("articles", []):
            if raw.get("draft"):
                continue
            body = raw.get("body") or ""
            if not body.strip():
                continue
            articles.append(raw)
            if max_articles > 0 and len(articles) >= max_articles:
                return articles

        url = payload.get("next_page")

    return articles


def make_slug(article: dict) -> str:
    """Derive a clean, deterministic filename slug from article URL or title."""
    html_url = article.get("html_url") or ""
    path_tail = urlparse(html_url).path.rstrip("/").split("/")[-1] if html_url else ""
    raw_slug = path_tail or f"{article.get('id', 'article')}-{article.get('title', '')}"
    cleaned = re.sub(r"[^a-z0-9-]+", "-", raw_slug.lower()).strip("-")
    cleaned = re.sub(r"-{2,}", "-", cleaned)
    return (cleaned[:100].rstrip("-")) or str(article.get("id", "article"))


def _has_noise_attr(tag: Tag) -> bool:
    classes = tag.get("class") or []
    if isinstance(classes, str):
        classes = [classes]
    tag_id = tag.get("id") or ""
    tokens = " ".join([*classes, str(tag_id)])
    return bool(tokens.strip() and NOISE_ATTR_PATTERN.search(tokens))


def clean_html_to_markdown(html: str) -> str:
    """Strip navigation/ads/scripts and convert article HTML to clean Markdown."""
    soup = BeautifulSoup(html or "", "html.parser")

    for tag_name in NOISE_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()

    for el in list(soup.find_all(True)):
        if el.attrs is not None and _has_noise_attr(el):
            el.decompose()

    for span in soup.find_all("span"):
        span.unwrap()

    md = markdownify(str(soup), heading_style="ATX", bullets="-")
    lines = [line.rstrip() for line in md.splitlines()]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def render_article_markdown(raw_article: dict) -> Article:
    """Convert a raw Zendesk article dict into a normalized Article with hash."""
    article_id = int(raw_article["id"])
    title = (raw_article.get("title") or f"Article {article_id}").strip()
    html_url = (raw_article.get("html_url") or "").strip()
    updated_at = (raw_article.get("updated_at") or "").strip()
    slug = make_slug(raw_article)
    body_md = clean_html_to_markdown(raw_article.get("body") or "")

    markdown = (
        f"# {title}\n\n"
        f"Article URL: {html_url}\n"
        f"Article ID: {article_id}\n"
        f"Last Updated: {updated_at}\n\n"
        f"---\n\n"
        f"{body_md}\n"
    )
    content_hash = hashlib.sha256(markdown.encode("utf-8")).hexdigest()

    return Article(
        id=article_id,
        title=title,
        html_url=html_url,
        updated_at=updated_at,
        slug=slug,
        markdown=markdown,
        content_hash=content_hash,
    )


def save_articles(articles: list[Article], articles_dir: Path) -> list[Path]:
    """Write normalized Markdown files as <slug>.md inside articles_dir."""
    articles_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for article in articles:
        path = articles_dir / f"{article.slug}.md"
        path.write_text(article.markdown, encoding="utf-8")
        written.append(path)
    return written
