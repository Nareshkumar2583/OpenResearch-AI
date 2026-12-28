import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app, storage
from backend.app.agents.comparison import (
    build_comparison_table,
    comparison_to_csv,
    comparison_to_markdown,
)


def test_comparison_extraction_and_exports():
    sources = [
        {
            "title": "Shared Solar Cold Storage",
            "url": "https://doi.org/10.1/cold",
            "year": 2025,
            "snippet": "Two cooperatives tested shared refrigeration. Spoiled cartons fell from 9 to 5 per delivery. Electricity costs were excluded.",
        },
        {
            "title": "Demand Forecasting Pilot",
            "url": None,
            "snippet": "Weekly orders used store-level demand estimates. Unsold crates fell by 33%.",
        },
    ]
    rows = build_comparison_table(sources)
    assert len(rows) == 2
    assert rows[0]["focus"] == "Cold chain / Storage"
    assert "2025" in rows[0]["source"]
    assert "fell from 9 to 5" in rows[0]["outcome"]
    assert "excluded" in rows[0]["caveats"]
    assert rows[1]["focus"] == "Food waste / Forecasting"
    assert "33%" in rows[1]["outcome"]

    md = comparison_to_markdown(rows)
    assert "| Source | Focus | Intervention | Reported Outcome | Caveats |" in md
    assert "Shared Solar Cold Storage (2025)" in md

    csv_text = comparison_to_csv(rows)
    assert "Source,URL,Focus,Intervention,Reported Outcome,Caveats" in csv_text
    assert "https://doi.org/10.1/cold" in csv_text


def test_api_returns_and_persists_evidence_table(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "cmp.db"))
    settings = Settings.from_env()
    store = storage(settings)

    async def fake_get(self, url, params):
        if "crossref" in url:
            return httpx.Response(200, request=httpx.Request("GET", url), json={"message": {"items": []}})
        return httpx.Response(
            200,
            request=httpx.Request("GET", url),
            json={
                "results": [
                    {
                        "title": "Cold Chain Study",
                        "doi": "https://doi.org/10.1/cc",
                        "publication_year": 2024,
                        "abstract_inverted_index": {
                            "Cold": [0],
                            "storage": [1],
                            "reduced": [2],
                            "spoilage": [3],
                            "by": [4],
                            "25%.": [5],
                        },
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    with TestClient(create_app(store, settings)) as client:
        mock_res = client.post("/api/v1/research", json={"query": "Cold storage", "mode": "mock"}).json()
        assert len(mock_res["evidence_table"]) == 3
        assert mock_res["evidence_table"][0]["focus"] == "Cold chain / Storage"

        web_res = client.post("/api/v1/research", json={"query": "Cold storage", "mode": "web"}).json()
        assert len(web_res["evidence_table"]) == 1
        assert "25%" in web_res["evidence_table"][0]["outcome"]

        fetched = client.get(f"/api/v1/research/{web_res['research_id']}").json()
        assert len(fetched["evidence_table"]) == 1
        assert fetched["evidence_table"][0]["focus"] == "Cold chain / Storage"
        assert fetched["evidence_table"][0]["outcome"] == web_res["evidence_table"][0]["outcome"]
