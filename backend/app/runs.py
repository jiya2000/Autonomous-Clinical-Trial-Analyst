"""Local run ownership, bounded history and token-protected event replay."""
from __future__ import annotations
from contextlib import contextmanager
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
from uuid import uuid4


class RunAccessError(ValueError):pass
class RunConflict(ValueError):pass
class RunCapacity(ValueError):pass


class RunStore:
    def __init__(self,path,max_runs=256,lease_seconds=30):
        self.path=Path(path);self.max_runs=max_runs;self.lease_seconds=lease_seconds
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connection() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS analyst_runs (
                id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, query TEXT NOT NULL,
                profile TEXT NOT NULL, status TEXT NOT NULL, owner TEXT, lease_until REAL,
                result TEXT, created REAL NOT NULL, updated REAL NOT NULL, review TEXT);
            CREATE TABLE IF NOT EXISTS analyst_events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, event TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS analyst_events_run ON analyst_events(run_id,seq);
            ''')
        self.path.chmod(0o600)

    @contextmanager
    def connection(self):
        db=sqlite3.connect(self.path,timeout=10);db.row_factory=sqlite3.Row
        try:yield db;db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()

    def create(self,query,profile,run_id=None):
        run_id=run_id or str(uuid4())
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',run_id):raise RunConflict('Invalid request ID')
        token=secrets.token_urlsafe(32);now=time.time()
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM analyst_runs WHERE id=?',(run_id,)).fetchone():
                raise RunConflict('Request ID already exists; use its run token to resume')
            if db.execute('SELECT COUNT(*) FROM analyst_runs').fetchone()[0]>=self.max_runs:
                raise RunCapacity('Run history is full; delete an owned inactive run before creating another')
            db.execute('INSERT INTO analyst_runs VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                (run_id,hashlib.sha256(token.encode()).hexdigest(),query,profile,'queued',None,None,None,now,now,None))
            self._event(db,run_id,{'type':'status','status':'queued','request_id':run_id})
        return run_id,token

    @staticmethod
    def _authorized(db,run_id,token):
        if not isinstance(run_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',run_id):
            raise RunAccessError('Run not found or invalid token')
        row=db.execute('SELECT * FROM analyst_runs WHERE id=?',(run_id,)).fetchone()
        if row is None or not isinstance(token,str) or len(token)>256 or not hmac.compare_digest(row['token_hash'],hashlib.sha256(token.encode()).hexdigest()):
            raise RunAccessError('Run not found or invalid token')
        return dict(row)

    def authorize(self,run_id,token):
        with self.connection() as db:return self._authorized(db,run_id,token)

    def claim(self,run_id,token,profile,owner):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE');row=self._authorized(db,run_id,token)
            if row is None:raise RunAccessError('Run not found or invalid token')
            if row['profile']!=profile:raise RunConflict('Run configuration changed; start a new run')
            if row['status']=='deleting':raise RunConflict('Run is being deleted')
            if row['status'] in ['completed','review_required']:return False
            if row['owner'] and (row['lease_until'] or 0)>time.time():return False
            db.execute('UPDATE analyst_runs SET owner=?,lease_until=?,status=?,updated=? WHERE id=?',
                (owner,time.time()+self.lease_seconds,'queued',time.time(),run_id))
            return True

    def renew(self,run_id,owner):
        with self.connection() as db:
            return db.execute('UPDATE analyst_runs SET lease_until=?,updated=? WHERE id=? AND owner=?',
                (time.time()+self.lease_seconds,time.time(),run_id,owner)).rowcount==1

    @staticmethod
    def _event(db,run_id,event):
        db.execute('INSERT INTO analyst_events(run_id,event) VALUES (?,?)',(run_id,json.dumps(event)))
        db.execute('DELETE FROM analyst_events WHERE run_id=? AND seq NOT IN '
            '(SELECT seq FROM analyst_events WHERE run_id=? ORDER BY seq DESC LIMIT 2000)',(run_id,run_id))

    def event(self,run_id,owner,event):
        with self.connection() as db:
            row=db.execute('SELECT owner FROM analyst_runs WHERE id=?',(run_id,)).fetchone()
            if not row or row['owner']!=owner:raise RunConflict('Run lease lost')
            self._event(db,run_id,{**event,'request_id':run_id})
            if event.get('type')=='status' and event.get('status')=='running':
                db.execute('UPDATE analyst_runs SET status=?,updated=? WHERE id=?',('running',time.time(),run_id))

    def finish(self,run_id,owner,status,result=None,error=None):
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM analyst_runs WHERE id=? AND owner=?',(run_id,owner)).fetchone():return
            if result:
                self._event(db,run_id,result)
                self._event(db,run_id,{'type':'done','request_id':run_id,'status':status})
            elif error:self._event(db,run_id,{'type':'error','request_id':run_id,'content':error})
            db.execute('UPDATE analyst_runs SET status=?,result=?,owner=NULL,lease_until=NULL,updated=? WHERE id=?',
                (status,json.dumps(result) if result else None,time.time(),run_id))

    def events(self,run_id,token,after=0):
        with self.connection() as db:
            db.execute('BEGIN')
            row=self._authorized(db,run_id,token)
            events=db.execute('SELECT seq,event FROM analyst_events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 200',
                (run_id,after)).fetchall()
        return [{**json.loads(e['event']),'event_id':e['seq']} for e in events],row

    def snapshot(self,run_id,token):
        row=self.authorize(run_id,token)
        return {'request_id':run_id,'query':row['query'],'status':row['status'],
            'lease_expired':bool(row['owner'] and (row['lease_until'] or 0)<time.time()),
            'result':json.loads(row['result']) if row['result'] else None,
            'review':json.loads(row['review']) if row['review'] else None,'created_at':row['created'],'updated_at':row['updated']}

    def review(self,run_id,token,decision,note):
        if decision not in ['acknowledge','reject']:raise RunConflict('Invalid review decision')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE');row=self._authorized(db,run_id,token)
            if row['status']!='review_required':raise RunConflict('Run is not awaiting review')
            review={'decision':decision,'note':note,'timestamp':time.time(),'overrides_answer':False}
            db.execute('UPDATE analyst_runs SET review=?,updated=? WHERE id=?',(json.dumps(review),time.time(),run_id))
        return review

    def begin_delete(self,run_id,token):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE');row=self._authorized(db,run_id,token)
            if row['owner'] and (row['lease_until'] or 0)>time.time():raise RunConflict('Cannot delete an active run')
            db.execute("UPDATE analyst_runs SET status='deleting' WHERE id=?",(run_id,))

    def delete(self,run_id,token):
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE');row=self._authorized(db,run_id,token)
            if row['owner'] and (row['lease_until'] or 0)>time.time():raise RunConflict('Cannot delete an active run')
            db.execute('DELETE FROM analyst_events WHERE run_id=?',(run_id,))
            db.execute('DELETE FROM analyst_runs WHERE id=?',(run_id,))
