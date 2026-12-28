from langgraph.graph import END, START, StateGraph

from ..agents.supervisor import Supervisor
from .state import State


def build_graph(model, search, rounds=2, limit=3, live=False):
    supervisor = Supervisor(model, search, rounds, limit, live)
    graph = StateGraph(State)

    def register(name, destinations):
        async def execute(state):
            return await supervisor.execute(name, state)

        def route(state):
            return supervisor.next_step(name, state)

        graph.add_node(name, execute)
        graph.add_conditional_edges(name, route, {"end": END, **{d: d for d in destinations}})

    register("planner", ["researcher"])
    register("researcher", ["fact_checker"])
    register("fact_checker", ["researcher", "writer"])
    register("writer", [])
    graph.add_edge(START, "planner")
    return graph.compile()
