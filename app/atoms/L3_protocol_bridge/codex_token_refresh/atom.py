"""[ATOM] L3_protocol_bridge/codex_token_refresh — Per-credential singleflight Codex token refresh and upstream wire adapter
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: owner | Inputs: SnapshotCredential, Responses payload -> Outputs: fresh access token, Codex-normalized wire
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from typing import Any

import httpx

from app.atoms.L0_foundation.crypto_aead import decrypt_secret, encrypt_secret, fingerprint_secret
from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential, get_credential_secret_for_runtime
from app.atoms.L1_persistence.repo_row_codec import bump_catalog_revision
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L3_protocol_bridge.codex_oauth_flow import (
    CODEX_CLIENT_ID,
    CODEX_ORIGINATOR,
    CODEX_TOKEN_URL,
    CODEX_USER_AGENT,
    normalize_oauth_token_payload,
)

_LOCKS_GUARD = threading.Lock()
_CRED_LOCKS: dict[str, threading.Lock] = {}
_REFRESHED: OrderedDict[tuple[str, str, str, float], dict[str, Any]] = OrderedDict()


def _get_cred_lock(cred_id: str) -> threading.Lock:
    key = str(cred_id or "default")
    with _LOCKS_GUARD:
        lk = _CRED_LOCKS.get(key)
        if lk is None:
            lk = threading.Lock()
            _CRED_LOCKS[key] = lk
        return lk


def is_codex_upstream(
    base_url: str, cred_type: str = "", oauth_meta: Mapping[str, Any] | None = None,
) -> bool:
    url = str(base_url or "").lower()
    if "chatgpt.com/backend-api/codex" in url:
        return True
    meta = oauth_meta if isinstance(oauth_meta, Mapping) else {}
    return str(cred_type or "") == "oauth" and str(meta.get("provider") or "") == "chatgpt_codex"


def needs_refresh(oauth_expires_at: float, *, now: float | None = None, skew_s: float = 300.0) -> bool:
    exp = float(oauth_expires_at or 0.0)
    if exp <= 0.0:
        return False
    ts = float(now if now is not None else time.time())
    return exp <= (ts + skew_s)


def refresh_codex_tokens(
    refresh_token: str, *, http_client: httpx.Client | None = None, now: float | None = None,
) -> dict[str, Any]:
    rtok = str(refresh_token or "").strip()
    if not rtok:
        raise ValueError("Missing refresh_token for Codex OAuth refresh")
    form = {"grant_type": "refresh_token", "client_id": CODEX_CLIENT_ID, "refresh_token": rtok}
    own = http_client is None
    cli = http_client or httpx.Client(timeout=20.0)
    try:
        resp = cli.post(CODEX_TOKEN_URL, data=form, headers={"User-Agent": CODEX_USER_AGENT})
        resp.raise_for_status()
        return normalize_oauth_token_payload(resp.json(), fallback_refresh=rtok, now=now)
    finally:
        if own:
            cli.close()


def ensure_fresh_codex_token(
    cred_id: str,
    access_token: str,
    refresh_token: str,
    expires_at: float,
    *,
    on_refreshed: Callable[[dict[str, Any]], None] | None = None,
    http_client: httpx.Client | None = None,
    now: float | None = None,
    skew_s: float = 300.0,
) -> str:
    if not needs_refresh(expires_at, now=now, skew_s=skew_s) or not str(refresh_token or "").strip():
        return access_token
    key = (cred_id, fingerprint_secret(access_token), fingerprint_secret(refresh_token), float(expires_at))
    with _get_cred_lock(cred_id):
        with _LOCKS_GUARD:
            previous = _REFRESHED.get(key)
        if previous is not None and not needs_refresh(previous["expires_at"], now=now, skew_s=skew_s):
            return str(previous["access_token"])
        current_refresh = str(previous["refresh_token"]) if previous else refresh_token
        refreshed = refresh_codex_tokens(current_refresh, http_client=http_client, now=now)
        if on_refreshed is not None:
            on_refreshed(refreshed)
        with _LOCKS_GUARD:
            _REFRESHED[key] = refreshed
            _REFRESHED.move_to_end(key)
            while len(_REFRESHED) > 256:
                _REFRESHED.popitem(last=False)
        return str(refreshed["access_token"])


def adapt_codex_responses_wire(
    payload: Mapping[str, Any], *, session_id: str, account_id: str, access_token: str,
) -> tuple[dict[str, Any], dict[str, str]]:
    out = dict(payload)
    out.pop("max_output_tokens", None)
    out.pop("max_completion_tokens", None)
    out["store"] = False
    out["stream"] = True
    if not str(out.get("instructions") or "").strip():
        out["instructions"] = "You are a helpful coding assistant."
    hdrs: dict[str, str] = {
        "Authorization": f"Bearer {access_token}",
        "originator": CODEX_ORIGINATOR,
        "User-Agent": CODEX_USER_AGENT,
        "session_id": str(session_id or ""),
    }
    if (acct := str(account_id or "").strip()):
        hdrs["ChatGPT-Account-ID"] = acct
    return out, hdrs


def save_codex_oauth_credential(
    conn: sqlite3.Connection, leg_id: str, parsed: Mapping[str, Any], *, label: str = "",
) -> dict[str, Any]:
    meta = {
        "provider": "chatgpt_codex",
        "account_id": str(parsed.get("account_id") or ""),
        "plan_type": str(parsed.get("plan_type") or ""),
    }
    lbl = label.strip() or str(parsed.get("email") or "").strip() or "ChatGPT Codex"
    return add_leg_credential(
        conn,
        leg_id,
        {
            "cred_type": "oauth",
            "label": lbl,
            "secret": str(parsed["access_token"]),
            "oauth_refresh_token": str(parsed.get("refresh_token") or ""),
            "oauth_email": str(parsed.get("email") or ""),
            "oauth_expires_at": float(parsed.get("expires_at") or 0.0),
            "oauth_meta": meta,
        },
    )


def persist_refreshed_codex_tokens(
    conn: sqlite3.Connection, cred_id: str, refreshed: Mapping[str, Any], *, now: float | None = None,
) -> None:
    acc = str(refreshed["access_token"])
    ref = str(refreshed.get("refresh_token") or "")
    row = conn.execute("SELECT oauth_meta_json, oauth_email FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
    meta = json.loads(row[0] or "{}") if row else {}
    meta.update({k: str(refreshed[k]) for k in ("account_id", "plan_type") if refreshed.get(k)})
    meta["provider"] = "chatgpt_codex"
    conn.execute(
        "UPDATE leg_credentials SET secret_ciphertext = ?, oauth_refresh_ciphertext = ?, "
        "oauth_expires_at = ?, oauth_meta_json = ?, oauth_email = ? WHERE id = ?",
        (
            encrypt_secret(acc), encrypt_secret(ref) if ref else "",
            float(refreshed.get("expires_at") or 0.0), json.dumps(meta),
            str(refreshed.get("email") or (row[1] if row else "") or ""), cred_id,
        ),
    )
    bump_catalog_revision(conn, float(now if now is not None else time.time()))


def load_and_refresh_codex_cred(
    db_path: Any, cred_id: str, *, http_client: httpx.Client | None = None, snapshot_store: Any = None,
) -> tuple[str, str]:
    from app.atoms.L1_persistence.snapshot_ram_cache import get_default_store
    with _get_cred_lock(f"{db_path}:{cred_id}"):
        with read_transaction(db_path) as rx:
            cr, acc = get_credential_secret_for_runtime(rx, cred_id)
            row = rx.execute("SELECT oauth_refresh_ciphertext FROM leg_credentials WHERE id = ?", (cred_id,)).fetchone()
        meta = cr.get("oauth_meta") if isinstance(cr.get("oauth_meta"), Mapping) else {}
        acct = str(meta.get("account_id") or "")
        if needs_refresh(float(cr.get("oauth_expires_at") or 0.0)) and row and row[0]:
            rtok = decrypt_secret(row[0])
            refreshed = refresh_codex_tokens(rtok, http_client=http_client)
            with transaction(db_path) as tx:
                persist_refreshed_codex_tokens(tx, cred_id, refreshed)
            acc = str(refreshed["access_token"])
            acct = str(refreshed.get("account_id") or acct)
        (snapshot_store or get_default_store()).refresh_snapshot_from_db(db_path)
        return acc, acct
