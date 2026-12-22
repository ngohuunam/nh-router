"""[ATOM] L2_domain/model_check_plan — Freeze safe live/draft model-check targets and chain occurrences
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: effective snapshot, scope, source revision -> Outputs: immutable ModelCheckPlan
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from app.atoms.L2_domain.chain_expander import ChainHookContext, expand_template_chain


@dataclass(frozen=True, slots=True)
class ModelCheckTarget:
    order: int
    occurrence_path: tuple[str, ...]
    source_template_id: str
    leg_id: str
    provider_id: str
    model_id: str
    protocol: str
    source: str
    source_revision: int | str
    draft_id: str | None
    leg_revision: int
    key_generation: int | None
    credential_id: str | None
    credential_label: str | None
    credential_type: str | None
    hook_context: ChainHookContext
    status: str
    skip_reason: str | None = None


@dataclass(frozen=True, slots=True)
class ModelCheckPlan:
    scope: str
    target_id: str
    source: str
    revision: int | str
    draft_id: str | None
    include_disabled: bool
    targets: tuple[ModelCheckTarget, ...]
    blocked: bool = False
    errors: tuple[str, ...] = ()


def _get(value: Any, key: str, default: Any = None) -> Any:
    return value.get(key, default) if isinstance(value, Mapping) else getattr(value, key, default)


def _as_map(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item) for item in value)
    return value


def _freeze_hook(context: ChainHookContext) -> ChainHookContext:
    return ChainHookContext(
        ua_mode=context.ua_mode, user_agent=context.user_agent,
        headers=MappingProxyType(dict(context.headers)), hook_ids=tuple(context.hook_ids),
        time_locks=tuple(_freeze(item) for item in context.time_locks),
        cache_guard_ids=tuple(context.cache_guard_ids),
    )


def _eligible_credential(
    leg_id: str, leg: Any, provider: Any, now_ts: float,
    cooldowns: Mapping[tuple[str, str], float],
) -> tuple[Any | None, str | None]:
    creds = tuple(_get(leg, "credentials", ()) or ())
    ordered = sorted(creds, key=lambda c: (int(_get(c, "sort_order", 0) or 0),
                                           str(_get(c, "cred_id", "") or _get(c, "id", ""))))
    expired_oauth = False
    for cred in ordered:
        if str(_get(cred, "status", "")).lower() != "active":
            continue
        cred_id = str(_get(cred, "cred_id", "") or _get(cred, "id", ""))
        if max(float(_get(cred, "cooldown_until", 0.0) or 0.0),
               float(cooldowns.get((leg_id, cred_id), 0.0) or 0.0)) > now_ts:
            continue
        if str(_get(cred, "cred_type", "") or _get(cred, "credential_type", "")).lower() == "oauth":
            expiry = float(_get(cred, "oauth_expires_at", 0.0) or 0.0)
            if expiry <= now_ts:
                expired_oauth = True
                continue
        return cred, None
    extra = _as_map(_get(provider, "extra", {}))
    if not creds and extra.get("auth_optional") is True:
        return None, None
    return None, "reauth_required" if expired_oauth else "no_eligible_credential"


def _target(
    leg_id: str, occurrence_path: tuple[str, ...], source_template_id: str, hook: ChainHookContext,
    order: int, providers: Mapping[str, Any], legs: Mapping[str, Any], *, source: str,
    revision: int | str, draft_id: str | None, include_disabled: bool, occurrence_enabled: bool,
    now_ts: float, cooldowns: Mapping[tuple[str, str], float],
) -> ModelCheckTarget | None:
    leg = legs.get(leg_id)
    if leg is None:
        return None
    pid = str(_get(leg, "provider_id", "") or "")
    provider = providers.get(pid)
    if provider is None:
        return None
    model = str(_get(leg, "model_id", "") or "").strip()
    if not model:
        return None
    reason = None
    if not include_disabled and not occurrence_enabled:
        reason = "occurrence_disabled"
    elif not include_disabled and _get(leg, "enabled", True) is False:
        reason = "leg_disabled"
    elif not include_disabled and str(_get(provider, "status", "active")).lower() != "active":
        reason = "provider_disabled"
    cred, cred_reason = _eligible_credential(leg_id, leg, provider, now_ts, cooldowns)
    if reason is None:
        reason = cred_reason
    cid = str(_get(cred, "cred_id", "") or _get(cred, "id", "")) if cred is not None else None
    return ModelCheckTarget(
        order=order, occurrence_path=occurrence_path, source_template_id=source_template_id,
        leg_id=leg_id, provider_id=pid, model_id=model,
        protocol=str(_get(provider, "protocol", "") or ""), source=source,
        source_revision=revision, draft_id=draft_id,
        leg_revision=int(_get(leg, "entity_revision", 0) or 0),
        key_generation=int(_get(cred, "key_generation", _get(leg, "key_generation", 0)) or 0) if cred else None,
        credential_id=cid, credential_label=str(_get(cred, "label", "") or "") if cred else None,
        credential_type=str(_get(cred, "cred_type", "") or _get(cred, "credential_type", "") or "") if cred else None,
        hook_context=_freeze_hook(hook), status="skipped" if reason else "queued", skip_reason=reason,
    )


def plan_model_check(
    snapshot: Mapping[str, Any], *, scope: str, target_id: str, source: str,
    revision: int | str, draft_id: str | None = None, include_disabled: bool = False,
    now_ts: float, mid_stream_cooldowns: Mapping[tuple[str, str], float] | None = None,
) -> ModelCheckPlan:
    """Build targets from one already-resolved effective view; never perform I/O."""
    scope, target_id, source = str(scope), str(target_id).strip(), str(source)
    if scope not in {"leg_model", "chain"} or not target_id:
        raise ValueError("scope or target_id is invalid")
    if source not in {"live", "draft"} or (source == "draft" and not draft_id):
        raise ValueError("source must be live or draft, with draft_id for draft")
    providers = _as_map(snapshot.get("providers_by_id"))
    legs = _as_map(snapshot.get("legs_by_id"))
    templates = _as_map(snapshot.get("templates_by_id"))
    cooldowns = mid_stream_cooldowns or {}
    errors: list[str] = []
    occurrences: list[tuple[str, tuple[str, ...], str, ChainHookContext, bool]] = []
    if scope == "leg_model":
        if target_id not in legs:
            raise LookupError(f"leg not found: {target_id}")
        occurrences.append((target_id, (f"leg:{target_id}", "occurrence:0"), "", ChainHookContext(), True))
    else:
        template = templates.get(target_id)
        if template is None:
            raise LookupError(f"template not found: {target_id}")
        allowed = {"leg", "hook", "template"}
        checked: set[str] = set()

        def _validate_chain(tid: str, depth: int = 0) -> None:
            if depth > 16:
                errors.append("template depth limit exceeded")
                return
            if tid in checked:
                return
            checked.add(tid)
            current = templates.get(tid)
            raw_items = _get(current, "items")
            if raw_items is not None and (isinstance(raw_items, (str, bytes)) or not isinstance(raw_items, (list, tuple))):
                errors.append(f"template {tid} has invalid items")
                return
            for index, item in enumerate(raw_items or ()):
                if not isinstance(item, Mapping) or str(item.get("type") or "") not in allowed:
                    errors.append(f"template {tid} item {index} is malformed")
                    continue
                kind = str(item.get("type"))
                if kind == "leg" and not str(item.get("leg_id") or "").strip():
                    errors.append(f"template {tid} item {index} has no leg_id")
                elif kind == "hook" and not str(item.get("hook_type") or "").strip():
                    errors.append(f"template {tid} item {index} has no hook_type")
                elif kind == "template":
                    child_id = str(item.get("template_id") or item.get("sub_template_id") or "").strip()
                    if not child_id:
                        errors.append(f"template {tid} item {index} has no template_id")
                    elif child_id in templates:
                        _validate_chain(child_id, depth + 1)

        _validate_chain(target_id)
        if errors:
            return ModelCheckPlan(scope, target_id, source, revision, draft_id, include_disabled, (), True, tuple(errors))
        expanded = expand_template_chain(template, templates)
        errors.extend(f"missing template: {item}" for item in expanded.missing_templates)
        errors.extend("template cycle: " + " -> ".join(path) for path in expanded.cycles)
        for index, step in enumerate(expanded.steps):
            if step.leg_id not in legs:
                errors.append(f"missing leg: {step.leg_id}")
                continue
            occurrences.append((step.leg_id, step.occurrence_path or
                                (f"template:{target_id}", f"expanded:{index}"),
                                step.source_template_id, step.hook_context, step.enabled))
        if len(occurrences) > 200:
            errors.append("chain exceeds 200 model-check occurrences")
            return ModelCheckPlan(scope, target_id, source, revision, draft_id,
                                  include_disabled, (), True, tuple(errors))
    if errors:
        return ModelCheckPlan(scope, target_id, source, revision, draft_id, include_disabled, (), True, tuple(errors))
    targets = tuple(
        target for order, (lid, path, template_id, hook, enabled) in enumerate(occurrences)
        if (target := _target(lid, path, template_id, hook, order, providers, legs,
                               source=source, revision=revision, draft_id=draft_id,
                               include_disabled=include_disabled, occurrence_enabled=enabled,
                               now_ts=float(now_ts), cooldowns=cooldowns)) is not None
    )
    if len(targets) != len(occurrences):
        return ModelCheckPlan(scope, target_id, source, revision, draft_id, include_disabled, (), True,
                              ("occurrence references an invalid leg/provider/model",))
    return ModelCheckPlan(scope, target_id, source, revision, draft_id, include_disabled, targets)
