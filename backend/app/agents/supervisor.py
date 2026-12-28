from .base import BaseAgent
from .planner import Planner
from .researcher import Researcher
from .fact_checker import FactChecker
from .writer import Writer
from .live import QuestionPlanner, EvidenceResearcher, EvidenceChecker, EvidenceWriter


class Supervisor:
    outputs = {"planner": "research_plan", "researcher": "research_findings",
               "fact_checker": "verification_results", "writer": "final_report"}

    def __init__(self, model, search, rounds=2, limit=3, live=False):
        self.rounds = max(1, min(2, rounds))
        self.limit = max(1, min(3, limit))
        self.agents: dict[str, BaseAgent] = {
            "planner": Planner(model), "researcher": Researcher(search, self.rounds, self.limit),
            "fact_checker": FactChecker(), "writer": Writer(model)}
        if live:
            self.agents = {
                "planner": QuestionPlanner(),
                "researcher": EvidenceResearcher(model, search, self.limit, self.rounds),
                "fact_checker": EvidenceChecker(self.limit), "writer": EvidenceWriter()}

    async def execute(self, name, state):
        try:
            result = await self.agents[name].run(state)
            if not result.get(self.outputs[name]):
                raise ValueError("Missing output")
            if name == "researcher" and result["iteration_count"] != state["iteration_count"] + 1:
                raise ValueError("Invalid iteration")
            if name == "fact_checker":
                checks = result["verification_results"]
                if len(checks) != len(state["research_findings"]):
                    raise ValueError("Missing verification")
                if any(type(check["needs_research"]) is not bool for check in checks):
                    raise ValueError("Invalid verification")
            return result
        except Exception:
            return dict(execution_status="failed", error_message=f"{name} failed")

    def next_step(self, name, state):
        if state["execution_status"] == "failed" or name == "writer":
            return "end"
        if name == "fact_checker":
            incomplete = any(v["needs_research"] for v in state["verification_results"])
            capacity = len(state["search_results"]) < self.limit
            if incomplete and capacity and state["iteration_count"] < self.rounds:
                return "researcher"
            return "writer"
        return {"planner": "researcher", "researcher": "fact_checker"}[name]
