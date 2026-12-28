import asyncio
import json
from typing import Literal
from uuid import UUID
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import AliasChoices, BaseModel, Field, ConfigDict
from starlette.concurrency import run_in_threadpool
from backend.app.graph.state import initial, public

from .config import Settings
from .providers import History, JsonHistory, MockSearch, MockModel, Ollama, UnavailableModel, select_model
from .workflow import build_graph
from .search import AcademicSearch


class Query(BaseModel):
    mode: Literal["mock", "web", "ollama", "ollama_web"] | None = None
    model_config = ConfigDict(str_strip_whitespace=True)
    topic: str = Field(min_length=1, max_length=180, validation_alias=AliasChoices("query", "topic"))


def storage(settings: Settings | None = None):
    if settings is None:
        settings = Settings.from_env()
    if settings.storage_mode == "DEMO":
        return JsonHistory(Path(settings.history_path))
    if settings.storage_mode == "SQLITE":
        from backend.app.database.connection import sqlite_engine
        from backend.app.database.models import Base
        from backend.app.database.repositories import SqlHistory

        engine = sqlite_engine(settings.sqlite_path)
        Base.metadata.create_all(engine)
        return SqlHistory(engine)
    if settings.storage_mode == "MYSQL":
        from backend.app.database.connection import mysql_engine
        from backend.app.database.repositories import SqlHistory
        return SqlHistory(mysql_engine())
    raise ValueError("STORAGE_MODE must be SQLITE, DEMO, or MYSQL")


async def access(operation, *args):
    try:
        return await run_in_threadpool(operation, *args)
    except Exception as exc:
        raise HTTPException(503, "Research storage unavailable. Check configuration and migrations.") from exc


def _build_local_model(settings: Settings) -> tuple[Ollama | UnavailableModel, str | None]:
    try:
        return Ollama(settings.ollama_base_url, settings.default_ollama_model), None
    except ValueError as exc:
        return UnavailableModel(str(exc)), str(exc)


def create_app(history: History, settings: Settings | None = None):
    settings = settings or Settings.from_env()
    api = FastAPI(title="OpenResearch AI")
    ollama_notice = None
    try:
        model, warning = select_model(settings)
    except ValueError as exc:
        if "OLLAMA" in str(exc).upper() or "local Ollama" in str(exc):
            model, warning = MockModel(), str(exc)
            ollama_notice = str(exc)
        else:
            raise
    rounds = settings.max_research_iterations
    limit = settings.max_search_results
    default = settings.default_mode(isinstance(model, MockModel))
    local, local_error = _build_local_model(settings)
    ollama_notice = ollama_notice or local_error
    academic_search = AcademicSearch(mailto=settings.openalex_mailto)
    graph = build_graph(MockModel(), MockSearch(), rounds, limit)
    live_graph = build_graph(local, academic_search, rounds, limit, live=True)
    lock = asyncio.Lock()

    @api.get("/")
    async def home():
        return FileResponse(Path(__file__).with_name("index.html"))

    @api.get("/health")
    async def health():
        return {"status": "ok"}

    @api.get("/ready")
    async def ready():
        try:
            await run_in_threadpool(history.recent)
        except Exception:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "unavailable",
                    "storage": settings.storage_mode,
                    "detail": "Research storage unavailable. Check configuration and migrations.",
                },
            )
        return {
            "status": "ready",
            "storage": settings.storage_mode,
            "mode": default,
            "ollama_url_valid": local_error is None,
        }

    path = "/api/v1/research"

    @api.get("/api/v1/options")
    async def options():
        return {
            "mode": default,
            "model": local.model or settings.default_ollama_model,
            "warning": warning or ollama_notice,
            "limits": {"max_iterations": rounds, "max_results": limit},
        }

    @api.get(path)
    @api.get("/history")
    async def recent():
        return await access(history.recent)

    @api.get(path + "/{research_id}")
    async def detail(research_id: UUID):
        record = await access(history.get, str(research_id))
        if record is None:
            raise HTTPException(404, "Research not found")
        return record

    @api.get(path + "/{research_id}/sources")
    async def sources(research_id: UUID):
        item = await detail(research_id)
        return dict(research_id=item["research_id"], label=item["label"], sources=item["search_results"])

    @api.get(path + "/{research_id}/status")
    async def status(research_id: UUID):
        item = await detail(research_id)
        return {key: item[key] for key in ("research_id", "execution_status", "iteration_count",
                                          "error_message", "label")}

    @api.post(path)
    @api.post("/research")
    async def research(query: Query):
        if lock.locked():
            raise HTTPException(429, "Research in progress. Try again shortly.")
        async with lock:
            mode = query.mode or default
            state = initial(query.topic, mode, warning if query.mode is None else None)
            await access(history.save, public(state))
            try:
                workflow = graph if mode == "mock" else live_graph
                result = await workflow.ainvoke(state, config={"recursion_limit": 10})
                if mode == "ollama" and result["execution_status"] == "failed" and result.get("warning"):
                    fallback = initial(query.topic, "mock", result["warning"] + " Showing DEMO DATA.",
                                       state["research_id"])
                    result = await graph.ainvoke(fallback)
            except Exception:
                result = dict(state, execution_status="failed", error_message="Workflow failed")
            item = public(result)
            await access(history.save, item)
            if item["execution_status"] == "failed":
                raise HTTPException(500, {"research_id": item["research_id"], "message": item["error_message"]})
            return item

    @api.post(path + "/stream")
    @api.post("/research/stream")
    async def research_stream(query: Query):
        if lock.locked():
            raise HTTPException(429, "Research in progress. Try again shortly.")

        def sse(event: str, payload: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

        async def event_stream():
            async with lock:
                mode = query.mode or default
                state = initial(query.topic, mode, warning if query.mode is None else None)
                try:
                    await access(history.save, public(state))
                except HTTPException as exc:
                    yield sse("error", {"message": exc.detail})
                    return
                yield sse("stage", {"stage": "started", "research_id": state["research_id"], "iteration_count": 0})
                try:
                    workflow = graph if mode == "mock" else live_graph
                    async for chunk in workflow.astream(state, config={"recursion_limit": 10}):
                        for node_name, update in chunk.items():
                            if isinstance(update, dict):
                                state.update(update)
                            yield sse("stage", {
                                "stage": node_name,
                                "iteration_count": state.get("iteration_count", 0),
                                "sources_count": len(state.get("search_results") or []),
                            })
                    if mode == "ollama" and state["execution_status"] == "failed" and state.get("warning"):
                        fallback = initial(
                            query.topic, "mock", state["warning"] + " Showing DEMO DATA.", state["research_id"]
                        )
                        state = dict(fallback)
                        async for chunk in graph.astream(fallback, config={"recursion_limit": 10}):
                            for node_name, update in chunk.items():
                                if isinstance(update, dict):
                                    state.update(update)
                                yield sse("stage", {
                                    "stage": node_name,
                                    "iteration_count": state.get("iteration_count", 0),
                                    "fallback": True,
                                })
                except Exception:
                    state = dict(state, execution_status="failed", error_message="Workflow failed")
                item = public(state)
                try:
                    await access(history.save, item)
                except HTTPException as exc:
                    yield sse("error", {"research_id": item["research_id"], "message": exc.detail})
                    return
                if item["execution_status"] == "failed":
                    yield sse("error", {"research_id": item["research_id"], "message": item["error_message"]})
                    return
                yield sse("result", item)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return api


_app: FastAPI | None = None


def build_app() -> FastAPI:
    load_dotenv()
    settings = Settings.from_env()
    return create_app(storage(settings), settings)


def __getattr__(name: str):
    global _app
    if name == "app":
        if _app is None:
            _app = build_app()
        return _app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
