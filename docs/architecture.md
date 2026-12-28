# Day 2 architecture

FastAPI in app/main.py selects one History implementation, compiles the graph once and admits one review at a time. Storage calls use the framework thread pool so status reads can proceed during inference. A review starts as running and ends as completed or failed. An interrupted process or a failed final write can leave a running record. There is no job queue or automatic recovery.

```text
START -> Planner -> Researcher -> Fact Checker -> Writer -> END
                        ^               |
                        +-- incomplete -+
```

Supervisor wraps each node, checks outputs and selects the conditional edge. Agent failures route to END with a sanitized error. A missing claim triggers another search only when both attempt and source budgets remain. MAX_RESEARCH_ITERATIONS and MAX_SEARCH_RESULTS default to their hard ceilings of 2 and 3. Missing evidence after the last pass produces a limited report.

The mock researcher proposes a fixed trial completion finding and a two-part timing finding. The checker compares each clause with complete source snippets after case and whitespace normalization. All, some or no matches produce supported, partially supported or unsupported. References are one-based positions in search_results. Fictional sources have null URLs. The checker cannot establish real-world truth, detect paraphrases or validate generated advice. Only matching claims enter the report body. Ollama can propose a plan and a separately labeled unverified follow-up.

For extensions implement BaseAgent.run(state) returning a partial State. Register the agent, output checks and routing in Supervisor and wire the graph in backend/app/graph/workflow.py. For new search domains replace the pilot-specific candidate claims as well as Search. Model, Search and History protocols live in app/providers.py. Storage adapters consume the same public record as the HTTP API. The optional DAG reuses agent execution and routing with a separate output file.
