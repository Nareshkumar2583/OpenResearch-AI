import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers import JsonHistory


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    with TestClient(create_app(JsonHistory(tmp_path / "history.json"))) as app:
        yield app


def ask(client, mode, topic):
    response = client.post("/research", json={"mode": mode, "query": topic})
    assert response.status_code == 200
    return response.json()


def test_search_and_local(client, monkeypatch):
    calls = []

    async def search(self, url, params):
        if "crossref" in url:
            return httpx.Response(200, request=httpx.Request("GET", url), json={"message": {"items": []}})
        title = params["search"]
        return httpx.Response(200, request=httpx.Request("GET", url), json={"results": [
            {"title": title, "doi": "https://doi.org/10.1/test",
             "abstract_inverted_index": {title: [0], "example.": [1]}}]})

    async def generate(self, url, json):
        calls.append(json)
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"response": "Consider historical demand."})

    monkeypatch.setattr(httpx.AsyncClient, "get", search)
    monkeypatch.setattr(httpx.AsyncClient, "post", generate)
    a = ask(client, "web", "solar")
    b = ask(client, "web", "forecasting")
    assert a["report"] != b["report"] and not calls
    assert a["search_results"][0]["url"].startswith("https://doi.org/")
    c = ask(client, "ollama_web", "forecasting")
    assert "forecasting example." in calls[0]["prompt"]
    assert len(calls) == 1 and calls[0]["keep_alive"] == 0
    assert "unverified" in c["report"] and "[1]" in c["report"]
    d = ask(client, "ollama", "inventory")
    assert not d["results"] and "historical demand" in d["report"]
    assert "inventory" in calls[1]["prompt"]
    assert "DEMO DATA" not in str(d)
    assert client.get("/history").json()[0] == d


def test_no_network(client, monkeypatch):
    async def down(*args, **kwargs):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx.AsyncClient, "get", down)
    item = ask(client, "web", "solar")
    assert item["iterations"] == 2 and not item["results"]
    assert "unavailable" in item["warning"] and "DEMO DATA" not in item["report"]
    assert ask(client, "mock", "solar")["report"] != ask(client, "mock", "forecasting")["report"]


def test_crossref(client, monkeypatch):
    async def search(self, url, params):
        if "openalex" in url:
            raise httpx.ConnectError("down")
        return httpx.Response(200, request=httpx.Request("GET", url), json={
            "message": {"items": [{"title": ["Research"], "URL": "https://doi.org/10.1/demo",
                                   "abstract": "<p>Cooling results.</p>"}]}})
    monkeypatch.setattr(httpx.AsyncClient, "get", search)
    item = ask(client, "web", "cooling")
    assert item["iterations"] == 2 and "[1] Cooling results." in item["report"]
