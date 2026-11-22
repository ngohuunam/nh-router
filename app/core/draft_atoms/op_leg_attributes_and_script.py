"""[ATOM] core/draft_atoms/op_leg_attributes_and_script — Sửa thuộc tính cổng & kịch bản lỗi trên nháp.
CLI: nhctl draft set-attribute|set-error-script | Tool: set_attribute, set_error_script | Spec: SKILL.md §2.2 (AB-05, BR-07)
Tx: owner | Inputs: (StorageManager, InvocationContext, args) -> Outputs: dict"""
from __future__ import annotations

import copy
from typing import Any

from app.core.auth_atoms.invocation_context import InvocationContext, require_permission
from app.core.draft_atoms.op_create_and_discard_draft import load_mutable_draft
from app.core.draft_atoms.tool_schema_and_aliases import (
    BadParamError,
    ConflictError,
    NotFoundError,
    normalize_error_script_rules,
)
from app.core.error_atoms.error_presets_and_validator import get_preset_script
from app.db.db_atoms.repo_drafts_and_versions import update_draft_state
from app.db.db_atoms.repo_legs_and_credentials import get_leg
from app.db.storage import StorageManager

CAPABILITY_NAMES = ("TEXT", "TOOL", "VISION", "IMAGE", "VIDEO")


def _ensure_leg_override_bucket(state: dict[str, Any], leg: dict[str, Any], expected_rev: int | None) -> dict[str, Any]:
    leg_id = leg["id"]
    current_rev = int(leg["entity_revision"])
    if expected_rev is not None and int(expected_rev) != current_rev:
        raise ConflictError(f"Leg '{leg_id}' đã đổi revision: expected={expected_rev}, current={current_rev}")
    overrides = state.setdefault("leg_overrides", {})
    bucket = overrides.setdefault(leg_id, {"base_entity_revision": current_rev, "fields": {}})
    return bucket


def set_attribute(
    storage: StorageManager,
    ctx: InvocationContext,
    draft_id: str,
    leg_id: str,
    attribute: str,
    mode: Any,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Cập nhật thuộc tính cổng của leg vào field-level delta trong bản nháp."""
    require_permission(ctx, "set_attribute", require_csrf_for_ui=True)
    attr = attribute.strip()
    upper_attr = attr.upper()

    with storage.transaction() as conn:
        leg = get_leg(conn, leg_id)
        if not leg:
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        bucket = _ensure_leg_override_bucket(state, leg, expected_revision)
        fields = bucket["fields"]

        if upper_attr in CAPABILITY_NAMES:
            mode_str = str(mode).lower()
            if mode_str not in ("allow", "block"):
                raise BadParamError(f"mode cho capability phải là 'allow' hoặc 'block' (nhận '{mode}')")
            caps = copy.deepcopy(fields.get("capabilities") or leg["capabilities"])
            entry = caps.setdefault(upper_attr, {"supported": False, "mode": "block"})
            entry["mode"] = mode_str
            fields["capabilities"] = caps
        elif attr in ("max_context", "allow_context_up_to"):
            fields["allow_context_up_to"] = int(mode)
        elif attr in ("max_output", "allow_output_up_to"):
            fields["allow_output_up_to"] = int(mode)
        elif attr in ("time_window", "time_windows"):
            if isinstance(mode, list):
                fields["time_windows"] = mode
            elif isinstance(mode, dict):
                windows = copy.deepcopy(fields.get("time_windows") or leg["time_windows"])
                win_id = str(mode.get("id") or mode.get("window") or "")
                replaced = False
                for w in windows:
                    if w.get("id") == win_id or w.get("label") == win_id:
                        w.update(mode)
                        replaced = True
                        break
                if not replaced:
                    windows.append(mode)
                fields["time_windows"] = windows
            else:
                raise BadParamError("mode cho time_windows phải là dict hoặc list")
        elif attr == "enabled":
            fields["enabled"] = bool(mode)
        else:
            raise BadParamError(f"Thuộc tính không hợp lệ: '{attribute}'")

        ops.append({"tool": "set_attribute", "leg_id": leg_id, "attribute": attr, "mode": mode})
        updated = update_draft_state(conn, draft_id, state, ops)

    return {
        "draft_id": draft_id,
        "draft_revision": updated["draft_revision"],
        "leg_id": leg_id,
        "attribute": attr,
        "base_entity_revision": bucket["base_entity_revision"],
    }


def set_error_script(
    storage: StorageManager,
    ctx: InvocationContext,
    draft_id: str,
    leg_id: str,
    rules: Any = None,
    preset: str | None = None,
    expected_revision: int | None = None,
) -> dict[str, Any]:
    """Cập nhật kịch bản xử lý lỗi của leg vào field-level delta trong bản nháp."""
    require_permission(ctx, "set_error_script", require_csrf_for_ui=True)
    with storage.transaction() as conn:
        leg = get_leg(conn, leg_id)
        if not leg:
            raise NotFoundError(f"Không tìm thấy leg '{leg_id}'")
        draft = load_mutable_draft(conn, ctx, draft_id)
        state, ops = draft["state"], draft["ops"]
        bucket = _ensure_leg_override_bucket(state, leg, expected_revision)
        fields = bucket["fields"]

        if preset and rules is None:
            fields["error_script_preset"] = preset
            fields["error_script"] = get_preset_script(preset)
        else:
            base = copy.deepcopy(fields.get("error_script") or leg["error_script"])
            fields["error_script_preset"] = preset or "custom"
            fields["error_script"] = normalize_error_script_rules(rules, base)

        ops.append({"tool": "set_error_script", "leg_id": leg_id, "preset": fields["error_script_preset"]})
        updated = update_draft_state(conn, draft_id, state, ops)

    return {
        "draft_id": draft_id,
        "draft_revision": updated["draft_revision"],
        "leg_id": leg_id,
        "preset": fields["error_script_preset"],
    }
