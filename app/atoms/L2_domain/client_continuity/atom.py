"""[ATOM] L2_domain/client_continuity — Shared client policy commands, preview and publication
Layer: L2_domain
CLI: nhctl client continuity | Tool: none
Tx: owner | Inputs: DB, client ID, policy envelope, optional store -> Outputs: zero-secret policy view
"""
from __future__ import annotations

from dataclasses import fields
from sqlite3 import Connection
from typing import Any

from app.atoms.L1_persistence.repo_client_continuity import (
    get_client_continuity, list_client_continuity, set_client_continuity, snapshot_stream_routes, stream_routes,
)
from app.atoms.L1_persistence.repo_routing_snapshot import get_routing_state_meta
from app.atoms.L1_persistence.repo_row_codec import CatalogConflictError as RevisionConflict, CatalogValidationError
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotStore
from app.atoms.L1_persistence.sqlite_tx import DbPath, transaction
from app.atoms.L2_domain.chain_expander import expand_template_chain
from app.atoms.L2_domain.continuity_policy import ContinuityPolicy, StreamDelivery, resolve_policy
from app.atoms.L2_domain.stream_migration import compare_streams, effective_streams, plan_migration
from app.atoms.L2_domain.stream_recovery_policy import StreamRecoveryPolicy, parse_stream_recovery_policies
from app.config import get_settings

_PUBLIC = tuple(f.name for f in fields(ContinuityPolicy) if f.name not in ('providers', 'legs', 'stream'))
Rules = tuple[StreamRecoveryPolicy, ...]
Catalog = tuple[int, list[tuple[str, str | None, int | None]], Rules]


def rollback_body(client_id: str, saved: dict, revision: str | None) -> dict:
    if not isinstance(saved, dict) or set(saved) != {'client_id', 'revision', 'mode', 'configured_policy'}:
        raise CatalogValidationError('Cần object rollback từ lần ghi.')
    if saved['client_id'] != client_id or (revision is not None and saved['revision'] != revision):
        raise RevisionConflict('Bản hoàn tác thuộc client hoặc revision khác.')
    return {k: v for k, v in saved.items() if k != 'client_id'}


def _replacement(body: dict, previous: dict | None) -> dict | None:
    mode = body.get('mode')
    if mode not in ('inherit', 'enabled', 'disabled'):
        raise CatalogValidationError('Hãy chọn chế độ bảo vệ phiên.')
    cfg = body.get('configured_policy', {})
    if not isinstance(cfg, dict) or 'enabled' in cfg or (mode == 'inherit' and cfg):
        raise CatalogValidationError('Chỉ nhập thông số khi bật riêng cho Client.')
    if cfg.keys() & {'providers', 'legs'}:
        raise CatalogValidationError('Chỉ quản trị viên có thể đặt trần provider và leg trong NH_SESSION_CONTINUITY.')
    if mode == 'inherit':
        return None
    values = {'enabled': mode == 'enabled', **cfg}
    if 'stream' in cfg:
        values['stream'] = StreamDelivery.parse(cfg['stream']).as_dict()
    elif previous and 'stream' in previous:
        values['stream'] = previous['stream'] if mode == 'enabled' else {'mode': 'direct'}
    if mode == 'disabled' and (cfg.keys() - {'stream'} or values.get('stream', {}).get('mode') == 'buffered'):
        raise CatalogValidationError('Khi tắt chỉ cho phép stream trực tiếp.')
    return values


def _mode(override: dict | None) -> str:
    if override is None:
        return 'inherit'
    return 'enabled' if override['enabled'] else 'disabled'


def _has_multiple_providers(snapshot: RoutingSnapshot, client_id: str) -> bool:
    # A static upper bound only. Runtime gates, issuer and credential state can further restrict eligibility.
    client = snapshot.clients_by_id[client_id]
    for tid in set(client.assignments.values()) - {None}:
        chain = expand_template_chain(tid, snapshot.templates_by_id)
        providers = set()
        for step in chain.steps:
            leg = snapshot.legs_by_id.get(step.leg_id)
            if step.enabled and leg and leg.enabled:
                provider = snapshot.providers_by_id.get(leg.provider_id)
                if provider and provider.status == 'active':
                    providers.add(provider.id)
        if len(providers) > 1:
            return True
    return False


def _deadlines(p: ContinuityPolicy) -> dict:
    reserve = p.independent_provider_reserve_s
    margin = p.transport_margin_s if p.client_idle_timeout_s is not None else 0
    return dict(primary_s=p.first_content_deadline_s - reserve, reserve_s=reserve, margin_s=margin,
                first_s=p.first_content_deadline_s, header_s=p.header_deadline_s, hard_s=p.hard_deadline_s, idle_s=p.idle_s)


def _warnings(p: ContinuityPolicy, snapshot: RoutingSnapshot | None, cid: str) -> list[str]:
    warnings = []
    if p.enabled:
        if p.independent_provider_reserve_s and snapshot and cid in snapshot.clients_by_id and not _has_multiple_providers(snapshot, cid):
            warnings.append('Chưa có dây nào của Client có hai nhà cung cấp đang hoạt động để dùng phần dự phòng.')
        if p.max_dispatches == 1:
            warnings.append('Giới hạn một lần gửi sẽ không cho phép thử lại hoặc chuyển nhà cung cấp.')
        if p.header_deadline_s < p.first_content_deadline_s:
            warnings.append(f'Nếu chưa mở kết nối HTTP, hạn nhận tiêu đề là {p.header_deadline_s:g} giây.')
        if p.providers or p.legs:
            warnings.append('Giới hạn riêng của nhà cung cấp hoặc tuyến có thể rút ngắn từng lần thử.')
    return warnings


def _rules(cid: str) -> Rules:
    rules = parse_stream_recovery_policies(get_settings().stream_recovery_policies_json)
    return tuple(r for r in rules if not r.client_ids or cid in r.client_ids)


def _view(row: dict, snapshot: RoutingSnapshot | None, raw: str, *, preview: bool = False, summary: bool = False,
          catalog: Catalog | None = None, rules: Rules | None = None) -> dict:
    cid, saved, rev = row['client_id'], row['override'], row['revision']
    active = snapshot.clients_by_id.get(cid) if snapshot else None
    active_rev = active.continuity_revision if active else None
    synced = None if preview or snapshot is None else active_rev == rev
    effective = saved if preview or snapshot is None else getattr(active, 'continuity_override', None)
    missing = snapshot is not None and active is None and not preview
    p, source = resolve_policy(raw, cid, effective)
    result = dict(mode=_mode(saved), effective_enabled=None if missing else p.enabled, runtime_synced=synced)
    if summary:
        return result
    warnings = _warnings(p, snapshot, cid) if not missing else []
    if synced is False:
        warnings.append('Bản đã lưu chưa đồng bộ với Router. Hãy tải lại và lưu lại để áp dụng.')
    if not preview and snapshot is not None:
        catalog = snapshot.catalog_rev, snapshot_stream_routes(snapshot), _rules(cid) if rules is None else rules
    if catalog is not None:
        revision, routes, rules = catalog
        streams = None if missing else effective_streams(cid, routes, rules, p)
        result.update(catalog_revision=revision, retained_rules=[r.name for r in rules], effective_streams=streams)
        matched = sorted({r['source'][4:] for r in streams or [] if r['source'].startswith('env:')})
        if matched:
            names = ', '.join(matched)
            warnings.append(f'Quy tắc quản trị {names} vẫn bật đệm trên tuyến khớp, kể cả khi chọn trực tiếp hoặc tắt.')
    policy = {k: getattr(p, k) for k in _PUBLIC}
    if p.stream is not None:
        policy['stream'] = p.stream.as_dict()
    return dict(**result, client_id=cid, revision=rev, effective_revision=None if preview else active_rev,
                configured_policy={k: v for k, v in (saved or {}).items() if k != 'enabled'},
                effective_policy=None if missing else policy,
                policy_source=None if missing else source, derived_deadlines=None if missing else _deadlines(p),
                validation_warnings=warnings)


def continuity_summaries(conn: Connection, snapshot: RoutingSnapshot | None = None) -> dict[str, dict]:
    raw = get_settings().session_continuity_json
    return {row['client_id']: _view(row, snapshot, raw, summary=True) for row in list_client_continuity(conn)}


def _catalog(conn: Connection, rules: Rules) -> Catalog:
    return get_routing_state_meta(conn).catalog_revision, stream_routes(conn), rules


def get_continuity(conn: Connection, client_id: str, snapshot: RoutingSnapshot | None = None, *, compare: bool = False) -> dict:
    row = get_client_continuity(conn, client_id)
    catalog = _catalog(conn, _rules(client_id)) if compare and snapshot is None else None
    return _view(row, snapshot, get_settings().session_continuity_json, catalog=catalog)


def _proposal(row: dict, body: dict, raw: str, *, writing: bool, migrate: bool,
              catalog_revision: int | None, restore: bool, catalog: Catalog | None) -> tuple[dict | None, dict]:
    allowed = {'revision'} if migrate else {'mode', 'configured_policy', 'revision'}
    if not isinstance(body, dict) or body.keys() - allowed or (migrate and restore):
        raise CatalogValidationError('Dữ liệu cấu hình không hợp lệ.')
    rev = body.get('revision')
    if (writing or 'revision' in body) and (not isinstance(rev, str) or not rev.strip()):
        raise CatalogValidationError('Cần phiên bản cấu hình hiện tại.')
    if rev is not None and rev != row['revision']:
        raise RevisionConflict('Cấu hình đã thay đổi. Hãy tải lại trước khi chỉnh sửa.')
    cid, old = row['client_id'], row['override']
    override = old if migrate else _replacement(body, None if restore else old)
    # A disabled override replaces an inherited profile. Keep the marker that suppresses provider toggles.
    if not restore and not migrate and old is None and override == {'enabled': False} and resolve_policy(raw, cid)[0].stream:
        override['stream'] = StreamDelivery().as_dict()
    details = {}
    if catalog is not None:
        current, routes, applicable = catalog
        if migrate and writing and type(catalog_revision) is not int:
            raise CatalogValidationError('Cần catalog_revision từ bản xem trước chuyển đổi.')
        if catalog_revision is not None and current != catalog_revision:
            raise RevisionConflict('Danh mục đã thay đổi. Hãy xem trước lại.')
        if migrate:
            override, decision = plan_migration(old, routes, applicable)
            details.update(decision=decision, changed=decision == 'convert')
        if not writing:
            before = resolve_policy(raw, cid, old)[0]
            after = resolve_policy(raw, cid, override)[0]
            details['stream_preview'] = compare_streams(cid, routes, applicable, before, after)
    return override, details


def preview_continuity(conn: Connection, client_id: str, body: dict, snapshot: RoutingSnapshot | None = None, *,
                       migrate: bool = False, catalog_revision: int | None = None, restore: bool = False, compare: bool = False) -> dict:
    row = get_client_continuity(conn, client_id)
    raw = get_settings().session_continuity_json
    cfg = body.get('configured_policy') if isinstance(body, dict) else None
    show = migrate or compare or 'stream' in (row['override'] or {}) or (isinstance(cfg, dict) and 'stream' in cfg)
    catalog = _catalog(conn, _rules(client_id)) if show else None
    override, details = _proposal(row, body, raw, writing=False, migrate=migrate, catalog_revision=catalog_revision,
                                  restore=restore, catalog=catalog)
    return {**_view({**row, 'override': override}, snapshot, raw, preview=True, catalog=catalog), **details}


def save_continuity(db_path: DbPath, client_id: str, body: dict[str, Any], store: SnapshotStore | None = None, *,
                    migrate: bool = False, catalog_revision: int | None = None, restore: bool = False, receipt: bool = False) -> dict:
    raw = get_settings().session_continuity_json
    rules = _rules(client_id)
    with transaction(db_path) as tx:
        old = get_client_continuity(tx, client_id)
        catalog = _catalog(tx, rules) if migrate or (receipt and store is None) else None
        override, details = _proposal(old, body, raw, writing=True, migrate=migrate, catalog_revision=catalog_revision,
                                      restore=restore, catalog=catalog)
        resolve_policy(raw, client_id, override)
        if migrate and not details['changed']:
            snapshot = store.get_current_snapshot() if store else None
            return {**_view(old, snapshot, raw, catalog=catalog, rules=rules), **details}
        row = set_client_continuity(tx, client_id, override, expected_revision=body['revision'])
    info = details if migrate or receipt else {}
    if receipt or migrate:
        saved = old['override']
        info['rollback'] = dict(client_id=client_id, revision=row['revision'], mode=_mode(saved),
                                configured_policy={k: v for k, v in (saved or {}).items() if k != 'enabled'})
    if store is None:
        return {**_view(row, None, raw, catalog=catalog), **info}
    try:
        # Publication lock encloses the DB read. An older writer cannot publish an earlier snapshot over a newer one.
        snapshot = store.refresh_snapshot_from_db(db_path, force=True)
    except Exception:
        # Commit already succeeded. Report the actual snapshot without disclosing database/exception details.
        snapshot = store.get_current_snapshot()
    return {**_view(row, snapshot, raw, rules=rules), **info}
