"""[ATOM] HTTPX connection pool singleton và dựng URL/Headers upstream có SSRF guard.
CLI: N/A | Tool: N/A | Spec: BACKEND-PLAN.md §4.2, ATOMIC-ARCHITECTURE-RULES.md §3
Tx: none | Inputs: provider, protocol, api_key -> Outputs: httpx.AsyncClient, (url, headers)
"""

from __future__ import annotations

from typing import Any

import httpx

from app.db.db_atoms.ssrf_outbound_guard import validate_outbound_url

_shared_client: httpx.AsyncClient | None = None


def get_shared_client(connect_timeout: float = 10.0, read_timeout: float = 180.0) -> httpx.AsyncClient:
    """Singleton HTTPX AsyncClient với connection pooling và keepalive."""
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        timeout = httpx.Timeout(connect=connect_timeout, read=read_timeout, write=30.0, pool=15.0)
        limits = httpx.Limits(max_keepalive_connections=20, max_connections=120, keepalive_expiry=20.0)
        _shared_client = httpx.AsyncClient(timeout=timeout, limits=limits)
    return _shared_client


async def close_shared_client() -> None:
    """Đóng HTTPX pool khi shutdown daemon."""
    global _shared_client
    if _shared_client is not None and not _shared_client.is_closed:
        await _shared_client.aclose()
        _shared_client = None


def build_target_url_and_headers(
    provider: dict[str, Any],
    protocol: str,
    api_key: str,
    endpoint_override: str | None = None,
    incoming_headers: dict[str, str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Dựng URL đích + headers và chạy SSRF outbound guard (resolve_dns=True)."""
    base_url = str(provider.get("base_url") or "").strip().rstrip("/")
    if endpoint_override:
        ep = endpoint_override if endpoint_override.startswith("/") else f"/{endpoint_override}"
    elif protocol == "anthropic":
        ep = "/messages"
    elif protocol == "openai_responses":
        ep = "/responses"
    else:
        ep = "/chat/completions"

    if base_url.endswith("/v1") and ep.startswith("/v1/"):
        url = f"{base_url}{ep[3:]}"
    elif base_url.endswith("/v1") or ep.startswith("/v1/"):
        url = f"{base_url}{ep}"
    else:
        url = f"{base_url}/v1{ep}"

    validate_outbound_url(url, resolve_dns=True)

    if protocol == "anthropic":
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "Authorization": f"Bearer {api_key}",
            "anthropic-version": "2023-06-01",
        }
        if incoming_headers:
            for k in ("anthropic-beta", "anthropic-version", "anthropic-dangerous-direct-browser-access"):
                for hk, hv in incoming_headers.items():
                    if hk.lower() == k and hv:
                        headers[k] = hv
    else:
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    extra = provider.get("extra_headers") or {}
    if isinstance(extra, dict):
        for k, v in extra.items():
            headers[str(k)] = str(v)
    return url, headers
