"""Unit tests for L3_protocol_bridge/codex_token_refresh."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
import pytest

from app.atoms.L0_foundation.crypto_aead import encrypt_secret
from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L3_protocol_bridge.codex_token_refresh import (
    adapt_codex_responses_wire,
    ensure_fresh_codex_token,
    is_codex_upstream,
    load_and_refresh_codex_cred,
    needs_refresh,
    save_codex_oauth_credential,
)
from app.atoms.L3_protocol_bridge.outbound_translator import translate_for_attempt


def _jwt(exp: float, acct: str = "acct-new") -> str:
    body = base64.urlsafe_b64encode(
        json.dumps({"email": "u@example.com", "exp": exp, "https://api.openai.com/auth": {"chatgpt_account_id": acct, "chatgpt_plan_type": "plus"}}).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    return f"eyJhbGciOiJSUzI1NiJ9.{body}.sig"


def test_needs_refresh_and_singleflight_refresh() -> None:
    assert needs_refresh(0.0, now=1000.0) is False
    assert needs_refresh(1200.0, now=1000.0, skew_s=300.0) is True
    assert needs_refresh(1500.0, now=1000.0, skew_s=300.0) is False

    calls = 0
    saved: list[dict] = []

    def _handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"access_token": "acc-fresh", "refresh_token": "ref-fresh", "id_token": _jwt(5000.0), "expires_in": 4000})

    cli = httpx.Client(transport=httpx.MockTransport(_handler))
    tok = ensure_fresh_codex_token(
        "cred-sf", "acc-old", "ref-old", 1100.0, now=1000.0, on_refreshed=saved.append, http_client=cli,
    )
    assert tok == "acc-fresh"
    assert calls == 1
    assert saved and saved[0]["account_id"] == "acct-new"


def test_adapt_codex_responses_wire_and_translate_for_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-codex-tr-secret")
    assert is_codex_upstream("https://chatgpt.com/backend-api/codex") is True
    payload, hdrs = adapt_codex_responses_wire(
        {"model": "gpt-5-codex", "input": [], "max_output_tokens": 1000, "instructions": ""},
        session_id="sess-1", account_id="acct-7", access_token="acc-xyz",
    )
    assert payload["store"] is False
    assert payload["stream"] is True
    assert "max_output_tokens" not in payload
    assert payload["instructions"]
    assert hdrs["originator"] == "codex_cli_rs"
    assert hdrs["ChatGPT-Account-ID"] == "acct-7"

    out = translate_for_attempt(
        original_payload={"model": "gpt-5-codex", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 500},
        src_proto="openai", up_proto="openai_responses",
        leg={"id": "L-codex", "model_id": "gpt-5-codex"},
        provider={"id": "p-codex", "base_url": "https://chatgpt.com/backend-api/codex", "protocol": "openai_responses", "auth_mode": "oauth"},
        cred={"id": "cr-1", "cred_type": "oauth", "secret_ciphertext": encrypt_secret("tok-codex"), "oauth_meta": {"provider": "chatgpt_codex", "account_id": "acct-8"}},
        session_id="sess-2", sidecar=None, aead_key="test-codex-tr-secret",
    )
    assert out.tx.payload["store"] is False
    assert out.tx.payload["stream"] is True
    assert "max_output_tokens" not in out.tx.payload
    assert out.headers["ChatGPT-Account-ID"] == "acct-8"
    assert out.headers["originator"] == "codex_cli_rs"


def test_save_and_load_refresh_codex_cred_in_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-codex-db-secret")
    db = tmp_path / "codex.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p-cx", "name": "Codex", "prefix": "CX", "base_url": "https://chatgpt.com/backend-api/codex", "protocol": "openai_responses", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "L-cx", "provider_id": "p-cx", "name": "GPT 5 Codex", "model_id": "gpt-5-codex"})
        cr = save_codex_oauth_credential(tx, "L-cx", {"access_token": "old-tok", "refresh_token": "rt-1", "expires_at": 100.0, "email": "u@example.com", "account_id": "acct-1", "plan_type": "plus"})

    cli = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"access_token": "new-tok", "refresh_token": "rt-2", "id_token": _jwt(9999999999.0, "acct-2"), "expires_in": 3600})))
    fresh, acct = load_and_refresh_codex_cred(db, cr["id"], http_client=cli)
    assert fresh == "new-tok"
    assert acct == "acct-2"


def test_aud01_06_rotation_persists_and_publishes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.atoms.L0_foundation.crypto_aead import decrypt_secret
    from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
    from app.atoms.L1_persistence.sqlite_tx import read_transaction
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "rotation-test-key")
    db = tmp_path / "rotation.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db))
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p", "name": "P", "prefix": "P", "base_url": "https://chatgpt.com/backend-api/codex", "protocol": "openai_responses", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "l", "provider_id": "p", "name": "L", "model_id": "gpt-5-codex"})
        cr = save_codex_oauth_credential(tx, "l", {"access_token": "old", "refresh_token": "old-ref", "expires_at": 1, "account_id": "acct-original"})
    store = SnapshotStore()
    snap = store.refresh_snapshot_from_db(db)
    stale = snap.credentials_by_id[cr["id"]]
    assert stale.oauth_meta["account_id"] == "acct-original"
    assert not stale.antigravity_config
    with pytest.raises(TypeError):
        stale.oauth_meta["account_id"] = "mutated"
    calls = []
    real_client = httpx.Client
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.content)
        assert len(calls) == 1
        return httpx.Response(200, json={"access_token": _jwt(9999999999), "refresh_token": "new-ref", "expires_in": 3600})
    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    from types import SimpleNamespace
    from app.atoms.L0_foundation.crypto_aead import redact_secrets
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import prepare_attempt_wire
    from app.atoms.L3_protocol_bridge.upstream_exec_types import ExecutionOptions
    known_secrets = []
    inbound = SimpleNamespace(original_payload={"messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai", session_id="s", route_stream_flag=None, reasoning_effort_override="")
    rb = SimpleNamespace(up_proto="openai_responses", capabilities=None)
    cand = SimpleNamespace(leg=snap.legs_by_id["l"], provider=snap.providers_by_id["p"])
    opts = ExecutionOptions(db_path=db, snapshot_store=store)
    def attempt():
        return prepare_attempt_wire(inbound=inbound, rb=rb, cand=cand, cred=stale,
            endpoint_path="/v1/chat/completions", media_payload=None, sc=None, opts=opts,
            secrets=known_secrets, warnings=[], eff_iid=f'l:{cr["id"]}')[0]
    first = attempt()
    wire_secret = first.headers["Authorization"].removeprefix("Bearer ")
    assert any(value == wire_secret for value in known_secrets), "Rotated wire token missing from redaction secrets"
    assert redact_secrets(f"Upstream rejected {wire_secret}", known_secrets=known_secrets) == "Upstream rejected [REDACTED]"
    from app.atoms.L0_foundation.log_correlation import bind_log_context, get_active_secrets
    from app.atoms.L3_protocol_bridge.upstream_attempt_io import sync_attempt_log_context
    from app.atoms.L3_protocol_bridge.log_event_codec import redact_nested_secrets
    with bind_log_context(attempt_no=1, active_secrets=("stale-context-only",)):
        with sync_attempt_log_context(1, known_secrets) as current:
            assert current.attempt_no == 1
            assert any(value == wire_secret for value in get_active_secrets())
            assert redact_nested_secrets({"message": f"Upstream rejected {wire_secret}"}) == {
                "message": "Upstream rejected [REDACTED]"}
        assert any(value == "stale-context-only" for value in get_active_secrets())
        with sync_attempt_log_context(2) as changed:
            assert changed.attempt_no == 2
            assert any(value == "stale-context-only" for value in get_active_secrets())
    second = attempt()
    assert first.headers["Authorization"] == second.headers["Authorization"]
    assert first.headers["ChatGPT-Account-ID"] == second.headers["ChatGPT-Account-ID"] == "acct-new"
    assert first.issuer_id == second.issuer_id == f'l:{cr["id"]}'
    assert first.cred_id == second.cred_id == cr["id"]
    assert len(calls) == 1
    fresh = store.get_current_snapshot().credentials_by_id[cr["id"]]
    assert decrypt_secret(fresh.oauth_refresh_ciphertext) == "new-ref"
    assert fresh.oauth_expires_at > 1000000000
    assert fresh.key_fingerprint == stale.key_fingerprint
    restarted = SnapshotStore().refresh_snapshot_from_db(db).credentials_by_id[cr["id"]]
    assert restarted.secret_ciphertext == fresh.secret_ciphertext
    with read_transaction(db) as rx:
        assert rx.execute("SELECT key_generation FROM leg_credentials WHERE id=?", (cr["id"],)).fetchone()[0] == stale.key_generation


def test_aud08_stale_concurrent_callers_share_generation() -> None:
    from concurrent.futures import ThreadPoolExecutor
    import threading
    barrier = threading.Barrier(2)
    calls = []
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json={"access_token": "new-concurrent", "refresh_token": "new-ref", "expires_in": 3600})
    with httpx.Client(transport=httpx.MockTransport(handler)) as cli:
        def worker():
            barrier.wait(timeout=3)
            return ensure_fresh_codex_token("aud08-concurrent", "old", "old-ref", 1, http_client=cli, now=100)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: worker(), range(2)))
    assert results == ["new-concurrent", "new-concurrent"]
    assert len(calls) == 1


def test_aud08_db_callers_reload_and_failure_releases_lock(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotStore
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "concurrent-db-key")
    db = tmp_path / "concurrent.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(tx, {"id": "p", "name": "P", "prefix": "P", "base_url": "https://example.test", "protocol": "openai_responses", "auth_mode": "oauth", "billing_mode": "subscription"})
        create_leg(tx, {"id": "l", "provider_id": "p", "name": "L", "model_id": "m"})
        cr = save_codex_oauth_credential(tx, "l", {"access_token": "old", "refresh_token": "old-ref", "expires_at": 1, "account_id": "stable-account"})
    calls = []
    barrier = threading.Barrier(2)
    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"access_token": "current", "refresh_token": "rotated", "expires_in": 3600})
    store = SnapshotStore()
    with httpx.Client(transport=httpx.MockTransport(handler)) as cli:
        def worker(_):
            barrier.wait(timeout=3)
            return load_and_refresh_codex_cred(db, cr["id"], http_client=cli, snapshot_store=store)
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = list(pool.map(worker, range(2)))
    assert result == [("current", "stable-account"), ("current", "stable-account")]
    assert len(calls) == 1
    assert store.get_current_snapshot().credentials_by_id[cr["id"]].oauth_expires_at > 1
    failed = []
    def flaky(req):
        failed.append(req)
        return httpx.Response(503 if len(failed) == 1 else 200,
            json={"access_token": "retry-ok", "refresh_token": "new", "expires_in": 3600})
    with httpx.Client(transport=httpx.MockTransport(flaky)) as cli:
        with pytest.raises(httpx.HTTPStatusError):
            ensure_fresh_codex_token("failure-retry", "old", "ref", 1, now=100, http_client=cli)
        assert ensure_fresh_codex_token("failure-retry", "old", "ref", 1, now=100, http_client=cli) == "retry-ok"


def test_aud08_different_credentials_refresh_independently():
    from concurrent.futures import ThreadPoolExecutor
    import threading
    concurrent_network = threading.Barrier(2)
    def handler(req):
        concurrent_network.wait(timeout=3)
        return httpx.Response(200, json={"access_token": "independent", "refresh_token": "rotated", "expires_in": 3600})
    with httpx.Client(transport=httpx.MockTransport(handler)) as cli:
        def worker(cred_id):
            return ensure_fresh_codex_token(cred_id, "old", "ref", 1, now=100, http_client=cli)
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(worker, ["independent-a", "independent-b"])) == ["independent", "independent"]
