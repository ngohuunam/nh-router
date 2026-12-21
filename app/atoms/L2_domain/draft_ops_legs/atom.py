"""[ATOM] L2_domain/draft_ops_legs — Draft leg chain mutations, attribute overrides, error scripts, and discard
Layer: L2_domain
CLI: nhctl draft add-leg|remove-leg|move-leg|set-attr|set-error-script|discard | Tool: add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft args -> Outputs: dict
"""
from __future__ import annotations

import copy
import json
import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogNotFoundError, CatalogValidationError, get_leg as _repo_get_leg, get_provider as _repo_get_prov,
)
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingConflictError, RoutingNotFoundError, RoutingRepoError, discard_draft as _repo_discard_draft,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair, normalize_turn_limit_scope
from app.atoms.L2_domain.capability_and_gate import CAPABILITY_KEYS, validate_time_windows
from app.atoms.L2_domain.draft_ops_chains import add_hook, add_subchain, ensure_tpl_items, mutate_leg_in_items, set_template_items
from app.atoms.L2_domain.draft_ops_read import _UNSET, _find_tpl, _load_draft, _load_leg_ov, _parse_bool, _parse_int, _save_op
from app.atoms.L2_domain.error_script_engine import ErrorScriptValidationError, normalize_error_script, validate_error_script
from app.atoms.L2_domain.turn_limit_validator import validate_leg_turn_limit_script


def _chk_tl_script(tx: sqlite3.Connection, lid: str, fields: Mapping[str, Any], es: Any) -> None:
    full_lg = _repo_get_leg(tx, lid, include_credentials=True)
    prov = _repo_get_prov(tx, full_lg["provider_id"])
    if errs := validate_leg_turn_limit_script({**full_lg, **fields}, prov, es, leg_id=lid):
        raise RoutingRepoError(errs[0])


def _chain_op(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, tool: str,
    tpl_ref: Any, leg_ref: Any, *, idx: int | None = None, enabled: bool | None = None, now: float | None = None,
) -> dict[str, Any]:
    if not (lid := str(leg_ref or "").strip()):
        raise RoutingRepoError("leg_id is required")
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, tool)
        _, tpl = _find_tpl(st.get("templates", []), tpl_ref)
        ensure_tpl_items(tpl)
        lgs = tpl["leg_ids"]
        if tool == "add_leg":
            try:
                _repo_get_leg(tx, lid, include_credentials=False)
            except CatalogNotFoundError as exc:
                raise RoutingNotFoundError(str(exc)) from exc
            if lid in lgs:
                raise RoutingConflictError(f"Leg {lid} already in template {tpl['id']}")
        elif lid not in lgs:
            raise RoutingNotFoundError(f"Leg {lid} not in template {tpl['id']}")
        mutate_leg_in_items(tpl, tool, lid, idx=idx, enabled=enabled)
        extra_args = {"to_index": idx} if tool == "move_leg" else (
            {"attr": "enabled", "value": bool(enabled)} if tool == "set_attribute" else {}
        )
        op_args = {"template_id": tpl["id"], "leg_id": lid, **extra_args}
        upd = _save_op(tx, d, st, tool, op_args, now)
    out: dict[str, Any] = {
        "draft_id": draft_id, "draft_revision": upd.draft_revision, "template_id": tpl["id"],
        "leg_id": lid, "leg_ids": list(tpl["leg_ids"]), "items": copy.deepcopy(tpl["items"]),
    }
    if tool == "remove_leg":
        return {**out, "is_empty": len(tpl["leg_ids"]) == 0}
    return {**out, "enabled": bool(enabled)} if tool == "set_attribute" else out


def add_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None,
    leg: str | None = None, position: int | None = None, pos: int | None = None,
    item: Mapping[str, Any] | None = None, hook: Mapping[str, Any] | None = None,
    sub_template_id: str | None = None, item_type: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    praw = position if position is not None else pos
    if isinstance(item, Mapping) and (itype := str(item.get("type") or "").strip()) in {"hook", "template"}:
        if itype == "hook":
            hook = item
        else:
            sub_template_id = item.get("template_id") or item.get("sub_template_id")
    elif isinstance(item, Mapping) and item.get("type") == "leg":
        leg_id = item.get("leg_id") or leg_id
    if isinstance(hook, Mapping) or item_type == "hook":
        hk = dict(hook or {})
        return add_hook(
            conn, ctx, draft_id, template_id=template_id, template=template,
            hook_type=str(hk.get("hook_type") or "override_ua"), ua_mode=hk.get("ua_mode"),
            user_agent=hk.get("user_agent"), headers=hk.get("headers"),
            hook_id=hk.get("id"), label=hk.get("label"), position=praw, now=now,
        )
    if sub_template_id is not None or item_type == "template":
        return add_subchain(
            conn, ctx, draft_id, template_id=template_id, template=template,
            sub_template_id=sub_template_id, position=praw, now=now,
        )
    idx = None if praw is None else _parse_int(praw, "position")
    return _chain_op(conn, ctx, draft_id, "add_leg", template_id or template, leg_id or leg, idx=idx, now=now)


def remove_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None, leg: str | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    return _chain_op(conn, ctx, draft_id, "remove_leg", template_id or template, leg_id or leg, now=now)


def move_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None, leg: str | None = None,
    to_index: int | None = None, position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    if (iraw := to_index if to_index is not None else (position if position is not None else pos)) is None:
        raise RoutingRepoError("to_index is required")
    return _chain_op(conn, ctx, draft_id, "move_leg", template_id or template, leg_id or leg, idx=_parse_int(iraw, "to_index"), now=now)


_ATTR_ALIASES = {
    "max_context": "allow_context_up_to", "max_output": "allow_output_up_to", "time_window": "time_windows",
    "time_windows": "time_windows", "allow_context_up_to": "allow_context_up_to", "allow_output_up_to": "allow_output_up_to",
    "max_requests_per_turn": "max_requests_per_turn", "allow_requests_per_turn": "allow_requests_per_turn",
    "turn_limit_scope": "turn_limit_scope", "stop_on_turn_limit": "stop_on_turn_limit",
    "turn_limit_stop_400": "stop_on_turn_limit", "enabled": "enabled", "items": "items",
}


def set_attribute(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, leg_id: str | None = None, leg: str | None = None, template_id: str | None = None,
    template: str | None = None, attr: str | None = None, attribute: str | None = None,
    value: Any = _UNSET, mode: Any = _UNSET, expected_revision: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    lid, tid = str((leg_id or leg) or "").strip(), str((template_id or template) or "").strip()
    raw_a = str((attr if attr is not None else attribute) or "").strip()
    val = value if value is not _UNSET else mode
    if not raw_a or val is _UNSET or (not lid and not tid):
        raise RoutingRepoError("leg_id (or template_id), attr, and value are required")
    anorm = _ATTR_ALIASES.get(raw_a.lower(), raw_a.upper() if raw_a.upper() in CAPABILITY_KEYS else raw_a)
    if tid and lid:
        if anorm != "enabled":
            raise RoutingRepoError(f"Unsupported chain leg attribute: {raw_a!r}")
        return _chain_op(conn, ctx, draft_id, "set_attribute", tid, lid, enabled=_parse_bool(val), now=now)
    if tid and not lid:
        if anorm == "items":
            return set_template_items(conn, ctx, draft_id, template_id=tid, items=val, now=now)
        if anorm != "stop_on_turn_limit":
            raise RoutingRepoError(f"Unsupported template attribute: {raw_a!r}")
        bval = _parse_bool(val)
        with transaction(conn) as tx:
            d, st = _load_draft(tx, ctx, draft_id, "set_attribute")
            _, tpl = _find_tpl(st.get("templates", []), tid)
            tpl[anorm] = bval
            upd = _save_op(tx, d, st, "set_attribute", {"template_id": tpl["id"], "attr": anorm, "value": bval}, now)
        return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "template_id": tpl["id"], "template": copy.deepcopy(tpl)}
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "set_attribute")
        lg, ov = _load_leg_ov(tx, st, lid, expected_revision)
        fields = ov.setdefault("fields", {})
        try:
            if anorm == "enabled":
                fields["enabled"] = _parse_bool(val)
            elif anorm == "model_id":
                if not isinstance(val, str) or not val.strip():
                    raise RoutingRepoError("model_id must be a non-empty string")
                fields[anorm] = val.strip()
            elif anorm in CAPABILITY_KEYS:
                cval = json.loads(val) if isinstance(val, str) and val.strip().startswith("{") else val
                cmode = str(cval.get("mode") if isinstance(cval, Mapping) else cval).strip().lower()
                if cmode not in {"allow", "block"}:
                    raise RoutingRepoError(f"Invalid capability mode: {cmode!r}")
                cat_sup = bool(lg.get("catalog_capabilities", {}).get(anorm, {}).get("supported", True))
                sup = cat_sup and bool(lg["capabilities"].get(anorm, {}).get("supported", True))
                fields.setdefault("capabilities", {})[anorm] = {"supported": sup, "mode": cmode}
            elif anorm in ("allow_context_up_to", "allow_output_up_to"):
                fields[anorm] = _parse_int(val, anorm)
            elif anorm == "turn_limit_scope":
                fields["turn_limit_scope"] = normalize_turn_limit_scope(val, default=None)
            elif anorm in ("max_requests_per_turn", "allow_requests_per_turn"):
                mt, at = normalize_turn_limit_pair(
                    val if anorm == "max_requests_per_turn" else None,
                    val if anorm == "allow_requests_per_turn" else None,
                    has_max=(anorm == "max_requests_per_turn"), has_allow=(anorm == "allow_requests_per_turn"),
                    cur_max=fields.get("max_requests_per_turn", lg.get("max_requests_per_turn")),
                    cur_allow=fields.get("allow_requests_per_turn", lg.get("allow_requests_per_turn")),
                )
                fields["max_requests_per_turn"], fields["allow_requests_per_turn"] = mt, at
                if mt is None or int(mt) <= 0:
                    _chk_tl_script(tx, lid, fields, fields.get("error_script", lg.get("error_script")))
            elif anorm == "time_windows":
                tw = json.loads(val) if isinstance(val, str) else val
                tw = [dict(tw)] if isinstance(tw, Mapping) else tw
                if not isinstance(tw, list):
                    raise RoutingRepoError("time_windows must be a list")
                if errs := validate_time_windows(tw):
                    raise RoutingRepoError("; ".join(errs))
                fields["time_windows"] = tw
            else:
                raise RoutingRepoError(f"Unsupported attribute: {raw_a!r}")
        except (CatalogValidationError, json.JSONDecodeError) as exc:
            raise RoutingRepoError(str(exc)) from exc
        upd = _save_op(tx, d, st, "set_attribute", {"leg_id": lid, "attr": anorm, "value": val}, now)
    return {"draft_id": draft_id, "draft_revision": upd.draft_revision, "leg_id": lid, "leg_override": copy.deepcopy(ov)}


def set_error_script(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, leg_id: str | None = None, leg: str | None = None, preset: str | None = "standard",
    rules: Any = None, rules_json: Any = None, expected_revision: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    eff_preset = str(preset or "").strip() or "standard"
    raw_rules = rules if rules is not None else rules_json
    if isinstance(raw_rules, str) and not raw_rules.strip():
        raw_rules = None
    if not (lid := str((leg_id or leg) or "").strip()):
        raise RoutingRepoError("leg_id is required")
    try:
        normalize_error_script(raw_rules, preset=eff_preset, fill_missing=False)
    except ErrorScriptValidationError as exc:
        raise RoutingRepoError(str(exc)) from exc
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, "set_error_script")
        lg, ov = _load_leg_ov(tx, st, lid, expected_revision)
        ov_es = ov.get("fields", {}).get("error_script")
        base = (ov_es or lg.get("error_script")) if (eff_preset == "custom" and raw_rules is not None) else None
        try:
            norm = normalize_error_script(raw_rules, preset=eff_preset, base_script=base)
        except ErrorScriptValidationError as exc:
            raise RoutingRepoError(str(exc)) from exc
        if errs := validate_error_script(norm)[0]:
            raise RoutingRepoError("; ".join(errs))
        _chk_tl_script(tx, lid, ov.get("fields", {}), norm)
        ov.setdefault("fields", {}).update({"error_script_preset": eff_preset, "error_script": norm})
        upd = _save_op(tx, d, st, "set_error_script", {"leg_id": lid, "preset": eff_preset}, now)
    return {
        "draft_id": draft_id, "draft_revision": upd.draft_revision, "leg_id": lid,
        "error_script_preset": eff_preset, "error_script": norm,
    }


def discard_draft(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, now: float | None = None,
) -> dict[str, Any]:
    with transaction(conn) as tx:
        _load_draft(tx, ctx, draft_id, "discard_draft")
        upd = _repo_discard_draft(tx, draft_id, now=now)
    return {"draft_id": upd.draft_id, "status": upd.status, "draft_revision": upd.draft_revision}
