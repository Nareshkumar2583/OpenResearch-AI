import json
from uuid import NAMESPACE_URL, uuid5
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

import httpx


class Model(Protocol):
    async def generate(self, prompt: str, sample: str) -> str: ...


class Search(Protocol):
    async def search(self, topic: str, plan: str, iteration: int, limit: int) -> list[dict]: ...


class History(Protocol):
    def get(self, research_id: str) -> dict | None: ...
    def recent(self) -> list[dict]: ...
    def save(self, item: dict) -> None: ...


class JsonHistory:
    def __init__(self, path: Path):
        self.path = path

    def recent(self):
        if not self.path.exists():
            return []
        items = json.loads(self.path.read_text(encoding="utf8"))
        if not isinstance(items, list):
            raise ValueError("Invalid history")
        for item in items[:30]:
            if not isinstance(item, dict):
                raise ValueError("Invalid record")
            if "research_id" not in item:
                key = json.dumps(item, sort_keys=True)
                item.update(research_id=str(uuid5(NAMESPACE_URL, key)),
                            query=item["topic"], research_plan=item["plan"],
                            iteration_count=item["iterations"], final_report=item["report"],
                            execution_status="completed", execution_mode="legacy",
                            error_message=None, research_findings=[], verification_results=[],
                            search_results=[dict(title="Legacy demo note", url=None, snippet=s)
                                            for s in item["results"]])
        return items[:30]

    def get(self, research_id):
        return next((i for i in self.recent() if i["research_id"] == research_id), None)

    def save(self, item):
        items = [item] + [i for i in self.recent() if i["research_id"] != item["research_id"]][:29]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf8")
        temp.replace(self.path)


def pilot(topic):
    text = topic.casefold()
    for terms, notes in [
        (("forecast", "food waste"), ["weekly orders used store-level demand estimates.",
          "unsold crates fell from 18 to 12 per week.", "the trial covered only one harvest season."]),
        (("cold storage", "refrigeration"), ["two farms tested shared refrigeration.",
          "spoiled cartons fell from nine to five per delivery.", "electricity costs were excluded."]),
        (("solar", "energy"), ["a cooperative installed rooftop solar panels.",
          "daytime grid purchases fell by one quarter.", "the sample excluded winter months."]),
        (("drone", "crop monitoring"), ["field teams inspected crops using aerial images.",
          "scouting time fell by two hours per plot.", "cloudy days were excluded."]),
    ]:
        if any(term in text for term in terms):
            return notes
    return [f"a pilot team explored this topic — {topic}",
            "median time per task fell from 40 to 32 minutes.",
            "the time study covered only teams that finished."]


class MockSearch:
    async def search(self, topic, plan, iteration, limit):
        setup, outcome, caveat = pilot(topic)
        samples = [
            ["Pilot log: " + setup,
             "Outcome: " + outcome,
             "Interview notes: three teams needed extra training."],
            ["Audit: " + caveat,
             "Cost review: setup required six staff hours per team.",
             "Follow-up: there was no comparison group."],
        ]
        return [dict(title=title, url=None, snippet=text.strip())
                for title, text in (note.split(":", 1) for note in samples[iteration-1][:limit])]


class MockModel:
    async def generate(self, prompt, sample):
        return sample


class UnavailableModel:
    """Placeholder model when local Ollama configuration is invalid."""

    def __init__(self, reason: str):
        self.reason = reason
        self.model = ""

    async def generate(self, prompt, sample):
        raise ValueError(self.reason)


class Ollama:
    def __init__(self, url, model):
        if urlparse(url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Use a local Ollama address")
        self.url = url.rstrip("/") + "/api/generate"
        self.model = model

    async def generate(self, prompt, sample):
        async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=2),
                                     trust_env=False) as client:
            response = await client.post(self.url, json={
                "model": self.model, "prompt": prompt, "stream": False,
                "keep_alive": 0, "options": {"num_predict": 256, "num_ctx": 2048, "num_thread": 4},
            })
            response.raise_for_status()
            body = response.json()
            answer = body.get("response") if isinstance(body, dict) else None
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Missing response")
            return answer.strip()[:3000]


def select_model(settings=None):
    if settings is None:
        from .config import Settings
        settings = Settings.from_env()
    if settings.mock_mode:
        return MockModel(), None
    provider = settings.llm_provider
    if provider == "mock":
        return MockModel(), None
    if provider != "ollama":
        raise ValueError("Unsupported LLM_PROVIDER")
    if not settings.ollama_model:
        return MockModel(), "OLLAMA_MODEL is empty. Using mock responses."
    return Ollama(settings.ollama_base_url, settings.ollama_model), None
