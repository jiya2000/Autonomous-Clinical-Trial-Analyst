"""A persistent project-wide page cap, not an account billing balance.

Reservations are committed before upload. Failed/uncertain submissions stay
charged to this ledger; it never resets or retries them automatically.
"""
from __future__ import annotations
from contextlib import contextmanager
from pathlib import Path
import sqlite3


class CloudBudgetExceeded(RuntimeError):
    pass


class CloudPageBudget:
    def __init__(self, path: Path | str, limit: int, max_document_pages: int):
        if not 0 <= limit <= 20 or not 1 <= max_document_pages <= 10:
            raise ValueError('Invalid cloud page budget')
        self.path = Path(path)
        self.limit = limit
        self.max_document_pages = max_document_pages

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=30)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS parses (digest TEXT PRIMARY KEY, pages INTEGER NOT NULL, status TEXT NOT NULL, content TEXT)')
            yield db
        finally:
            db.close()

    def reserve(self, digest: str, pages: int) -> str | None:
        if pages < 1 or pages > self.max_document_pages:
            raise CloudBudgetExceeded('Document exceeds the per-document cloud page limit')
        with self.connection() as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT status, content FROM parses WHERE digest=?', (digest,)).fetchone()
            if old:
                if old[0] == 'completed':
                    db.rollback()
                    return old[1]
                raise CloudBudgetExceeded('This document was already submitted or failed; automatic resubmission is disabled')
            used = db.execute('SELECT COALESCE(SUM(pages), 0) FROM parses').fetchone()[0]
            if used + pages > self.limit:
                raise CloudBudgetExceeded('Project cloud page budget exhausted or disabled; use local parsing')
            db.execute('INSERT INTO parses VALUES (?, ?, ?, NULL)', (digest, pages, 'reserved'))
            db.commit()
        return None

    def finish(self, digest: str, content: str | None):
        with self.connection() as db:
            db.execute('UPDATE parses SET status=?, content=? WHERE digest=?',
                       ('completed' if content else 'failed', content, digest))
            db.commit()

    def usage(self) -> dict:
        with self.connection() as db:
            used, documents = db.execute('SELECT COALESCE(SUM(pages), 0), COUNT(*) FROM parses').fetchone()
        return {'page_limit': self.limit, 'reserved_pages': used, 'documents_submitted': documents,
                'remaining_project_pages': max(0, self.limit - used),
                'scope': 'This project only; not the account credit balance. Failures remain reserved.'}


def single_upload_guard():
    """Stop SDK retries from issuing duplicate POSTs after uncertain failures."""
    submitted = False
    async def guard(request):
        nonlocal submitted
        if request.method == 'POST':
            if submitted:
                raise CloudBudgetExceeded('Automatic cloud upload retry blocked to prevent duplicate submissions')
            submitted = True
    return guard
