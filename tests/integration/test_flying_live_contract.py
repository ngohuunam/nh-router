"""Committed live bundles survive hub serialization and match actual HTTP rows."""
from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.sse_event_hub import SseHub
from app.atoms.L4b_http.http_logs_dashboard import router


def test_commit_once_fanout_twice_and_http_snapshot_parity(tmp_path, monkeypatch):
    from app.atoms.L1_persistence.sqlite_log_writer import atom as writer_module

    db = tmp_path / 'fanout.db'
    monkeypatch.delenv('NH_ADMIN_TOKEN', raising=False)
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', 'isolated-live-contract-test-key')
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {
            'id': 'prov-live', 'name': 'Live provider', 'prefix': 'LIVE',
            'base_url': 'https://example.com', 'protocol': 'openai',
            'auth_mode': 'api_key', 'billing_mode': 'topup',
            'max_requests_per_turn': 120, 'allow_requests_per_turn': 104,
            'turn_limit_scope': 'session',
        }, now=1.0)
        create_leg(conn, {
            'id': 'LIVE-1', 'provider_id': 'prov-live', 'name': 'Live leg', 'model_id': 'model-live',
            'max_requests_per_turn': 9, 'allow_requests_per_turn': 7, 'turn_limit_scope': 'turn',
        }, now=1.0)
        record_request_log(conn, {
            'request_id': 'already-existed', 'session_id': 's-live', 'turn_id': 't-live',
            'session_source': 'header', 'turn_source': 'header', 'timestamp': 10.0,
            'provider_id': 'prov-live', 'leg_id': 'LIVE-1', 'input_tokens': 100,
            'cached_tokens': 80, 'output_tokens': 10, 'cost_vnd': 3.5,
        })
    builds = []
    original = writer_module.build_live_logged_events

    def build_once(*args, **kwargs):
        result = original(*args, **kwargs)
        builds.append(result)
        return result

    monkeypatch.setattr(writer_module, 'build_live_logged_events', build_once)
    hub = SseHub()

    async def run():
        streams = [hub.stream_events(), hub.stream_events()]
        for stream in streams:
            assert b'event: connected' in await anext(stream)
        writer = AsyncSqliteLogWriter(db)
        await writer.start()
        assert writer.enqueue_request_bundle({
            'request_id': 'new-completion', 'session_id': 's-live', 'turn_id': 't-live',
            'session_source': 'header', 'turn_source': 'header', 'timestamp': 20.0,
            'provider_id': 'prov-live', 'leg_id': 'LIVE-1', 'input_tokens': 50,
            'cached_tokens': 25, 'output_tokens': 5, 'cost_vnd': 1.5,
            'user_prompt': 'PRIVATE_PROMPT_MUST_NOT_BE_SENT',
        }, on_request_logged=lambda event: hub.broadcast(event['event'], event['data']))
        assert await writer.flush_and_close() == {'flushed': 1, 'dropped': 0}
        frames = [await asyncio.wait_for(anext(stream), 3) for stream in streams]
        for stream in streams:
            await stream.aclose()
        hub.close()
        assert frames[0] == frames[1]
        assert b'PRIVATE_PROMPT_MUST_NOT_BE_SENT' not in frames[0]
        assert frames[0].startswith(b'event: request_logged\n')
        return json.loads(frames[0].decode().split('\ndata: ', 1)[1].strip())

    data = asyncio.run(run())
    assert len(builds) == 1
    assert data['schema_version'] == 1
    assert data['prompt']['request_count'] == data['session']['request_count'] == 2
    assert data['prompt']['cost_vnd'] == data['session']['cost_vnd'] == 5.0
    assert data['request']['primary_limit']['allow'] == 7
    assert data['request']['primary_limit']['max'] == 9
    app = FastAPI()
    app.state.db_path = db
    app.include_router(router)
    with TestClient(app) as client:
        paths = ['/api/logs/requests/new-completion', '/api/logs/turns', '/api/logs/sessions']
        for key, path in zip(('request', 'prompt', 'session'), paths):
            response = client.get(path)
            assert response.status_code == 200
            body = response.json()
            row = body if key == 'request' else body['items'][0]
            for field in ('input_tokens', 'output_tokens', 'total_tokens', 'cached_tokens', 'cache_pct',
                          'cost_vnd', 'limit_usage'):
                assert data[key][field] == row[field]
