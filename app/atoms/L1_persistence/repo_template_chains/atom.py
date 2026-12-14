"""[ATOM] L1_persistence/repo_template_chains — Normalized template chain items (leg/hook/sub-template) persistence & hydration
Layer: L1_persistence
CLI: none | Tool: none
Tx: participant | Inputs: sqlite3.Connection, template dicts -> Outputs: normalized items, leg_ids, hydrated chain maps
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from app.atoms.L0_foundation.time_lock_policy import normalize_time_lock
from app.atoms.L1_persistence.repo_routing_records import (
    RoutingConflictError,
    RoutingRepoError,
    _jloads,
    opt_bool,
    opt_str,
    req_str,
)

ITEM_TYPES: tuple[str, ...] = ("leg", "hook", "template")
HOOK_TYPES: tuple[str, ...] = ("override_ua", "set_headers", "time_lock", "cache_hit_guard")
UA_MODES: tuple[str, ...] = ("passthrough", "fallback", "override")
_HDR_TOKEN_RE = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
_STRIP_HDRS = frozenset(
    {
        "authorization", "x-api-key", "x-goog-api-key",
        "host", "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
        "te", "trailers", "transfer-encoding", "upgrade", "content-length",
        "x-auth-token", "anthropic-api-key", "openai-api-key",
    }
)


def _is_clean_ascii(val: str) -> bool:
    return not any(ord(c) < 32 or ord(c) >= 127 for c in val)


def _norm_hook_headers(raw: Any) -> dict[str, str]:
    if not isinstance(raw, Mapping):
        raise RoutingRepoError("hook.headers must be an object")
    out: dict[str, str] = {}
    ci_keys: dict[str, str] = {}
    for rk, rv in raw.items():
        if isinstance(rk, bool) or not isinstance(rk, str):
            raise RoutingRepoError("hook.headers key must be a string")
        sk = rk.strip()
        if not sk or not _HDR_TOKEN_RE.fullmatch(sk):
            raise RoutingRepoError(f"Invalid header name in hook.headers: {sk!r}")
        if rv is None:
            continue
        if isinstance(rv, bool) or not isinstance(rv, str):
            raise RoutingRepoError(f"hook.headers[{sk!r}] must be a string")
        if not _is_clean_ascii(rv):
            raise RoutingRepoError(f"hook.headers[{sk!r}] contains invalid characters")
        lk = sk.lower()
        if lk in _STRIP_HDRS:
            continue
        if (prev := ci_keys.get(lk)) is not None and prev != sk:
            out.pop(prev, None)
        ci_keys[lk] = sk
        out[sk] = rv
    return out


def _norm_hook_item(item: Mapping[str, Any]) -> dict[str, Any]:
    ht = req_str(item.get("hook_type"), "hook_type")
    if ht not in HOOK_TYPES:
        raise RoutingRepoError(f"Invalid hook_type: {ht!r}")
    hk: dict[str, Any] = {"type": "hook", "hook_type": ht}
    if item.get("id") is not None and (hid := opt_str(item.get("id"), "hook.id")):
        hk["id"] = hid
    if item.get("label") is not None and (lbl := opt_str(item.get("label"), "hook.label")):
        hk["label"] = lbl
    if ht == "cache_hit_guard":
        return hk
    if ht == "time_lock":
        try:
            hk.update(normalize_time_lock(item))
        except ValueError as exc:
            raise RoutingRepoError(str(exc)) from exc
        return hk
    if item.get("ua_mode") is not None:
        if isinstance(item["ua_mode"], bool) or not isinstance(item["ua_mode"], str):
            raise RoutingRepoError("hook.ua_mode must be a string")
        um = item["ua_mode"].strip().lower()
        if um:
            if um not in UA_MODES:
                raise RoutingRepoError(f"Invalid hook ua_mode: {um!r}")
            hk["ua_mode"] = um
    if item.get("user_agent") is not None:
        if isinstance(item["user_agent"], bool) or not isinstance(item["user_agent"], str):
            raise RoutingRepoError("hook.user_agent must be a string")
        ua = item["user_agent"].strip()
        if ua:
            if not _is_clean_ascii(ua):
                raise RoutingRepoError("hook.user_agent contains invalid characters")
            hk["user_agent"] = ua
    if item.get("headers") is not None:
        hk["headers"] = _norm_hook_headers(item["headers"])
    return hk


def normalize_template_items(tpl: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    raw_items = tpl.get("items")
    if raw_items is None:
        items = [{"type": "leg", "leg_id": req_str(lid, "leg_id")} for lid in (tpl.get("leg_ids") or ())]
        return items, [it["leg_id"] for it in items]
    if isinstance(raw_items, (str, bytes)) or not isinstance(raw_items, Sequence):
        raise RoutingRepoError("template.items must be a list")
    items = []
    leg_ids: list[str] = []
    for entry in raw_items:
        if not isinstance(entry, Mapping):
            raise RoutingRepoError("template.items entries must be objects")
        itype = req_str(entry.get("type"), "item.type")
        if itype not in ITEM_TYPES:
            raise RoutingRepoError(f"Invalid template item type: {itype!r}")
        if itype == "leg":
            lid = req_str(entry.get("leg_id"), "item.leg_id")
            leg_item: dict[str, Any] = {"type": "leg", "leg_id": lid}
            if "enabled" in entry and entry["enabled"] is not None and not opt_bool(entry["enabled"], "item.enabled", default=True):
                leg_item["enabled"] = False
            items.append(leg_item)
            leg_ids.append(lid)
        elif itype == "template":
            sub_id = req_str(entry.get("template_id") or entry.get("sub_template_id"), "item.template_id")
            items.append({"type": "template", "template_id": sub_id})
        else:
            items.append(_norm_hook_item(entry))
    return items, leg_ids


def hydrate_template_items(
    conn: sqlite3.Connection,
) -> tuple[dict[str, tuple[dict[str, Any], ...]], dict[str, tuple[str, ...]]]:
    items_map: dict[str, list[dict[str, Any]]] = {}
    legs_map: dict[str, list[str]] = {}
    rows = conn.execute(
        "SELECT template_id, item_type, leg_id, sub_template_id, config_json "
        "FROM template_items ORDER BY template_id ASC, position ASC"
    ).fetchall()
    for tid, itype, lid, sub_id, cfg_json in rows:
        if itype == "leg" and lid:
            cfg = _jloads(cfg_json, {})
            leg_item: dict[str, Any] = {"type": "leg", "leg_id": str(lid)}
            if isinstance(cfg, dict) and cfg.get("enabled") is False:
                leg_item["enabled"] = False
            items_map.setdefault(tid, []).append(leg_item)
            legs_map.setdefault(tid, []).append(str(lid))
        elif itype == "template" and sub_id:
            items_map.setdefault(tid, []).append({"type": "template", "template_id": str(sub_id)})
        elif itype == "hook":
            cfg = _jloads(cfg_json, {})
            if not isinstance(cfg, dict):
                cfg = {}
            items_map.setdefault(tid, []).append({**cfg, "type": "hook"})
    tleg_rows = conn.execute(
        "SELECT template_id, leg_id FROM template_legs ORDER BY template_id ASC, position ASC"
    ).fetchall()
    legacy_legs: dict[str, list[str]] = {}
    for tid, lid in tleg_rows:
        legacy_legs.setdefault(tid, []).append(str(lid))
    for tid, lids in legacy_legs.items():
        if tid not in items_map:
            items_map[tid] = [{"type": "leg", "leg_id": lid} for lid in lids]
            legs_map[tid] = list(lids)
    return (
        {tid: tuple(v) for tid, v in items_map.items()},
        {tid: tuple(v) for tid, v in legs_map.items()},
    )


def replace_template_chains(
    conn: sqlite3.Connection,
    templates: Sequence[Mapping[str, Any]],
    ts: float,
    *,
    opt_bool_fn: Callable[..., bool],
) -> None:
    prev_created = {r[0]: float(r[1]) for r in conn.execute("SELECT id, created_at FROM templates").fetchall()}
    conn.execute("DELETE FROM template_legs")
    conn.execute("DELETE FROM template_items")
    conn.execute("DELETE FROM templates")
    prepared: list[tuple[str, str, int, int, list[dict[str, Any]]]] = []
    for idx, tpl in enumerate(templates):
        tid, name, sorder = str(tpl["id"]), str(tpl["name"]), int(tpl.get("sort_order", idx))
        stop_tl = 1 if opt_bool_fn(tpl.get("stop_on_turn_limit"), "stop_on_turn_limit", default=False) else 0
        items, _ = normalize_template_items(tpl)
        prepared.append((tid, name, sorder, stop_tl, items))
    try:
        for tid, name, sorder, stop_tl, _ in prepared:
            conn.execute(
                "INSERT INTO templates (id, name, sort_order, stop_on_turn_limit, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (tid, name, sorder, stop_tl, prev_created.get(tid, ts), ts),
            )
        for tid, _, _, _, items in prepared:
            for pos, it in enumerate(items):
                itype = it["type"]
                if itype == "leg":
                    cfg_str = json.dumps({"enabled": False}) if it.get("enabled") is False else "{}"
                    conn.execute(
                        "INSERT INTO template_items (template_id, position, item_type, leg_id, sub_template_id, config_json) "
                        "VALUES (?, ?, 'leg', ?, NULL, ?)",
                        (tid, pos, it["leg_id"], cfg_str),
                    )
                    conn.execute(
                        "INSERT OR IGNORE INTO template_legs (template_id, leg_id, position) VALUES (?, ?, ?)",
                        (tid, it["leg_id"], pos),
                    )
                elif itype == "template":
                    conn.execute(
                        "INSERT INTO template_items (template_id, position, item_type, leg_id, sub_template_id, config_json) "
                        "VALUES (?, ?, 'template', NULL, ?, '{}')",
                        (tid, pos, it["template_id"]),
                    )
                else:
                    cfg = {k: v for k, v in it.items() if k != "type"}
                    conn.execute(
                        "INSERT INTO template_items (template_id, position, item_type, leg_id, sub_template_id, config_json) "
                        "VALUES (?, ?, 'hook', NULL, NULL, ?)",
                        (tid, pos, json.dumps(cfg)),
                    )
    except sqlite3.IntegrityError as exc:
        raise RoutingConflictError(f"Template/chain reference conflict: {exc}") from exc
