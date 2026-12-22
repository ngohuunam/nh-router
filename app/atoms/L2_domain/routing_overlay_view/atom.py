"""[ATOM] L2_domain/routing_overlay_view — Routing types, draft state overlay, credential iterator & path formatter
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: RoutingSnapshot | draft_state, catalog, clients -> Outputs: view dict, credentials, path str
"""
from __future__ import annotations

import copy
import sqlite3
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any

from app.atoms.L1_persistence.repo_catalog_clients import CatalogValidationError, list_catalog, list_clients
from app.atoms.L1_persistence.repo_routing_drafts import (
    RoutingNotFoundError, RoutingRepoError, get_draft, get_live_routing_state, opt_bool, opt_int,
)
from app.atoms.L1_persistence.repo_routing_records import req_str
from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot
from app.atoms.L1_persistence.turn_usage_tracker import (
    TurnUsageSnapshot, normalize_turn_limit_pair, normalize_turn_limit_scope,
)
from app.atoms.L2_domain.cache_hit_guard import CacheHitGuard
from app.atoms.L2_domain.capability_and_gate import DEFAULT_SHORT_COOLDOWN_WAIT_S, GateResult
from app.atoms.L2_domain.error_script_engine import ErrorScriptValidationError, normalize_error_script
from app.atoms.L2_domain.stream_health_guard import get_mid_stream_cooldown_until
from app.atoms.L2_domain.turn_limit_policy import is_credential_turn_usable
class RoutingSelectorError(ValueError):
    http_status, cli_exit_code, code = 400, 2, "ROUTING_SELECTOR_ERROR"
class SelectorValidationError(RoutingSelectorError):
    http_status, cli_exit_code, code = 400, 2, "VALIDATION_ERROR"
class SelectorNotFoundError(RoutingSelectorError, LookupError):
    http_status, cli_exit_code, code = 404, 3, "NOT_FOUND"
SimulationTargetNotFoundError = SelectorNotFoundError

@dataclass(frozen=True, slots=True)
class CandidateLegDecision:
    leg: Any
    provider: Any | None
    gate: GateResult
    initial_cred: Any | None
    credentials: tuple[Any, ...] = ()
    hook_ua_mode: str | None = None
    hook_user_agent: str | None = None
    hook_headers: Mapping[str, str] = MappingProxyType({})
    hook_ids: tuple[str, ...] = ()
    chain_enabled: bool = True
    hook_time_locks: tuple[Mapping[str, Any], ...] = ()
    cache_guard: CacheHitGuard | None = None
@dataclass(frozen=True, slots=True)
class RouteSelection:
    template: Any | None
    client: Any | None
    candidates: tuple[CandidateLegDecision, ...]
    blocked_status: int | None = None
    outcome_category: str = ""
    reason: str = ""
    @property
    def usable_legs(self) -> tuple[CandidateLegDecision, ...]:
        return tuple(c for c in self.candidates if c.gate.allowed)
    @property
    def selected_legs(self) -> tuple[CandidateLegDecision, ...]:
        return self.usable_legs
    @property
    def status_code(self) -> int:
        return self.blocked_status if self.blocked_status is not None else (200 if self.usable_legs else 503)

@dataclass(frozen=True, slots=True)
class SimResult:
    final_status: int
    outcome_category: str
    path_summary: str
    path_full: str
    steps: list[dict[str, str]]
    leg_id: str | None = None
    route_reason: str = ""
    gate_blocked: bool = False
    error_reason: str = ""
    template_id: str | None = None
    client_id: str | None = None
    request_type: str = "TEXT_TOOL"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

def _v(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, Mapping) else getattr(obj, key, default)


def _cid(cred: Any) -> str:
    if isinstance(cred, Mapping):
        return str(cred.get("id") or cred.get("cred_id") or "")
    return str(getattr(cred, "cred_id", "") or getattr(cred, "id", ""))

def _ts(at_utc: datetime | float | int | None) -> tuple[datetime, float]:
    if at_utc is None:
        dt = datetime.now(timezone.utc)
    elif isinstance(at_utc, datetime):
        dt = at_utc.replace(tzinfo=timezone.utc) if at_utc.tzinfo is None else at_utc.astimezone(timezone.utc)
    else:
        dt = datetime.fromtimestamp(float(at_utc), tz=timezone.utc)
    return dt, dt.timestamp()


def _src_maps(source: RoutingSnapshot | Mapping[str, Any]) -> tuple[Mapping[str, Any], Mapping[str, Any], Mapping[tuple[str, str], str]]:
    if isinstance(source, RoutingSnapshot):
        return source.providers_by_id, source.legs_by_id, source.assignments
    return source.get("providers_by_id", {}), source.get("legs_by_id", {}), source.get("assignments", {})


def resolve_client(source: RoutingSnapshot | Mapping[str, Any], id_or_name: str) -> Any | None:
    if not (key := str(id_or_name or "").strip()):
        return None
    cmap = source.clients_by_id if isinstance(source, RoutingSnapshot) else source.get("clients_by_id", {})
    return cmap[key] if key in cmap else next((c for c in cmap.values() if _v(c, "name") == key), None)


def resolve_template(source: RoutingSnapshot | Mapping[str, Any], id_or_name: str) -> Any | None:
    if not (key := str(id_or_name or "").strip()):
        return None
    tmap = source.templates_by_id if isinstance(source, RoutingSnapshot) else source.get("templates_by_id", {})
    if key in tmap:
        return tmap[key]
    tpls = source.templates if isinstance(source, RoutingSnapshot) else source.get("templates", ())
    return next((t for t in tpls if _v(t, "name") == key), None)


def overlay_draft_state(
    draft_state: Mapping[str, Any], catalog: Mapping[str, Any], clients: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    provs = {str(p["id"]): copy.deepcopy(dict(p)) for p in (catalog.get("providers") or ())}
    legs = {str(lg["id"]): copy.deepcopy(dict(lg)) for lg in (catalog.get("legs") or ())}
    for lid, ov in (draft_state.get("leg_overrides") or {}).items():
        if lid not in legs or not isinstance(ov, Mapping) or not isinstance((fields := ov.get("fields", ov)), Mapping):
            continue
        lg = legs[lid]
        try:
            if "model_id" in fields:
                lg["model_id"] = req_str(fields["model_id"], "model_id")
            if "enabled" in fields:
                lg["enabled"] = opt_bool(fields["enabled"], "enabled")
            if isinstance(fields.get("capabilities"), Mapping):
                caps = copy.deepcopy(dict(lg.get("capabilities") or {}))
                for ck, cv in fields["capabilities"].items():
                    caps[ck] = (
                        {**caps[ck], **cv}
                        if isinstance(cv, Mapping) and isinstance(caps.get(ck), Mapping)
                        else copy.deepcopy(cv)
                    )
                lg["capabilities"] = caps
            for col in ("allow_context_up_to", "allow_output_up_to"):
                if col in fields:
                    if (iv := opt_int(fields[col], col)) is None:
                        raise SelectorValidationError(f"{col} is required")
                    lg[col] = iv
            if "max_requests_per_turn" in fields or "allow_requests_per_turn" in fields:
                mt, at = normalize_turn_limit_pair(
                    fields.get("max_requests_per_turn"), fields.get("allow_requests_per_turn"),
                    has_max="max_requests_per_turn" in fields, has_allow="allow_requests_per_turn" in fields,
                    cur_max=lg.get("max_requests_per_turn"), cur_allow=lg.get("allow_requests_per_turn"),
                )
                lg["max_requests_per_turn"], lg["allow_requests_per_turn"] = mt, at
            if "turn_limit_scope" in fields:
                lg["turn_limit_scope"] = normalize_turn_limit_scope(fields["turn_limit_scope"], default=None)
            if "time_windows" in fields:
                lg["time_windows"] = copy.deepcopy(list(fields["time_windows"] or ()))
            if "error_script_preset" in fields or "error_script" in fields:
                prev_preset = str(lg.get("error_script_preset") or "")
                preset = str(fields.get("error_script_preset") or prev_preset or "standard")
                lg["error_script_preset"] = preset
                reset_b = preset != "custom" and "error_script_preset" in fields and ("error_script" not in fields or preset != prev_preset)
                base = None if reset_b else lg.get("error_script")
                lg["error_script"] = normalize_error_script(fields.get("error_script"), preset=preset, base_script=base)
        except (CatalogValidationError, ErrorScriptValidationError, RoutingRepoError) as exc:
            raise SelectorValidationError(str(exc)) from exc
    deleted = {str(x) for x in (draft_state.get("deleted_client_ids") or ())}
    renames = {str(k): str(v) for k, v in (draft_state.get("client_renames") or {}).items()}
    d_assigns, c_by_id, assigns = (draft_state.get("client_assignments") or {}), {}, {}
    for c in clients:
        if (cid := str(c["id"])) in deleted:
            continue
        slots = dict(d_assigns[cid] if cid in d_assigns else (c.get("assignments") or {}))
        c_by_id[cid] = {**copy.deepcopy(dict(c)), "name": renames.get(cid, str(c["name"])), "assignments": slots}
        for rt, tid in slots.items():
            if tid:
                assigns[(cid, str(rt))] = str(tid)
    for cid, slots in d_assigns.items():
        if (scid := str(cid)) in c_by_id or scid in deleted or not isinstance(slots, Mapping):
            continue
        smap = {str(rt): str(tid) for rt, tid in slots.items() if tid}
        c_by_id[scid] = {"id": scid, "name": renames.get(scid, scid), "enabled": True, "assignments": smap}
        for rt, tid in smap.items():
            assigns[(scid, rt)] = tid
    tpls = [copy.deepcopy(dict(t)) for t in (draft_state.get("templates") or ())]
    return {
        "client_route_policies": copy.deepcopy(draft_state.get("client_route_policies") or {}),
        "providers_by_id": provs, "legs_by_id": legs, "templates": tpls,
        "templates_by_id": {str(t["id"]): t for t in tpls}, "clients_by_id": c_by_id, "assignments": assigns,
    }


def build_live_routing_view(conn: sqlite3.Connection, *, draft_id: str | None = None) -> dict[str, Any]:
    cat, clients = list_catalog(conn), list_clients(conn)
    if draft_id is None:
        return overlay_draft_state(get_live_routing_state(conn).to_draft_state(), cat, clients)
    try:
        return overlay_draft_state(get_draft(conn, draft_id).state, cat, clients)
    except RoutingNotFoundError as exc:
        raise SelectorNotFoundError(str(exc)) from exc


def iter_usable_credentials(
    leg: Any, *, now_ts: float | None = None, short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
    turn_usage: TurnUsageSnapshot | None = None, provider: Any = None,
) -> tuple[Any, ...]:
    ts = time.time() if now_ts is None else float(now_ts)
    lid = str(_v(leg, "id", "") or "")
    raw_creds = _v(leg, "credentials", ()) or ()
    pe = _v(provider, "extra", {})
    if not raw_creds and isinstance(pe, Mapping) and pe.get("auth_optional"):
        return ({
            "id": f"noauth:{lid}", "leg_id": lid, "cred_type": "api_key", "label": "Local (No Auth)",
            "secret_ciphertext": "", "status": "active", "auth_optional": True,
        },)
    active, expired, short = [], [], []
    for cred in raw_creds:
        if not is_credential_turn_usable(cred, lid, turn_usage):
            continue
        st = str(_v(cred, "status", "")).lower()
        if st not in ("active", "cooldown"):
            continue
        eff_cd = max(float(_v(cred, "cooldown_until", 0.0) or 0.0), get_mid_stream_cooldown_until(lid, _cid(cred), now=ts))
        if eff_cd <= ts:
            (active if st == "active" else expired).append(cred)
        elif (eff_cd - ts) <= short_cooldown_wait_s:
            short.append((eff_cd, cred))
    short.sort(key=lambda item: item[0])
    return (*active, *expired, *(c for _, c in short))


def format_path_summary(
    summary_hops: Sequence[str], full_hops: Sequence[str] | None = None, *, max_hops: int = 3,
) -> tuple[str, str]:
    s_list = list(map(str, summary_hops))
    p_full = " -> ".join(str(h) for h in (full_hops if full_hops is not None else s_list))
    summary = " -> ".join(s_list) if len(s_list) <= max_hops else f"{s_list[0]} -> ... (+{len(s_list) - 2} leg) -> {s_list[-1]}"
    return summary, p_full
