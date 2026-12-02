"""Unit tests for L3_protocol_bridge/codex_oauth_flow."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.atoms.L3_protocol_bridge.codex_oauth_flow import (
    CodexOAuthManager,
    build_authorize_url,
    generate_pkce_pair,
    import_codex_auth_file,
    parse_jwt_claims,
)


def _fake_jwt(payload: dict[str, Any]) -> str:
    hdr = base64.urlsafe_b64encode(b'{"alg":"RS256","typ":"JWT"}').rstrip(b"=").decode("ascii")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).rstrip(b"=").decode("ascii")
    return f"{hdr}.{body}.sig"


def test_pkce_authorize_url_and_jwt_claims() -> None:
    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 40
    assert "=" not in challenge
    url = build_authorize_url("st-123", challenge)
    assert "client_id=app_EMoamEEZ73f0CkXaXp7hrann" in url
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A1455%2Fauth%2Fcallback" in url
    assert f"code_challenge={challenge}" in url

    tok = _fake_jwt({
        "email": "dev@example.com",
        "sub": "user-1",
        "exp": 1800000000,
        "https://api.openai.com/auth": {"chatgpt_account_id": "acct-99", "chatgpt_plan_type": "plus"},
    })
    claims = parse_jwt_claims(tok)
    assert claims == {
        "chatgpt_account_id": "acct-99", "plan_type": "plus", "email": "dev@example.com", "sub": "user-1", "exp": 1800000000.0,
    }


def test_import_codex_auth_file_valid_and_security_guards(tmp_path: Path) -> None:
    id_tok = _fake_jwt({
        "email": "pro@example.com", "exp": 1900000000,
        "https://api.openai.com/auth": {"chatgpt_account_id": "acct-pro", "chatgpt_plan_type": "pro"},
    })
    auth_f = tmp_path / "auth.json"
    auth_f.write_text(json.dumps({"tokens": {"access_token": "acc-1", "refresh_token": "ref-1", "id_token": id_tok}}), encoding="utf-8")
    parsed = import_codex_auth_file(auth_f)
    assert parsed["access_token"] == "acc-1"
    assert parsed["refresh_token"] == "ref-1"
    assert parsed["account_id"] == "acct-pro"
    assert parsed["plan_type"] == "pro"
    assert parsed["provider"] == "chatgpt_codex"

    big_f = tmp_path / "big.json"
    big_f.write_bytes(b"{" + b" " * 1_050_000 + b"}")
    with pytest.raises(ValueError, match="1 MiB"):
        import_codex_auth_file(big_f)

    sym_f = tmp_path / "sym.json"
    try:
        os.symlink(auth_f, sym_f)
    except OSError:
        return
    with pytest.raises(ValueError, match="Symlink"):
        import_codex_auth_file(sym_f)


def test_codex_oauth_manager_pkce_state_callback_and_cancel() -> None:
    mgr = CodexOAuthManager()
    id_tok = _fake_jwt({
        "email": "free@example.com", "exp": 1900000000,
        "https://api.openai.com/auth": {"chatgpt_account_id": "acct-free", "chatgpt_plan_type": "free"},
    })

    def _handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "secret-acc", "refresh_token": "secret-ref", "id_token": id_tok})

    cli = httpx.Client(transport=httpx.MockTransport(_handler))
    st = mgr.start("L-codex", bind_server=False)
    assert st["status"] == "pending" and st["active"] is True
    assert "secret-acc" not in json.dumps(mgr.status())
    from urllib.parse import parse_qs, urlparse

    state_val = parse_qs(urlparse(st["authorize_url"]).query)["state"][0]
    done = mgr.handle_callback("auth-code-1", state_val, http_client=cli, on_complete=lambda _t: "cred-1")
    assert done["status"] == "completed"
    assert done["cred_id"] == "cred-1"
    assert done["account_id"] == "acct-free"
    assert "secret-acc" not in json.dumps(mgr.status())

    mgr.start("L-codex", bind_server=False)
    cancelled = mgr.cancel()
    assert cancelled["status"] == "cancelled" and cancelled["active"] is False
