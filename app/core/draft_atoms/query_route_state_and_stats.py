"""[ATOM] core/draft_atoms/query_route_state_and_stats — Đọc route state, catalog (masked) & leg stats.
CLI: nhctl state show, nhctl catalog list, nhctl leg stats | Tool: get_route_state, list_catalog, get_leg_stats | Spec: SKILL.md §2.1
Tx: none | Inputs: (StorageManager, InvocationContext, ...) -> Outputs: dict"""
from __future__ import annotations

import time
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.tool_schema_and_aliases import NotFoundError
from app.db.db_atoms.repo_drafts_and_versions import get_state_meta
from app.db.db_atoms.repo_legs_and_credentials import list_credentials_for_leg, list_legs
from app.db.db_atoms.repo_providers_and_wallets import list_providers
from app.db.db_atoms.repo_templates_and_clients import (
    get_all_client_assignments,
    list_clients,
    list_templates_with_legs,
)
from app.db.storage import StorageManager


def get_route_state(
    storage: StorageManager,
    ctx: InvocationContext,
    template_id: str | None = None,
) -> dict[str, Any]:
    """Trả về toàn bộ sơ đồ định tuyến hiện hành + version (không lộ secret/client token)."""
    require_permission(ctx, "get_route_state")
    with storage.read_conn() as conn:
        meta = get_state_meta(conn)
        templates = list_templates_with_legs(conn)
        if template_id:
            templates = [t for t in templates if t["id"] == template_id or t["name"] == template_id]
        legs = list_legs(conn)
        clients = [
            {"id": c["id"], "name": c["name"], "token_masked": c["token_masked"],
             "enabled": bool(c["enabled"]), "is_internal": bool(c["is_internal"])}
            for c in list_clients(conn)
        ]
        assignments = get_all_client_assignments(conn)
    return {
        "version": int(meta["current_version"]),
        "catalog_revision": int(meta["catalog_revision"]),
        "templates": templates,
        "legs": legs,
        "clients": clients,
        "client_assignments": assignments,
    }


def list_catalog(storage: StorageManager, ctx: InvocationContext) -> dict[str, Any]:
    """Liệt kê providers, legs và credentials (CHỈ masked_value, không secret)."""
    require_permission(ctx, "list_catalog")
    with storage.read_conn() as conn:
        providers = list_providers(conn)
        legs = list_legs(conn)
        for leg in legs:
            creds = list_credentials_for_leg(conn, leg["id"])
            leg["credentials"] = [
                {
                    "id": cr["id"], "cred_type": cr["cred_type"], "label": cr["label"],
                    "masked_value": cr["masked_value"], "key_fingerprint": cr["key_fingerprint"],
                    "oauth_email": cr["oauth_email"], "status": cr["status"],
                    "cooldown_until": cr["cooldown_until"],
                }
                for cr in creds
            ]
    return {"providers": providers, "legs": legs}


def get_leg_stats(
    storage: StorageManager,
    ctx: InvocationContext,
    leg_id: str,
    window: str = "24h",
) -> dict[str, Any]:
    """Thống kê hiệu suất 24h + 15 phút gần nhất cho thẻ leg Studio & Inspector."""
    require_permission(ctx, "get_leg_stats")
    secs = {"1h": 3600, "24h": 86400, "7d": 7 * 86400}.get(window, 86400)
    now = time.time()
    cutoff = now - secs
    cutoff_15m = now - 900.0
    with storage.read_conn() as conn:
        exists = conn.execute("SELECT id FROM legs WHERE id = ?", (leg_id,)).fetchone()
        if not exists:
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        row = conn.execute(
            """SELECT COUNT(*) AS reqs,
                SUM(CASE WHEN status_code BETWEEN 200 AND 299 THEN 1 ELSE 0 END) AS ok_cnt,
                SUM(CASE WHEN attempt_kind='upstream_call' AND status_code >= 500 THEN 1 ELSE 0 END) AS err_cnt,
                AVG(latency_ms) AS avg_lat,
                SUM(CASE WHEN attempt_no > 1 AND attempt_kind='upstream_call' THEN 1 ELSE 0 END) AS failover_in
            FROM request_attempts WHERE leg_id = ? AND timestamp >= ?""",
            (leg_id, cutoff),
        ).fetchone()
        r15 = conn.execute(
            "SELECT COUNT(*) AS reqs, SUM(CASE WHEN status_code >= 500 THEN 1 ELSE 0 END) AS errs "
            "FROM request_attempts WHERE leg_id = ? AND attempt_kind='upstream_call' AND timestamp >= ?",
            (leg_id, cutoff_15m),
        ).fetchone()
    reqs = int(row["reqs"] or 0)
    r15_reqs = int(r15["reqs"] or 0)
    return {
        "leg_id": leg_id,
        "window": window,
        "requests": reqs,
        "success_rate_pct": round(int(row["ok_cnt"] or 0) * 100.0 / reqs, 1) if reqs else 100.0,
        "error_rate_pct": round(int(row["err_cnt"] or 0) * 100.0 / reqs, 1) if reqs else 0.0,
        "avg_latency_ms": round(float(row["avg_lat"] or 0.0), 1),
        "failover_in_count": int(row["failover_in"] or 0),
        "recent_error_15m_pct": round(int(r15["errs"] or 0) * 100.0 / r15_reqs, 1) if r15_reqs else 0.0,
    }
