from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from uuid import uuid4
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .agents import build_workflow
from .config import settings
from .workflows import WorkflowRunner

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.runner = WorkflowRunner(build_workflow().compile(), settings.workflow_concurrency)
    yield


app = FastAPI(title="Autonomous Clinical Trial Analyst", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
    allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


class BatchRequest(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=settings.max_batch_queries)


@app.get("/health")
async def health_check() -> dict:
    return {"status": "ok", "agents": 3, "workflow_concurrency": settings.workflow_concurrency}


@app.post("/analyze/batch")
async def analyze_batch(body: BatchRequest) -> dict:
    if any(not q.strip() or len(q) > 4000 for q in body.queries):
        raise HTTPException(422, "Each query must contain 1–4000 characters.")
    return {"results": await app.state.runner.batch(body.queries)}


@app.websocket("/ws/chat/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str) -> None:
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    send_lock = asyncio.Lock()
    tasks: set[asyncio.Task] = set()

    def completed(task):
        tasks.discard(task)
        if not task.cancelled() and task.exception():
            logger.error("WebSocket delivery failed: %s", task.exception())

    async def send(event):
        async with send_lock:
            await websocket.send_json(event)

    async def process(query, request_id):
        try:
            async for event in app.state.runner.stream(query, request_id):
                await send(event)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Workflow failed for request %s", request_id)
            await send({"type": "error", "request_id": request_id, "content": "Analysis failed; check backend logs."})

    try:
        while True:
            try:
                data = await websocket.receive_json()
            except ValueError:
                await send({"type": "error", "content": "Expected a JSON object."})
                continue
            if not isinstance(data, dict):
                await send({"type": "error", "content": "Expected a JSON object."})
                continue
            query = data.get("query")
            request_id = data.get("request_id")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
                request_id = str(uuid4())
            if not isinstance(query, str) or not query.strip() or len(query) > 4000:
                await send({"type": "error", "request_id": request_id, "content": "Query must contain 1–4000 characters."})
            elif len(tasks) >= settings.max_batch_queries:
                await send({"type": "error", "request_id": request_id, "content": "Too many pending questions."})
            else:
                task = asyncio.create_task(process(query.strip(), request_id))
                tasks.add(task)
                task.add_done_callback(completed)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
