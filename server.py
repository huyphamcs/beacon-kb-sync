"""FastAPI backend for the OptiBot chat interface."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel, Field

from src.config import OPTIBOT_SYSTEM_PROMPT, Config
from src.delta import load_state

ARTICLE_URL_RE = re.compile(r"Article URL:\s*(https?://\S+)", re.IGNORECASE)
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does",
    "for", "from", "how", "i", "in", "is", "it", "my", "of", "on", "or",
    "the", "to", "what", "when", "where", "which", "with", "you", "your",
}

app = FastAPI(title="OptiBot Chat API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    thread_id: str | None = None


class Citation(BaseModel):
    title: str
    url: str
    domain: str = "support.optisigns.com"


class ChatResponse(BaseModel):
    thread_id: str
    reply: str
    citations: list[Citation]
    steps: list[str]
    mode: str


def extract_citations(text: str) -> list[Citation]:
    """Parse up to 3 'Article URL:' lines into Citation objects."""
    citations: list[Citation] = []
    seen: set[str] = set()
    for match in ARTICLE_URL_RE.finditer(text):
        url = match.group(1).rstrip(").,;\"'")
        if url in seen:
            continue
        seen.add(url)
        slug_part = url.rstrip("/").split("/")[-1]
        title = re.sub(r"^\d+-", "", slug_part).replace("-", " ").strip() or url
        citations.append(Citation(title=title, url=url, domain="support.optisigns.com"))
        if len(citations) >= 3:
            break
    return citations


def _tokenize(text: str) -> list[str]:
    return [
        tok
        for tok in re.findall(r"[a-z0-9]+", text.lower())
        if len(tok) > 1 and tok not in STOPWORDS
    ]


def _parse_local_article(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    title = path.stem.replace("-", " ")
    url = ""
    body_start = 0

    for idx, line in enumerate(lines):
        if line.startswith("# ") and idx == 0:
            title = line[2:].strip()
        elif line.startswith("Article URL:"):
            url = line.split("Article URL:", 1)[1].strip()
        elif line.strip() == "---":
            body_start = idx + 1
            break

    body = "\n".join(lines[body_start:]).strip()
    return {"title": title, "url": url, "body": body, "path": path}


def _answer_from_local_kb(
    query: str, articles_dir: Path, thread_id: str | None
) -> ChatResponse:
    md_files = sorted(articles_dir.glob("*.md")) if articles_dir.exists() else []
    if not md_files:
        return ChatResponse(
            thread_id=thread_id or "local-thread",
            reply=(
                "• No local articles found in `data/articles/`.\n"
                "• Run `DRY_RUN=true python main.py` or `python main.py` first to scrape OptiSigns docs."
            ),
            citations=[],
            steps=["Checked local knowledge base", "No Markdown articles indexed yet"],
            mode="local-kb",
        )

    query_tokens = set(_tokenize(query))
    scored: list[tuple[int, dict[str, Any]]] = []
    for path in md_files:
        art = _parse_local_article(path)
        title_tokens = set(_tokenize(art["title"]))
        body_tokens = set(_tokenize(art["body"]))
        score = (len(query_tokens & title_tokens) * 3) + len(query_tokens & body_tokens)
        if score > 0:
            scored.append((score, art))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_articles = [item[1] for item in scored[:3]]

    if not top_articles:
        return ChatResponse(
            thread_id=thread_id or "local-thread",
            reply=(
                "• I couldn't find a matching article in the uploaded OptiSigns docs.\n"
                "• Try rephrasing your question or contact OptiSigns support at support@optisigns.com."
            ),
            citations=[],
            steps=[
                f"Searched {len(md_files)} local Markdown articles",
                "No direct keyword matches found",
            ],
            mode="local-kb",
        )

    bullets: list[str] = []
    citations: list[Citation] = []
    url_lines: list[str] = []

    for art in top_articles:
        clean_lines = [
            ln.lstrip("#*- ").strip()
            for ln in art["body"].splitlines()
            if ln.strip()
            and not ln.strip().startswith("![")
            and not ln.strip().startswith("---")
        ]
        snippet = clean_lines[0] if clean_lines else art["title"]
        if len(snippet) > 160:
            snippet = snippet[:157].rstrip() + "..."
        bullets.append(f"• **{art['title']}**: {snippet}")
        if art["url"]:
            citations.append(
                Citation(
                    title=art["title"],
                    url=art["url"],
                    domain="support.optisigns.com",
                )
            )
            url_lines.append(f"Article URL: {art['url']}")

    reply = "\n".join(bullets[:5])
    if url_lines:
        reply += "\n\n" + "\n".join(url_lines[:3])

    return ChatResponse(
        thread_id=thread_id or "local-thread",
        reply=reply,
        citations=citations[:3],
        steps=[
            f"Indexed {len(md_files)} local Markdown articles",
            f"Matched {len(top_articles)} OptiSigns support guides",
            "Formatted grounded answer with citations",
        ],
        mode="local-kb",
    )


def _answer_from_openai(
    query: str, config: Config, thread_id: str | None
) -> ChatResponse:
    client = OpenAI(api_key=config.api_key)
    state = load_state(config.state_file)
    vector_store_id = config.vector_store_id or state.get("vector_store_id")

    if not vector_store_id:
        raise HTTPException(
            status_code=400,
            detail="No OPENAI_VECTOR_STORE_ID configured. Run main.py first.",
        )

    kwargs: dict[str, Any] = {
        "model": config.openai_model,
        "instructions": OPTIBOT_SYSTEM_PROMPT,
        "input": query,
        "tools": [{"type": "file_search", "vector_store_ids": [vector_store_id]}],
    }
    if thread_id and thread_id.startswith("resp_"):
        kwargs["previous_response_id"] = thread_id

    resp = client.responses.create(**kwargs)
    reply_text = (resp.output_text or "").strip()
    citations = extract_citations(reply_text)
    return ChatResponse(
        thread_id=resp.id,
        reply=reply_text or "No response returned by OptiBot.",
        citations=citations,
        steps=[
            f"Queried OpenAI Vector Store ({vector_store_id}) via file_search",
            f"Generated concise OptiBot response with {config.openai_model}",
            f"Extracted {len(citations)} article citation(s)",
        ],
        mode="openai",
    )


@app.get("/api/health")
def health() -> dict[str, Any]:
    config = Config.from_env()
    articles_count = (
        len(list(config.articles_dir.glob("*.md")))
        if config.articles_dir.exists()
        else 0
    )
    last_run = None
    if config.last_run_file.exists():
        try:
            last_run = json.loads(config.last_run_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            last_run = None

    state = load_state(config.state_file)
    mode = "openai" if (config.api_key and not config.dry_run) else "local-kb"
    return {
        "status": "ok",
        "mode": mode,
        "articles_count": articles_count,
        "vector_store_id": config.vector_store_id or state.get("vector_store_id"),
        "assistant_id": config.assistant_id or state.get("assistant_id"),
        "last_run": last_run,
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    config = Config.from_env()
    if config.api_key and not config.dry_run:
        return _answer_from_openai(req.message, config, req.thread_id)
    return _answer_from_local_kb(req.message, config.articles_dir, req.thread_id)
