from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
import hmac
import ipaddress
from uuid import uuid4
from fastapi import Header, Request, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from .agents import build_workflow
from .config import settings
from .workflows import WorkflowRunner
from .runs import RunStore, RunAccessError, RunConflict, RunCapacity

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import aiosqlite
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    store=RunStore(settings.workflow_db_path,settings.workflow_max_runs,settings.workflow_lease_seconds)
    async with aiosqlite.connect(str(settings.workflow_db_path)) as connection:
        saver=AsyncSqliteSaver(connection,serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
        await saver.setup()
        graph=build_workflow().compile(checkpointer=saver)
        app.state.run_store=store
        app.state.runner=WorkflowRunner(graph,settings.workflow_concurrency,store)
        try:yield
        finally:await app.state.runner.close()



app = FastAPI(title="Autonomous Clinical Trial Analyst", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
    allow_credentials=False, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "Authorization", "X-Analyst-Key"])


class BatchRequest(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=settings.max_batch_queries)


class NewRun(BaseModel):
    query: str = Field(min_length=1,max_length=4000)


class ReviewRequest(BaseModel):
    decision: str = Field(pattern='^(acknowledge|reject)$')
    note: str = Field(max_length=2000)


def token_from(authorization):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401,'A run token is required')
    return authorization[7:]


def run_error(exc):
    code=404 if isinstance(exc,RunAccessError) else 429 if isinstance(exc,RunCapacity) else 409
    return HTTPException(code,str(exc))


def authorize_creation(peer, provided):
    """Run capabilities protect ownership; admission protects shared compute/history."""
    expected=settings.api_access_key.get_secret_value() if settings.api_access_key else ''
    if expected:
        if not isinstance(provided,str) or not hmac.compare_digest(provided.encode(),expected.encode()):
            raise HTTPException(401,'A valid server access key is required')
    else:
        try:local=ipaddress.ip_address(peer or '').is_loopback
        except ValueError:local=False
        if not local:raise HTTPException(403,'Remote run creation requires a configured API_ACCESS_KEY')


@app.post('/runs',status_code=201)
async def create_run(body: NewRun, request: Request, x_analyst_key: str | None=Header(default=None)):
    authorize_creation(request.client.host if request.client else None,x_analyst_key)
    if not body.query.strip():raise HTTPException(422,'Query cannot be blank')
    try:
        run_id,token=await app.state.runner.persistent.create(body.query.strip())
        return {'request_id':run_id,'run_token':token,'status':'queued'}
    except (RunAccessError,RunConflict,RunCapacity) as exc:raise run_error(exc)


@app.get('/runs/{run_id}')
async def get_run(run_id: str,authorization: str | None=Header(default=None)):
    try:return await asyncio.to_thread(app.state.run_store.snapshot,run_id,token_from(authorization))
    except (RunAccessError,RunConflict) as exc:raise run_error(exc)


@app.post('/runs/{run_id}/resume',status_code=202)
async def resume_run(run_id: str,authorization: str | None=Header(default=None)):
    try:
        token=token_from(authorization)
        await app.state.runner.persistent.start(run_id,token)
        return await asyncio.to_thread(app.state.run_store.snapshot,run_id,token)
    except (RunAccessError,RunConflict) as exc:raise run_error(exc)


@app.post('/runs/{run_id}/review')
async def review_run(run_id: str,body: ReviewRequest,authorization: str | None=Header(default=None)):
    try:return await asyncio.to_thread(app.state.run_store.review,run_id,token_from(authorization),body.decision,body.note)
    except (RunAccessError,RunConflict) as exc:raise run_error(exc)


@app.delete('/runs/{run_id}')
async def delete_run(run_id: str,authorization: str | None=Header(default=None)):
    try:
        await app.state.runner.persistent.delete(run_id,token_from(authorization))
        return {'deleted':True}
    except (RunAccessError,RunConflict) as exc:raise run_error(exc)


@app.get("/health")
async def health_check() -> dict:
    return {"status": "ok", "agents": 3, "workflow_concurrency": settings.workflow_concurrency}


@app.post("/analyze/batch")
async def analyze_batch(body: BatchRequest, request: Request, x_analyst_key: str | None=Header(default=None)) -> dict:
    authorize_creation(request.client.host if request.client else None,x_analyst_key)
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

    async def process(query, request_id, run_token=None, after=0):
        try:
            async for event in app.state.runner.stream(query, request_id,run_token=run_token,after_event_id=after):
                await send(event)
        except (RunAccessError,RunConflict,RunCapacity) as exc:
            await send({'type':'error','request_id':request_id,'content':str(exc)})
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
            run_id = data.get('run_id')
            run_token = data.get('run_token')
            after = data.get('after_event_id',0)
            if type(after) is not int or after<0:
                await send({'type':'error','content':'Invalid event cursor'});continue
            if run_id is not None:
                try:
                    row=await asyncio.to_thread(app.state.run_store.authorize,run_id,run_token)
                    query=row['query']
                except (RunAccessError,TypeError):
                    await send({'type':'error','request_id':run_id,'content':'Run not found or invalid token'});continue
            if run_id is None:
                try:authorize_creation(websocket.client.host if websocket.client else None,data.get('access_key'))
                except HTTPException as exc:
                    await send({'type':'error','request_id':data.get('request_id'),'content':exc.detail});continue
            request_id = run_id or data.get("request_id")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
                request_id = str(uuid4())
            if not isinstance(query, str) or not query.strip() or len(query) > 4000:
                await send({"type": "error", "request_id": request_id, "content": "Query must contain 1–4000 characters."})
            elif len(tasks) >= settings.max_batch_queries:
                await send({"type": "error", "request_id": request_id, "content": "Too many pending questions."})
            else:
                task = asyncio.create_task(process(query.strip(), request_id,run_token if run_id else None,after))
                tasks.add(task)
                task.add_done_callback(completed)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
