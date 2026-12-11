"""[ATOM] L2_domain/draft_hook_config — Normalize hook payloads and partial type changes
Layer: L2_domain
CLI: nhctl draft hook add|update | Tool: none
Tx: none | Inputs: hook Mapping, explicit changes -> Outputs: normalized hook dict
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.repo_routing_records import RoutingRepoError
from app.atoms.L1_persistence.repo_template_chains import normalize_template_items


def parse_chain_json(raw: Any, label: str) -> Any:
    if not isinstance(raw, str) or not raw.strip():
        return None if isinstance(raw, str) else raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RoutingRepoError(f"Invalid {label} JSON: {exc}") from exc


def normalize_draft_hook(hook: Mapping[str, Any], changes: Mapping[str, Any]) -> dict[str, Any]:
    """Apply supplied fields while retaining omitted fields and dropping stale policy."""
    cur = dict(hook)
    if (target := changes.get("hook_type")) is not None:
        if target != cur.get("hook_type"):
            stale = ("ua_mode", "user_agent", "headers") if target == "time_lock" else ("mode", "time_windows")
            for key in stale:
                cur.pop(key, None)
        cur["hook_type"] = target
    for key in ("ua_mode", "user_agent", "label", "mode"):
        if key not in changes:
            continue
        value = changes[key]
        if key != "mode" and (value is None or (isinstance(value, str) and not value.strip())):
            cur.pop(key, None)
        else:
            cur[key] = value
    for key in ("headers", "time_windows"):
        alias = f"{key}_json"
        if key not in changes and alias not in changes:
            continue
        value = parse_chain_json(changes[key] if key in changes else changes[alias], key)
        if key == "headers" and value is None:
            cur.pop(key, None)
        else:
            cur[key] = value
    return normalize_template_items({"items": [cur]})[0][0]
