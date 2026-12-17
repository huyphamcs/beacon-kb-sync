# OptiBot Mini-Clone

Automated pipeline that scrapes all articles from `support.optisigns.com` via the Zendesk Help Center API, normalizes them into clean Markdown, and performs delta-only uploads into an OpenAI Vector Store attached to the **OptiBot** Assistant.

## Architecture & Chunking Strategy

- **Scraper (`src/scraper.py`)**: Paginates the Zendesk Help Center API (`/api/v2/help_center/en-us/articles.json`), strips navigation, scripts, ads, and boilerplate, preserves headings, fenced code blocks, and relative links, and saves `<slug>.md` with an `Article URL:` header for accurate citations.
- **Delta Engine (`src/delta.py`)**: Computes SHA-256 hashes per article and compares against `data/state.json` (or hydrates from remote Vector Store filenames `slug__id__hash12.md` on stateless cloud runs) so only **added** and **updated** articles are uploaded.
- **Chunking Strategy (`src/uploader.py`)**: Uses OpenAI's **static chunking** (`max_chunk_size_tokens=800`, `chunk_overlap_tokens=200`). `800` tokens keeps full how-to sections intact for retrieval accuracy, while `200`-token overlap prevents step-by-step instructions from being split across chunk boundaries.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env
# Add your OpenAI key to .env (API_KEY or OPENAI_API_KEY)
```

## Run Locally

### Python
```bash
python main.py
# Or test without OpenAI API calls:
DRY_RUN=true MAX_ARTICLES=35 python main.py
```

### Docker
```bash
docker build -t optibot-sync .
docker run --rm -e API_KEY=sk-... optibot-sync main.py
```

### Tests
```bash
python -m pytest -v
```

## Chat UI (Bonus — beUI)

Built with `beui.dev/components/agents/` (`AISidebar`, `MessageScroller`, `Message`, `StreamingResponse`, `Citations`, `AgentActivity`, `ThinkingShimmer`, `PromptInput`).

```bash
# 1. Start the FastAPI backend (uses OpenAI Assistant if API_KEY is set, else local-kb)
uvicorn server:app --port 8000

# 2. Start the React chat UI (auto-falls back to Standalone Mock Data Mode if backend is off)
cd web && npm run dev
```

You can also toggle **Mock: ON / OFF** in the UI header or open `?mock=1` to test the frontend without the backend.

## Daily Job Deployment (GitHub Actions / Render / Railway / Fly.io)

- **GitHub Actions (Active)**: `.github/workflows/daily-sync.yml` builds `Dockerfile` and runs `main.py` daily at `06:00 UTC`, uploading `data/last_run.json` as an artifact.
- **Render / Railway / Fly.io**: `render.yaml`, `railway.json`, and `fly.toml` are also included.

- **Daily Job Logs / Last Run Artifact**: [GitHub Actions — Daily Knowledge Base Sync](https://github.com/huyphamcs/beacon-kb-sync/actions/workflows/daily-sync.yml)

## Assistant Sanity Check

Test in OpenAI Playground with: *"How do I add a YouTube video?"*

![OptiBot Playground Sanity Check](docs/playground-screenshot.jpg)
