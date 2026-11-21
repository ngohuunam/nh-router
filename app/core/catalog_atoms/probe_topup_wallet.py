"""[ATOM] Probe ví thật (balance endpoint & minimal chat max_tokens=1) có SSRF guard (resolve_dns=True).
CLI: nhctl provider probe --json | Tool: N/A | Spec: BACKEND-PLAN.md §6.2
Tx: none | Inputs: provider_cfg, leg_cfg, decrypted_key -> Outputs: dict ok, balance/wallet result
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.db.db_atoms.ssrf_outbound_guard import validate_outbound_url

_BALANCE_PATHS = (
    "/v1/dashboard/billing/subscription",
    "/v1/dashboard/billing/usage",
    "/api/user/self",
    "/v1/credits",
)


def _join_base(base_url: str, path: str) -> str:
    b = base_url.rstrip("/")
    if b.endswith("/v1") and path.startswith("/v1/"):
        return f"{b}{path[3:]}"
    return f"{b}{path}"


def _extract_balance_field(data: dict[str, Any]) -> tuple[float, str] | None:
    for key in ("hard_limit_usd", "soft_limit_usd", "system_hard_limit_usd", "total_available", "balance", "credits"):
        val = data.get(key)
        if isinstance(val, (int, float)):
            return float(val), "USD"
    nested = data.get("data")
    if isinstance(nested, dict):
        for key in ("quota", "balance", "remain_quota"):
            val = nested.get(key)
            if isinstance(val, (int, float)):
                return float(val), "USD"
    return None


async def probe_provider_balance(
    provider_cfg: dict[str, Any],
    decrypted_key: str,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    """Thử truy vấn các endpoint số dư phổ biến sau khi kiểm tra SSRF."""
    base_url = str(provider_cfg.get("base_url") or "").strip()
    headers = {"Authorization": f"Bearer {decrypted_key}"}
    last_err = "no_endpoint"
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        for path in _BALANCE_PATHS:
            url = _join_base(base_url, path)
            try:
                validate_outbound_url(url, resolve_dns=True)
                resp = await client.get(url, headers=headers)
            except Exception as exc:
                last_err = f"{path}: {type(exc).__name__}"
                continue
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except Exception:
                    last_err = f"{path}: invalid_json"
                    continue
                if isinstance(data, dict):
                    extracted = _extract_balance_field(data)
                    if extracted is not None:
                        bal, unit = extracted
                        usd_to_vnd = float(provider_cfg.get("usd_to_vnd") or 25500.0)
                        return {
                            "available": True,
                            "balance": bal,
                            "unit": unit,
                            "balance_vnd": round(bal * usd_to_vnd, 2),
                            "source": url,
                        }
                last_err = f"{path}: no_balance_field"
            else:
                last_err = f"{path}: HTTP {resp.status_code}"
    return {"available": False, "note": last_err, "endpoints_tried": list(_BALANCE_PATHS)}


async def probe_key_wallet(
    provider_cfg: dict[str, Any],
    leg_cfg: dict[str, Any] | None,
    decrypted_key: str,
    model_id: str | None = None,
    timeout_s: float = 12.0,
) -> dict[str, Any]:
    """Kiểm tra ví thật của 1 key bằng POST /chat/completions max_tokens=1 (B85 check capability trước)."""
    caps = (leg_cfg or {}).get("capabilities") or ["text"]
    if "text" not in caps and "tool" not in caps:
        return {
            "ok": False,
            "wallet_ok": None,
            "error": "non_text_key",
            "message": f"Key chỉ phục vụ {caps}, không probe ví qua /chat/completions.",
            "status_code": 0,
            "latency_ms": 0.0,
        }
    base_url = str(provider_cfg.get("base_url") or "").strip()
    url = _join_base(base_url, "/v1/chat/completions")
    validate_outbound_url(url, resolve_dns=True)
    target_model = model_id or str((leg_cfg or {}).get("model_id") or "gpt-4o-mini")
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=float(provider_cfg.get("test_timeout_s") or timeout_s)) as client:
            resp = await client.post(
                url,
                headers={"Authorization": f"Bearer {decrypted_key}", "Content-Type": "application/json"},
                json={
                    "model": target_model,
                    "messages": [{"role": "user", "content": "hi"}],
                    "max_tokens": 1,
                    "stream": False,
                },
            )
    except Exception as exc:
        return {
            "ok": False,
            "wallet_ok": False,
            "error": f"unreachable:{type(exc).__name__}",
            "message": str(exc)[:200],
            "status_code": 0,
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    ok = 200 <= resp.status_code < 300
    return {
        "ok": ok,
        "wallet_ok": ok,
        "error": None if ok else f"http_{resp.status_code}",
        "message": "" if ok else resp.text[:240],
        "status_code": resp.status_code,
        "latency_ms": latency_ms,
        "model": target_model,
    }
