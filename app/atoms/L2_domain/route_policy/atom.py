"""[ATOM] L2_domain/route_policy — Pure client route-policy validation and resolution
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: policy mapping, client/type/model/time -> Outputs: template ID or validation errors
"""
from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from datetime import datetime
from typing import Any

from app.atoms.L2_domain.time_window_schedule import match_time_window, validate_time_windows

REQUEST_TYPES = frozenset(("TEXT_TOOL", "VISION", "IMAGE", "VIDEO"))
_POLICY_FIELDS = frozenset(("template_id", "model_aliases", "time_windows", "priority", "enabled"))
_WINDOW_FIELDS = frozenset(("start_hour", "end_hour", "tz_offset", "mode"))


def _policy_map(policies: Any) -> Mapping[str, Any]:
    return policies if isinstance(policies, Mapping) else {}


def _template_set(template_ids: Collection[str] | Mapping[str, Any] | None) -> set[str] | None:
    if template_ids is None:
        return None
    if isinstance(template_ids, Mapping):
        return {str(key) for key in template_ids}
    return {str(value) for value in template_ids}


def _source_policy_map(source: Any) -> Mapping[str, Any]:
    raw = source.get("client_route_policies") if isinstance(source, Mapping) else getattr(source, "route_policies", None)
    return _policy_map(raw)


def _source_template_ids(source: Any) -> set[str]:
    if isinstance(source, Mapping):
        by_id = source.get("templates_by_id") or {}
        if isinstance(by_id, Mapping) and by_id:
            return {str(key) for key in by_id}
        values = source.get("templates") or ()
    else:
        by_id = getattr(source, "templates_by_id", {}) or {}
        if by_id:
            return {str(key) for key in by_id}
        values = getattr(source, "templates", ()) or ()
    return {str(item.get("id") if isinstance(item, Mapping) else getattr(item, "id", "")) for item in values}


def _rules_for(policies: Mapping[str, Any], client_id: str, request_type: str) -> tuple[Any, ...]:
    if request_type not in REQUEST_TYPES:
        return ()
    client = policies.get(str(client_id))
    if not isinstance(client, Mapping):
        return ()
    rules = client.get(str(request_type), ())
    return tuple(rules) if isinstance(rules, (list, tuple)) else ()


def _rule_error(rule: Any, idx: int, templates: set[str] | None) -> list[str]:
    if not isinstance(rule, Mapping):
        return [f"policy[{idx}] must be an object"]
    errors: list[str] = []
    unknown = sorted(str(key) for key in set(rule) - _POLICY_FIELDS)
    if unknown:
        errors.append(f"policy[{idx}] contains unknown fields: {', '.join(unknown)}")
    tid = rule.get("template_id")
    if not isinstance(tid, str) or not tid.strip():
        errors.append(f"policy[{idx}].template_id must be a nonempty string")
    elif templates is not None and tid not in templates:
        errors.append(f"policy[{idx}].template_id does not exist: {tid}")
    aliases = rule.get("model_aliases", ())
    if not isinstance(aliases, (list, tuple)):
        errors.append(f"policy[{idx}].model_aliases must be a list")
    else:
        seen: set[str] = set()
        for alias in aliases:
            if not isinstance(alias, str) or not alias.strip():
                errors.append(f"policy[{idx}].model_aliases entries must be nonempty strings")
            elif alias != alias.strip():
                errors.append(f"policy[{idx}].model_aliases entries cannot have surrounding whitespace")
            elif alias.casefold() in seen:
                errors.append(f"policy[{idx}].model_aliases contains duplicate alias: {alias}")
            if isinstance(alias, str):
                seen.add(alias.casefold())
    priority = rule.get("priority", 0)
    if isinstance(priority, bool) or not isinstance(priority, int) or priority < 0:
        errors.append(f"policy[{idx}].priority must be an integer >= 0")
    enabled = rule.get("enabled", True)
    if not isinstance(enabled, bool):
        errors.append(f"policy[{idx}].enabled must be boolean")
    windows = rule.get("time_windows", ())
    if not isinstance(windows, (list, tuple)):
        errors.append(f"policy[{idx}].time_windows must be a list")
    else:
        for widx, win in enumerate(windows):
            if isinstance(win, Mapping):
                extra = sorted(str(key) for key in set(win) - _WINDOW_FIELDS)
                if extra:
                    errors.append(f"policy[{idx}].time_windows[{widx}] contains unknown fields: {', '.join(extra)}")
        errors.extend(f"policy[{idx}].time_windows: {err}" for err in validate_time_windows(windows))
    if not aliases and not windows:
        errors.append(f"policy[{idx}] must define at least one model alias or time window")
    return errors


def validate_route_policies(
    policies: Mapping[str, Any] | None,
    client_assignments: Mapping[str, Mapping[str, str | None]] | None = None,
    template_ids: Collection[str] | Mapping[str, Any] | None = None,
) -> list[str]:
    """Return all structural and referential errors without mutating policy input."""
    policy_map = _policy_map(policies)
    templates = _template_set(template_ids)
    errors: list[str] = []
    assignments = client_assignments or {}
    if policies is not None and not isinstance(policies, Mapping):
        return ["route policies must be an object"]
    for cid, by_type in policy_map.items():
        cid_s = str(cid)
        if not isinstance(cid, str) or not cid_s.strip() or cid_s != cid_s.strip():
            errors.append("policy client ID must be nonempty")
        if cid_s not in assignments:
            errors.append(f"policy client does not exist: {cid_s}")
        if not isinstance(by_type, Mapping):
            errors.append(f"policies[{cid_s}] must be an object")
            continue
        for request_type, rules in by_type.items():
            rt = str(request_type)
            if rt not in REQUEST_TYPES:
                errors.append(f"policy request type is invalid: {rt}")
            if not isinstance(rules, (list, tuple)):
                errors.append(f"policies[{cid_s}][{rt}] must be a list")
                continue
            assigned = assignments.get(cid_s, {}) if isinstance(assignments, Mapping) else {}
            default_tid = assigned.get(rt) if isinstance(assigned, Mapping) else None
            if not isinstance(default_tid, str) or not default_tid:
                errors.append(f"{cid_s}/{rt}: default assignment is required")
            elif templates is not None and default_tid not in templates:
                errors.append(f"{cid_s}/{rt}: default assignment template does not exist: {default_tid}")
            seen_aliases: set[str] = set()
            for idx, rule in enumerate(rules):
                errors.extend(f"{cid_s}/{rt}: {err}" for err in _rule_error(rule, idx, templates))
                if isinstance(rule, Mapping) and isinstance(rule.get("model_aliases", ()), (list, tuple)):
                    for alias in rule.get("model_aliases", ()) or ():
                        if isinstance(alias, str):
                            key = alias.strip().casefold()
                            if key in seen_aliases:
                                errors.append(f"{cid_s}/{rt}: duplicate model alias: {alias}")
                            elif key:
                                seen_aliases.add(key)
    return errors


def _valid_rule(rule: Any, templates: set[str]) -> bool:
    return isinstance(rule, Mapping) and not _rule_error(rule, 0, templates)


def _resolve_policy_match(
    source: Any, client_id: str, request_type: str, requested_model: str | None,
    at_utc: datetime | float | int | None,
) -> tuple[str, bool] | None:
    policies = _source_policy_map(source)
    rules = _rules_for(policies, str(client_id), str(request_type))
    templates = _source_template_ids(source)
    valid = [r for r in rules if _valid_rule(r, templates) and r.get("enabled", True)]
    model = str(requested_model or "").strip().casefold()
    aliases = [r for r in valid if any(a.casefold() == model for a in r.get("model_aliases", ()) or ())]
    if aliases:
        return str(max(enumerate(aliases), key=lambda pair: (int(pair[1].get("priority", 0)), -pair[0]))[1]["template_id"]), True
    for rule in sorted(valid, key=lambda r: int(r.get("priority", 0)), reverse=True):
        try:
            window = match_time_window(rule.get("time_windows", ()) or (), at_utc=at_utc)
        except (OverflowError, TypeError, ValueError):
            continue
        if window is not None and str(window.get("mode", "allow")).lower() != "block":
            return str(rule["template_id"]), False
    return None


def resolve_policy_template(
    source: Any,
    client_id: str,
    request_type: str,
    requested_model: str | None = None,
    at_utc: datetime | float | int | None = None,
) -> str | None:
    """Resolve a valid policy template; no match lets the selector use its default."""
    found = _resolve_policy_match(source, client_id, request_type, requested_model, at_utc)
    return found[0] if found else None


def is_policy_alias_match(
    source: Any, client_id: str, request_type: str, requested_model: str | None,
    template_id: str,
) -> bool:
    """Report whether an enabled, valid alias rule selected this template."""
    model = str(requested_model or "").strip().casefold()
    templates = _source_template_ids(source)
    return any(
        _valid_rule(rule, templates) and rule.get("enabled", True)
        and str(rule.get("template_id")) == str(template_id)
        and any(alias.casefold() == model for alias in rule.get("model_aliases", ()) or ())
        for rule in _rules_for(_source_policy_map(source), str(client_id), str(request_type))
    ) if model else False


def iter_route_model_aliases(
    route_policies: Mapping[str, Any] | None, client_id: str,
    template_ids: Collection[str] | Mapping[str, Any],
) -> Iterator[str]:
    """Yield this client's enabled aliases in policy order, skipping invalid targets."""
    policies = _policy_map(route_policies)
    templates = _template_set(template_ids) or set()
    seen: set[str] = set()
    client = policies.get(str(client_id), {})
    if not isinstance(client, Mapping):
        return
    for request_type, rules in client.items():
        if request_type not in REQUEST_TYPES or not isinstance(rules, (list, tuple)):
            continue
        for rule in rules:
            if not _valid_rule(rule, templates) or not rule.get("enabled", True):
                continue
            for alias in rule.get("model_aliases", ()) or ():
                key = alias.casefold()
                if key not in seen:
                    seen.add(key)
                    yield alias
