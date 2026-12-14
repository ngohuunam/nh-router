"""[ATOM] L2_domain/chain_hook_policy — Cumulative wire hooks and next-leg gates
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: hook context, raw hook, leg/profile/time -> Outputs: hook context, GateResult
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from types import MappingProxyType
from typing import Any

from app.atoms.L0_foundation.time_lock_policy import time_lock_allows
from app.atoms.L1_persistence.repo_template_chains import UA_MODES
from app.atoms.L1_persistence.turn_usage_tracker import TurnUsageSnapshot
from app.atoms.L2_domain.cache_hit_guard import CacheHitGuard
from app.atoms.L2_domain.capability_and_gate import DEFAULT_SHORT_COOLDOWN_WAIT_S, GateResult, evaluate_leg_gate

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
    time_locks: tuple[Mapping[str, Any], ...] = ()
    cache_guard_ids: tuple[str, ...] = ()

    @property
    def effective_hook_ids(self) -> tuple[str, ...]:
        return (*self.hook_ids, *(str(h.get("id") or "time_lock") for h in self.time_locks), *self.cache_guard_ids)


def _copy_hook_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _copy_hook_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return tuple(_copy_hook_json(item) for item in value)
    return value


def apply_hook_to_context(ctx: ChainHookContext, hook: Mapping[str, Any]) -> ChainHookContext:
    htype = str(hook.get("hook_type") or "").strip()
    if htype == "cache_hit_guard":
        return replace(ctx, cache_guard_ids=(*ctx.cache_guard_ids, str(hook.get("id") or htype)))
    if htype == "time_lock":
        # Validation owns normalization: malformed raw drafts must still expand.
        return replace(ctx, time_locks=(*ctx.time_locks, _copy_hook_json(hook)))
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
    return replace(ctx, ua_mode=new_um, user_agent=new_ua, headers=MappingProxyType(merged), hook_ids=(*ctx.hook_ids, hid))


def consume_time_locks(ctx: ChainHookContext) -> ChainHookContext:
    return replace(ctx, time_locks=()) if ctx.time_locks else ctx


def consume_leg_hooks(ctx: ChainHookContext) -> ChainHookContext:
    if ctx.cache_guard_ids:
        return replace(ctx, time_locks=(), cache_guard_ids=())
    return consume_time_locks(ctx)


def evaluate_chain_leg_gate(
    leg: Any, provider: Any, profile: Any, at_utc: datetime | float | int | None = None, *,
    time_locks: Sequence[Mapping[str, Any]] = (), short_cooldown_wait_s: float = DEFAULT_SHORT_COOLDOWN_WAIT_S,
    turn_usage: TurnUsageSnapshot | None = None, chain_enabled: bool = True,
    cache_guard: CacheHitGuard | None = None,
) -> GateResult:
    enabled = leg.get("enabled", False) if isinstance(leg, Mapping) else getattr(leg, "enabled", False)
    status = provider.get("status", "") if isinstance(provider, Mapping) else getattr(provider, "status", "")
    # Preserve paused-leg reporting, then deny clocks before credential/turn policy.
    if chain_enabled and enabled and str(status).lower() == "active":
        for hook in time_locks:
            if not time_lock_allows(hook, at_utc=at_utc):
                hid = str(hook.get("id") or "time_lock")
                return GateResult(False, f"time_lock {hid}: blocked")
        if cache_guard and (reason := cache_guard.reason()):
            return GateResult(False, reason)
    return evaluate_leg_gate(
        leg, provider, profile, at_utc=at_utc, short_cooldown_wait_s=short_cooldown_wait_s,
        turn_usage=turn_usage, chain_enabled=chain_enabled,
    )
