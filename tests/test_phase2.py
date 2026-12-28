import asyncio
import json

import httpx
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.config import Settings
from app.main import create_app, storage
from app.providers import JsonHistory
from app.search import AcademicSearch, snippet
from backend.app.agents.live import EvidenceChecker, QuestionPlanner
from backend.app.database.models import Research
from backend.app.database.repositories import SqlHistory
from backend.app.graph.state import initial


def test_multi_sentence_snippet_and_metadata(monkeypatch):
    text = (
        "Background context is brief. "
        "Solar cold storage reduced tomato spoilage by 35%. "
        "Grid electricity was excluded from the trial."
    )
    extracted = snippet(text, "solar cold storage spoilage", max_sentences=2)
    assert "Solar cold storage reduced tomato spoilage by 35%." in extracted

    async def fake_get(self, url, params):
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "results": [
                    {
                        "title": "Solar Cooling Trial",
                        "doi": "https://doi.org/10.1/solar",
                        "publication_year": 2025,
                        "authorships": [{"author": {"display_name": "A. Rao"}}],
                        "primary_location": {"source": {"display_name": "Agri Logistics Journal"}},
                        "abstract_inverted_index": {
                            "Solar": [0],
                            "cooling": [1],
                            "reduced": [2],
                            "spoilage.": [3],
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    rows = asyncio.run(AcademicSearch(cache_ttl=0).search("solar cooling", "", 1, 3))
    assert rows[0]["authors"] == ["A. Rao"]
    assert rows[0]["year"] == 2025
    assert rows[0]["venue"] == "Agri Logistics Journal"
    assert rows[0]["provider"] == "OpenAlex"


def test_semantic_scholar_fallback_and_cache(monkeypatch):
    calls = []

    async def fake_get(self, url, params):
        calls.append(url)
        if "crossref" in url:
            return httpx.Response(200, request=httpx.Request("GET", url), json={"message": {"items": []}})
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "data": [
                    {
                        "title": "Cold Chain IoT",
                        "url": "https://www.semanticscholar.org/paper/123",
                        "abstract": "Sensors reduced cold chain spoilage across two cooperatives.",
                        "authors": [{"name": "B. Patel"}],
                        "year": 2024,
                        "venue": "Postharvest Tech",
                        "externalIds": {"DOI": "10.1/iot"},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    searcher = AcademicSearch(cache_ttl=60)
    first = asyncio.run(searcher.search("cold chain", "", 2, 3))
    second = asyncio.run(searcher.search("cold chain", "", 2, 3))
    assert len(calls) == 2
    assert first == second
    assert first[0]["url"] == "https://doi.org/10.1/iot"
    assert first[0]["provider"] == "Semantic Scholar"


def test_planner_multi_query_and_citation_checker():
    state = initial("How does cold storage reduce spoilage?", mode="ollama_web")
    plan_update = asyncio.run(QuestionPlanner().run(state))
    assert len(plan_update["search_queries"]) == 2
    assert "empirical outcomes limitations" in plan_update["search_queries"][1]

    state.update(
        search_results=[{"title": "Study", "url": "https://doi.org/10.1/s", "snippet": "Cold storage reduced tomato spoilage."}],
        research_findings=[
            ["Cold storage reduces tomato spoilage [1]."],
            ["Unrelated claim citing missing [3]."],
            ["Cold storage reduced tomato spoilage."],
        ],
    )
    checks = asyncio.run(EvidenceChecker(limit=1).run(state))["verification_results"]
    assert checks[0]["status"] == "cited · lexical match"
    assert checks[0]["claims"][0]["references"] == [1]
    assert checks[1]["status"] == "citation out of range"
    assert checks[2]["status"] == "excerpt match"


def test_sql_history_ignores_extra_source_metadata(tmp_path):
    engine = create_engine("sqlite:///" + str(tmp_path / "phase2.db"))
    config = Config("alembic.ini")
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")

    store = SqlHistory(engine)
    state = initial("Cold storage", mode="web")
    state.update(
        execution_status="completed",
        final_report="[1] Cold storage helps.",
        search_results=[
            {
                "title": "Cold Storage",
                "url": "https://doi.org/10.1/cs",
                "snippet": "Cold storage helps.",
                "authors": ["A. Rao"],
                "year": 2025,
                "venue": "Agri Journal",
                "provider": "OpenAlex",
            }
        ],
    )
    store.save(state)
    loaded = store.get(state["research_id"])
    assert loaded is not None
    assert loaded["search_results"][0]["title"] == "Cold Storage"
    engine.dispose()


def test_sse_stream_endpoint(tmp_path):
    with TestClient(create_app(JsonHistory(tmp_path / "stream.json"))) as client:
        with client.stream("POST", "/api/v1/research/stream", json={"query": "Cold storage", "mode": "mock"}) as res:
            assert res.status_code == 200
            raw = "".join(res.iter_text())
    events = []
    for block in raw.strip().split("\n\n"):
        lines = block.splitlines()
        event = lines[0].removeprefix("event: ").strip()
        data = json.loads(lines[1].removeprefix("data: ").strip())
        events.append((event, data))
    stages = [data["stage"] for ev, data in events if ev == "stage"]
    assert "started" in stages
    assert "planner" in stages
    assert "writer" in stages
    results = [data for ev, data in events if ev == "result"]
    assert len(results) == 1
    assert results[0]["execution_status"] == "completed"


def test_default_sqlite_storage_auto_creates_tables(tmp_path, monkeypatch):
    db_file = tmp_path / "nested" / "openresearch.db"
    monkeypatch.delenv("STORAGE_MODE", raising=False)
    monkeypatch.setenv("SQLITE_PATH", str(db_file))
    settings = Settings.from_env()
    assert settings.storage_mode == "SQLITE"
    store = storage(settings)
    assert isinstance(store, SqlHistory)
    assert db_file.exists()

    with TestClient(create_app(store, settings)) as client:
        res = client.post("/api/v1/research", json={"query": "Cold storage", "mode": "mock"})
        assert res.status_code == 200
        rid = res.json()["research_id"]
        assert client.get(f"/api/v1/research/{rid}").status_code == 200
        assert client.get("/ready").json()["storage"] == "SQLITE"

    with store.sessions.begin() as session:
        row = session.get(Research, rid)
        assert row is not None
        session.delete(row)
    assert store.get(rid) is None

