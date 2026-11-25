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
            t_legs = list(t.get("leg_ids") or ())
            if t_legs != list(lt.leg_ids):
                aff_tpls.append(tid)
                lines.append(f"Sửa chuỗi leg của '{t['name']}': {list(lt.leg_ids)} -> {t_legs}")
                if len(t_legs) == 0 and len(lt.leg_ids) > 0:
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

    llegs = {str(lg["id"]): lg for lg in (catalog.get("legs") or ())}
    for lid, ov in (state.get("leg_overrides") or {}).items():
        if not isinstance(ov, Mapping) or lid not in llegs:
            continue
        f = ov.get("fields", ov)
        if not isinstance(f, Mapping) or not f:
            continue
        lg, ch = llegs[lid], []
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
            "allow_requests_per_turn", "time_windows", "error_script_preset", "error_script",
        ):
            if k in f and f[k] != lg.get(k):
                ch.append(k)
        if ch:
            lines.append(f"Sửa thuộc tính leg {lid} ({', '.join(ch)})")
            aff_tpls.extend(str(t["id"]) for t in (state.get("templates") or ()) if lid in (t.get("leg_ids") or ()))

    deleted = {str(x) for x in (state.get("deleted_client_ids") or ())}
    for c in live.clients:
        cid = str(c["id"])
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
        if cid not in deleted and any(tid and str(tid) in aff_set for tid in slots.values()):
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
