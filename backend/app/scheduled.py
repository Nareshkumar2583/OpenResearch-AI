"""Small synchronous task boundary for the optional mock scheduler."""
import asyncio
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.providers import JsonHistory, MockModel, MockSearch
from .agents.supervisor import Supervisor
from .graph.state import initial, public


async def advance(state, name):
    supervisor = Supervisor(MockModel(), MockSearch())
    while True:
        state.update(await supervisor.execute(name, state))
        if state["execution_status"] == "failed":
            raise RuntimeError(state["error_message"])
        following = supervisor.next_step(name, state)
        if name == "fact_checker" and following == "researcher":
            state.update(await supervisor.execute("researcher", state))
            if state["execution_status"] == "failed":
                raise RuntimeError(state["error_message"])
            continue
        return state


def run_stage(stage, state=None, run_id=None, directory="/opt/airflow/output"):
    if stage == "planner":
        state = initial("Cold storage for small farms", research_id=str(uuid5(NAMESPACE_URL, run_id)))
    if stage == "save":
        JsonHistory(Path(directory) / "scheduled.json").save(public(state))
        return state["research_id"]
    return asyncio.run(advance(state, stage))
