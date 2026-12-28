# Contributing to OpenResearch AI

Thank you for your interest in contributing! OpenResearch AI is designed to be simple to run locally, easy to extend, and safe by default.

## Local Setup

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

## Architecture Extension Points

- **Add a Search Provider**: Implement the `Search` protocol in `app/providers.py` (`async def search(self, topic, plan, iteration, limit) -> list[dict]`) or extend `AcademicSearch` in `app/search.py`.
- **Add an LLM Provider**: Implement the `Model` protocol in `app/providers.py` (`async def generate(self, prompt, sample) -> str`) and wire it in `select_model()`.
- **Add a Storage Backend**: Implement the `History` protocol (`get`, `recent`, `save`) in `app/providers.py` or `backend/app/database/repositories.py`.
- **Add or Modify Agents**: Implement `BaseAgent.run(state)` returning a partial `State`, register it in `backend/app/agents/supervisor.py`, and wire edges in `backend/app/graph/workflow.py`.

## Pull Request Checklist

1. Keep tests offline by default (mock external HTTP calls with `monkeypatch`).
2. Run `pytest -q` and ensure all tests pass.
3. Update relevant docs in `README.md` or `docs/` when changing configuration or API contracts.
