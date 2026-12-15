"""BUG-04: subscription quota learned mid-request must skip sibling legs of the same provider.

Formal CI version of repro case 04 in `docs/backend/ROUTING-REPRO-0.8.15.md`. Every exchange
runs in-process through the protocol bridge with `httpx.MockTransport`; no live provider is used.
"""
import asyncio
import sqlite3
import time
from contextlib import closing
from dataclasses import replace

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.snapshot_ram_cache import reset_snapshot_store
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.cache_pause import clear_pause_state
from app.atoms.L2_domain.routing_selector import simulate
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram
from tests.sdk.stream_recovery_fixture import response_frames


@pytest.fixture(autouse=True)
def isolate(monkeypatch, isolated_ram):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    clear_pause_state()
    reset_snapshot_store()
    yield
    clear_pause_state()
    reset_snapshot_store()


def leg(lid, pid, **options):
    ip = 34 if pid == 'P' else 35
    return dict(leg_id=lid, provider_id=pid, protocol='openai_responses',
                base_url=f'https://93.184.216.{ip}', **options)


def exchange(path, failure, *, legs=None, scripts=None):
    return OfflineExchange(path, scripts=scripts or [failure, response_frames(marker='OK', success=True)],
                           legs=legs or [leg('A1', 'P'), leg('A2', 'P'), leg('B', 'Q')])


def seed(path, providers, legs=(('A1', 'P'), ('A2', 'P'), ('B', 'Q'))):
    with transaction(path) as conn:
        for spec in providers:
            create_provider(conn, spec)
        for lid, pid in legs:
            create_leg(conn, {'id': lid, 'provider_id': pid, 'name': lid, 'model_id': 'gpt-5'})
            add_leg_credential(conn, lid, {'id': f'{lid}-c0', 'cred_type': 'api_key',
                                          'label': 'k', 'secret': f'sk-{lid}-synthetic'})


def provider_row(pid, billing_mode):
    ip = 34 if pid == 'P' else 35
    return dict(id=pid, name=f'Provider {pid}', prefix=pid, base_url=f'https://93.184.216.{ip}',
                protocol='openai_responses', auth_mode='api_key', billing_mode=billing_mode)


def subscription(ex):
    providers = dict(ex.snap.providers_by_id)
    providers['P'] = replace(providers['P'], billing_mode='subscription')
    ex.snap = replace(ex.snap, providers_by_id=providers)


def calls(res):
    return [a.leg_id for a in res.attempts if a.attempt_kind == 'upstream_call']


def quota_until(ex, pid='P'):
    with closing(sqlite3.connect(ex.db)) as conn:
        return conn.execute('SELECT quota_exhausted_until FROM providers WHERE id=?', (pid,)).fetchone()[0]


def locked_keys(ex):
    with closing(sqlite3.connect(ex.db)) as conn:
        return conn.execute(
            "SELECT id FROM leg_credentials WHERE status != 'active' OR cooldown_until > 0").fetchall()


def test_subscription_402_skips_sibling_legs_in_same_request(tmp_path, monkeypatch):
    ex = exchange(tmp_path, httpx.Response(402, text='quota exceeded'))
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', 'subscription'), provider_row('Q', 'topup')])
    subscription(ex)
    res, _wire = asyncio.run(ex.run())
    assert (res.status_code, calls(res)) == (200, ['A1', 'B'])
    assert quota_until(ex) > time.time()
    assert locked_keys(ex) == []
    assert [a.leg_id for a in res.attempts if a.attempt_kind == 'gate_blocked'] == []


def test_429_insufficient_quota_skips_sibling_legs(tmp_path, monkeypatch):
    failure = httpx.Response(429, json={'error': {'code': 'insufficient_quota', 'message': 'quota'}})
    ex = exchange(tmp_path, failure)
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', 'subscription'), provider_row('Q', 'topup')])
    subscription(ex)
    res, _wire = asyncio.run(ex.run())
    assert (res.status_code, calls(res)) == (200, ['A1', 'B'])
    assert quota_until(ex) > time.time()


@pytest.mark.parametrize('billing,failure,scripts', [
    ('subscription', httpx.Response(429, text='rate limited'), None),
    ('topup', httpx.Response(402, text='quota exceeded'), None),
], ids=['plain-429', 'topup-402'])
def test_non_subscription_quota_keeps_sibling_legs(tmp_path, monkeypatch, billing, failure, scripts):
    ex = exchange(tmp_path, failure, scripts=scripts or [
        failure, failure, response_frames(marker='OK', success=True)])
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', billing), provider_row('Q', 'topup')])
    if billing == 'subscription':
        subscription(ex)
    res, _wire = asyncio.run(ex.run())
    # Sibling legs of P stay eligible without a subscription-quota verdict.
    assert calls(res)[0] == 'A1' and 'A2' in calls(res), calls(res)
    assert quota_until(ex) == 0.0


def test_sole_subscription_provider_stops_without_extra_send(tmp_path, monkeypatch):
    ex = exchange(tmp_path, httpx.Response(402, text='quota exceeded'), legs=[leg('A1', 'P'), leg('A2', 'P')])
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', 'subscription')], legs=(('A1', 'P'), ('A2', 'P')))
    subscription(ex)
    res, _wire = asyncio.run(ex.run())
    assert calls(res) == ['A1']
    assert res.status_code != 200
    assert quota_until(ex) > time.time()


def test_simulation_agrees_with_execution(tmp_path, monkeypatch):
    ex = exchange(tmp_path, httpx.Response(402, text='quota exceeded'))
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    seed(ex.db, [provider_row('P', 'subscription'), provider_row('Q', 'topup')])
    subscription(ex)
    predicted = simulate(ex.snap, client_id=ex.cli.id, simulated_failures=[
        dict(leg_id='A1', status_code=402, body_text='quota exceeded')])
    assert predicted.leg_id == 'B'
