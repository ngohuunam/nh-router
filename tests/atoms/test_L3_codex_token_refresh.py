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
        return httpx.Response(200, json={"access_token": "acc-fresh", "refresh_token": "ref-fresh", "id_token": _jwt(5000.0)})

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

    cli = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={"access_token": "new-tok", "refresh_token": "rt-2", "id_token": _jwt(9999999999.0, "acct-2")})))
    fresh, acct = load_and_refresh_codex_cred(db, cr["id"], http_client=cli)
    assert fresh == "new-tok"
    assert acct == "acct-2"
