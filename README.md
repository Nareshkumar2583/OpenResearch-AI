# OpenResearch AI

[![CI](https://github.com/Nareshkumar2583/OpenResearch-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Nareshkumar2583/OpenResearch-AI/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A lightweight, local-first multi-agent research workspace built with **FastAPI**, **LangGraph**, **SQLite**, and optional **Ollama** + **OpenAlex / Crossref / Semantic Scholar** search.

Designed to be **zero-config out of the box**—run offline demos, query live scholarly abstracts, or synthesize answers locally without external databases or paid API keys.

## Features

- **Supervised Multi-Agent Graph**: `Planner → Researcher → Fact Checker → Writer` with bounded retries and strict output validation ([architecture](docs/architecture.md)).
- **4 Execution Modes**:
  | Mode | Behavior |
  |---|---|
  | `mock` | Offline `DEMO DATA` with preset scenarios (no internet or LLM required). |
  | `web` | Queries OpenAlex, then Crossref / Semantic Scholar to fill evidence. Returns linked excerpts. |
  | `ollama` | Local AI generation via Ollama (no web search; labeled `unverified`). |
  | `ollama_web` | Collects scholarly excerpts across search passes, then synthesizes once with local Ollama + citation verification. |
- **Live SSE Streaming UI**: Real-time 4-stage pipeline progress, inline paper metadata (`authors`, `year`, `venue`), and **Copy Markdown**, **Export JSON**, & **Export BibTeX** buttons.
- **Zero-Config SQLite Storage**: Persists research history locally in `data/openresearch.db` by default (with optional JSON `DEMO` mode or [MySQL](docs/database.md)).
- **Privacy & Provenance First**: Only search keywords leave the machine in `web` modes; Ollama hosts are restricted to localhost; external links are allowlisted (`doi.org`, `openalex.org`, `semanticscholar.org`, `arxiv.org`).

## 30-Second Quickstart

Requires **Python 3.10+**:

```bash
pip install -r requirements.txt
uvicorn app.main:app
```

- Open **`http://127.0.0.1:8000/`** for the offline demo workspace
- Open **`http://127.0.0.1:8000/?mode=web`** for live academic abstract search
- Open **`http://127.0.0.1:8000/docs`** for interactive OpenAPI docs (`GET /health`, `GET /ready`, `POST /api/v1/research`, `POST /api/v1/research/stream`)

## Optional Local AI (Ollama)

Install [Ollama](https://ollama.com/) and pull a small local model (for example `qwen2.5:1.5b`):

```bash
ollama pull qwen2.5:1.5b
ollama serve
```

Then select **Local AI · Ollama** or **Internet + Ollama** in the browser, or configure `.env`:

```env
MOCK_MODE=false
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:1.5b
SEARCH_PROVIDER=web
OPENALEX_MAILTO=you@example.com
```

## API Examples

```powershell
$api = 'http://127.0.0.1:8000/api/v1/research'
$review = Invoke-RestMethod -Method Post -Uri $api -ContentType application/json -Body '{"query":"Cold storage","mode":"web"}'
Invoke-RestMethod "$api/$($review.research_id)/status"
Invoke-RestMethod "$api/$($review.research_id)/sources"
```

- `GET /api/v1/research` (`/history`) — latest 30 reviews
- `POST /api/v1/research/stream` — Server-Sent Events (`stage`, `result`, `error`)
- `GET /health` & `GET /ready` — liveness and storage readiness checks

## Development & Testing

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

On Windows sandboxes with cross-volume temp directory restrictions, add `--basetemp=.pytest-local`. See [CONTRIBUTING.md](CONTRIBUTING.md) for extension points (custom search providers, models, agents, and storage backends) and [docs/airflow.md](docs/airflow.md) for the optional Airflow scheduler profile.

## License

[MIT](LICENSE)
