"""[ATOM] L1_persistence/repo_logs_limit_index — Catalog limit rules loader, batched 2xx index, and entry scorer
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, session/turn keys -> Outputs: rule maps, 2xx index, sorted limit entries
"""
from __future__ import annotations

import sqlite3
from bisect import bisect_right
from collections.abc import Iterable, Sequence
from typing import Any

from app.atoms.L1_persistence.turn_usage_tracker import default_allow_requests_per_turn

_LEVEL_RANK = {"credential": 0, "leg": 1, "provider": 2}
_CHUNK = 400
_SQL_2XX = (
    "SELECT id, timestamp, session_id, turn_id, provider_id, leg_id, key_fingerprint, "
    "turn_source, session_source, status_code, prior_session_turns "
    "FROM request_logs WHERE session_id IN ({sph}){extra} "
    "AND (status_code BETWEEN 200 AND 299 OR prior_session_turns > 0) "
    "ORDER BY session_id ASC, timestamp ASC, id ASC"
)


def _norm_rule(raw_max: Any, raw_allow: Any, raw_scope: Any) -> tuple[int, int, str] | None:
    if raw_max is None and raw_allow is None:
        return None
    if raw_max is not None:
        if (m := int(raw_max)) < 1:
            return None
        a = max(1, min(int(raw_allow) if raw_allow is not None else default_allow_requests_per_turn(m), m))
    else:
        if (a := int(raw_allow)) < 1:
            return None
        m = a
    return a, m, ("session" if str(raw_scope or "turn").strip().lower() == "session" else "turn")


def _cred_label(label: Any, masked: Any, cid: str) -> str:
    lp, mp = str(label or "").strip(), str(masked or "").strip()
    return f"{lp} ({mp})" if (lp and mp and mp not in lp) else (lp or mp or cid)


def chunks(items: Sequence[str], size: int = _CHUNK) -> Iterable[Sequence[str]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


def load_catalog_limit_rules(conn: sqlite3.Connection) -> dict[str, Any] | None:
    prov, leg, cred, cred_by_leg = {}, {}, {}, {}
    for pid, name, mx, al, sc in conn.execute(
        "SELECT id, name, max_requests_per_turn, allow_requests_per_turn, turn_limit_scope FROM providers "
        "WHERE max_requests_per_turn IS NOT NULL OR allow_requests_per_turn IS NOT NULL"
    ).fetchall():
        if norm := _norm_rule(mx, al, sc):
            prov[str(pid)] = {
                "level": "provider", "target_id": str(pid), "target_label": str(name or "").strip() or str(pid),
                "allow": norm[0], "max": norm[1], "scope": norm[2],
            }
    for lid, _pid, name, mx, al, sc in conn.execute(
        "SELECT id, provider_id, name, max_requests_per_turn, allow_requests_per_turn, turn_limit_scope FROM legs "
        "WHERE max_requests_per_turn IS NOT NULL OR allow_requests_per_turn IS NOT NULL"
    ).fetchall():
        if norm := _norm_rule(mx, al, sc):
            leg[str(lid)] = {
                "level": "leg", "target_id": str(lid), "target_label": str(name or "").strip() or str(lid),
                "allow": norm[0], "max": norm[1], "scope": norm[2],
            }
    for cid, lid, lbl, kfp, msk, mx, al, sc in conn.execute(
        "SELECT id, leg_id, label, key_fingerprint, masked_value, max_requests_per_turn, allow_requests_per_turn, "
        "turn_limit_scope FROM leg_credentials WHERE max_requests_per_turn IS NOT NULL OR "
        "allow_requests_per_turn IS NOT NULL ORDER BY sort_order ASC, created_at ASC"
    ).fetchall():
        if norm := _norm_rule(mx, al, sc):
            rule = {
                "level": "credential", "target_id": str(cid), "target_label": _cred_label(lbl, msk, str(cid)),
                "allow": norm[0], "max": norm[1], "scope": norm[2],
            }
            lid_s, kfp_s = str(lid), str(kfp or "")
            if kfp_s and (lid_s, kfp_s) not in cred:
                cred[(lid_s, kfp_s)] = rule
            cred_by_leg.setdefault(lid_s, []).append((kfp_s, rule))
    if not (prov or leg or cred or cred_by_leg):
        return None
    l2p = {str(lid): str(pid) for lid, pid in conn.execute("SELECT id, provider_id FROM legs").fetchall()} if prov else {}
    has_sess = any(r["scope"] == "session" for r in (*prov.values(), *leg.values(), *cred.values())) or any(
        r["scope"] == "session" for rows in cred_by_leg.values() for _, r in rows
    )
    return {"prov": prov, "leg": leg, "cred": cred, "cred_by_leg": cred_by_leg, "leg_to_prov": l2p, "has_sess": has_sess}


def has_matching_rule(pid: str, lid: str, kfp: str, has_tl: bool, has_gb: bool, rules: dict[str, Any]) -> bool:
    return bool(
        pid in rules["prov"] or lid in rules["leg"] or (lid and kfp and (lid, kfp) in rules["cred"])
        or (lid and not kfp and (has_tl or has_gb) and lid in rules["cred_by_leg"])
    )


def fetch_2xx_index(
    conn: sqlite3.Connection, sids: Sequence[str], rules: dict[str, Any], *, tids: Sequence[str] = (),
) -> dict[str, dict[Any, Any]]:
    idx: dict[str, dict[Any, Any]] = {"sp": {}, "sl": {}, "sc": {}, "tp": {}, "tl": {}, "tc": {}, "po": {}}
    if not sids:
        return idx
    narrow = list(tids) if (tids and not rules["has_sess"] and len(tids) <= _CHUNK) else []
    extra = f" AND turn_id IN ({','.join('?' * len(narrow))})" if narrow else ""
    for sc in chunks(list(sids), _CHUNK):
        sql = _SQL_2XX.format(sph=",".join("?" * len(sc)), extra=extra)
        params: list[Any] = [*sc, *narrow] if narrow else list(sc)
        for rid, ts, sid, tid, pid, lid, kfp, tsrc, ssrc, st_v, po_v in conn.execute(sql, params).fetchall():
            pt = (float(ts), int(rid))
            sid_s, tid_s, lid_s, kfp_s = str(sid or ""), str(tid or ""), str(lid or ""), str(kfp or "")
            pid_s = str(pid or "") or rules["leg_to_prov"].get(lid_s, "")
            real_s = bool(sid_s and str(ssrc or "") != "fallback")
            if real_s and (po_i := max(0, int(po_v or 0))) > 0:
                pts_l, vals_l = idx["po"].setdefault(sid_s, ([], []))
                if not vals_l or po_i > vals_l[-1]:
                    pts_l.append(pt)
                    vals_l.append(po_i)
            if not (200 <= int(st_v or 0) <= 299):
                continue
            if real_s:
                if pid_s:
                    idx["sp"].setdefault((sid_s, pid_s), []).append(pt)
                if lid_s:
                    idx["sl"].setdefault((sid_s, lid_s), []).append(pt)
                    if kfp_s:
                        idx["sc"].setdefault((sid_s, lid_s, kfp_s), []).append(pt)
            if sid_s and tid_s and str(tsrc or "") != "fallback":
                if pid_s:
                    idx["tp"].setdefault((sid_s, tid_s, pid_s), []).append(pt)
                if lid_s:
                    idx["tl"].setdefault((sid_s, tid_s, lid_s), []).append(pt)
                    if kfp_s:
                        idx["tc"].setdefault((sid_s, tid_s, lid_s, kfp_s), []).append(pt)
    return idx


def prior_at(idx: dict[str, dict[Any, Any]], sid: str, cutoff: tuple[float, int] | None) -> int:
    pair = idx.get("po", {}).get(sid)
    if not pair:
        return 0
    pts, vals = pair
    if cutoff is None:
        return vals[-1]
    pos = bisect_right(pts, cutoff)
    return vals[pos - 1] if pos > 0 else 0


def sort_limit_entries(entries: list[dict[str, Any]], *, prefer_session: bool = False) -> list[dict[str, Any]]:
    if prefer_session:
        entries.sort(key=lambda e: (not e["exceeded"], e["scope"] != "session", -(e["used"] / e["allow"]),
                                    e["allow"], _LEVEL_RANK[e["level"]], e["target_id"]))
    else:
        entries.sort(key=lambda e: (not e["exceeded"], -(e["used"] / e["allow"]), e["allow"],
                                    _LEVEL_RANK[e["level"]], e["target_id"]))
    return entries


def build_group_entries(
    rules: dict[str, Any], idx: dict[str, dict[Any, Any]], *,
    sid: str, tid: str, pid: str, lid: str, kfp: str, real_turn: bool, real_sess: bool,
    has_tl: bool, has_gb: bool, cutoff: tuple[float, int] | None, peak: dict[str, dict[Any, int]] | None = None,
) -> list[dict[str, Any]]:
    def _cnt(sk: str, tk: str, s_key: Any, t_key: Any, sc: str) -> int | None:
        if sc == "session":
            if not real_sess or not sid:
                return None
            pts = idx[sk].get(s_key, ())
            base = len(pts) if cutoff is None else bisect_right(pts, cutoff)
            return base + prior_at(idx, sid, cutoff)
        if not real_turn or not sid:
            return None
        if peak is not None:
            return peak[tk].get(s_key, 0)
        if not tid:
            return None
        pts = idx[tk].get(t_key, ())
        return len(pts) if cutoff is None else bisect_right(pts, cutoff)

    entries: list[dict[str, Any]] = []
    if pid and (pr := rules["prov"].get(pid)):
        if (u := _cnt("sp", "tp", (sid, pid), (sid, tid, pid), pr["scope"])) is not None:
            entries.append({**pr, "used": u, "exceeded": u >= pr["allow"]})
    if lid and (lr := rules["leg"].get(lid)):
        if (u := _cnt("sl", "tl", (sid, lid), (sid, tid, lid), lr["scope"])) is not None:
            entries.append({**lr, "used": u, "exceeded": u >= lr["allow"]})
    if lid and kfp and (cr := rules["cred"].get((lid, kfp))):
        if (u := _cnt("sc", "tc", (sid, lid, kfp), (sid, tid, lid, kfp), cr["scope"])) is not None:
            entries.append({**cr, "used": u, "exceeded": u >= cr["allow"]})
    elif lid and not kfp and (has_tl or has_gb) and (leg_creds := rules["cred_by_leg"].get(lid)):
        for ckfp, cr in leg_creds:
            if ckfp and (u := _cnt("sc", "tc", (sid, lid, ckfp), (sid, tid, lid, ckfp), cr["scope"])) is not None:
                if u >= cr["allow"] or has_tl:
                    entries.append({**cr, "used": u, "exceeded": u >= cr["allow"]})
    if has_tl and entries and not any(e["exceeded"] for e in entries):
        provs = [e for e in entries if e["level"] == "provider"]
        legs = [e for e in entries if e["level"] == "leg"]
        creds = [e for e in entries if e["level"] == "credential"]
        for e in (provs or (legs if (legs and not creds) else (creds or legs))):
            e["exceeded"] = True
    return entries
