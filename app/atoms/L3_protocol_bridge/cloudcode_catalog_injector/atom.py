"""[ATOM] L3_protocol_bridge/cloudcode_catalog_injector — CloudCode catalog, orchestrator-model-roles, and local countTokens builders
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: CloudCode JSON dict, RoutingSnapshot -> Outputs: mutated catalog/experiments doc, local token estimate
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.snapshot_records import RoutingSnapshot, SnapshotLeg, SnapshotProvider
from app.atoms.L3_protocol_bridge.gemini_replay_cache import estimate_gemini_count_tokens

_HOST_OUTPUT_RESERVE = 40000
_LEVEL_SPECS = (("low", "Low", 1), ("medium", "Medium", 2), ("high", "High", 3), ("xhigh", "Extra", 4))
_DEFAULT_ORCHESTRATORS = ["gemini-4-neon", "gemini-4-carbon", "gemini-4-argon", "claude-opus-5-5"]
_DEFAULT_EXECUTORS = ["gemini-4-hydrogen", "claude-sonnet-5-5"]


def leg_antigravity_alias(leg: SnapshotLeg) -> str:
    alias = str(leg.antigravity_config.get("alias") or "").strip().lower()
    return alias or leg.model_id.strip().lower()


def _leg_supports_media(leg: SnapshotLeg, key: str, cap_key: str) -> bool:
    if key in leg.antigravity_config and isinstance(leg.antigravity_config[key], bool):
        return bool(leg.antigravity_config[key])
    cap = leg.capabilities.get(cap_key)
    return isinstance(cap, Mapping) and bool(cap.get("supported")) and str(cap.get("mode") or "allow").lower() != "block"


def _pick_thinking_levels(leg: SnapshotLeg) -> list[tuple[str, str, int]]:
    raw = leg.antigravity_config.get("thinking_efforts")
    if isinstance(raw, (list, tuple)) and raw:
        wanted = {str(x or "").strip().lower() for x in raw}
        picked = [spec for spec in _LEVEL_SPECS if spec[0] in wanted]
        return picked or [("high", "High", 3)]
    if bool(leg.protocol_capabilities.get("supports_reasoning")) or leg.antigravity_config.get("default_thinking"):
        return [("low", "Low", 1), ("high", "High", 3)]
    return []


def _default_thinking_num(leg: SnapshotLeg) -> tuple[str, int]:
    lvl = str(leg.antigravity_config.get("default_thinking") or "high").strip().lower()
    num_map = {"minimal": 1, "low": 1, "medium": 2, "high": 3, "xhigh": 4, "max": 4}
    return (lvl or "high"), num_map.get(lvl, 3)


def _build_catalog_entry(
    slot: str, leg: SnapshotLeg, display_name: str, effort_suffix: str, thinking_level: int, has_reasoning: bool,
) -> dict[str, Any]:
    alias = leg_antigravity_alias(leg)
    supp_img = _leg_supports_media(leg, "supports_images", "VISION")
    supp_vid = _leg_supports_media(leg, "supports_video", "VIDEO")
    mimes: dict[str, bool] = {"text/plain": True}
    if supp_img:
        mimes.update({"image/png": True, "image/jpeg": True, "image/webp": True, "image/gif": True})
    if supp_vid:
        mimes["video/mp4"] = True
    max_tok = leg.allow_context_up_to if leg.allow_context_up_to > 0 else (leg.max_context or 200000)
    max_out = leg.allow_output_up_to if leg.allow_output_up_to > 0 else (leg.max_output or 65536)
    model_url = f"gemini-api://{alias}@{effort_suffix}" if (has_reasoning and effort_suffix) else f"gemini-api://{alias}"
    entry: dict[str, Any] = {
        "model": slot, "displayName": display_name, "modelUrl": model_url,
        "maxTokens": max_tok + max(max_out, _HOST_OUTPUT_RESERVE), "maxOutputTokens": max_out, "recommended": True,
        "supportsThinking": has_reasoning, "supportsThoughtCirculation": has_reasoning,
        "supportsImages": supp_img, "supportsVideo": supp_vid, "supportsPdf": False, "supportedMimeTypes": mimes,
        "apiProvider": "API_PROVIDER_GOOGLE_GEMINI", "modelProvider": "MODEL_PROVIDER_GOOGLE",
        "toolFormatterType": "TOOL_FORMATTER_TYPE_NONE", "quotaInfo": {"remainingFraction": 1.0},
    }
    if has_reasoning:
        entry["thinkingLevel"] = thinking_level
    return entry


def _append_agent_model_sorts(doc: dict[str, Any], keys: list[str]) -> None:
    sorts = doc.get("agentModelSorts")
    if not isinstance(sorts, list) or not sorts:
        doc["agentModelSorts"] = [{"displayName": "Recommended", "groups": [{"displayName": "Models", "modelIds": list(keys)}]}]
        return
    target = next((s for s in sorts if isinstance(s, dict) and str(s.get("displayName") or "").lower() == "recommended"), sorts[0])
    if not isinstance(target, dict):
        return
    groups = target.get("groups")
    if not isinstance(groups, list) or not groups:
        target["groups"] = [{"displayName": "Models", "modelIds": list(keys)}]
        return
    g0 = groups[0]
    if not isinstance(g0, dict):
        return
    existing = g0.setdefault("modelIds", [])
    if isinstance(existing, list):
        seen = {x for x in existing if isinstance(x, str)}
        for k in keys:
            if k not in seen:
                existing.append(k)
                seen.add(k)


def enabled_byom_keys_for_role(snapshot: RoutingSnapshot, role: str) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for _, leg in snapshot.resolve_antigravity_legs():
        roles = leg.antigravity_config.get("roles") or ("orchestrator", "executor")
        if role in {str(r).strip().lower() for r in roles}:
            key = f"byom/{leg_antigravity_alias(leg)}"
            if key not in seen:
                seen.add(key)
                keys.append(key)
    return keys


def find_orchestrator_leg(snapshot: RoutingSnapshot) -> tuple[SnapshotProvider, SnapshotLeg] | None:
    for prov, leg in snapshot.resolve_antigravity_legs():
        roles = leg.antigravity_config.get("roles") or ("orchestrator", "executor")
        if "orchestrator" in {str(r).strip().lower() for r in roles}:
            return prov, leg
    return None


def inject_byom_models_into_catalog(doc: dict[str, Any], snapshot: RoutingSnapshot) -> None:
    models_map = doc.get("models")
    if not isinstance(models_map, dict):
        models_map = {}
        doc["models"] = models_map
    used_slots = {str(v.get("model")) for v in models_map.values() if isinstance(v, Mapping) and v.get("model")}
    next_idx = 334

    def _alloc() -> str:
        nonlocal next_idx
        while next_idx <= 365:
            cand = f"MODEL_PLACEHOLDER_M{next_idx}"
            next_idx += 1
            if cand not in used_slots:
                used_slots.add(cand)
                return cand
        return ""

    grouped_map = doc.get("groupedModels")
    use_grouped = isinstance(grouped_map, dict) and len(grouped_map) > 0
    prefix = snapshot.antigravity_settings.model_prefix.strip()
    added_keys: list[str] = []
    for _, leg in snapshot.resolve_antigravity_legs():
        alias = leg_antigravity_alias(leg)
        disp = str(leg.antigravity_config.get("display_name") or leg.name or leg.model_id)
        if prefix:
            disp = f"{prefix} {disp}"
        base_key = f"byom/{alias}"
        levels = _pick_thinking_levels(leg)
        has_reasoning = bool(levels)
        if use_grouped and has_reasoning and len(levels) > 1 and isinstance(grouped_map, dict):
            g_levels, other_keys, high_key, def_sfx = [], [], "", ""
            for sfx, lbl, lvl_num in levels:
                if not (slot := _alloc()):
                    break
                vkey = f"{base_key}-{sfx}"
                models_map[vkey] = _build_catalog_entry(slot, leg, f"{disp} ({lbl})", sfx, lvl_num, True)
                def_sfx = def_sfx or sfx
                if sfx == "high":
                    high_key, def_sfx = vkey, "high"
                else:
                    other_keys.append(vkey)
                g_levels.append({"thinkingSuffix": sfx, "thinkingDisplayName": lbl})
            if high_key:
                added_keys.append(high_key)
            added_keys.extend(other_keys)
            if g_levels:
                grouped_map[base_key] = {"displayName": disp, "defaultThinkingSuffix": def_sfx, "supportedThinkingLevels": g_levels}
        elif (slot := _alloc()):
            def_sfx, def_num = _default_thinking_num(leg)
            models_map[base_key] = _build_catalog_entry(slot, leg, disp, def_sfx, def_num, has_reasoning)
            added_keys.append(base_key)
    if not added_keys:
        return
    if snapshot.antigravity_settings.unlock_orchestrator and (orch_pair := find_orchestrator_leg(snapshot)) is not None:
        if "gemini-pro-orchestrator" not in models_map and (slot := _alloc()):
            _, orch = orch_pair
            has_lvls = bool(_pick_thinking_levels(orch))
            entry = _build_catalog_entry(slot, orch, "Orchestrator", "high" if has_lvls else "", 3, has_lvls)
            entry["recommended"] = False
            models_map["gemini-pro-orchestrator"] = entry
            added_keys.append("gemini-pro-orchestrator")
    _append_agent_model_sorts(doc, added_keys)


def _merge_role_flags(flags: Any, snapshot: RoutingSnapshot) -> list[Any]:
    out = list(flags) if isinstance(flags, list) else []
    orch_keys = enabled_byom_keys_for_role(snapshot, "orchestrator")
    exec_keys = enabled_byom_keys_for_role(snapshot, "executor")
    if not orch_keys and not exec_keys:
        return out
    target = next((f for f in out if isinstance(f, dict) and f.get("name") == "orchestrator-model-roles"), None)
    roles: dict[str, list[str]] = {"orchestrators": list(_DEFAULT_ORCHESTRATORS), "executors": list(_DEFAULT_EXECUTORS)}
    if target is not None and isinstance(target.get("stringValue"), str) and target["stringValue"].strip():
        try:
            parsed = json.loads(target["stringValue"])
            if isinstance(parsed, dict):
                roles["orchestrators"] = [str(x) for x in (parsed.get("orchestrators") or [])]
                roles["executors"] = [str(x) for x in (parsed.get("executors") or [])]
        except json.JSONDecodeError:
            pass
    if snapshot.antigravity_settings.unlock_orchestrator:
        roles["orchestrators"] = list(dict.fromkeys([*orch_keys, *roles["orchestrators"]]))
        roles["executors"] = list(dict.fromkeys([*exec_keys, *roles["executors"]]))
    else:
        roles["orchestrators"] = list(dict.fromkeys([*roles["orchestrators"], *orch_keys]))
        roles["executors"] = list(dict.fromkeys([*roles["executors"], *exec_keys]))
    encoded = json.dumps(roles, separators=(",", ":"))
    if target is not None:
        target["stringValue"] = encoded
        return out
    out.append({"name": "orchestrator-model-roles", "stringValue": encoded})
    return out


def inject_orchestrator_roles_into_experiments(doc: dict[str, Any], snapshot: RoutingSnapshot) -> None:
    doc["flags"] = _merge_role_flags(doc.get("flags"), snapshot)


def inject_orchestrator_roles_into_aicode_config(doc: dict[str, Any], snapshot: RoutingSnapshot) -> None:
    exp_cfg = doc.get("experimentConfig")
    if not isinstance(exp_cfg, dict):
        exp_cfg = {}
        doc["experimentConfig"] = exp_cfg
    exp_cfg["experimentFlags"] = _merge_role_flags(exp_cfg.get("experimentFlags"), snapshot)


def build_gemini_models_list(snapshot: RoutingSnapshot) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for _, leg in snapshot.resolve_antigravity_legs():
        alias = leg_antigravity_alias(leg)
        disp = str(leg.antigravity_config.get("display_name") or leg.name or leg.model_id)
        items.append({
            "name": f"models/{alias}",
            "displayName": disp,
            "inputTokenLimit": leg.allow_context_up_to or leg.max_context or 200000,
            "outputTokenLimit": leg.allow_output_up_to or leg.max_output or 65536,
            "supportedGenerationMethods": ["generateContent", "streamGenerateContent", "countTokens"],
        })
    return {"models": items}
