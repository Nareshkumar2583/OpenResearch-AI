import asyncio
import importlib

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.main import create_app
from app.providers import JsonHistory
from app.search import AcademicSearch, clean_text, extract, normalize_url, snippet
from backend.app.database.repositories import SqlHistory


def test_settings_defaults_and_bounds(monkeypatch):
    monkeypatch.setenv("MAX_RESEARCH_ITERATIONS", "99")
    monkeypatch.setenv("MAX_SEARCH_RESULTS", "not-a-number")
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("SEARCH_PROVIDER", "web")
    monkeypatch.setenv("OPENALEX_MAILTO", "researcher@example.org")
    settings = Settings.from_env()
    assert settings.max_research_iterations == 2
    assert settings.max_search_results == 3
    assert settings.default_mode(uses_mock_model=True) == "web"
    assert settings.default_mode(uses_mock_model=False) == "ollama_web"
    assert settings.openalex_mailto == "researcher@example.org"


def test_lazy_app_import_has_no_storage_side_effect(monkeypatch):
    monkeypatch.setenv("STORAGE_MODE", "INVALID_MODE")
    module = importlib.reload(importlib.import_module("app.main"))
    assert hasattr(module, "create_app")


def test_search_sanitization_and_normalization():
    assert clean_text("<jats:p>Cold <i>chain</i> &amp; storage</jats:p>") == "Cold chain & storage"
    assert snippet("<p>   </p>", "cold storage") == ""
    assert normalize_url("http://dx.doi.org/10.1000/xyz") == "https://doi.org/10.1000/xyz"
    assert normalize_url("https://openalex.org/W123") == "https://openalex.org/W123"
    assert normalize_url("https://evil.example/paper") is None
    assert extract({"alpha": [0], "bad": "oops", "beta": [1, "x"]}) == "alpha beta"


def test_search_skips_malformed_row_and_sends_polite_headers(monkeypatch):
    captured = {}

    class RecordingClient:
        def __init__(self, *args, **kwargs):
            captured["headers"] = kwargs.get("headers", {})

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params):
            captured["params"] = params
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={
                    "results": [
                        {"title": "Empty", "doi": "https://doi.org/10.1/empty", "abstract_inverted_index": {}},
                        {
                            "title": "<i>Cooling</i> &amp; storage",
                            "doi": "http://dx.doi.org/10.1/ok",
                            "abstract_inverted_index": {"Cold": [0], "storage": [1], "works.": [2]},
                        },
                    ]
                },
            )

    monkeypatch.setattr(httpx, "AsyncClient", RecordingClient)
    rows = asyncio.run(AcademicSearch(mailto="team@example.org").search("cold storage", "", 1, 3))
    assert captured["params"]["mailto"] == "team@example.org"
    assert "team@example.org" in captured["headers"]["User-Agent"]
    assert rows == [
        {
            "title": "Cooling & storage",
            "url": "https://doi.org/10.1/ok",
            "snippet": "Cold storage works.",
            "provider": "OpenAlex",
        }
    ]


def test_partial_budget_backfills_crossref_and_calls_ollama_once(tmp_path, monkeypatch):
    ollama_calls = []
    search_urls = []

    async def fake_get(self, url, params):
        search_urls.append(url)
        if "openalex" in url:
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={
                    "results": [
                        {
                            "title": "OpenAlex Paper",
                            "doi": "https://doi.org/10.1/oa",
                            "abstract_inverted_index": {"Solar": [0], "cooling": [1], "helps.": [2]},
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "message": {
                    "items": [
                        {
                            "title": ["<i>Crossref</i> Paper"],
                            "URL": "http://dx.doi.org/10.1/cr",
                            "abstract": "<p>Thermal storage reduces spoilage.</p>",
                        }
                    ]
                }
            },
        )

    async def fake_post(self, url, json):
        ollama_calls.append(json["prompt"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"response": "Solar cooling and thermal storage reduce spoilage."},
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    with TestClient(create_app(JsonHistory(tmp_path / "history.json"))) as client:
        response = client.post("/research", json={"mode": "ollama_web", "query": "solar cooling"})
        assert response.status_code == 200
        body = response.json()

    assert len(search_urls) == 2
    assert len(body["search_results"]) == 2
    assert len(ollama_calls) == 1
    assert "Solar cooling helps." in ollama_calls[0]
    assert "Thermal storage reduces spoilage." in ollama_calls[0]
    assert body["search_results"][1]["title"] == "Crossref Paper"
    assert body["search_results"][1]["url"] == "https://doi.org/10.1/cr"


def test_health_and_ready_endpoints(tmp_path, monkeypatch):
    with TestClient(create_app(JsonHistory(tmp_path / "history.json"))) as client:
        assert client.get("/health").json() == {"status": "ok"}
        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"
        assert ready.json()["ollama_url_valid"] is True

    engine = create_engine("sqlite://")

    def unavailable(*args, **kwargs):
        raise OperationalError("private", {}, Exception("offline"))

    monkeypatch.setattr(engine, "connect", unavailable)
    with TestClient(create_app(SqlHistory(engine))) as client:
        assert client.get("/health").status_code == 200
        ready = client.get("/ready")
        assert ready.status_code == 503
        assert "private" not in ready.text


def test_non_local_ollama_url_does_not_crash_startup(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:1.5b")
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://remote.example.com")
    with TestClient(create_app(JsonHistory(tmp_path / "history.json"))) as client:
        options = client.get("/api/v1/options").json()
        assert options["mode"] == "mock"
        assert "local Ollama" in options["warning"]
        assert client.get("/ready").json()["ollama_url_valid"] is False
        demo = client.post("/research", json={"mode": "mock", "query": "Cold storage"})
        assert demo.status_code == 200
