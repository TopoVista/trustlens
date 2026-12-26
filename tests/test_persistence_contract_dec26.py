"""Local synthetic tests for the exact managed storage connection contract."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import pytest

BACKEND=Path(__file__).resolve().parents[1]/'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0,str(BACKEND))

from app.knowledge import db, user_storage
from app.api import routes


def test_postgres_timestamp_and_binary_rows_match_sqlite_wire_contract():
    row=db._PostgresRow(['created_at','score','data'],(datetime(2026,12,26,12,30,45,123456),42,b'abc'))
    assert row['created_at']==row[0]=='2026-12-26 12:30:45.123456'
    assert row['score']==row[1]==42
    assert row['data']==row[2]==b'abc'


def test_one_shared_initialization_under_concurrent_users_and_retry(monkeypatch):
    monkeypatch.setattr(db,'_PG_SCHEMA_READY',False)
    monkeypatch.setattr(db,'using_postgres',lambda:True)
    attempted=[]
    def initialize(path):
        attempted.append(path)
        if len(attempted)==1:raise RuntimeError('synthetic startup failure')
    monkeypatch.setattr(db,'_initialize_schema',initialize)
    with pytest.raises(RuntimeError):db.ensure_schema('ignored.db')
    assert db._PG_SCHEMA_READY is False
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(db.ensure_schema,[f'user-{i}.db' for i in range(24)]))
    assert attempted==[None,None]
    assert db._PG_SCHEMA_READY is True


def test_each_sqlite_partition_still_initializes(monkeypatch):
    monkeypatch.setattr(db,'using_postgres',lambda:False)
    seen=[]
    monkeypatch.setattr(db,'_initialize_schema',lambda path:seen.append(path))
    db.ensure_schema('owner-a.db');db.ensure_schema('owner-b.db')
    assert seen==['owner-a.db','owner-b.db']


def test_schema_initialization_always_closes_on_failure(monkeypatch):
    closed=[]
    monkeypatch.setattr(db,'get_db_connection',lambda _path:SimpleNamespace(close=lambda:closed.append(True)))
    def fail(_conn):raise RuntimeError('synthetic ddl failure')
    monkeypatch.setattr(db,'_apply_schema',fail)
    with pytest.raises(RuntimeError):db._initialize_schema(None)
    assert closed==[True]


def test_configured_postgres_connect_failure_is_sanitized_and_no_fallback(monkeypatch,tmp_path):
    class OperationalError(Exception):pass
    def fail(*_a,**_kw):raise OperationalError('synthetic credential value')
    monkeypatch.setitem(sys.modules,'psycopg',SimpleNamespace(connect=fail,OperationalError=OperationalError))
    monkeypatch.setenv('DATABASE_URL','postgresql://synthetic.invalid/test')
    local=tmp_path/'must-not-exist.db'
    with pytest.raises(db.WorkspaceStorageUnavailable,match='temporarily unavailable') as exc:
        db.get_db_connection(str(local))
    assert 'synthetic credential value' not in str(exc.value)
    assert not local.exists()


def test_commit_error_closes_without_replaying_write(monkeypatch):
    class OperationalError(Exception):pass
    monkeypatch.setitem(sys.modules,'psycopg',SimpleNamespace(OperationalError=OperationalError))
    calls=[]
    def commit():
        calls.append('commit')
        raise OperationalError('synthetic private error')
    raw=SimpleNamespace(commit=commit,rollback=lambda:calls.append('rollback'),close=lambda:calls.append('close'))
    with pytest.raises(db.WorkspaceStorageUnavailable):
        with db._PostgresConnection(raw):pass
    assert calls==['commit','close']


def test_readiness_in_postgres_uses_database_not_sqlite_or_ddl(monkeypatch,tmp_path):
    seen=[]
    fake=SimpleNamespace(execute=lambda query:seen.append(query) or SimpleNamespace(fetchone=lambda:None), close=lambda:seen.append('close'))
    monkeypatch.setattr(db,'using_postgres',lambda:True)
    monkeypatch.setattr(db,'DEFAULT_DB_PATH',tmp_path/'missing.db')
    monkeypatch.setattr(db,'get_db_connection',lambda:fake)
    monkeypatch.setattr(db,'ensure_schema',lambda *_:pytest.fail('readiness must not perform DDL'))
    result=routes.readiness_check()
    assert result.status_code==200
    assert json.loads(result.body)=={'status':'ready','version':'2.0.0','database':True,'storage_backend':'postgres'}
    assert seen==['SELECT id FROM workspaces LIMIT 1','close']


def test_readiness_degraded_storage_without_creating_sqlite(monkeypatch,tmp_path):
    monkeypatch.setattr(db,'using_postgres',lambda:False)
    monkeypatch.setattr(db,'DEFAULT_DB_PATH',tmp_path/'missing.db')
    monkeypatch.delenv('TRUSTLENS_DB_PATH',raising=False)
    monkeypatch.setattr(db,'get_db_connection',lambda:pytest.fail('must not create local file'))
    result=routes.readiness_check()
    assert result.status_code==503 and json.loads(result.body)['storage_backend']=='sqlite'
    assert not db.DEFAULT_DB_PATH.exists()


def test_postgres_storage_stats_are_owner_scoped_and_do_not_claim_measured_bytes(monkeypatch):
    seen=[]
    monkeypatch.setattr(user_storage,'using_postgres',lambda:True)
    monkeypatch.setattr(user_storage,'init_knowledge_schema',lambda:seen.append('initialized'))
    fake=SimpleNamespace(list_workspaces=lambda owner_user_id:seen.append(owner_user_id) or [{'id':'a'}],get_knowledge_health=lambda _: {'documents':2,'claims':3})
    monkeypatch.setattr(user_storage,'KnowledgeRepository',lambda:fake)
    stats=user_storage.get_user_storage_stats('synthetic_owner')
    assert seen==['initialized','synthetic_owner']
    assert stats['storage_path']=='Managed Postgres (durable)' and stats['durable'] is True
    assert stats['byte_metrics_available'] is False and stats['document_count']==2


def test_postgres_context_does_not_create_local_partition(monkeypatch):
    seen=[]
    monkeypatch.setattr(user_storage,'using_postgres',lambda:True)
    monkeypatch.setattr(user_storage,'get_user_storage_dir',lambda _:pytest.fail('no local partition'))
    monkeypatch.setattr(user_storage,'get_user_db_path',lambda _:pytest.fail('no local path'))
    monkeypatch.setattr(user_storage,'init_knowledge_schema',lambda path:seen.append(path))
    monkeypatch.setattr(user_storage,'KnowledgeRepository',lambda db_path:SimpleNamespace(ensure_default_workspace=lambda owner_user_id:seen.append(owner_user_id)))
    ctx=user_storage.UserKnowledgeContext('synthetic_owner')
    assert ctx.storage_dir is None and ctx.db_path is None
    assert seen==[None,'synthetic_owner']
