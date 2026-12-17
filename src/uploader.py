"""OpenAI Vector Store & Assistant uploader with delta-only sync."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import tiktoken
from openai import NotFoundError, OpenAI

from src.config import OPTIBOT_SYSTEM_PROMPT, Config
from src.delta import DeltaResult, encode_remote_filename, parse_remote_filename
from src.scraper import Article

logger = logging.getLogger(__name__)

BATCH_LIMIT = 100


@dataclass(frozen=True)
class UploadStats:
    """Summary of files and chunks embedded in an upload run."""

    files_embedded: int
    chunks_embedded: int


def estimate_chunks(text: str, chunk_size: int = 800, overlap: int = 200) -> int:
    """Estimate number of static chunks produced for a Markdown document."""
    if not text.strip():
        return 0
    encoding = tiktoken.get_encoding("cl100k_base")
    token_count = len(encoding.encode(text))
    if token_count <= chunk_size:
        return 1
    step = max(1, chunk_size - overlap)
    return 1 + ((token_count - chunk_size + step - 1) // step)


class OpenAIVectorStoreUploader:
    """Manages OpenAI Files, Vector Stores, and the OptiBot Assistant."""

    def __init__(self, config: Config, client: OpenAI | None = None) -> None:
        self.config = config
        self.client = client or OpenAI(api_key=config.api_key)

    @property
    def _vector_stores(self):
        if hasattr(self.client, "vector_stores"):
            return self.client.vector_stores
        return self.client.beta.vector_stores

    def ensure_vector_store(self, vector_store_id: str | None) -> str:
        """Return an existing Vector Store ID or create a new one."""
        if vector_store_id:
            try:
                vs = self._vector_stores.retrieve(vector_store_id)
                logger.info("Using existing Vector Store: %s", vs.id)
                return vs.id
            except NotFoundError:
                logger.warning(
                    "Vector Store %s not found; creating a new one.", vector_store_id
                )

        vs = self._vector_stores.create(name="optibot-knowledge-base")
        logger.info("Created Vector Store: %s", vs.id)
        return vs.id

    def hydrate_state_from_vector_store(
        self, vector_store_id: str, state: dict
    ) -> dict:
        """Rebuild article state from remote Vector Store filenames on stateless runs."""
        if state.get("articles"):
            return state

        logger.info(
            "Local state is empty; hydrating article index from Vector Store %s",
            vector_store_id,
        )
        file_names_by_id: dict[str, str] = {}
        for f in self.client.files.list(purpose="assistants"):
            file_names_by_id[f.id] = f.filename

        hydrated: dict[str, dict] = {}
        for vs_file in self._vector_stores.files.list(vector_store_id=vector_store_id):
            filename = file_names_by_id.get(vs_file.id)
            if not filename:
                try:
                    filename = self.client.files.retrieve(vs_file.id).filename
                except NotFoundError:
                    continue
            parsed = parse_remote_filename(filename)
            if not parsed:
                continue
            slug, article_id, hash_prefix = parsed
            hydrated[article_id] = {
                "slug": slug,
                "html_url": "",
                "updated_at": "",
                "content_hash": hash_prefix,
                "openai_file_id": vs_file.id,
                "chunk_count": 0,
            }

        state["articles"] = hydrated
        logger.info("Hydrated %d existing articles from Vector Store.", len(hydrated))
        return state

    def _delete_old_file(self, vector_store_id: str, file_id: str | None) -> None:
        if not file_id:
            return
        try:
            self._vector_stores.files.delete(
                vector_store_id=vector_store_id, file_id=file_id
            )
        except NotFoundError:
            pass
        try:
            self.client.files.delete(file_id)
        except NotFoundError:
            pass

    def sync_delta(
        self, vector_store_id: str, delta: DeltaResult, state: dict
    ) -> UploadStats:
        """Upload only added/updated articles and attach them to the Vector Store."""
        to_upload: list[Article] = [*delta.added, *delta.updated]
        if not to_upload:
            logger.info("No new or updated articles to upload.")
            return UploadStats(files_embedded=0, chunks_embedded=0)

        for article in delta.updated:
            old_entry = state.get("articles", {}).get(str(article.id), {})
            self._delete_old_file(vector_store_id, old_entry.get("openai_file_id"))

        uploaded_records: list[tuple[Article, str, int]] = []
        for article in to_upload:
            remote_name = encode_remote_filename(
                article.slug, article.id, article.content_hash
            )
            file_obj = self.client.files.create(
                file=(remote_name, article.markdown.encode("utf-8"), "text/markdown"),
                purpose="assistants",
            )
            chunks = estimate_chunks(
                article.markdown,
                chunk_size=self.config.chunk_size_tokens,
                overlap=self.config.chunk_overlap_tokens,
            )
            uploaded_records.append((article, file_obj.id, chunks))

        chunking_strategy = {
            "type": "static",
            "static": {
                "max_chunk_size_tokens": self.config.chunk_size_tokens,
                "chunk_overlap_tokens": self.config.chunk_overlap_tokens,
            },
        }

        file_ids = [rec[1] for rec in uploaded_records]
        for idx in range(0, len(file_ids), BATCH_LIMIT):
            batch_ids = file_ids[idx : idx + BATCH_LIMIT]
            self._vector_stores.file_batches.create_and_poll(
                vector_store_id=vector_store_id,
                file_ids=batch_ids,
                chunking_strategy=chunking_strategy,
            )

        total_chunks = 0
        articles_state = state.setdefault("articles", {})
        for article, file_id, chunks in uploaded_records:
            total_chunks += chunks
            articles_state[str(article.id)] = {
                "slug": article.slug,
                "html_url": article.html_url,
                "updated_at": article.updated_at,
                "content_hash": article.content_hash,
                "openai_file_id": file_id,
                "chunk_count": chunks,
            }

        logger.info(
            "Embedded %d files (%d chunks) into Vector Store %s",
            len(uploaded_records),
            total_chunks,
            vector_store_id,
        )
        return UploadStats(
            files_embedded=len(uploaded_records),
            chunks_embedded=total_chunks,
        )

    def ensure_assistant(
        self, vector_store_id: str, assistant_id: str | None
    ) -> str | None:
        """Create or update the OptiBot Assistant attached to vector_store_id."""
        kwargs = {
            "name": "OptiBot",
            "model": self.config.openai_model,
            "instructions": OPTIBOT_SYSTEM_PROMPT,
            "tools": [{"type": "file_search"}],
            "tool_resources": {"file_search": {"vector_store_ids": [vector_store_id]}},
        }
        if assistant_id:
            try:
                asst = self.client.beta.assistants.update(assistant_id, **kwargs)
                logger.info("Updated Assistant: %s", asst.id)
                return asst.id
            except NotFoundError:
                logger.warning(
                    "Assistant %s not found; attempting to create a new one.",
                    assistant_id,
                )

        try:
            asst = self.client.beta.assistants.create(**kwargs)
            logger.info("Created Assistant: %s", asst.id)
            return asst.id
        except NotFoundError:
            logger.info(
                "Legacy Assistants API is unavailable on this account; "
                "using OpenAI Responses API directly with Vector Store %s.",
                vector_store_id,
            )
            return None
