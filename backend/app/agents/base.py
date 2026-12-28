from typing import Protocol

import httpx

from app.providers import Model
from ..graph.state import State


class BaseAgent(Protocol):
    async def run(self, state: State) -> dict: ...


class GenerativeAgent:
    def __init__(self, model: Model):
        self.model = model

    async def generate(self, state, prompt, sample):
        if state.get("warning"):
            return sample, state["warning"]
        try:
            return await self.model.generate("Use only fictional DEMO DATA. " + prompt, sample), None
        except (httpx.HTTPError, ValueError, OSError):
            return sample, "Ollama unavailable. Using mock responses."
