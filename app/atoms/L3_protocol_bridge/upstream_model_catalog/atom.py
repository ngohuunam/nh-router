"""[ATOM] L3_protocol_bridge/upstream_model_catalog — Read-only model listing with same-leg credential
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: provider, leg, credential, secret -> Outputs: ordered model catalog
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import partial
from typing import Any, Literal

import anyio
import httpx

from app.atoms.L0_foundation.ssrf_net_guard import SAFE_HTTP_FOLLOW_REDIRECTS
from app.atoms.L3_protocol_bridge.bridge_client_pool import get_async_http_client
from app.atoms.L3_protocol_bridge.upstream_model_probe.atom import _probe_slot
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import (
    MAX_PROBE_BYTES,
    build_pinned_request_args,
    build_probe_request,
    prepare_pinned_target,
)
from app.atoms.L3_protocol_bridge.upstream_http_probe import read_bounded_bytes

MAX_LISTING_TIMEOUT_S = 30.0
MAX_LISTED_MODELS = 200


@dataclass(frozen=True, slots=True)
class ModelCatalogResult:
    models: tuple[str, ...]
    listing_complete: Literal["unknown"] = "unknown"


def _model_ids(body: Any) -> list[str]:
    if isinstance(body, Mapping):
        items = body.get("data") if isinstance(body.get("data"), list) else body.get("models", [])
    else:
        items = body
    if not isinstance(items, list):
        raise ValueError("Model listing response has no model list")
    found: list[str] = []
    seen: set[str] = set()
    for item in items:
        raw = item if isinstance(item, str) else None
        if isinstance(item, Mapping):
            raw = item.get("id")
            if not isinstance(raw, str) or not raw.strip():
                raw = item.get("name")
                if isinstance(raw, str):
                    raw = raw.removeprefix("models/")
        if not isinstance(raw, str) or not raw.strip() or raw in seen:
            continue
        seen.add(raw)
        found.append(raw)
    if len(found) > MAX_LISTED_MODELS:
        raise ValueError(f"Model listing exceeds {MAX_LISTED_MODELS} model limit")
    return found


async def list_upstream_models(
    provider: Mapping[str, Any],
    leg: Mapping[str, Any],
    credential: Mapping[str, Any],
    secret: str,
    timeout_s: float = MAX_LISTING_TIMEOUT_S,
    http_client: httpx.AsyncClient | None = None,
) -> ModelCatalogResult:
    """Fetch one bounded model-list request using the supplied leg credential."""
    provider_id = str(provider.get("id") or "")
    leg_id = str(leg.get("id") or "")
    if not provider_id or str(leg.get("provider_id") or "") != provider_id:
        raise ValueError("Leg does not belong to provider")
    if not leg_id or str(credential.get("leg_id") or "") != leg_id:
        raise ValueError("Credential does not belong to leg")
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or not 0 < timeout_s <= MAX_LISTING_TIMEOUT_S:
        raise ValueError(f"Listing timeout must be in (0, {MAX_LISTING_TIMEOUT_S:g}]")
    url, headers = build_probe_request(
        provider, secret, str(credential.get("cred_type") or "api_key"), require_secret=bool(secret)
    )
    with anyio.fail_after(float(timeout_s)):
        async with _probe_slot(provider_id):
            pinned = await anyio.to_thread.run_sync(
                partial(prepare_pinned_target, url, resolve_dns=True), abandon_on_cancel=True
            )
            client = http_client or get_async_http_client()
            request_url, request_headers, extensions = build_pinned_request_args(
                pinned, headers, http_client=client
            )
            async with client.stream(
                "GET", request_url, headers=request_headers, timeout=float(timeout_s),
                extensions=extensions, follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
            ) as response:
                raw = await read_bounded_bytes(response, max_bytes=MAX_PROBE_BYTES + 1)
                if len(raw) > MAX_PROBE_BYTES:
                    raise ValueError(f"Model listing exceeds {MAX_PROBE_BYTES} byte limit")
                response.raise_for_status()
    try:
        body = json.loads(raw) if raw else {}
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Model listing response is not valid JSON") from exc
    return ModelCatalogResult(tuple(_model_ids(body)))
