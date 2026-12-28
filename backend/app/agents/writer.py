from .base import GenerativeAgent
from .comparison import build_comparison_table


class Writer(GenerativeAgent):
    async def run(self, state):
        lines = ["DEMO DATA — Fictional pilot review"]
        missing = False
        for finding in state["verification_results"]:
            missing |= finding["needs_research"]
            for part in finding["claims"]:
                refs = part["references"]
                if refs:
                    citations = " ".join(f"[{n}]" for n in refs)
                    lines.append(f"{part['claim']} {citations}")
        if missing:
            lines.append("Evidence incomplete. Unmatched claims were omitted.")
        sample = "Review trial coverage and interview participants before expanding."
        advice, warning = await self.generate(
            state, "Suggest one follow-up question without adding factual claims. " + " ".join(lines),
            sample)
        lines.append("Suggested next step (unverified): " + advice)
        return dict(
            final_report="\n".join(lines),
            evidence_table=build_comparison_table(state["search_results"]),
            warning=warning,
            execution_status="completed",
        )
