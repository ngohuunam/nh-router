"""[ATOM] L1_persistence/repo_logs_limit_usage — Non-N+1 batch limit_usage enrichers for request, turn, and session logs
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, log rows -> Outputs: rows enriched with limit_usage
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from typing import Any

from app.atoms.L1_persistence.repo_logs_limit_index import (
    build_group_entries,
    chunks,
    fetch_2xx_index,
    has_matching_rule,
    load_catalog_limit_rules,
    sort_limit_entries,
)


def _empty_usage(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for it in items:
        it["limit_usage"] = []
    return items


def _merge(dest: dict[tuple[str, str, str], dict[str, Any]], entries: Sequence[dict[str, Any]]) -> None:
    for e in entries:
        key = (e["level"], e["target_id"], e["scope"])
        if (prev := dest.get(key)) is None:
            dest[key] = dict(e)
        else:
            prev["used"] = max(prev["used"], e["used"])
            prev["exceeded"] = bool(prev["exceeded"] or e["exceeded"])


def enrich_request_limit_usage(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items or (rules := load_catalog_limit_rules(conn)) is None:
        return _empty_usage(items)
    sids_s, tids_s, meta = set(), set(), []
    for it in items:
        sid, tid = str(it.get("session_id") or ""), str(it.get("turn_id") or "")
        lid, kfp = str(it.get("leg_id") or ""), str(it.get("key_fingerprint") or "")
        pid = str(it.get("provider_id") or "") or rules["leg_to_prov"].get(lid, "")
        htl = str(it.get("final_error_class") or "") == "turn_limit"
        hgb = str(it.get("outcome_category") or "") == "gate_blocked_all"
        matched = bool(sid and has_matching_rule(pid, lid, kfp, htl, hgb, rules))
        meta.append((sid, tid, pid, lid, kfp, htl, hgb, matched))
        if matched:
            sids_s.add(sid)
            if tid:
                tids_s.add(tid)
    idx = fetch_2xx_index(conn, sorted(sids_s), rules, tids=sorted(tids_s))
    for it, (sid, tid, pid, lid, kfp, htl, hgb, matched) in zip(items, meta):
        if not matched:
            it["limit_usage"] = []
            continue
        rid = it.get("id")
        cut = (float(it.get("timestamp") or 0.0), int(rid) if rid is not None else 2**62)
        entries = build_group_entries(
            rules, idx, sid=sid, tid=tid, pid=pid, lid=lid, kfp=kfp,
            real_turn=str(it.get("turn_source") or "") != "fallback",
            real_sess=str(it.get("session_source") or "") != "fallback",
            has_tl=htl, has_gb=hgb, cutoff=cut,
        )
        it["limit_usage"] = sort_limit_entries(entries)
    return items


def enrich_turn_limit_usage(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items or (rules := load_catalog_limit_rules(conn)) is None:
        return _empty_usage(items)
    pairs = {
        (str(it.get("session_id") or ""), str(it.get("turn_id") or ""))
        for it in items if it.get("session_id") and it.get("turn_id")
    }
    if not pairs:
        return _empty_usage(items)
    groups: dict[tuple[str, str], list[tuple[Any, ...]]] = {}
    turn_end: dict[tuple[str, str], tuple[float, int]] = {}
    m_sids, m_tids = set(), set()
    tids_all = sorted({t for _, t in pairs})
    for sc in chunks(sorted({s for s, _ in pairs}), 200):
        ex = f" AND turn_id IN ({','.join('?' * len(tids_all))})" if len(tids_all) <= 200 else ""
        sql = (
            "SELECT session_id, turn_id, provider_id, leg_id, key_fingerprint, MAX(timestamp), MAX(id), "
            "MAX(CASE WHEN turn_source != 'fallback' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN session_source != 'fallback' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN final_error_class = 'turn_limit' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN outcome_category = 'gate_blocked_all' THEN 1 ELSE 0 END) "
            f"FROM request_logs WHERE session_id IN ({','.join('?' * len(sc))}){ex} "
            "GROUP BY session_id, turn_id, provider_id, leg_id, key_fingerprint"
        )
        for row in conn.execute(sql, [*sc, *tids_all] if ex else list(sc)).fetchall():
            key = (str(row[0] or ""), str(row[1] or ""))
            if key not in pairs:
                continue
            lid_s, kfp_s = str(row[3] or ""), str(row[4] or "")
            pid_s = str(row[2] or "") or rules["leg_to_prov"].get(lid_s, "")
            pt = (float(row[5] or 0.0), int(row[6] or 0))
            if key not in turn_end or pt > turn_end[key]:
                turn_end[key] = pt
            htl, hgb = bool(row[9]), bool(row[10])
            if has_matching_rule(pid_s, lid_s, kfp_s, htl, hgb, rules):
                groups.setdefault(key, []).append((pid_s, lid_s, kfp_s, bool(row[7]), bool(row[8]), htl, hgb))
                m_sids.add(key[0])
                m_tids.add(key[1])
    idx = fetch_2xx_index(conn, sorted(m_sids), rules, tids=sorted(m_tids))
    for it in items:
        key = (str(it.get("session_id") or ""), str(it.get("turn_id") or ""))
        merged: dict[tuple[str, str, str], dict[str, Any]] = {}
        for pid_s, lid_s, kfp_s, rt, rs, htl, hgb in groups.get(key, ()):
            _merge(merged, build_group_entries(
                rules, idx, sid=key[0], tid=key[1], pid=pid_s, lid=lid_s, kfp=kfp_s,
                real_turn=rt, real_sess=rs, has_tl=htl, has_gb=hgb, cutoff=turn_end.get(key),
            ))
        it["limit_usage"] = sort_limit_entries(list(merged.values()))
    return items


def enrich_session_limit_usage(conn: sqlite3.Connection, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not items or (rules := load_catalog_limit_rules(conn)) is None:
        return _empty_usage(items)
    sids_all = sorted({str(it.get("session_id") or "") for it in items if it.get("session_id")})
    if not sids_all:
        return _empty_usage(items)
    groups: dict[str, list[tuple[Any, ...]]] = {}
    m_sids = set()
    for sc in chunks(sids_all, 400):
        sql = (
            "SELECT session_id, provider_id, leg_id, key_fingerprint, "
            "MAX(CASE WHEN turn_source != 'fallback' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN session_source != 'fallback' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN final_error_class = 'turn_limit' THEN 1 ELSE 0 END), "
            "MAX(CASE WHEN outcome_category = 'gate_blocked_all' THEN 1 ELSE 0 END) "
            f"FROM request_logs WHERE session_id IN ({','.join('?' * len(sc))}) "
            "GROUP BY session_id, provider_id, leg_id, key_fingerprint"
        )
        for row in conn.execute(sql, list(sc)).fetchall():
            sid_s, lid_s, kfp_s = str(row[0] or ""), str(row[2] or ""), str(row[3] or "")
            pid_s = str(row[1] or "") or rules["leg_to_prov"].get(lid_s, "")
            htl, hgb = bool(row[6]), bool(row[7])
            if has_matching_rule(pid_s, lid_s, kfp_s, htl, hgb, rules):
                groups.setdefault(sid_s, []).append((pid_s, lid_s, kfp_s, bool(row[4]), bool(row[5]), htl, hgb))
                m_sids.add(sid_s)
    idx = fetch_2xx_index(conn, sorted(m_sids), rules)
    peak: dict[str, dict[Any, int]] = {"tp": {}, "tl": {}, "tc": {}}
    for k_idx, slots in (("tp", 2), ("tl", 2), ("tc", 3)):
        for full_k, pts in idx[k_idx].items():
            sk = (full_k[0], *full_k[2:]) if slots == 3 else (full_k[0], full_k[2])
            peak[k_idx][sk] = max(peak[k_idx].get(sk, 0), len(pts))
    for it in items:
        sid_s = str(it.get("session_id") or "")
        merged: dict[tuple[str, str, str], dict[str, Any]] = {}
        for pid_s, lid_s, kfp_s, rt, rs, htl, hgb in groups.get(sid_s, ()):
            _merge(merged, build_group_entries(
                rules, idx, sid=sid_s, tid="", pid=pid_s, lid=lid_s, kfp=kfp_s,
                real_turn=rt, real_sess=rs, has_tl=htl, has_gb=hgb, cutoff=None, peak=peak,
            ))
        it["limit_usage"] = sort_limit_entries(list(merged.values()), prefer_session=True)
    return items
