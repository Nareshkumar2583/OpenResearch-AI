import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers import JsonHistory


class Demo(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(folder.cleanup)
        self.history = JsonHistory(Path(folder.name) / "history.json")
        env = patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def run_demo(self):
        with TestClient(create_app(self.history)) as client:
            self.assertIn("DEMO DATA", client.get("/").text)
            self.assertEqual(client.post("/research", json={"topic": " "}).status_code, 422)
            result = client.post("/research", json={"topic": "Cold storage"}).json()
            self.assertEqual(client.get("/history").json(), [result])
            self.assertTrue(result["plan"])
            self.assertIn("DEMO DATA", result["report"])
            return result

    @patch("socket.getaddrinfo", side_effect=AssertionError("network access"))
    def test_offline(self, connect):
        result = self.run_demo()
        self.assertIsNone(result["warning"])
        self.assertEqual(result["iterations"], 2)
        self.assertEqual(len(result["results"]), 3)
        connect.assert_not_called()

    def test_limits(self):
        os.environ.update(MAX_RESEARCH_ITERATIONS="99", MAX_SEARCH_RESULTS="1")
        self.assertEqual(len(self.run_demo()["results"]), 1)

    @patch("httpx.AsyncClient.post", side_effect=httpx.ConnectError("offline"))
    def test_fallback(self, post):
        os.environ.update(MOCK_MODE="false", LLM_PROVIDER="ollama", OLLAMA_MODEL="local")
        self.assertIn("unavailable", self.run_demo()["warning"])
        post.assert_called_once()
