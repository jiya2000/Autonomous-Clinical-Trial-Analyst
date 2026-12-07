from fastapi.testclient import TestClient
from pydantic import SecretStr
from app.main import app
from app.config import settings


def test_remote_without_configured_key_cannot_fill_history():
    with TestClient(app,client=('203.0.113.10',50000)) as client:
        assert client.post('/runs',json={'query':'question'}).status_code==403
        assert client.post('/analyze/batch',json={'queries':['q']}).status_code==403
        with client.websocket_connect('/ws/chat/remote') as ws:
            ws.send_json({'query':'q','request_id':'blocked'})
            assert ws.receive_json()['type']=='error'
        with app.state.run_store.connection() as db:
            assert db.execute('SELECT COUNT(*) FROM analyst_runs').fetchone()[0]==0


def test_configured_key_and_run_ownership_are_separate(monkeypatch):
    monkeypatch.setattr(settings,'api_access_key',SecretStr('fixture-access-key'))
    with TestClient(app,client=('203.0.113.10',50000)) as client:
        assert client.post('/runs',json={'query':'q'}).status_code==401
        assert client.post('/runs',headers={'X-Analyst-Key':'wrong'},json={'query':'q'}).status_code==401
        result=client.post('/runs',headers={'X-Analyst-Key':'fixture-access-key'},json={'query':'q'})
        assert result.status_code==201
        run_id,token=result.json()['request_id'],result.json()['run_token']
        assert client.get('/runs/'+run_id,headers={'Authorization':'Bearer fixture-access-key'}).status_code==404
        assert client.get('/runs/'+run_id,headers={'Authorization':'Bearer '+token}).status_code==200
        assert client.delete('/runs/'+run_id,headers={'Authorization':'Bearer '+token}).status_code==200


def test_localhost_still_requires_key_when_configured(monkeypatch):
    monkeypatch.setattr(settings,'api_access_key',SecretStr('fixture-access-key'))
    with TestClient(app,client=('127.0.0.1',50000)) as client:
        assert client.post('/runs',json={'query':'q'}).status_code==401


def test_new_websocket_query_accepts_configured_key(monkeypatch):
    from app import agents
    monkeypatch.setattr(settings,'api_access_key',SecretStr('fixture-access-key'))
    monkeypatch.setattr(agents,'retrieve',lambda _:[])
    with TestClient(app,client=('203.0.113.10',50000)) as client:
        with client.websocket_connect('/ws/chat/admitted') as ws:
            ws.send_json({'query':'no matching evidence','request_id':'admitted','access_key':'fixture-access-key'})
            event=ws.receive_json()
            assert event['type']=='run' and event['request_id']=='admitted'
            token=event['run_token']
            while ws.receive_json()['type']!='done':pass
        assert client.delete('/runs/admitted',headers={'Authorization':'Bearer '+token}).status_code==200
