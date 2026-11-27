"""[ATOM] L2_domain/chain_expander — Recursive template chain expansion, cycle detection, and hook context accumulation
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: template, templates_by_id, live_legs -> Outputs: ExpandedChain, hook context, validation results
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from app.atoms.L1_persistence.repo_routing_records import RoutingRepoError
from app.atoms.L1_persistence.repo_template_chains import ITEM_TYPES, UA_MODES, normalize_template_items

_EMPTY_MAP: Mapping[str, str] = MappingProxyType({})
_STRIP_HDRS = frozenset({
    "authorization", "x-api-key", "x-goog-api-key", "host", "connection", "keep-alive", "proxy-authenticate",
    "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade", "content-length",
    "x-auth-token", "anthropic-api-key", "openai-api-key",
})


@dataclass(frozen=True, slots=True)
class ChainHookContext:
    ua_mode: str | None = None
    user_agent: str | None = None
    headers: Mapping[str, str] = _EMPTY_MAP
    hook_ids: tuple[str, ...] = ()

@dataclass(frozen=True, slots=True)
class ExpandedChainStep:
    leg_id: str
    hook_context: ChainHookContext
    source_template_id: str = ""
    enabled: bool = True

@dataclass(frozen=True, slots=True)
class ExpandedChain:
    steps: tuple[ExpandedChainStep, ...]
    final_context: ChainHookContext
    missing_templates: tuple[str, ...] = ()
    cycles: tuple[tuple[str, ...], ...] = ()


def _v(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def template_items_of(tpl: Any) -> tuple[Mapping[str, Any], ...]:
    if tpl is None:
        return ()
    if items := _v(tpl, "items"):
        return tuple(items)
    return tuple({"type": "leg", "leg_id": str(lid)} for lid in (_v(tpl, "leg_ids") or ()))


def extract_direct_leg_ids(items: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        str(it.get("leg_id") or "").strip()
        for it in items
        if isinstance(it, Mapping) and it.get("type") == "leg" and str(it.get("leg_id") or "").strip()
    ]


def extract_sub_template_ids(items: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        sid
        for it in items
        if isinstance(it, Mapping) and it.get("type") == "template"
        and (sid := str(it.get("template_id") or it.get("sub_template_id") or "").strip())
    ]


def apply_hook_to_context(ctx: ChainHookContext, hook: Mapping[str, Any]) -> ChainHookContext:
    htype = str(hook.get("hook_type") or "").strip()
    raw_um = hook.get("ua_mode")
    um = str(raw_um).strip().lower() if isinstance(raw_um, str) and raw_um.strip() else None
    if um is None and htype == "override_ua" and hook.get("user_agent"):
        um = "override"
    new_um = um if um in UA_MODES else ctx.ua_mode
    raw_ua = hook.get("user_agent")
    new_ua = raw_ua.strip() if isinstance(raw_ua, str) and raw_ua.strip() else ctx.user_agent
    merged: dict[str, str] = {}
    ci: dict[str, str] = {}
    clear_prior_ua = htype == "override_ua" or um is not None or bool(isinstance(raw_ua, str) and raw_ua.strip())
    for idx, src in enumerate((ctx.headers, hook.get("headers") if isinstance(hook.get("headers"), Mapping) else {})):
        for rk, rv in src.items():
            if not isinstance(rk, str) or rv is None:
                continue
            sk, lk = rk.strip(), rk.strip().lower()
            if not sk or lk in _STRIP_HDRS or (idx == 0 and clear_prior_ua and lk == "user-agent"):
                continue
            if (prev := ci.get(lk)) is not None and prev != sk:
                merged.pop(prev, None)
            ci[lk] = sk
            merged[sk] = str(rv)
    hid = str(hook.get("id") or htype or "hook").strip()
    return ChainHookContext(new_um, new_ua, MappingProxyType(merged), (*ctx.hook_ids, hid))


def expand_template_chain(template: Any, templates_by_id: Mapping[str, Any], *, max_depth: int = 16) -> ExpandedChain:
    tpl = templates_by_id.get(template) if isinstance(template, str) else template
    if tpl is None:
        return ExpandedChain((), ChainHookContext())
    steps: list[ExpandedChainStep] = []
    missing: list[str] = []
    cycles: list[tuple[str, ...]] = []
    root_id = str(_v(tpl, "id") or "")

    def _walk(
        cur_tpl: Any, cur_tid: str, ctx: ChainHookContext, active: frozenset[str], path: tuple[str, ...], depth: int,
    ) -> ChainHookContext:
        for it in template_items_of(cur_tpl):
            if not isinstance(it, Mapping):
                continue
            itype = str(it.get("type") or "")
            if itype == "hook":
                ctx = apply_hook_to_context(ctx, it)
            elif itype == "leg":
                if lid := str(it.get("leg_id") or "").strip():
                    steps.append(ExpandedChainStep(lid, ctx, cur_tid, enabled=(it.get("enabled") is not False)))
            elif itype == "template":
                sub_id = str(it.get("template_id") or it.get("sub_template_id") or "").strip()
                if not sub_id:
                    continue
                if sub_id in active or depth >= max_depth:
                    cycles.append((*path, sub_id))
                    continue
                if (sub_tpl := templates_by_id.get(sub_id)) is None:
                    if sub_id not in missing:
                        missing.append(sub_id)
                    continue
                ctx = _walk(sub_tpl, sub_id, ctx, active | {sub_id}, (*path, sub_id), depth + 1)
        return ctx

    root_set = frozenset({root_id}) if root_id else frozenset()
    final_ctx = _walk(tpl, root_id, ChainHookContext(), root_set, (root_id,) if root_id else (), 0)
    return ExpandedChain(tuple(steps), final_ctx, tuple(missing), tuple(cycles))


def reorder_steps_for_requested_model(
    steps: Sequence[ExpandedChainStep], legs_by_id: Mapping[str, Any], requested_model: str | None,
) -> tuple[ExpandedChainStep, ...]:
    if not (rm := str(requested_model or "").strip()):
        return tuple(steps)
    matched = [s for s in steps if (lg := legs_by_id.get(s.leg_id)) is not None and _v(lg, "model_id", "") == rm]
    if not matched:
        return tuple(steps)
    rest = [s for s in steps if (lg := legs_by_id.get(s.leg_id)) is None or _v(lg, "model_id", "") != rm]
    return (*matched, *rest)


def format_cand_hook_steps(cand: Any) -> list[dict[str, str]]:
    hids = getattr(cand, "hook_ids", ()) or ()
    um, ua, hdrs = getattr(cand, "hook_ua_mode", None), getattr(cand, "hook_user_agent", None), getattr(cand, "hook_headers", {}) or {}
    if not (hids or um or ua or hdrs):
        return []
    lid = str(_v(getattr(cand, "leg", None), "id", ""))
    parts = [f"hooks={','.join(hids)}" if hids else "hook"]
    if um:
        parts.append(f"ua_mode={um}")
    if ua:
        parts.append(f"ua={ua}")
    if hdrs:
        parts.append(f"headers={','.join(sorted(hdrs.keys()))}")
    return [{"leg_id": lid, "result": "hook", "reason": " | ".join(parts)}]


def find_template_cycles(templates_by_id: Mapping[str, Any]) -> list[tuple[str, ...]]:
    color: dict[str, int] = {}
    stack: list[str] = []
    cycles: list[tuple[str, ...]] = []

    def _dfs(tid: str) -> None:
        color[tid] = 1
        stack.append(tid)
        for sub_id in extract_sub_template_ids(template_items_of(templates_by_id.get(tid))):
            if sub_id not in templates_by_id:
                continue
            if (st := color.get(sub_id, 0)) == 1:
                cycles.append((*stack[stack.index(sub_id):], sub_id))
            elif st == 0:
                _dfs(sub_id)
        stack.pop()
        color[tid] = 2

    for tid in templates_by_id:
        if color.get(tid, 0) == 0:
            _dfs(tid)
    return cycles


def validate_templates_chains(
    templates: Sequence[Mapping[str, Any]], live_legs: Mapping[str, Any],
) -> tuple[list[str], set[str], dict[str, tuple[str, ...]]]:
    errors, used_legs, expanded_legs = [], set(), {}
    seen_tids, seen_names, tpl_by_id = set(), set(), {}
    for t in templates:
        tid, nm = str(t.get("id") or ""), str(t.get("name") or "").strip()
        if not tid or tid in seen_tids:
            errors.append(f"Template ID trùng/rỗng: {tid!r}")
        if not nm or nm in seen_names:
            errors.append(f"Tên template trùng/rỗng: {nm!r}")
        seen_tids.add(tid)
        seen_names.add(nm)
        if tid:
            tpl_by_id[tid] = t
    for t in templates:
        tid, nm = str(t.get("id") or ""), str(t.get("name") or "").strip() or str(t.get("id") or "")
        raw_items = t.get("items")
        if raw_items is not None and (isinstance(raw_items, (str, bytes)) or not isinstance(raw_items, Sequence)):
            errors.append(f"Template '{nm}': items phải là danh sách")
            continue
        direct_lids: list[str] = []
        for idx, it in enumerate(template_items_of(t)):
            if not isinstance(it, Mapping):
                errors.append(f"Template '{nm}' mục #{idx} phải là object")
            elif (itype := str(it.get("type") or "")) not in ITEM_TYPES:
                errors.append(f"Template '{nm}' có loại mục không hợp lệ: {itype!r}")
            elif itype == "leg":
                if not (lid := str(it.get("leg_id") or "").strip()):
                    errors.append(f"Template '{nm}' mục #{idx} thiếu leg_id")
                else:
                    direct_lids.append(lid)
                    if "enabled" in it and not isinstance(it["enabled"], bool):
                        errors.append(f"Template '{nm}' leg '{lid}': enabled phải là boolean")
                    if lid not in live_legs:
                        errors.append(f"Leg '{lid}' trong template '{nm}' không tồn tại")
            elif itype == "hook":
                try:
                    normalize_template_items({"items": [it]})
                except RoutingRepoError as exc:
                    errors.append(f"Template '{nm}' hook #{idx}: {exc}")
            else:
                sub_id = str(it.get("template_id") or it.get("sub_template_id") or "").strip()
                if not sub_id or sub_id not in tpl_by_id:
                    errors.append(f"Sub-template '{sub_id}' trong template '{nm}' không tồn tại")
        if len(set(direct_lids)) != len(direct_lids):
            errors.append(f"Template '{nm}' chứa leg trùng lặp")
    errors.extend(f"Phát hiện vòng lặp sub-chain: {' -> '.join(cyc)}" for cyc in find_template_cycles(tpl_by_id))
    for t in templates:
        tid, nm = str(t.get("id") or ""), str(t.get("name") or "").strip() or str(t.get("id") or "")
        lgs = tuple(s.leg_id for s in expand_template_chain(t, tpl_by_id).steps)
        expanded_legs[tid] = lgs
        used_legs.update(lgs)
        if not lgs:
            errors.append(f"Template '{nm}' không có leg nào")
    return errors, used_legs, expanded_legs
