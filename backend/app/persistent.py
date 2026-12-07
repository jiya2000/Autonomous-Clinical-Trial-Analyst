"""Durable LangGraph execution with leases and replay independent of sockets."""
import asyncio
import hashlib
import json
import time
from uuid import uuid4
import portalocker
from .config import settings


def profile_fingerprint():
    fields=['llm_model','vllm_url','llm_max_tokens','llm_structured_analysis','evidence_verification','evidence_max_tokens',
        'source_manifest_path','original_pdf_root','clinical_collection','qdrant_url','qdrant_path','embedding_model','reranker_model','retrieval_candidates','retrieval_top_k',
        'retrieval_strip_nct','retrieval_hybrid','retrieval_local_exact','retrieval_filter_noise']
    values={name:str(getattr(settings,name)) for name in fields}
    values['workflow_version']='evidence-runs-v6'
    return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()


def answer_event(state,run_id):
    return {'type':'answer','request_id':run_id,'content':state['final_answer'],
        'verification':state['verification'],'sources':state.get('sources',[]),'timings_ms':state.get('timings_ms',{})}


class PersistentExecution:
    def __init__(self,graph,slots,store):
        self.graph=graph;self.slots=slots;self.store=store;self.jobs={}

    async def create(self,query,run_id=None):
        return await asyncio.to_thread(self.store.create,query,profile_fingerprint(),run_id)

    async def start(self,run_id,token):
        await asyncio.to_thread(self.store.authorize,run_id,token)
        directory=self.store.path.parent/'run-locks-v5';directory.mkdir(parents=True,exist_ok=True)
        path=directory/(hashlib.sha256(run_id.encode()).hexdigest()+'.lock')
        lock=portalocker.Lock(str(path),mode='a+b',timeout=0)
        try:await asyncio.to_thread(lock.acquire)
        except portalocker.exceptions.LockException:return
        owner=str(uuid4())
        try:claimed=await asyncio.to_thread(self.store.claim,run_id,token,profile_fingerprint(),owner)
        except BaseException:
            lock.release();raise
        if claimed:
            task=asyncio.create_task(self.execute(run_id,token,owner,lock));self.jobs[run_id]=task
            def done(completed):
                lock.release()  # Also covers cancellation before execute() first runs.
                if self.jobs.get(run_id) is completed:self.jobs.pop(run_id,None)
                if not completed.cancelled():completed.exception()  # Consume unexpected storage errors.
            task.add_done_callback(done)
        else:lock.release()

    async def heartbeat(self,run_id,owner):
        while True:
            await asyncio.sleep(self.store.lease_seconds/3)
            if not await asyncio.to_thread(self.store.renew,run_id,owner):
                raise RuntimeError('Run lease lost')

    async def execute(self,run_id,token,owner,lock):
        heartbeat=asyncio.create_task(self.heartbeat(run_id,owner))
        try:
            async with self.slots:
                await asyncio.to_thread(self.store.event,run_id,owner,{'type':'status','status':'running'})
                config={'configurable':{'thread_id':run_id}}
                snapshot=await self.graph.aget_state(config)
                if snapshot.values and not snapshot.next and 'final_answer' in snapshot.values:
                    state=snapshot.values
                else:
                    row=await asyncio.to_thread(self.store.authorize,run_id,token)
                    initial=None if snapshot.values else {'query':row['query']}
                    async for mode,data in self.graph.astream(initial,config,stream_mode=['custom','updates'],durability='sync'):
                        if heartbeat.done():await heartbeat
                        if mode=='custom':await asyncio.to_thread(self.store.event,run_id,owner,data)
                    state=(await self.graph.aget_state(config)).values
                if 'final_answer' not in state:raise RuntimeError('Workflow completed without an answer')
                result=answer_event(state,run_id)
                status='review_required' if state['verification'].get('review_required') else 'completed'
                await asyncio.to_thread(self.store.finish,run_id,owner,status,result)
        except asyncio.CancelledError:
            await asyncio.to_thread(self.store.finish,run_id,owner,'interrupted')
            raise
        except Exception:
            await asyncio.to_thread(self.store.finish,run_id,owner,'failed',None,'Workflow failed; resume this run to retry its unfinished stage.')
        finally:
            heartbeat.cancel();await asyncio.gather(heartbeat,return_exceptions=True)
            lock.release()

    async def stream(self,query,run_id=None,token=None,after=0):
        if token is None:
            run_id,token=await self.create(query,run_id)
            yield {'type':'run','request_id':run_id,'run_token':token}
        else:
            row=await asyncio.to_thread(self.store.authorize,run_id,token)
            if query is not None and query!=row['query']:raise ValueError('Query differs from the saved run')
        await self.start(run_id,token)
        while True:
            events,row=await asyncio.to_thread(self.store.events,run_id,token,after)
            for event in events:
                after=event['event_id'];yield event
            if not events and row['status'] in ['completed','review_required','failed','interrupted']:break
            if not events and row['owner'] and (row['lease_until'] or 0)<time.time():
                await self.start(run_id,token)
            await asyncio.sleep(.1)

    async def delete(self,run_id,token):
        await asyncio.to_thread(self.store.authorize,run_id,token)
        # Hold the same execution lock so a stale process cannot race deletion.
        directory=self.store.path.parent/'run-locks-v5';directory.mkdir(parents=True,exist_ok=True)
        path=directory/(hashlib.sha256(run_id.encode()).hexdigest()+'.lock')
        lock=portalocker.Lock(str(path),mode='a+b',timeout=0)
        try:await asyncio.to_thread(lock.acquire)
        except portalocker.exceptions.LockException:
            from .runs import RunConflict
            raise RunConflict('Cannot delete an executing run')
        try:
            await asyncio.to_thread(self.store.begin_delete,run_id,token)
            await self.graph.checkpointer.setup()
            await self.graph.checkpointer.adelete_thread(run_id)
            await asyncio.to_thread(self.store.delete,run_id,token)
        finally:lock.release()

    async def close(self):
        jobs=list(self.jobs.values())
        for job in jobs:job.cancel()
        await asyncio.gather(*jobs,return_exceptions=True)
