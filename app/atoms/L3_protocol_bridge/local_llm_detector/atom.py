"""[ATOM] L3_protocol_bridge/local_llm_detector — Parallel localhost probe for Ollama, LM Studio, vLLM, and llama.cpp
Layer: L3_protocol_bridge
CLI: nhctl catalog detect-local | Tool: none
Tx: participant | Inputs: timeout_s, targets -> Outputs: list[DetectedLocalRuntime], provisioning summary
"""
from __future__ import annotations

import asyncio
import hashlib
import re
import sqlite3
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider, list_catalog
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator

DEFAULT_LOCAL_TARGETS: tuple[dict[str, str], ...] = (
    {
        "kind": "ollama", "name": "Ollama (Local)", "prefix": "OLLAMA",
        "probe_url": "http://127.0.0.1:11434/api/tags", "base_url": "http://127.0.0.1:11434/v1",
    },
    {
        "kind": "lmstudio", "name": "LM Studio (Local)", "prefix": "LMS",
        "probe_url": "http://127.0.0.1:1234/v1/models", "base_url": "http://127.0.0.1:1234/v1",
    },
    {
        "kind": "vllm", "name": "vLLM (Local)", "prefix": "VLLM",
        "probe_url": "http://127.0.0.1:8000/v1/models", "base_url": "http://127.0.0.1:8000/v1",
    },
    {
        "kind": "llamacpp", "name": "llama.cpp (Local)", "prefix": "LLAMA",
        "probe_url": "http://127.0.0.1:8080/v1/models", "base_url": "http://127.0.0.1:8080/v1",
    },
)


def _extract_models(kind: str, payload: Any) -> list[str]:
    if not isinstance(payload, Mapping):
        return []
    if kind == "ollama" and isinstance(payload.get("models"), list):
        return [
            str(m.get("name") or "").strip()
            for m in payload["models"] if isinstance(m, Mapping) and str(m.get("name") or "").strip()
        ]
    if isinstance(payload.get("data"), list):
        return [
            str(m.get("id") or "").strip()
            for m in payload["data"] if isinstance(m, Mapping) and str(m.get("id") or "").strip()
        ]
    if isinstance(payload.get("models"), list):
        return [
            str(m.get("id") or m.get("name") or "").strip()
            for m in payload["models"]
            if isinstance(m, Mapping) and str(m.get("id") or m.get("name") or "").strip()
        ]
    return []


async def _probe_one(client: httpx.AsyncClient, spec: Mapping[str, Any]) -> dict[str, Any] | None:
    t0 = time.perf_counter()
    try:
        resp = await client.get(str(spec["probe_url"]))
    except (httpx.HTTPError, OSError, TimeoutError):
        return None
    if resp.status_code != 200 or resp.headers.get("x-nh-router"):
        return None
    try:
        body = resp.json()
    except ValueError:
        return None
    if isinstance(body, Mapping) and "nh-router" in str(body).lower():
        return None
    kind = str(spec["kind"])
    return {
        "kind": kind,
        "name": str(spec["name"]),
        "prefix": str(spec.get("prefix") or kind.upper()[:6]),
        "base_url": str(spec["base_url"]),
        "protocol": "openai",
        "auth_optional": True,
        "reachable": True,
        "models": _extract_models(kind, body),
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


async def detect_local_llms(
    timeout_s: float = 1.5, *, http_client: httpx.AsyncClient | None = None, targets: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    t_sec = max(0.1, min(float(timeout_s), 15.0))
    specs = targets if targets is not None else DEFAULT_LOCAL_TARGETS
    if http_client is not None:
        raw = await asyncio.gather(*(_probe_one(http_client, s) for s in specs))
        return [item for item in raw if item is not None]
    async with httpx.AsyncClient(timeout=t_sec, trust_env=False) as cli:
        raw = await asyncio.gather(*(_probe_one(cli, s) for s in specs))
        return [item for item in raw if item is not None]


def detect_local_llms_sync(
    timeout_s: float = 1.5, *, targets: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(detect_local_llms(timeout_s, targets=targets))
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(detect_local_llms(timeout_s, targets=targets))).result()


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", str(text or "").strip()).strip("-") or "model"


def _available_leg_id(provider_id: str, model: str, used_ids: set[str]) -> str:
    base = f"leg-{provider_id}-{_slug(model)}"
    candidate, attempt = base[:64], 0
    while candidate in used_ids:
        identity = f"{provider_id}\0{model}\0{attempt}".encode("utf-8")
        suffix = hashlib.sha256(identity).hexdigest()[:12]
        candidate = f"{base[:51]}-{suffix}"
        attempt += 1
    return candidate


def provision_detected_local_llms(
    conn: sqlite3.Connection, detected: Sequence[Mapping[str, Any]], *, enable_antigravity: bool = False,
) -> dict[str, Any]:
    cat = list_catalog(conn)
    provs_by_url = {str(p.get("base_url") or "").rstrip("/"): p for p in cat["providers"]}
    existing_legs = {(str(lg["provider_id"]), str(lg["model_id"])): lg for lg in cat["legs"]}
    used_leg_ids = {str(lg["id"]) for lg in cat["legs"]}
    created_provs: list[dict[str, Any]] = []
    created_legs: list[dict[str, Any]] = []
    for rt in detected:
        burl = str(rt.get("base_url") or "").rstrip("/")
        kind = _slug(str(rt.get("kind") or "local"))
        prov = provs_by_url.get(burl)
        if prov is None:
            pid = f"local-{kind}"
            suffix = 1
            existing_pids = {str(p["id"]) for p in cat["providers"]} | {str(p["id"]) for p in created_provs}
            while pid in existing_pids:
                suffix += 1
                pid = f"local-{kind}-{suffix}"
            prov = create_provider(
                conn,
                {
                    "id": pid,
                    "name": str(rt.get("name") or f"Local {kind}"),
                    "prefix": str(rt.get("prefix") or kind.upper()[:6]),
                    "base_url": burl,
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "subscription",
                    "extra": {"auth_optional": True, "local_kind": kind},
                },
            )
            provs_by_url[burl] = prov
            created_provs.append(prov)
        pid = str(prov["id"])
        for raw_model in rt.get("models") or ():
            model = str(raw_model or "").strip()
            if not model or (pid, model) in existing_legs:
                continue
            lid = _available_leg_id(pid, model, used_leg_ids)
            ag_cfg = {"enabled": True, "display_name": model} if enable_antigravity else {}
            caps_val = make_catalog_caps_validator(model, base_layers=(prov.get("protocol_capabilities"),))
            lg = create_leg(
                conn,
                {"id": lid, "provider_id": pid, "name": model, "model_id": model, "antigravity_config": ag_cfg},
                caps_validator=caps_val,
            )
            existing_legs[(pid, model)] = lg
            used_leg_ids.add(lid)
            created_legs.append(lg)
    return {"created_providers": created_provs, "created_legs": created_legs}
