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
from app.atoms.L1_persistence.repo_catalog_clients import CatalogNotFoundError, CatalogValidationError, get_leg as _repo_get_leg
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair
from app.atoms.L1_persistence.repo_routing_drafts import RoutingConflictError, RoutingNotFoundError, RoutingRepoError
from app.atoms.L1_persistence.repo_routing_drafts import discard_draft as _repo_discard_draft
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.capability_and_gate import CAPABILITY_KEYS, validate_time_windows
from app.atoms.L2_domain.draft_ops_read import _UNSET, _find_tpl, _load_draft, _load_leg_ov, _parse_bool, _parse_int, _save_op
from app.atoms.L2_domain.error_script_engine import ErrorScriptValidationError, normalize_error_script, validate_error_script


def _chain_op(
    conn: DbPath | sqlite3.Connection,
    ctx: InvocationContext,
    draft_id: str,
    tool: str,
    tpl_ref: Any,
    leg_ref: Any,
    *,
    idx: int | None = None,
    now: float | None = None,
) -> dict[str, Any]:
    if not (lid := str(leg_ref or "").strip()):
        raise RoutingRepoError("leg_id is required")
    with transaction(conn) as tx:
        d, st = _load_draft(tx, ctx, draft_id, tool)
        _, tpl = _find_tpl(st.get("templates", []), tpl_ref)
        lgs, new_lgs = tpl["leg_ids"], tpl.setdefault("new_leg_ids", [])
        if tool == "add_leg":
            try:
                _repo_get_leg(tx, lid, include_credentials=False)
            except CatalogNotFoundError as exc:
                raise RoutingNotFoundError(str(exc)) from exc
            if lid in lgs:
                raise RoutingConflictError(f"Leg {lid} already in template {tpl['id']}")
            lgs.insert(len(lgs) if idx is None else max(0, min(idx, len(lgs))), lid)
            if lid not in new_lgs:
                new_lgs.append(lid)
        else:
            if lid not in lgs:
                raise RoutingNotFoundError(f"Leg {lid} not in template {tpl['id']}")
            lgs.remove(lid)
            if tool == "remove_leg" and lid in new_lgs:
                new_lgs.remove(lid)
            elif tool == "move_leg":
                lgs.insert(max(0, min(int(idx or 0), len(lgs))), lid)
        op_args = {"template_id": tpl["id"], "leg_id": lid, **({"to_index": idx} if tool == "move_leg" else {})}
        upd = _save_op(tx, d, st, tool, op_args, now)
    out: dict[str, Any] = {
        "draft_id": draft_id,
        "draft_revision": upd.draft_revision,
        "template_id": tpl["id"],
        "leg_id": lid,
        "leg_ids": list(lgs),
    }
    return {**out, "is_empty": len(lgs) == 0} if tool == "remove_leg" else out


def add_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None,
    leg: str | None = None, position: int | None = None, pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    praw = position if position is not None else pos
    idx = None if praw is None else _parse_int(praw, "position")
    return _chain_op(conn, ctx, draft_id, "add_leg", template_id or template, leg_id or leg, idx=idx, now=now)


def remove_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None,
    leg: str | None = None, now: float | None = None,
) -> dict[str, Any]:
    return _chain_op(conn, ctx, draft_id, "remove_leg", template_id or template, leg_id or leg, now=now)


def move_leg(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, template_id: str | None = None, template: str | None = None, leg_id: str | None = None,
    leg: str | None = None, to_index: int | None = None, position: int | None = None,
    pos: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    iraw = to_index if to_index is not None else (position if position is not None else pos)
    if iraw is None:
        raise RoutingRepoError("to_index is required")
    return _chain_op(
        conn, ctx, draft_id, "move_leg", template_id or template, leg_id or leg,
        idx=_parse_int(iraw, "to_index"), now=now,
    )


_ATTR_ALIASES = {
    "max_context": "allow_context_up_to",
    "max_output": "allow_output_up_to",
    "time_window": "time_windows",
    "time_windows": "time_windows",
    "allow_context_up_to": "allow_context_up_to",
    "allow_output_up_to": "allow_output_up_to",
    "max_requests_per_turn": "max_requests_per_turn",
    "allow_requests_per_turn": "allow_requests_per_turn",
    "stop_on_turn_limit": "stop_on_turn_limit",
    "turn_limit_stop_400": "stop_on_turn_limit",
    "enabled": "enabled",
}


def set_attribute(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str,
    *, leg_id: str | None = None, leg: str | None = None, template_id: str | None = None,
    template: str | None = None, attr: str | None = None, attribute: str | None = None,
    value: Any = _UNSET, mode: Any = _UNSET, expected_revision: int | None = None, now: float | None = None,
) -> dict[str, Any]:
    lid = str((leg_id or leg) or "").strip()
    tid = str((template_id or template) or "").strip()
    raw_a = str((attr if attr is not None else attribute) or "").strip()
    val = value if value is not _UNSET else mode
    if not raw_a or val is _UNSET or (not lid and not tid):
        raise RoutingRepoError("leg_id (or template_id), attr, and value are required")
    anorm = _ATTR_ALIASES.get(raw_a.lower(), raw_a.upper() if raw_a.upper() in CAPABILITY_KEYS else raw_a)
    if tid and not lid:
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
        if anorm == "enabled":
            fields["enabled"] = _parse_bool(val)
        elif anorm in CAPABILITY_KEYS:
            try:
                cval = json.loads(val) if isinstance(val, str) and val.strip().startswith("{") else val
            except json.JSONDecodeError as exc:
                raise RoutingRepoError(f"Invalid capability JSON: {exc}") from exc
            cmode = str(cval.get("mode") if isinstance(cval, Mapping) else cval).strip().lower()
            if cmode not in {"allow", "block"}:
                raise RoutingRepoError(f"Invalid capability mode: {cmode!r}")
            cat_sup = bool(lg.get("catalog_capabilities", {}).get(anorm, {}).get("supported", True))
            sup = cat_sup and bool(lg["capabilities"].get(anorm, {}).get("supported", True))
            fields.setdefault("capabilities", {})[anorm] = {"supported": sup, "mode": cmode}
        elif anorm in ("allow_context_up_to", "allow_output_up_to"):
            fields[anorm] = _parse_int(val, anorm)
        elif anorm in ("max_requests_per_turn", "allow_requests_per_turn"):
            try:
                mt, at = normalize_turn_limit_pair(
                    val if anorm == "max_requests_per_turn" else None,
                    val if anorm == "allow_requests_per_turn" else None,
                    has_max=(anorm == "max_requests_per_turn"), has_allow=(anorm == "allow_requests_per_turn"),
                    cur_max=fields.get("max_requests_per_turn", lg.get("max_requests_per_turn")),
                    cur_allow=fields.get("allow_requests_per_turn", lg.get("allow_requests_per_turn")),
                )
            except CatalogValidationError as exc:
                raise RoutingRepoError(str(exc)) from exc
            fields["max_requests_per_turn"], fields["allow_requests_per_turn"] = mt, at
        elif anorm == "time_windows":
            try:
                tw = json.loads(val) if isinstance(val, str) else val
            except json.JSONDecodeError as exc:
                raise RoutingRepoError(f"Invalid time_windows JSON: {exc}") from exc
            tw = [dict(tw)] if isinstance(tw, Mapping) else tw
            if not isinstance(tw, list):
                raise RoutingRepoError("time_windows must be a list")
            if errs := validate_time_windows(tw):
                raise RoutingRepoError("; ".join(errs))
            fields["time_windows"] = tw
        else:
            raise RoutingRepoError(f"Unsupported attribute: {raw_a!r}")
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
        ov.setdefault("fields", {}).update({"error_script_preset": eff_preset, "error_script": norm})
        upd = _save_op(tx, d, st, "set_error_script", {"leg_id": lid, "preset": eff_preset}, now)
    return {
        "draft_id": draft_id,
        "draft_revision": upd.draft_revision,
        "leg_id": lid,
        "error_script_preset": eff_preset,
        "error_script": norm,
    }


def discard_draft(
    conn: DbPath | sqlite3.Connection, ctx: InvocationContext, draft_id: str, *, now: float | None = None,
) -> dict[str, Any]:
    with transaction(conn) as tx:
        _load_draft(tx, ctx, draft_id, "discard_draft")
        upd = _repo_discard_draft(tx, draft_id, now=now)
    return {"draft_id": upd.draft_id, "status": upd.status, "draft_revision": upd.draft_revision}
