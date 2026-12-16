"""Committed owner digests, request-local staging, and compatible replay imports."""
from hashlib import sha256

import pytest
from protocol_bridge.sidecar import encode_sidecar_payload

from app.atoms.L3_protocol_bridge.replay_route import AttemptStore as ReexportedStore
from app.atoms.L3_protocol_bridge.replay_store import AttemptStore, digest_id


class RecordingStore:
    def __init__(self):
        self.values = {}
        self.writes = []
        self.deletes = []
        self.commits = 0

    def get_bytes(self, key):
        return self.values.get(key)

    def set_bytes(self, key, data, ttl_s=3600.0):
        self.values[key] = data
        self.writes.append((key, data, ttl_s))

    def delete(self, key):
        self.values.pop(key, None)
        self.deletes.append(key)

    def commit_response(self):
        self.commits += 1


@pytest.fixture(autouse=True)
def replay_policy(monkeypatch):
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'enabled')


def record(issuer='issuer-a', details=None):
    return encode_sidecar_payload({'issuer_id': issuer, 'reasoning_details': details if details is not None else [
        {'format': 'openai-responses-v1', 'data': 'synthetic-cipher'},
    ]})


def test_digest_and_legacy_import_remain_compatible():
    assert ReexportedStore is AttemptStore
    for value in ('', 'issuer-a', 'client\0session', '\ud800'):
        assert digest_id(value) == sha256(value.encode('utf-8', 'surrogatepass')).hexdigest()


@pytest.mark.parametrize('client', ['enabled', 'disabled'])
def test_owner_is_staged_then_committed_with_ttl_and_scope(client):
    store = RecordingStore()
    attempt = AttemptStore(store, client, 'session-a')
    blob = record()
    attempt.set_bytes('response', blob, ttl_s=17.0)
    owner_key = attempt.scope + digest_id('synthetic-cipher')
    owner = digest_id('issuer-a').encode()
    assert attempt.get_bytes('response') == blob and attempt.owner('synthetic-cipher') == owner
    assert store.values == {} and store.writes == []
    assert 'synthetic-cipher' not in owner_key and b'issuer-a' not in attempt.pending[owner_key][0]
    attempt.commit_response()
    assert store.values == {'response': blob, owner_key: owner}
    assert store.writes == [('response', blob, 17.0), (owner_key, owner, 17.0)]
    assert not attempt.pending and store.commits == 1
    assert AttemptStore(store, client, 'session-a').owner('synthetic-cipher') == owner
    assert AttemptStore(store, client, 'session-b').owner('synthetic-cipher') is None
    assert AttemptStore(store, 'other-client', 'session-a').owner('synthetic-cipher') is None


def test_failed_attempt_can_discard_uncommitted_sidecar_and_owner():
    store = RecordingStore()
    attempt = AttemptStore(store, 'enabled', 'session-a')
    attempt.set_bytes('response', record())
    attempt.pending.clear()
    attempt.commit_response()
    assert attempt.get_bytes('response') is None and attempt.owner('synthetic-cipher') is None
    assert store.values == {} and store.writes == []


@pytest.mark.parametrize('client,isolated', [('enabled', True), ('disabled', False)])
def test_sdk_invalidation_is_staged_only_for_replay_clients(client, isolated):
    store = RecordingStore()
    store.values['response'] = b'committed'
    attempt = AttemptStore(store, client, 'session-a')
    attempt.set_bytes('response', b'uncommitted')
    attempt.delete('response')
    assert attempt.get_bytes('response') is None
    assert store.values == ({'response': b'committed'} if isolated else {})
    assert store.deletes == ([] if isolated else ['response'])
    attempt.commit_response()
    assert store.values == {} and store.deletes == ['response'] and not attempt.pending


@pytest.mark.parametrize('blob', [
    b'invalid-sidecar', record(issuer=''), record(issuer=123),
    record(details=[{'format': 'other-format', 'data': 'synthetic-cipher'}]),
    record(details=[{'format': 'openai-responses-v1', 'data': ''}]),
    record(details=[{'format': 'openai-responses-v1', 'data': 123}]),
    record(details=[None]), encode_sidecar_payload({'issuer_id': 'issuer-a', 'reasoning_details': {}}),
])
def test_unrecognized_records_do_not_invent_owner_evidence(blob):
    store = RecordingStore()
    attempt = AttemptStore(store, 'enabled', 'session-a')
    attempt.set_bytes('response', blob)
    assert attempt.pending == {'response': (blob, 3600.0)}
    assert attempt.owner('synthetic-cipher') is None
    attempt.commit_response()
    assert store.values == {'response': blob}
