import asyncio
import json
import runpy
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import OperationalError

from app.main import create_app
from app.providers import JsonHistory, MockModel, MockSearch
from backend.app.agents.fact_checker import verify
from backend.app.agents.supervisor import Supervisor
from backend.app.database.repositories import SqlHistory
from backend.app.graph.state import initial
from backend.app.graph.workflow import build_graph

API = "/api/v1/research"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("SEARCH_PROVIDER", "mock")
    monkeypatch.setenv("MAX_RESEARCH_ITERATIONS", "2")
    monkeypatch.setenv("MAX_SEARCH_RESULTS", "3")


@pytest.mark.parametrize("count,status", [(0, "unsupported"), (1, "partially supported"), (2, "supported")])
def test_checker(count, status):
    check = verify(["one", "two"], [{"snippet": "one"}, {"snippet": "two"}][:count])
    assert check["status"] == status
    assert check["needs_research"] == (count < 2)
    assert check["claims"][1]["references"] == ([2] if count == 2 else [])


def test_supervisor():
    agent = Supervisor(MockModel(), MockSearch(), 99, 99)
    state = initial("demo")
    state["verification_results"] = [{"needs_research": False}]
    assert agent.next_step("fact_checker", state) == "writer"
    state["verification_results"][0]["needs_research"] = True
    assert agent.next_step("fact_checker", state) == "researcher"
    state["iteration_count"] = 2
    assert agent.next_step("fact_checker", state) == "writer"
    state["execution_status"] = "failed"
    assert agent.next_step("planner", state) == "end"


@pytest.mark.parametrize("rounds,expected", [(1, 1), (20, 2)])
def test_no_evidence(rounds, expected):
    class Empty:
        async def search(self, *args):
            return []
    result = asyncio.run(build_graph(MockModel(), Empty(), rounds).ainvoke(initial("demo")))
    assert result["iteration_count"] == expected
    assert "8 of 12" not in result["final_report"]
    assert "incomplete" in result["final_report"]


@pytest.fixture(params=["json", "sql"])
def history(request, tmp_path):
    if request.param == "json":
        yield JsonHistory(tmp_path / "reports.json")
        return
    engine = create_engine("sqlite:///" + str(tmp_path / "test.db"))
    config = Config("alembic.ini")
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    assert inspect(engine).get_foreign_keys("research_source")
    yield SqlHistory(engine)
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.downgrade(config, "base")
    assert "research" not in inspect(engine).get_table_names()
    engine.dispose()


def test_endpoints(history):
    with TestClient(create_app(history)) as client:
        assert client.get(f"{API}/{uuid4()}").status_code == 404
        assert client.get(API + "/bad").status_code == 422
        assert client.post(API, json={"query": " "}).status_code == 422
        result = client.post(API, json={"query": "Farmer's market; SELECT 1"}).json()
        url = API + "/" + result["research_id"]
        assert client.get(url).json() == result
        assert client.get(API).json() == [result]
        assert client.get(url + "/status").json()["execution_status"] == "completed"
        assert client.get(url + "/sources").json()["sources"] == result["search_results"]
        assert "[3]" in result["final_report"]
        assert result["iteration_count"] == 2


def test_failed_agent(history, monkeypatch):
    async def broken(*args):
        raise RuntimeError("sensitive")
    monkeypatch.setattr(MockSearch, "search", broken)
    with TestClient(create_app(history)) as client:
        response = client.post(API, json={"query": "test"})
        assert response.status_code == 500 and "sensitive" not in response.text
        assert history.recent()[0]["execution_status"] == "failed"


def test_connection_failure(monkeypatch):
    engine = create_engine("sqlite://")
    def unavailable(*args, **kwargs):
        raise OperationalError("private", {}, Exception("offline"))
    monkeypatch.setattr(engine, "connect", unavailable)
    with TestClient(create_app(SqlHistory(engine))) as client:
        assert client.get(API).status_code == 503
        response = client.post(API, json={"query": "test"})
        assert response.status_code == 503 and "private" not in response.text


def test_legacy(tmp_path):
    path = tmp_path / "history.json"
    path.write_text(json.dumps([dict(topic="old", plan="plan", results=["sample"],
                                     report="old", iterations=1, label="DEMO DATA")]))
    store = JsonHistory(path)
    assert store.get(store.recent()[0]["research_id"])["query"] == "old"


def test_dag(monkeypatch, tmp_path):
    from contextlib import nullcontext
    from backend.app import scheduled
    nodes, edges = {}, []

    class Operator:
        def __init__(self, task_id, **kwargs):
            self.name = task_id
            nodes[task_id] = kwargs

        def __rshift__(self, other):
            edges.append((self.name, other.name))
            return other

    def dag(*args, **kwargs):
        assert kwargs["default_args"]["retries"] and kwargs["default_args"]["execution_timeout"]
        return nullcontext()
    monkeypatch.setitem(sys.modules, "airflow", SimpleNamespace(DAG=dag))
    for name in ("empty", "python"):
        monkeypatch.setitem(sys.modules, "airflow.operators." + name,
                            SimpleNamespace(EmptyOperator=Operator, PythonOperator=Operator))
    runpy.run_path("airflow/dags/research_pipeline.py")
    chain = "start prepare_research collect_research verify_findings generate_report save_report end".split()
    assert edges == list(zip(chain, chain[1:]))
    original = scheduled.run_stage
    monkeypatch.setattr(scheduled, "run_stage", lambda *a: original(*a, directory=tmp_path))
    for _ in range(2):
        outputs = {}
        ti = SimpleNamespace(xcom_pull=lambda task_ids: outputs[task_ids])
        for name in chain[1:-1]:
            task = nodes[name]
            outputs[name] = task["python_callable"](**task["op_kwargs"], ti=ti, run_id="daily")
    records = JsonHistory(tmp_path / "scheduled.json").recent()
    assert len(records) == 1 and records[0]["execution_status"] == "completed"
