"""[ATOM] L2_domain/draft_validator — Draft state validation and snapshot helpers
Layer: L2_domain
CLI: nhctl draft validate | Tool: validate
Tx: owner | Inputs: DbPath | Connection, draft_id, InvocationContext -> Outputs: ValidationResult
"""
from __future__ import annotations

import copy
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, require_draft_access
from app.atoms.L1_persistence.repo_catalog_clients import CatalogValidationError, list_catalog, list_clients
from app.atoms.L1_persistence.turn_usage_tracker import normalize_turn_limit_pair, normalize_turn_limit_scope
from app.atoms.L1_persistence.repo_routing_drafts import REQUEST_TYPES, RoutingConflictError, RoutingRepoError, get_draft
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction
from app.atoms.L2_domain.capability_and_gate import CAPABILITY_KEYS, validate_time_windows
from app.atoms.L2_domain.chain_expander import expand_template_chain, validate_templates_chains
from app.atoms.L2_domain.draft_ops_read import validate_draft_client_mutations
from app.atoms.L2_domain.draft_ops_route_policy import validate_draft_route_policies
from app.atoms.L2_domain.error_script_engine import (
    VALID_PRESETS, ErrorScriptValidationError, normalize_error_script, validate_error_script,
)
from app.atoms.L2_domain.routing_selector import SelectorValidationError, overlay_draft_state
from app.atoms.L2_domain.turn_limit_validator import validate_leg_turn_limit_script

_SLOT_CAP = {"TEXT_TOOL": "TEXT", "VISION": "VISION", "IMAGE": "IMAGE", "VIDEO": "VIDEO"}
_LEG_ATTR_KEYS = (
    "model_id", "enabled", "capabilities", "allow_context_up_to", "allow_output_up_to",
    "max_requests_per_turn", "allow_requests_per_turn", "turn_limit_scope",
    "time_windows", "error_script_preset", "error_script",
)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _uniq(seq: Sequence[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(seq))


def _leg_attrs(lg: Mapping[str, Any]) -> dict[str, Any]:
    return {k: copy.deepcopy(lg[k]) for k in _LEG_ATTR_KEYS if k in lg}


def _capture_leg_snapshots(
    state: Mapping[str, Any],
    cat: Mapping[str, Any],
    clis: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    pre = {str(lg["id"]): _leg_attrs(lg) for lg in (cat.get("legs") or ())}
    post = overlay_draft_state(state, cat, clis)
    prev = {
        str(lid): pre[str(lid)]
        for lid, ov in (state.get("leg_overrides") or {}).items()
        if str(lid) in pre and isinstance(ov, Mapping) and ov.get("fields", ov)
    }
    return {lid: _leg_attrs(lg) for lid, lg in post["legs_by_id"].items()}, prev


class DraftValidationError(RoutingRepoError):
    http_status, cli_exit_code, code = 400, 2, "DRAFT_VALIDATION_ERROR"

    def __init__(self, message: str, *, errors: Sequence[str] = (), warnings: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.errors, self.warnings = tuple(errors), tuple(warnings)


@dataclass(frozen=True, slots=True)
class ValidationResult:
    valid: bool
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"valid": self.valid, "errors": list(self.errors), "warnings": list(self.warnings)}


def _merge_live_clients(state: Mapping[str, Any], clients: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    st = copy.deepcopy(dict(state))
    deleted = {str(x) for x in (st.get("deleted_client_ids") or ())}
    live_map = {str(c["id"]): c for c in clients}
    assigns = {
        str(cid): dict(sl)
        for cid, sl in (st.get("client_assignments") or {}).items()
        if str(cid) in live_map and str(cid) not in deleted
    }
    for cid, c in live_map.items():
        if cid not in deleted and cid not in assigns:
            assigns[cid] = dict(c.get("assignments") or {rt: None for rt in REQUEST_TYPES})
    st["client_assignments"] = assigns
    return st


def _validate_state(
    state: Mapping[str, Any],
    catalog: Mapping[str, Any],
    clients: Sequence[Mapping[str, Any]],
    *,
    check_rev: bool,
    allow_empty_baseline: bool = False,
) -> tuple[ValidationResult, bool]:
    errors, warnings, has_rev_conflict, can_overlay = [], [], False, True
    live_legs = {str(lg["id"]): lg for lg in (catalog.get("legs") or ())}
    for lid, ov in (state.get("leg_overrides") or {}).items():
        if str(lid) not in live_legs:
            errors.append(f"Leg {lid} không tồn tại trong catalog")
            continue
        fields = ov.get("fields", ov) if isinstance(ov, Mapping) else {}
        if not isinstance(fields, Mapping):
            errors.append(f"leg_overrides[{lid}] không hợp lệ")
            can_overlay = False
            continue
        if "model_id" in fields and (not isinstance(fields["model_id"], str) or not fields["model_id"].strip()):
            errors.append(f"{lid}.model_id phải là chuỗi không rỗng")
            can_overlay = False
        if check_rev and fields and isinstance(ov, Mapping) and ov.get("base_entity_revision") is not None:
            if int(live_legs[str(lid)]["entity_revision"]) != int(ov["base_entity_revision"]):
                has_rev_conflict = True
                errors.append(f"Xung đột entity_revision cho leg {lid}")
        for bkey in ("allow_context_up_to", "allow_output_up_to"):
            if bkey in fields and not _is_int(fields[bkey]):
                errors.append(f"{lid}.{bkey} phải là số nguyên")
                can_overlay = False
        if "max_requests_per_turn" in fields or "allow_requests_per_turn" in fields:
            try:
                normalize_turn_limit_pair(
                    fields.get("max_requests_per_turn"), fields.get("allow_requests_per_turn"),
                    has_max="max_requests_per_turn" in fields, has_allow="allow_requests_per_turn" in fields,
                    cur_max=live_legs[str(lid)].get("max_requests_per_turn"),
                    cur_allow=live_legs[str(lid)].get("allow_requests_per_turn"),
                )
            except CatalogValidationError as exc:
                errors.append(f"{lid}: {exc}")
                can_overlay = False
        if "turn_limit_scope" in fields:
            try:
                normalize_turn_limit_scope(fields["turn_limit_scope"], default=None)
            except CatalogValidationError as exc:
                errors.append(f"{lid}: {exc}")
                can_overlay = False
        if "error_script_preset" in fields and str(fields["error_script_preset"]) not in VALID_PRESETS:
            errors.append(f"{lid}.error_script_preset không hợp lệ: {fields['error_script_preset']!r}")
            can_overlay = False
        if "error_script" in fields:
            live_lg = live_legs[str(lid)]
            prev_p = str(live_lg.get("error_script_preset") or "")
            eff_p = str(fields.get("error_script_preset") or prev_p or "standard")
            reset_b = eff_p != "custom" and "error_script_preset" in fields and eff_p != prev_p
            base_es = None if reset_b else live_lg.get("error_script")
            try:
                normalize_error_script(fields["error_script"], preset=eff_p, base_script=base_es)
            except ErrorScriptValidationError as exc:
                errors.append(f"{lid}.error_script: {exc}")
                can_overlay = False
    try:
        view = overlay_draft_state(state, catalog, clients) if can_overlay else None
    except (SelectorValidationError, TypeError, ValueError) as exc:
        errors.append(str(exc))
        view = None
    if view is None:
        return ValidationResult(False, _uniq(errors), _uniq(warnings)), has_rev_conflict
    errors.extend(validate_draft_client_mutations(
        {str(c["id"]): c for c in clients}, state.get("deleted_client_ids") or (), state.get("client_renames") or {},
    ))
    deleted = {str(x) for x in (state.get("deleted_client_ids") or ())}
    tpls, tpl_by_id = view["templates"], view["templates_by_id"]
    errors.extend(validate_draft_route_policies(state, view, clients, deleted))
    tpl_errs, used_legs, expanded_legs = validate_templates_chains(tpls, live_legs)
    errors.extend(tpl_errs)
    for t in tpls:
        t_steps = expand_template_chain(t, tpl_by_id).steps
        if t_steps and all(not s.enabled for s in t_steps):
            warnings.append(f"Template '{t['name']}' đang tắt toàn bộ leg trên dây")
    for c in clients:
        cid = str(c["id"])
        if cid in deleted:
            continue
        slots = view["clients_by_id"].get(cid, {}).get("assignments") or {}
        if not allow_empty_baseline and not c.get("is_internal") and not slots.get("TEXT_TOOL"):
            errors.append(f"Client '{c['name']}' thiếu template cho TEXT_TOOL")
        for rt, tid in slots.items():
            if tid and str(tid) not in tpl_by_id:
                errors.append(f"Client '{c['name']}' ({rt}) gán template không tồn tại: {tid}")
            elif tid and (tlgs := [x for x in expanded_legs.get(str(tid), ()) if str(x) in live_legs]):
                bcap = _SLOT_CAP.get(rt, "TEXT")
                enabled_tlgs = [
                    s.leg_id for s in expand_template_chain(tpl_by_id[str(tid)], tpl_by_id).steps
                    if s.enabled and s.leg_id in live_legs
                ]
                if not enabled_tlgs:
                    warnings.append(f"Template '{tpl_by_id[str(tid)]['name']}' đang tắt 100% leg cho '{c['name']}'")
                elif all(
                    view["legs_by_id"][str(x)]["capabilities"].get(bcap, {}).get("supported") is False
                    or str(view["legs_by_id"][str(x)]["capabilities"].get(bcap, {}).get("mode", "allow")).lower() == "block"
                    for x in enabled_tlgs
                ):
                    warnings.append(f"Template '{tpl_by_id[str(tid)]['name']}' chặn 100% {bcap} cho '{c['name']}'")

    for lid in sorted((used_legs | {str(k) for k in (state.get("leg_overrides") or {})}) & set(live_legs)):
        lg = view["legs_by_id"][lid]
        prov = view["providers_by_id"].get(str(lg.get("provider_id") or ""))
        for cap in CAPABILITY_KEYS:
            cat_sup = lg.get("catalog_capabilities", {}).get(cap, {}).get("supported", True)
            ecap = lg.get("capabilities", {}).get(cap, {})
            mode = str(ecap.get("mode", "allow")).lower() if isinstance(ecap, Mapping) else "invalid"
            if mode not in {"allow", "block"}:
                errors.append(f"{lid}.capabilities.{cap}.mode không hợp lệ")
            elif cat_sup is False and mode == "allow":
                errors.append(f"Leg {lid} không hỗ trợ {cap} nhưng đang bật allow")
        mc, ac = lg.get("max_context", 0), lg.get("allow_context_up_to", 0)
        mo, ao = lg.get("max_output", 0), lg.get("allow_output_up_to", 0)
        if not (_is_int(ac) and _is_int(mc) and 0 < ac <= mc):
            errors.append(f"Leg {lid}: allow_context_up_to ({ac}) vượt phạm vi (0, {mc}]")
        if not (_is_int(ao) and _is_int(mo) and 0 < ao <= mo):
            errors.append(f"Leg {lid}: allow_output_up_to ({ao}) vượt phạm vi (0, {mo}]")
        errors.extend(f"Leg {lid}: {e}" for e in validate_time_windows(lg.get("time_windows") or ()))
        if str(lg.get("error_script_preset") or "") not in VALID_PRESETS:
            errors.append(f"Leg {lid}: error_script_preset không hợp lệ")
        if str(lg.get("turn_limit_scope") or "turn") not in {"turn", "session"}:
            errors.append(f"Leg {lid}: turn_limit_scope không hợp lệ")
        se, sw = validate_error_script(lg.get("error_script") or {})
        errors.extend(f"Leg {lid}: {e}" for e in se)
        warnings.extend(f"Leg {lid}: {w}" for w in sw)
        errors.extend(validate_leg_turn_limit_script(lg, prov, lg.get("error_script"), leg_id=lid))
        if lid in used_legs:
            has_act = any(cr.get("status") == "active" for cr in (lg.get("credentials") or ()))
            if not lg.get("enabled") or prov is None or prov.get("status") != "active" or not has_act:
                warnings.append(f"Leg {lid} đang tắt, provider tạm dừng, hoặc chưa có key active")
    return ValidationResult(not errors, _uniq(errors), _uniq(warnings)), has_rev_conflict


def validate_draft(
    conn: DbPath | sqlite3.Connection,
    draft_id: str,
    *,
    ctx: InvocationContext | None = None,
) -> ValidationResult:
    with read_transaction(conn) as tx:
        d = get_draft(tx, draft_id)
        if ctx is not None:
            require_draft_access(ctx, d.owner_principal, mutate=False)
        if d.status != "open":
            raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
        cat, clis = list_catalog(tx), list_clients(tx)
    val, _ = _validate_state(_merge_live_clients(d.state, clis), cat, clis, check_rev=True)
    return val
