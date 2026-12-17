"""Configuration and constants for OptiBot sync."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

OPTIBOT_SYSTEM_PROMPT = """You are OptiBot, the customer-support bot for OptiSigns.com.
• Tone: helpful, factual, concise.
• Only answer using the uploaded docs.
• Max 5 bullet points; else link to the doc.
• Cite up to 3 "Article URL:" lines per reply."""


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Config:
    """Runtime configuration loaded from environment variables."""

    api_key: str
    openai_model: str
    vector_store_id: str | None
    assistant_id: str | None
    ensure_assistant: bool
    zendesk_base_url: str
    zendesk_locale: str
    max_articles: int
    chunk_size_tokens: int
    chunk_overlap_tokens: int
    data_dir: Path
    articles_dir: Path
    state_file: Path
    last_run_file: Path
    dry_run: bool

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv()
        api_key = (
            os.getenv("OPENAI_API_KEY", "").strip()
            or os.getenv("API_KEY", "").strip()
        )
        openai_model = os.getenv("OPENAI_MODEL", "gpt-5.4").strip() or "gpt-5.4"
        vector_store_id = os.getenv("OPENAI_VECTOR_STORE_ID", "").strip() or None
        assistant_id = os.getenv("OPENAI_ASSISTANT_ID", "").strip() or None
        ensure_assistant = _parse_bool(os.getenv("ENSURE_ASSISTANT"), default=False)
        zendesk_base_url = os.getenv(
            "ZENDESK_BASE_URL", "https://support.optisigns.com"
        ).rstrip("/")
        zendesk_locale = os.getenv("ZENDESK_LOCALE", "en-us").strip() or "en-us"
        max_articles = int(os.getenv("MAX_ARTICLES", "0") or "0")
        chunk_size_tokens = int(os.getenv("CHUNK_SIZE_TOKENS", "800") or "800")
        chunk_overlap_tokens = int(os.getenv("CHUNK_OVERLAP_TOKENS", "200") or "200")
        dry_run = _parse_bool(os.getenv("DRY_RUN"), default=False)

        data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
        articles_dir = data_dir / "articles"
        state_name = "state_dry_run.json" if dry_run else "state.json"
        state_file = data_dir / state_name
        last_run_file = data_dir / "last_run.json"

        return cls(
            api_key=api_key,
            openai_model=openai_model,
            vector_store_id=vector_store_id,
            assistant_id=assistant_id,
            ensure_assistant=ensure_assistant,
            zendesk_base_url=zendesk_base_url,
            zendesk_locale=zendesk_locale,
            max_articles=max_articles,
            chunk_size_tokens=chunk_size_tokens,
            chunk_overlap_tokens=chunk_overlap_tokens,
            data_dir=data_dir,
            articles_dir=articles_dir,
            state_file=state_file,
            last_run_file=last_run_file,
            dry_run=dry_run,
        )
