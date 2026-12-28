"""Typed runtime configuration loaded from environment variables."""
from dataclasses import dataclass
import os

MAX_ITERATIONS_CAP = 2
MAX_RESULTS_CAP = 3


def _bounded_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


@dataclass(frozen=True)
class Settings:
    app_env: str = "development"
    mock_mode: bool = True
    llm_provider: str = "mock"
    search_provider: str = "mock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = ""
    max_research_iterations: int = MAX_ITERATIONS_CAP
    max_search_results: int = MAX_RESULTS_CAP
    storage_mode: str = "SQLITE"
    sqlite_path: str = "data/openresearch.db"
    history_path: str = "data/history.json"
    openalex_mailto: str = ""

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            app_env=os.getenv("APP_ENV", "development").strip() or "development",
            mock_mode=os.getenv("MOCK_MODE", "true").strip().lower() == "true",
            llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower() or "mock",
            search_provider=os.getenv("SEARCH_PROVIDER", "mock").strip().lower() or "mock",
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
            or "http://localhost:11434",
            ollama_model=os.getenv("OLLAMA_MODEL", "").strip(),
            max_research_iterations=_bounded_int(
                "MAX_RESEARCH_ITERATIONS", MAX_ITERATIONS_CAP, 1, MAX_ITERATIONS_CAP
            ),
            max_search_results=_bounded_int(
                "MAX_SEARCH_RESULTS", MAX_RESULTS_CAP, 1, MAX_RESULTS_CAP
            ),
            storage_mode=os.getenv("STORAGE_MODE", "SQLITE").strip().upper() or "SQLITE",
            sqlite_path=os.getenv("SQLITE_PATH", "data/openresearch.db").strip()
            or "data/openresearch.db",
            history_path=os.getenv("HISTORY_PATH", "data/history.json").strip()
            or "data/history.json",
            openalex_mailto=os.getenv("OPENALEX_MAILTO", "").strip(),
        )

    @property
    def default_ollama_model(self) -> str:
        return self.ollama_model or "qwen2.5:1.5b"

    def default_mode(self, uses_mock_model: bool) -> str:
        mode = "mock" if uses_mock_model else "ollama"
        if not self.mock_mode and self.search_provider == "web":
            return "web" if mode == "mock" else "ollama_web"
        return mode
