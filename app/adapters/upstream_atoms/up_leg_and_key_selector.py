"""[ATOM] Chọn danh sách leg hợp lệ từ RoutingSnapshot qua Cổng AND (AND Gate) và giải mã credential.
CLI: nhctl draft simulate --json | Tool: N/A | Spec: BACKEND-PLAN.md §7.2
Tx: none | Inputs: snapshot, storage, client_id, profile -> Outputs: eligible leg plan + skipped reasons
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.core.classify_atoms.classify_request_type import RequestProfile
from app.core.gate_atoms.evaluate_leg_and_gate import evaluate_leg_gate
from app.db.db_atoms.crypto_aead import decrypt_secret
from app.db.db_atoms.repo_legs_and_credentials import list_credentials_for_leg
from app.db.db_atoms.snapshot_store import RoutingSnapshot
from app.db.storage import StorageManager


def build_leg_execution_plan(
    snapshot: RoutingSnapshot,
    storage: StorageManager,
    client_id: str,
    profile: RequestProfile,
    at_utc: datetime | None = None,
) -> dict[str, Any]:
    """Đánh giá toàn bộ leg trong template gán cho (client_id, request_type) qua Cổng AND."""
    now_dt = at_utc or datetime.now(timezone.utc)
    tpl_id = snapshot.client_assignments.get(client_id, {}).get(profile.request_type)
    if not tpl_id:
        tpl_id = snapshot.client_assignments.get(client_id, {}).get("TEXT_TOOL")
    tpl = snapshot.templates_by_id.get(tpl_id or "")
    if not tpl and snapshot.templates:
        tpl = snapshot.templates[0]
        tpl_id = tpl.get("id")

    eligible: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    if not tpl:
        return {"template_id": None, "eligible": eligible, "skipped": [{"reason": "no_template"}]}

    leg_ids = [str(lid) for lid in (tpl.get("leg_ids") or [])]
    with storage.read_conn() as conn:
        creds_by_leg = {lid: list_credentials_for_leg(conn, lid) for lid in leg_ids}

    for lid in leg_ids:
        leg = snapshot.legs.get(lid)
        if not leg:
            skipped.append({"leg_id": lid, "reason": "leg_not_found"})
            continue
        pid = str(leg.get("provider_id") or "")
        provider = snapshot.providers.get(pid)
        if not provider:
            skipped.append({"leg_id": lid, "reason": "provider_not_found"})
            continue
        leg_creds = creds_by_leg.get(lid, [])
        decision = evaluate_leg_gate(leg, provider, profile, leg_creds, now_dt)
        if not decision.passed:
            skipped.append({"leg_id": lid, "provider_id": pid, "reason": decision.reason})
            continue
        usable_keys: list[dict[str, Any]] = []
        for cred in leg_creds:
            if cred.get("status") in ("exhausted", "disabled", "invalid"):
                continue
            secret_ct = cred.get("secret_ciphertext") or cred.get("secret_enc")
            plain = ""
            if secret_ct:
                try:
                    plain = decrypt_secret(str(secret_ct))
                except Exception:
                    plain = ""
            usable_keys.append({"cred": cred, "api_key": plain})
        if not usable_keys:
            skipped.append({"leg_id": lid, "provider_id": pid, "reason": "no_usable_key"})
            continue
        eligible.append({"leg": leg, "provider": provider, "keys": usable_keys})

    return {"template_id": tpl_id, "eligible": eligible, "skipped": skipped}
