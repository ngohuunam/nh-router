"""[ATOM] L2_domain/draft_verify_commit — Atomic draft commit, RAM snapshot publish, and version undo
Layer: L2_domain
CLI: nhctl draft commit, nhctl version undo | Tool: commit, undo_version
Tx: owner | Inputs: DbPath | Connection, InvocationContext, draft_id/version -> Outputs: CommitResult
"""
from __future__ import annotations

import copy
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.atoms.L0_foundation.principal_auth import (
    InvocationContext,
    Permission,
    require_draft_access,
    require_permission,
    requires_strict_draft_revision,
)
from app.atoms.L1_persistence.repo_catalog_clients import list_catalog, list_clients
from app.atoms.L1_persistence.repo_routing_drafts import (
    REQUEST_TYPES,
    RoutingConflictError,
    RoutingRepoError,
    apply_routing_snapshot,
    backfill_v1_leg_states,
    filter_stale_route_policies,
    get_draft,
    get_live_routing_state,
    get_previous_version,
    get_routing_state_meta,
    get_version,
    list_versions_after,
    opt_int,
    req_int,
)
from app.atoms.L1_persistence.repo_routing_snapshot import get_route_policy_client_identities
from app.atoms.L1_persistence.snapshot_ram_cache import (
    publish_snapshot,
    rebuild_snapshot_from_db,
    refresh_snapshot_from_db,
    snapshot_publish_lock,
)
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.draft_diff_engine import _compute_diff
from app.atoms.L2_domain.draft_validator import (
    DraftValidationError,
    _capture_leg_snapshots,
    _leg_attrs,
    _merge_live_clients,
    _validate_state,
)


@dataclass(frozen=True, slots=True)
class CommitResult:
    version: int
    catalog_revision: int
    diff_summary: str
    diff_lines: tuple[str, ...]
    committed_by: str
    committed_at: float
    warnings: tuple[str, ...] = ()
    draft_id: str | None = None
    target_version: int | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "version": self.version, "catalog_revision": self.catalog_revision,
            "diff_summary": self.diff_summary, "diff_lines": list(self.diff_lines),
            "committed_by": self.committed_by, "committed_at": self.committed_at,
            "warnings": list(self.warnings),
        }
        if self.draft_id is not None:
            out["draft_id"] = self.draft_id
        if self.target_version is not None:
            out["target_version"] = self.target_version
        return out


def _publish_after_tx(target: DbPath | sqlite3.Connection) -> None:
    with snapshot_publish_lock:
        if isinstance(target, sqlite3.Connection):
            publish_snapshot(rebuild_snapshot_from_db(target), force=True)
        else:
            refresh_snapshot_from_db(target, force=True)


def _apply_and_maybe_publish(
    target: DbPath | sqlite3.Connection, tx: sqlite3.Connection, snapshot: dict[str, Any],
    new_version: int, diff_summary: str, diff_lines: Sequence[str], actor_id: str,
    draft_id: str | None = None, *, check_rev: bool = True, ignore_missing: bool = False,
    warnings: tuple[str, ...] = (), target_version: int | None = None, now: float | None = None,
) -> CommitResult:
    ver = apply_routing_snapshot(
        tx, snapshot=snapshot, new_version=new_version, diff_summary=diff_summary, diff_lines=diff_lines,
        committed_by=actor_id, draft_id=draft_id, check_entity_revisions=check_rev,
        ignore_missing_leg_overrides=ignore_missing, now=now,
    )
    new_cat_rev = get_routing_state_meta(tx).catalog_revision
    return CommitResult(
        ver.version, new_cat_rev, ver.diff_summary, tuple(ver.diff_lines),
        ver.committed_by, ver.committed_at, warnings, draft_id=draft_id, target_version=target_version,
    )


def commit_draft(
    conn: DbPath | sqlite3.Connection | None,
    ctx: InvocationContext,
    draft_id: str,
    *,
    base_version: int,
    draft_revision: int | None = None,
    summary: str = "",
    db_path: DbPath | None = None,
    publish_ram: bool = True,
    now: float | None = None,
) -> CommitResult:
    require_permission(ctx, Permission.DRAFT_COMMIT)
    bv = req_int(base_version, "base_version")
    rev = opt_int(draft_revision, "draft_revision")
    if (target := conn if conn is not None else db_path) is None:
        raise RoutingRepoError("conn or db_path is required")
    with transaction(target) as tx:
        d, meta = get_draft(tx, draft_id), get_routing_state_meta(tx)
        require_draft_access(ctx, d.owner_principal, mutate=True)
        if d.status != "open":
            raise RoutingConflictError(f"Draft {draft_id} is {d.status}, expected 'open'")
        if bv != meta.current_version or d.base_version != meta.current_version:
            raise RoutingConflictError(
                f"Version conflict: base_version={bv}, "
                f"draft.base_version={d.base_version}, current={meta.current_version}"
            )
        if requires_strict_draft_revision(ctx) and rev is None:
            raise RoutingConflictError("draft_revision is required")
        if rev is not None and rev != d.draft_revision:
            raise RoutingConflictError(f"Draft revision mismatch: expected {rev}, got {d.draft_revision}")
        cat, clis, live = list_catalog(tx), list_clients(tx), get_live_routing_state(tx)
        merged = _merge_live_clients(d.state, clis)
        identities = get_route_policy_client_identities(tx)
        merged["client_route_policies"] = (
            filter_stale_route_policies(merged, identities) if "client_route_policies" in merged else live.client_route_policies
        )
        val, rev_conflict = _validate_state(merged, cat, clis, check_rev=True)
        if rev_conflict:
            raise RoutingConflictError("; ".join(val.errors))
        if not val.valid:
            raise DraftValidationError("; ".join(val.errors), errors=val.errors, warnings=val.warnings)
        diff_res = _compute_diff(draft_id, d.base_version, d.draft_revision, merged, live, cat)
        eff_sum = (
            str(summary or "").strip()
            or "; ".join(diff_res.summary_lines[:3])
            or f"Cập nhật v{meta.current_version + 1}"
        )
        leg_states, prev_leg_states = _capture_leg_snapshots(merged, cat, clis)
        if prev_leg_states:
            backfill_v1_leg_states(tx, [prev_leg_states])
        snap = {**merged, "client_route_policy_identities": identities, "leg_states": leg_states, "prev_leg_states": prev_leg_states}
        res = _apply_and_maybe_publish(
            target, tx, snap, meta.current_version + 1, eff_sum, diff_res.summary_lines,
            ctx.actor_id, draft_id=draft_id, warnings=val.warnings, now=now,
        )
    if publish_ram:
        _publish_after_tx(target)
    return res


def undo_version(
    conn: DbPath | sqlite3.Connection | None,
    ctx: InvocationContext,
    *,
    target_version: int | None = None,
    db_path: DbPath | None = None,
    publish_ram: bool = True,
    now: float | None = None,
) -> CommitResult:
    require_permission(ctx, Permission.VERSION_UNDO)
    tgt_v = opt_int(target_version, "target_version")
    if (target := conn if conn is not None else db_path) is None:
        raise RoutingRepoError("conn or db_path is required")
    with transaction(target) as tx:
        meta = get_routing_state_meta(tx)
        if tgt_v is not None and tgt_v >= meta.current_version:
            raise RoutingRepoError(
                f"target_version {tgt_v} must be < current_version {meta.current_version}"
            )
        rec = (
            get_previous_version(tx, meta.current_version)
            if tgt_v is None
            else get_version(tx, tgt_v)
        )
        cat, clis = list_catalog(tx), list_clients(tx)
        live_legs = {str(lg["id"]): lg for lg in cat["legs"]}
        tpl_list = copy.deepcopy(list(rec.snapshot.get("templates") or ()))
        tpl_ids = {str(t["id"]) for t in tpl_list}
        snap_assigns = rec.snapshot.get("client_assignments") or {}
        assigns: dict[str, dict[str, str | None]] = {}
        for c in clis:
            cid, raw_sl = str(c["id"]), snap_assigns.get(c["id"], c.get("assignments") or {})
            slots = {
                rt: (str(raw_sl[rt]) if raw_sl.get(rt) and str(raw_sl[rt]) in tpl_ids else None)
                for rt in REQUEST_TYPES
            }
            if not c.get("is_internal") and not slots.get("TEXT_TOOL") and tpl_list:
                slots["TEXT_TOOL"] = str(tpl_list[0]["id"])
            assigns[cid] = slots
        target_attrs = {
            str(lid): copy.deepcopy(attrs)
            for ver_rec in list_versions_after(tx, rec.version, meta.current_version)
            for lid, attrs in (ver_rec.snapshot.get("prev_leg_states") or {}).items()
            if str(lid) in live_legs
        }
        target_attrs.update(
            {
                str(lid): copy.deepcopy(attrs)
                for lid, attrs in (rec.snapshot.get("leg_states") or {}).items()
                if str(lid) in live_legs
            }
        )
        ov_map: dict[str, Any] = {}
        for k, v in (rec.snapshot.get("leg_overrides") or {}).items():
            sk = str(k)
            if sk in live_legs and sk not in target_attrs:
                ov_map[sk] = copy.deepcopy(v)
        for lid, raw_tgt in target_attrs.items():
            tgt = {"max_requests_per_turn": None, "allow_requests_per_turn": None, "turn_limit_scope": "turn", **raw_tgt}
            if _leg_attrs(live_legs[lid]) != tgt:
                ov_map[lid] = {"fields": tgt}
        identities = get_route_policy_client_identities(tx)
        # Legacy versions without policy metadata restore no route policies.
        restored = {
            "templates": tpl_list, "leg_overrides": ov_map, "client_assignments": assigns,
            "client_route_policies": filter_stale_route_policies(rec.snapshot, identities),
            "client_route_policy_identities": identities,
        }
        val, _ = _validate_state(restored, cat, clis, check_rev=False, allow_empty_baseline=(len(tpl_list) == 0))
        if not val.valid:
            raise DraftValidationError("; ".join(val.errors), errors=val.errors, warnings=val.warnings)
        restored["leg_states"], restored["prev_leg_states"] = _capture_leg_snapshots(restored, cat, clis)
        res = _apply_and_maybe_publish(
            target, tx, restored, meta.current_version + 1, f"Hoàn tác về v{rec.version}",
            [f"Hoàn tác cấu hình về v{rec.version}"], ctx.actor_id,
            check_rev=False, ignore_missing=True, warnings=val.warnings, target_version=rec.version, now=now,
        )
    if publish_ram:
        _publish_after_tx(target)
    return res
