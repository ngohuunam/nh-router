"""[ATOM] core/draft_atoms/op_validate_draft — Kiểm chứng 8 luật Errors & 3 luật Warnings trên bản nháp.
CLI: nhctl draft validate | Tool: validate | Spec: BACKEND-PLAN.md §5.5 (BR-07, BI-07)
Tx: none | Inputs: (StorageManager, InvocationContext, draft_id) -> Outputs: dict"""
from __future__ import annotations

import copy
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.error_atoms.error_presets_and_validator import validate_error_script
from app.db.db_atoms.repo_legs_and_credentials import list_credentials_for_leg, list_legs
from app.db.db_atoms.repo_providers_and_wallets import list_providers
from app.db.db_atoms.repo_templates_and_clients import list_clients
from app.db.storage import StorageManager


def _expand_window_hours(start_h: int, end_h: int) -> set[int]:
    if start_h == end_h:
        return set()
    if start_h < end_h:
        return set(range(start_h, end_h))
    return set(range(start_h, 24)) | set(range(0, end_h))


def validate_state_against_catalog(
    conn: Any, state: dict[str, Any]
) -> tuple[list[str], list[str]]:
    """Chạy đầy đủ 8 luật Errors và 3 luật Warnings trên state + catalog SQLite hiện hành."""
    errors: list[str] = []
    warnings: list[str] = []

    legs_by_id = {l["id"]: l for l in list_legs(conn)}
    providers_by_id = {p["id"]: p for p in list_providers(conn)}
    clients = list_clients(conn)
    deleted_clients = set(state.get("deleted_client_ids") or [])
    templates_by_id = {t["id"]: t for t in state.get("templates", [])}
    overrides = state.get("leg_overrides") or {}
    assignments = state.get("client_assignments") or {}

    # Merge effective legs
    effective_legs: dict[str, dict[str, Any]] = {}
    for lid, base_leg in legs_by_id.items():
        merged = copy.deepcopy(base_leg)
        ov = overrides.get(lid)
        if ov:
            base_rev = int(ov.get("base_entity_revision", base_leg["entity_revision"]))
            if base_rev != int(base_leg["entity_revision"]):
                errors.append(f"Leg '{lid}' đã bị sửa trực tiếp ở Providers (revision {base_rev} != {base_leg['entity_revision']})")
            for k, v in (ov.get("fields") or {}).items():
                merged[k] = copy.deepcopy(v)
        effective_legs[lid] = merged

    for lid in overrides:
        if lid not in legs_by_id:
            errors.append(f"Leg '{lid}' trong bản nháp đã bị xóa khỏi catalog")

    # Check templates & leg rules
    for tpl in state.get("templates", []):
        for lid in tpl.get("leg_ids", []):
            if lid not in legs_by_id:
                errors.append(f"Template '{tpl['name']}' chứa leg '{lid}' không tồn tại trong catalog")

    for lid, leg in effective_legs.items():
        cat_caps = leg["catalog_capabilities"]
        for cap, entry in (leg.get("capabilities") or {}).items():
            if entry.get("mode") == "allow" and not (cat_caps.get(cap) or {}).get("supported", False):
                errors.append(f"Leg '{lid}': không được Allow '{cap}' vì model gốc không hỗ trợ")
        if int(leg["allow_context_up_to"]) <= 0 or int(leg["allow_context_up_to"]) > int(leg["max_context"]):
            errors.append(f"Leg '{lid}': allow_context_up_to phải trong khoảng (0, {leg['max_context']}]")
        if int(leg["allow_output_up_to"]) <= 0 or int(leg["allow_output_up_to"]) > int(leg["max_output"]):
            errors.append(f"Leg '{lid}': allow_output_up_to phải trong khoảng (0, {leg['max_output']}]")

        seen_hours: set[int] = set()
        for win in leg.get("time_windows") or []:
            sh, eh = int(win.get("start_hour", 0)), int(win.get("end_hour", 0))
            hrs = _expand_window_hours(sh, eh)
            if not hrs:
                errors.append(f"Leg '{lid}': khung giờ giá có start_hour == end_hour ({sh})")
            elif seen_hours & hrs:
                errors.append(f"Leg '{lid}': có 2 khung giờ giá chồng lấn (overlap)")
            seen_hours |= hrs

        es_errs, es_warns = validate_error_script(leg.get("error_script") or {})
        errors.extend(f"Leg '{lid}': {e}" for e in es_errs)
        warnings.extend(f"Leg '{lid}': {w}" for w in es_warns)

    # Check client assignments
    for c in clients:
        cid = c["id"]
        if cid in deleted_clients:
            continue
        slots = assignments.get(cid) or {}
        text_tid = slots.get("TEXT_TOOL")
        if not text_tid:
            errors.append(f"Client '{c['name']}' thiếu dây TEXT_TOOL bắt buộc")
        for rtype, tid in slots.items():
            if tid is None:
                continue
            tpl = templates_by_id.get(tid)
            if not tpl:
                errors.append(f"Client '{c['name']}' ({rtype}) trỏ tới template '{tid}' không tồn tại")
            elif len(tpl.get("leg_ids", [])) == 0:
                errors.append(f"Template '{tpl['name']}' đang gán cho '{c['name']}.{rtype}' bị rỗng dây")
            else:
                # Warning nếu toàn bộ leg trong dây chặn hoặc tắt
                req_cap = "TEXT" if rtype == "TEXT_TOOL" else rtype
                all_blocked = all(
                    (effective_legs.get(lid, {}).get("capabilities", {}).get(req_cap, {}).get("mode", "block") == "block")
                    for lid in tpl["leg_ids"] if lid in effective_legs
                )
                if all_blocked:
                    warnings.append(f"Ô '{c['name']}.{rtype}': 100% leg trong '{tpl['name']}' đang chặn {req_cap}")

    for lid, leg in effective_legs.items():
        prov = providers_by_id.get(leg["provider_id"], {})
        if not leg.get("enabled", True) or prov.get("status") == "paused":
            warnings.append(f"Leg '{lid}' hoặc provider đang tạm dừng")
        elif not any(cr["status"] == "active" for cr in list_credentials_for_leg(conn, lid)):
            warnings.append(f"Leg '{lid}' chưa có key/OAuth active")

    return errors, warnings


def validate_draft(storage: StorageManager, ctx: InvocationContext, draft_id: str) -> dict[str, Any]:
    """Validate bản nháp và trả về {valid, errors, warnings}."""
    require_permission(ctx, "validate")
    with storage.read_conn() as conn:
        draft = load_mutable_draft(conn, ctx, draft_id)
        errors, warnings = validate_state_against_catalog(conn, draft["state"])
    return {"draft_id": draft_id, "valid": len(errors) == 0, "errors": errors, "warnings": warnings}
