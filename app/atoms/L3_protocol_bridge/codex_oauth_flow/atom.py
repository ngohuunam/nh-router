"""[ATOM] L3_protocol_bridge/codex_oauth_flow — ChatGPT Codex PKCE S256 non-blocking sign-in and ~/.codex/auth.json importer
Layer: L3_protocol_bridge
CLI: nhctl oauth chatgpt | Tool: none
Tx: none | Inputs: leg_id, PKCE callback params, codex auth path -> Outputs: SignInStatus, parsed OAuth tokens
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import os
import secrets
import stat
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

CODEX_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
CODEX_AUTHORIZE_URL = "https://auth.openai.com/oauth/authorize"
CODEX_TOKEN_URL = "https://auth.openai.com/oauth/token"
CODEX_REDIRECT_URI = "http://localhost:1455/auth/callback"
CODEX_SCOPES = "openid profile email offline_access"
CODEX_ORIGINATOR = "codex_cli_rs"
CODEX_USER_AGENT = "codex_cli_rs/0.167.1"
CODEX_BASE_URL = "https://chatgpt.com/backend-api/codex"
_MAX_AUTH_FILE_BYTES = 1_048_576

def parse_jwt_claims(token: str) -> dict[str, Any]:
    parts = str(token or "").split(".")
    if len(parts) < 2 or not parts[1]:
        return {}
    seg = parts[1] + ("=" * ((4 - len(parts[1]) % 4) % 4))
    try:
        raw = base64.urlsafe_b64decode(seg.encode("ascii"))
        doc = json.loads(raw.decode("utf-8"))
    except Exception:
        return {}
    if not isinstance(doc, dict):
        return {}
    auth_ns = doc.get("https://api.openai.com/auth")
    ns = auth_ns if isinstance(auth_ns, dict) else {}
    return {
        "chatgpt_account_id": str(ns.get("chatgpt_account_id") or doc.get("chatgpt_account_id") or ""),
        "plan_type": str(ns.get("chatgpt_plan_type") or ns.get("plan_type") or doc.get("plan_type") or ""),
        "email": str(doc.get("email") or ""),
        "sub": str(doc.get("sub") or ""),
        "exp": float(doc.get("exp") or 0.0),
    }

def normalize_oauth_token_payload(
    data: dict[str, Any], *, fallback_refresh: str = "", now: float | None = None,
) -> dict[str, Any]:
    access_tok = str(data.get("access_token") or "").strip()
    if not access_tok:
        raise ValueError("Missing access_token in OAuth token response")
    refresh_tok = str(data.get("refresh_token") or fallback_refresh or "").strip()
    id_tok = str(data.get("id_token") or "").strip()
    claims = {**parse_jwt_claims(access_tok), **{k: v for k, v in parse_jwt_claims(id_tok).items() if v}}
    ts = float(now if now is not None else time.time())
    expires_in = float(data.get("expires_in") or 0.0)
    exp = float(parse_jwt_claims(access_tok).get("exp") or 0.0)
    if exp <= 0.0 and expires_in > 0.0:
        exp = ts + expires_in
    return {
        "access_token": access_tok,
        "refresh_token": refresh_tok,
        "expires_at": exp,
        "email": str(claims.get("email") or ""),
        "account_id": str(data.get("account_id") or claims.get("chatgpt_account_id") or ""),
        "plan_type": str(claims.get("plan_type") or ""),
        "provider": "chatgpt_codex",
    }

def import_codex_auth_file(path: Path | None = None) -> dict[str, Any]:
    target = path or (Path.home() / ".codex" / "auth.json")
    st = os.lstat(target)
    if stat.S_ISLNK(st.st_mode):
        raise ValueError("Symlink auth.json is rejected for security")
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("auth.json must be a regular file")
    if st.st_size > _MAX_AUTH_FILE_BYTES:
        raise ValueError("auth.json exceeds 1 MiB safety limit")
    doc = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise ValueError("auth.json must be a JSON object")
    tokens = doc.get("tokens") if isinstance(doc.get("tokens"), dict) else doc
    return normalize_oauth_token_payload(tokens)

def generate_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge

def build_authorize_url(state: str, code_challenge: str) -> str:
    params = {
        "response_type": "code",
        "client_id": CODEX_CLIENT_ID,
        "redirect_uri": CODEX_REDIRECT_URI,
        "scope": CODEX_SCOPES,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "id_token_add_organizations": "true",
        "codex_cli_simplified_flow": "true",
        "originator": CODEX_ORIGINATOR,
        "state": state,
    }
    return f"{CODEX_AUTHORIZE_URL}?{urlencode(params)}"

class CodexOAuthManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {"status": "idle", "active": False}
        self._verifier: str = ""
        self._expected_state: str = ""
        self._server: HTTPServer | None = None

    def _stop_server_locked(self) -> None:
        srv, self._server = self._server, None
        if srv is not None:
            def close() -> None:
                srv.shutdown()
                srv.server_close()
            threading.Thread(target=close, daemon=True).start()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def cancel(self) -> dict[str, Any]:
        with self._lock:
            self._stop_server_locked()
            self._verifier = ""
            self._expected_state = ""
            self._state = {"status": "cancelled", "active": False}
            return dict(self._state)

    def exchange_code(
        self, code: str, verifier: str, *, http_client: httpx.Client | None = None,
    ) -> dict[str, Any]:
        form = {
            "grant_type": "authorization_code",
            "client_id": CODEX_CLIENT_ID,
            "code": code,
            "code_verifier": verifier,
            "redirect_uri": CODEX_REDIRECT_URI,
        }
        own = http_client is None
        cli = http_client or httpx.Client(timeout=20.0)
        try:
            resp = cli.post(CODEX_TOKEN_URL, data=form, headers={"User-Agent": CODEX_USER_AGENT})
            resp.raise_for_status()
            return normalize_oauth_token_payload(resp.json())
        finally:
            if own:
                cli.close()

    def handle_callback(
        self, code: str, state: str, *, http_client: httpx.Client | None = None,
        on_complete: Callable[[dict[str, Any]], str | None] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if not self._state.get("active") or not self._expected_state:
                raise RuntimeError("No active ChatGPT OAuth flow")
            if not secrets.compare_digest(str(state or ""), self._expected_state):
                self._state = {**self._state, "status": "error", "active": False, "error": "Invalid OAuth state"}
                self._stop_server_locked()
                raise ValueError("Invalid OAuth state")
            verifier = self._verifier
            leg_id = str(self._state.get("leg_id") or "")
        try:
            tokens = self.exchange_code(code, verifier, http_client=http_client)
            cred_id = on_complete({**tokens, "leg_id": leg_id}) if on_complete else ""
            with self._lock:
                self._verifier, self._expected_state = "", ""
                self._state = {
                    "status": "completed", "active": False, "leg_id": leg_id, "cred_id": cred_id or "",
                    "email": tokens["email"], "account_id": tokens["account_id"], "plan_type": tokens["plan_type"],
                }
                self._stop_server_locked()
                return dict(self._state)
        except Exception as exc:
            with self._lock:
                self._verifier, self._expected_state = "", ""
                self._state = {**self._state, "status": "error", "active": False, "error": str(exc)}
                self._stop_server_locked()
            raise

    def start(
        self, leg_id: str, *, bind_server: bool = True, http_client: httpx.Client | None = None,
        on_complete: Callable[[dict[str, Any]], str | None] | None = None, callback_port: int = 1455,
    ) -> dict[str, Any]:
        verifier, challenge = generate_pkce_pair()
        state = secrets.token_urlsafe(24)
        url = build_authorize_url(state, challenge)
        with self._lock:
            if self._state.get("active"):
                raise RuntimeError("ChatGPT OAuth sign-in already in progress")
            self._verifier, self._expected_state = verifier, state
            self._state = {
                "status": "pending", "active": True, "leg_id": leg_id, "authorize_url": url,
                "started_at": time.time(),
            }
            if bind_server:
                mgr = self

                class _Handler(BaseHTTPRequestHandler):
                    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: ARG002
                        return None

                    def do_GET(self) -> None:
                        q = parse_qs(urlparse(self.path).query)
                        if (err := (q.get("error") or [""])[0]):
                            self._reply(400, f"OAuth error: {html.escape(err)}")
                            return
                        code, st = (q.get("code") or [""])[0], (q.get("state") or [""])[0]
                        try:
                            mgr.handle_callback(code, st, http_client=http_client, on_complete=on_complete)
                            self._reply(200, "ChatGPT Codex sign-in complete. You may close this window.")
                        except Exception as exc:
                            self._reply(400, f"OAuth callback failed: {html.escape(str(exc))}")

                    def _reply(self, code: int, body: str) -> None:
                        raw = f"<html><body><h3>{body}</h3></body></html>".encode("utf-8")
                        self.send_response(code)
                        self.send_header("Content-Type", "text/html; charset=utf-8")
                        self.send_header("Content-Length", str(len(raw)))
                        self.end_headers()
                        self.wfile.write(raw)

                try:
                    srv = HTTPServer(("127.0.0.1", callback_port), _Handler)
                except OSError as exc:
                    self._verifier, self._expected_state = "", ""
                    self._state = {"status": "error", "active": False, "error": "OAuth callback port unavailable"}
                    raise RuntimeError("Cannot bind OAuth callback listener; close the other sign-in and retry") from exc
                self._server = srv
                threading.Thread(target=srv.serve_forever, daemon=True).start()
            return dict(self._state)

_DEFAULT_MANAGER = CodexOAuthManager()

def get_codex_oauth_manager() -> CodexOAuthManager:
    return _DEFAULT_MANAGER
