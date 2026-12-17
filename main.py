"""Entrypoint for daily OptiSigns Help Center scrape and OpenAI Vector Store sync."""

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

from src.config import Config
from src.delta import compute_delta, load_state, save_state
from src.scraper import fetch_articles, render_article_markdown, save_articles
from src.uploader import OpenAIVectorStoreUploader, UploadStats, estimate_chunks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def run(config: Config) -> int:
    """Execute scrape -> delta -> vector store upload pipeline."""
    if not config.dry_run and not config.api_key:
        logger.error(
            "Missing OpenAI API key. Set API_KEY or OPENAI_API_KEY (or set DRY_RUN=true)."
        )
        return 1

    logger.info(
        "Starting OptiBot sync (source=%s, locale=%s, max_articles=%s, dry_run=%s)",
        config.zendesk_base_url,
        config.zendesk_locale,
        config.max_articles or "all",
        config.dry_run,
    )

    raw_articles = fetch_articles(
        base_url=config.zendesk_base_url,
        locale=config.zendesk_locale,
        max_articles=config.max_articles,
    )
    articles = [render_article_markdown(raw) for raw in raw_articles]
    save_articles(articles, config.articles_dir)
    logger.info("Scraped and saved %d Markdown articles to %s", len(articles), config.articles_dir)

    state = load_state(config.state_file)
    vector_store_id = config.vector_store_id or state.get("vector_store_id")
    assistant_id = config.assistant_id or state.get("assistant_id")

    uploader: OpenAIVectorStoreUploader | None = None
    if not config.dry_run:
        uploader = OpenAIVectorStoreUploader(config)
        vector_store_id = uploader.ensure_vector_store(vector_store_id)
        if not state.get("articles"):
            uploader.hydrate_state_from_vector_store(vector_store_id, state)

    delta = compute_delta(articles, state)

    if config.dry_run:
        to_embed = [*delta.added, *delta.updated]
        estimated_chunks = sum(
            estimate_chunks(
                art.markdown,
                chunk_size=config.chunk_size_tokens,
                overlap=config.chunk_overlap_tokens,
            )
            for art in to_embed
        )
        stats = UploadStats(files_embedded=len(to_embed), chunks_embedded=estimated_chunks)
        for art in to_embed:
            state["articles"][str(art.id)] = {
                "slug": art.slug,
                "html_url": art.html_url,
                "updated_at": art.updated_at,
                "content_hash": art.content_hash,
                "openai_file_id": None,
                "chunk_count": estimate_chunks(
                    art.markdown,
                    chunk_size=config.chunk_size_tokens,
                    overlap=config.chunk_overlap_tokens,
                ),
            }
        save_state(config.state_file, state)
        logger.info("[DRY RUN] Skipping OpenAI API upload.")
    else:
        assert uploader is not None and vector_store_id is not None
        stats = uploader.sync_delta(vector_store_id, delta, state)
        state["vector_store_id"] = vector_store_id
        save_state(config.state_file, state)
        if config.ensure_assistant:
            assistant_id = uploader.ensure_assistant(vector_store_id, assistant_id)
            state["assistant_id"] = assistant_id
            save_state(config.state_file, state)

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dry_run": config.dry_run,
        "total_scraped": len(articles),
        "added": len(delta.added),
        "updated": len(delta.updated),
        "skipped": len(delta.skipped),
        "files_embedded": stats.files_embedded,
        "chunks_embedded": stats.chunks_embedded,
        "vector_store_id": vector_store_id,
        "assistant_id": assistant_id,
    }

    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.last_run_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    logger.info(
        "Sync complete: added=%d, updated=%d, skipped=%d, files_embedded=%d, chunks_embedded=%d",
        summary["added"],
        summary["updated"],
        summary["skipped"],
        summary["files_embedded"],
        summary["chunks_embedded"],
    )
    return 0


def main() -> None:
    config = Config.from_env()
    sys.exit(run(config))


if __name__ == "__main__":
    main()
