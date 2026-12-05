import pytest
from app.config import settings

@pytest.fixture(autouse=True)
def isolated_run_db(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, 'workflow_db_path', tmp_path/'runs.sqlite3')
