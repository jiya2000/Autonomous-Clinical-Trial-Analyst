"""Bounded concurrency shared by HTTP and WebSocket requests."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import time
from uuid import uuid4


class WorkflowRunner:
    def __init__(self, graph, concurrency: int, store=None):
        self.graph = graph
        self.slots = asyncio.Semaphore(concurrency)
        from .persistent import PersistentExecution
        self.persistent = PersistentExecution(graph,self.slots,store) if store else None

    async def stream(self, query: str | None, request_id: str | None = None, *, run_token=None, after_event_id=0) -> AsyncIterator[dict]:
        if self.persistent:
            async for event in self.persistent.stream(query,request_id,run_token,after_event_id):yield event
            return
        request_id = request_id or str(uuid4())
        yield {"type": "status", "status": "queued", "request_id": request_id}
        async with self.slots:
            started = time.perf_counter()
            yield {"type": "status", "status": "running", "request_id": request_id}
            async for mode, data in self.graph.astream({"query": query}, stream_mode=["custom", "updates"]):
                if mode == "custom":
                    yield {**data, "request_id": request_id}
                elif "VerificationAgent" in data:
                    result = data["VerificationAgent"]
                    yield {"type": "answer", "request_id": request_id,
                        "content": result["final_answer"], "verification": result["verification"],
                        "sources": result.get("sources", []),
                        "timings_ms": result["timings_ms"]}
            yield {"type": "done", "request_id": request_id,
                "duration_ms": (time.perf_counter() - started) * 1000}

    async def run(self, query: str) -> dict:
        answer = None
        handle = {}
        async for event in self.stream(query):
            if event["type"] == "run":
                handle = {"request_id": event["request_id"], "run_token": event["run_token"]}
            if event["type"] == "error":
                answer = event
            if event["type"] == "answer":
                answer = event
        if answer is None:
            raise RuntimeError("Workflow completed without an answer")
        return {**answer, **handle}

    async def close(self):
        if self.persistent:await self.persistent.close()

    async def batch(self, queries: list[str], *, concurrent: bool = True) -> list[dict]:
        async def one(query):
            try:
                return await self.run(query)
            except Exception as exc:
                return {"type": "error", "content": str(exc)}
        if concurrent:
            return await asyncio.gather(*(one(q) for q in queries))
        return [await one(q) for q in queries]
