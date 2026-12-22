"""[ATOM] L2_domain/draft_diff_engine — Routing draft semantic diff computation
Layer: L2_domain
CLI: nhctl draft diff | Tool: diff
Tx: owner | Inputs: DbPath | Connection, draft_id, InvocationContext -> Outputs: DiffResult
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, require_draft_access
from app.atoms.L1_persistence.repo_catalog_clients import list_catalog, list_clients
from app.atoms.L1_persistence.repo_routing_drafts import (
    REQUEST_TYPES,
    RoutingConflictError,
    get_draft,
    get_live_routing_state,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction
from app.atoms.L2_domain.chain_expander import expand_template_chain, template_items_of
from app.atoms.L2_domain.draft_validator import _merge_live_clients, _uniq


@dataclass(frozen=True, slots=True)
class DiffResult:
    draft_id: str
    base_version: int
    draft_revision: int
    changes_count: int
    summary_lines: tuple[str, ...]
    is_destructive: bool
    affected_templates: tuple[str, ...]
    affected_clients: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "draft_id": self.draft_id,
            "base_version": self.base_version,
            "draft_revision": self.draft_revision,
            "changes_count": self.changes_count,
            "summary_lines": list(self.summary_lines),
            "summary": " · ".join(self.summary_lines),
            "is_destructive": self.is_destructive,
            "affected_templates": list(self.affected_templates),
            "affected_clients": list(self.affected_clients),
        }


def _item_sig(it: Mapping[str, Any]) -> str:
    itype = str(it.get("type") or "")
    if itype == "leg":
        lid = str(it.get("leg_id") or "")
        return f"{lid} (tắt)" if it.get("enabled") is False else lid
    if itype == "template":
        return f"@{it.get('template_id') or it.get('sub_template_id') or ''}"
    return f"hook:{it.get('id') or it.get('hook_type') or 'hook'}"


def _norm_items_cmp(items: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for it in items:
        if not isinstance(it, Mapping):
            continue
        itype = str(it.get("type") or "")
        if itype == "leg":
            entry: dict[str, Any] = {"type": "leg", "leg_id": str(it.get("leg_id") or "")}
            if it.get("enabled") is False:
                entry["enabled"] = False
            out.append(entry)
        elif itype == "template":
            out.append({"type": "template", "template_id": str(it.get("template_id") or it.get("sub_template_id") or "")})
        else:
            out.append({k: v for k, v in it.items()})
    return out


def _policy_slots(policies: Any, client_id: str) -> Mapping[str, Any]:
    slots = policies.get(client_id) if isinstance(policies, Mapping) else None
    return slots if isinstance(slots, Mapping) else {}


def _policy_templates(rules: Any) -> list[str]:
    if not isinstance(rules, (list, tuple)):
        return []
    return [r["template_id"] for r in rules if isinstance(r, Mapping) and isinstance(r.get("template_id"), str)]


def _compute_diff(
    draft_id: str,
    base_ver: int,
    rev: int,
    state: Mapping[str, Any],
    live: Any,
    catalog: Mapping[str, Any],
) -> DiffResult:
    lines: list[str] = []
    destr = False
    aff_tpls: list[str] = []
    aff_clis: list[str] = []
    ltpls = {t.id: t for t in live.templates}
    dtpls = {str(t["id"]): t for t in (state.get("templates") or ())}
    for tid, t in ltpls.items():
        if tid not in dtpls:
            destr = True
            aff_tpls.append(tid)
            lines.append(f"Xóa template '{t.name}' ({tid})")
    for tid, t in dtpls.items():
        if tid not in ltpls:
            aff_tpls.append(tid)
            lines.append(f"Tạo template '{t['name']}' ({tid})")
        else:
            lt = ltpls[tid]
            if str(t["name"]) != lt.name:
                aff_tpls.append(tid)
                lines.append(f"Đổi tên template {tid}: '{lt.name}' -> '{t['name']}'")
            d_items, l_items = _norm_items_cmp(template_items_of(t)), _norm_items_cmp(template_items_of(lt))
            if d_items != l_items:
                aff_tpls.append(tid)
                l_sigs, d_sigs = [_item_sig(it) for it in l_items], [_item_sig(it) for it in d_items]
                lines.append(f"Sửa chuỗi của '{t['name']}': {l_sigs} -> {d_sigs}")
                l_enabled = {it["leg_id"] for it in l_items if it.get("type") == "leg" and it.get("enabled") is not False}
                d_disabled = {it["leg_id"] for it in d_items if it.get("type") == "leg" and it.get("enabled") is False}
                if (len(d_items) == 0 and len(l_items) > 0) or (l_enabled & d_disabled):
                    destr = True
            new_stop = bool(t.get("stop_on_turn_limit", False))
            if new_stop != bool(getattr(lt, "stop_on_turn_limit", False)):
                aff_tpls.append(tid)
                mode_lbl = "trả 400 (dừng dây)" if new_stop else "failover sang leg tiếp theo"
                lines.append(f"Đổi chính sách hết lượt của '{t['name']}': {mode_lbl}")
    live_order = [t.id for t in live.templates]
    draft_order = [str(t["id"]) for t in (state.get("templates") or ())]
    live_common = [tid for tid in live_order if tid in dtpls]
    draft_common = [tid for tid in draft_order if tid in ltpls]
    if len(live_common) >= 2 and live_common != draft_common:
        lines.append("Thay đổi thứ tự hiển thị các template")

    exp_legs_map = {tid: {s.leg_id for s in expand_template_chain(t, dtpls).steps} for tid, t in dtpls.items()}
    llegs = {str(lg["id"]): lg for lg in (catalog.get("legs") or ())}
    for lid, ov in (state.get("leg_overrides") or {}).items():
        if not isinstance(ov, Mapping) or lid not in llegs:
            continue
        f = ov.get("fields", ov)
        if not isinstance(f, Mapping) or not f:
            continue
        lg, ch = llegs[lid], []
        if "model_id" in f and str(f["model_id"]).strip() != str(lg.get("model_id") or ""):
            ch.append(f"model_id: {lg.get('model_id', '')} -> {str(f['model_id']).strip()}")
        if "enabled" in f and bool(f["enabled"]) != bool(lg["enabled"]):
            ch.append(f"enabled={bool(f['enabled'])}")
            destr = destr or (bool(lg["enabled"]) and not bool(f["enabled"]))
        for ck, cv in (f.get("capabilities") or {}).items():
            live_cfg = lg.get("capabilities", {}).get(ck) or {}
            if not isinstance(cv, Mapping):
                continue
            live_mode, live_sup = live_cfg.get("mode", "allow"), live_cfg.get("supported", True)
            new_mode, new_sup = cv.get("mode", live_mode), cv.get("supported", live_sup)
            if new_mode != live_mode:
                ch.append(f"{ck}={new_mode}")
                destr = destr or (live_mode == "allow" and new_mode == "block")
            if bool(new_sup) != bool(live_sup):
                ch.append(f"{ck} supported={bool(new_sup)}")
                destr = destr or (bool(live_sup) and not bool(new_sup))
        for k in (
            "allow_context_up_to", "allow_output_up_to", "max_requests_per_turn",
            "allow_requests_per_turn", "turn_limit_scope", "time_windows", "error_script_preset", "error_script",
        ):
            if k in f and f[k] != lg.get(k):
                ch.append(k)
        if ch:
            lines.append(f"Sửa thuộc tính leg {lid} ({', '.join(ch)})")
            aff_tpls.extend(tid for tid, lset in exp_legs_map.items() if lid in lset)

    deleted = {str(x) for x in (state.get("deleted_client_ids") or ())}
    draft_policies = state.get("client_route_policies", live.client_route_policies)
    for c in live.clients:
        cid = str(c["id"])
        lpol = _policy_slots(live.client_route_policies, cid)
        dpol = {} if cid in deleted else _policy_slots(draft_policies, cid)
        for rt in REQUEST_TYPES:
            before, after = lpol.get(rt) or [], dpol.get(rt) or []
            if before != after:
                old_tids, new_tids = _policy_templates(before), _policy_templates(after)
                aff_clis.append(cid)
                aff_tpls.extend(old_tids + new_tids)
                changes = f"{old_tids} -> {new_tids}" if old_tids != new_tids else f"sửa điều kiện/thứ tự cho {new_tids}"
                lines.append(f"Sửa chính sách định tuyến {c['name']} ({cid}) [{rt}]: {changes}")
        if cid in deleted:
            destr = True
            aff_clis.append(cid)
            lines.append(f"Xóa client '{c['name']}' ({cid})")
            continue
        renames = state.get("client_renames") or {}
        if cid in renames and renames[cid] != c["name"]:
            aff_clis.append(cid)
            lines.append(f"Đổi tên client {cid}: '{c['name']}' -> '{renames[cid]}'")
        dslots = (state.get("client_assignments") or {}).get(cid) or {}
        lslots = live.client_assignments.get(cid) or {}
        for rt in REQUEST_TYPES:
            if dslots.get(rt) != lslots.get(rt):
                aff_clis.append(cid)
                lines.append(f"Gán {c['name']} [{rt}]: {lslots.get(rt)} -> {dslots.get(rt)}")
                if lslots.get(rt):
                    aff_tpls.append(str(lslots[rt]))
                if dslots.get(rt):
                    aff_tpls.append(str(dslots[rt]))
                if c.get("enabled") and lslots.get(rt) is not None:
                    destr = True
    aff_set = set(aff_tpls)
    for c in live.clients:
        cid = str(c["id"])
        slots = (state.get("client_assignments") or {}).get(cid) or live.client_assignments.get(cid) or {}
        policy_tids = [tid for rules in _policy_slots(draft_policies, cid).values() for tid in _policy_templates(rules)]
        if cid not in deleted and (any(tid and str(tid) in aff_set for tid in slots.values()) or aff_set.intersection(policy_tids)):
            aff_clis.append(cid)
    ul = _uniq(lines)
    return DiffResult(draft_id, base_ver, rev, len(ul), ul, destr, _uniq(aff_tpls), _uniq(aff_clis))


def diff_draft(
    conn: DbPath | sqlite3.Connection,
    draft_id: str,
    *,
    ctx: InvocationContext | None = None,
) -> DiffResult:
    with read_transaction(conn) as tx:
        d = get_draft(tx, draft_id)
        if ctx is not None:
            require_draft_access(ctx, d.owner_principal, mutate=False)
        if d.status != "open":
            raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
        live, cat, clis = get_live_routing_state(tx), list_catalog(tx), list_clients(tx)
    return _compute_diff(draft_id, d.base_version, d.draft_revision, _merge_live_clients(d.state, clis), live, cat)
