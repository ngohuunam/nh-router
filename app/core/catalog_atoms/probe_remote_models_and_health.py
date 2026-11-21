"""[ATOM] Probe danh sách model từ /v1/models (có SSRF guard; không tự hồi sinh key exhausted - B30).
CLI: nhctl provider probe --json | Tool: N/A | Spec: BACKEND-PLAN.md §6.2
Tx: none | Inputs: provider_cfg, decrypted_key -> Outputs: dict {ok, models, latency_ms, error}
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.db.db_atoms.ssrf_outbound_guard import validate_outbound_url


async def probe_remote_models(
    provider_cfg: dict[str, Any],
    decrypted_key: str,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Gọi GET /v1/models sau khi kiểm tra SSRF; chỉ đọc danh sách model, không đổi status key."""
    base_url = str(provider_cfg.get("base_url") or "").strip().rstrip("/")
    url = f"{base_url}/models" if base_url.endswith("/v1") else f"{base_url}/v1/models"
    validate_outbound_url(url, resolve_dns=True)
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {decrypted_key}"})
    except Exception as exc:
        return {
            "ok": False,
            "models": [],
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
            "status_code": 0,
            "error": f"unreachable:{type(exc).__name__}",
        }
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    if resp.status_code != 200:
        return {
            "ok": False,
            "models": [],
            "latency_ms": latency_ms,
            "status_code": resp.status_code,
            "error": f"http_{resp.status_code}",
        }
    try:
        data = resp.json()
    except Exception:
        return {"ok": False, "models": [], "latency_ms": latency_ms, "status_code": 200, "error": "invalid_json"}
    raw_items = data.get("data") if isinstance(data, dict) else None
    models: list[str] = []
    if isinstance(raw_items, list):
        for item in raw_items:
            if isinstance(item, dict) and item.get("id"):
                models.append(str(item["id"]))
            elif isinstance(item, str):
                models.append(item)
    return {
        "ok": True,
        "models": sorted(set(models)),
        "latency_ms": latency_ms,
        "status_code": 200,
        "error": None,
    }
