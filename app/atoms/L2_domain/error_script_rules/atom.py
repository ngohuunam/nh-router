"""[ATOM] L2_domain/error_script_rules — Error script constants, dataclasses, normalization, and validation
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: raw rules, preset, script mapping -> Outputs: normalized script, (errors, warnings)
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from app.atoms.L2_domain.error_script_custom_rules import (
    ERROR_SCRIPT_META_KEYS, merge_error_script_meta, normalize_step_extras,
    validate_error_script_meta, validate_step_chain_rules,
)

MAX_ATTEMPTS_PER_LEG = 6
MAX_TOTAL_ATTEMPTS = 24
ERROR_CLASSES: tuple[str, ...] = ("5xx", "429", "4xx", "timeout", "stream_error", "key_exhausted", "turn_limit")
STEP_ACTIONS: tuple[str, ...] = ("retry", "cooldown_key", "mark_key_dead", "next_key", "next_leg", "stop")
VALID_PRESETS: tuple[str, ...] = ("standard", "persistent", "fail_fast", "custom")
_STEP_RE = re.compile(r"^([a-z_]+)(?:\((\d+(?:\.\d+)?)s?\))?$")

PRESET_SCRIPTS: dict[str, dict[str, list[dict[str, Any]]]] = {
    "standard": {
        "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
        "turn_limit": [{"action": "next_leg"}], "4xx": [{"action": "stop"}],
    },
    "persistent": {
        "5xx": [{"action": "retry", "times": 2}, {"action": "next_key"}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "retry", "times": 1}, {"action": "next_leg"}],
        "timeout": [{"action": "retry", "times": 1}, {"action": "next_leg"}], "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
        "turn_limit": [{"action": "next_leg"}], "4xx": [{"action": "stop"}],
    },
    "fail_fast": {c: [{"action": "next_leg" if c == "turn_limit" else "stop"}] for c in ERROR_CLASSES},
}


class ErrorScriptValidationError(ValueError):
    http_status, cli_exit_code, code = 400, 2, "INVALID_ERROR_SCRIPT"


@dataclass(frozen=True, slots=True)
class FailureClassification:
    error_class: str
    failure_kind: str
    status_code: int
    is_client_4xx: bool = False
    is_oauth: bool = False
    quota_exhausted_until: float | None = None
    force_next_leg: bool = False
    force_stop: bool = False
    reason: str = ""


@dataclass(frozen=True, slots=True)
class KeyMutation:
    cred_id: str
    target_status: Literal["cooldown", "dead", "reauth_required"]
    cooldown_until: float
    expected_key_generation: int
    applied: bool
    skipped_stale_generation: bool = False


@dataclass(frozen=True, slots=True)
class ErrorScriptCursor:
    leg_id: str
    current_cred_id: str
    attempt_key_generation: int
    tried_key_ids: tuple[str, ...]
    key_retry_count: int = 0
    leg_attempts: int = 0
    total_attempts: int = 0


@dataclass(frozen=True, slots=True)
class ErrorScriptDecision:
    directive: Literal["retry", "next_key", "next_leg", "stop"]
    cursor: ErrorScriptCursor
    next_cred_id: str | None = None
    mutations: tuple[KeyMutation, ...] = ()
    provider_quota_until: float | None = None
    cap_reached: str | None = None
    script_action: str = ""
    retry_delay_ms: int = 0
    matched_rule_id: str = ""
    matched_rule_name: str = ""


def _is_seq(v: Any) -> bool:
    return isinstance(v, Sequence) and not isinstance(v, (str, bytes))


def _norm_step(raw: Any, *, cls_key: str | None = None) -> dict[str, Any]:
    if cls_key == "turn_limit":
        if isinstance(raw, str) and raw.strip().lower() == "return_400":
            return {"action": "stop"}
        if isinstance(raw, Mapping) and str(raw.get("action") or "").strip().lower() == "return_400":
            return {"action": "stop"}
    if isinstance(raw, str):
        m = _STEP_RE.match(raw.strip().lower())
        if not m or m.group(1) not in STEP_ACTIONS:
            raise ErrorScriptValidationError(f"Invalid step string: {raw!r}")
        act, num = m.group(1), m.group(2)
        if act == "retry":
            if num is None:
                return {"action": act, "times": 1}
            if "." in num or raw.strip().lower().endswith("s)"):
                raise ErrorScriptValidationError(f"retry.times must be an integer >= 1: {raw!r}")
            try:
                times_i = int(num)
            except (ValueError, OverflowError) as exc:
                raise ErrorScriptValidationError(f"Invalid retry count in {raw!r}") from exc
            if times_i < 1:
                raise ErrorScriptValidationError(f"retry.times must be >= 1: {raw!r}")
            return {"action": act, "times": times_i}
        if act == "cooldown_key":
            try:
                secs = float(num) if num else 15.0
            except (ValueError, OverflowError) as exc:
                raise ErrorScriptValidationError(f"Invalid cooldown_key duration in {raw!r}") from exc
            if not math.isfinite(secs) or secs <= 0:
                raise ErrorScriptValidationError(f"cooldown_key.seconds must be > 0, got {secs!r}")
            return {"action": act, "seconds": secs}
        return {"action": act}
    if not isinstance(raw, Mapping):
        raise ErrorScriptValidationError("Error script step must be a mapping or string")
    act = str(raw.get("action") or "").strip()
    if act not in STEP_ACTIONS:
        raise ErrorScriptValidationError(f"Unknown error script action: {act!r}")
    if act == "retry":
        t = raw.get("times", 1)
        if isinstance(t, bool) or not isinstance(t, int) or t < 1:
            raise ErrorScriptValidationError(f"retry.times must be int >= 1, got {t!r}")
        return normalize_step_extras({"action": "retry", "times": t}, raw, ErrorScriptValidationError)
    if act == "cooldown_key":
        s = raw.get("seconds", 15)
        if isinstance(s, bool) or not isinstance(s, (int, float)):
            raise ErrorScriptValidationError(f"cooldown_key.seconds must be > 0, got {s!r}")
        try:
            f = float(s)
        except OverflowError as exc:
            raise ErrorScriptValidationError(f"cooldown_key.seconds overflows float: {s!r}") from exc
        if not math.isfinite(f) or f <= 0:
            raise ErrorScriptValidationError(f"cooldown_key.seconds must be > 0, got {s!r}")
        base_cd = {"action": "cooldown_key", "seconds": int(s) if isinstance(s, int) else f}
        return normalize_step_extras(base_cd, raw, ErrorScriptValidationError)
    return normalize_step_extras({"action": act}, raw, ErrorScriptValidationError)


def normalize_error_script(
    rules: Any, *, preset: str = "standard", base_script: Mapping[str, Any] | None = None, fill_missing: bool = True,
) -> dict[str, Any]:
    if preset not in VALID_PRESETS:
        raise ErrorScriptValidationError(f"Invalid error_script_preset: {preset!r}")
    if isinstance(rules, str):
        try:
            rules = json.loads(rules) if rules.strip() else None
        except json.JSONDecodeError as exc:
            raise ErrorScriptValidationError(f"Invalid JSON rules: {exc}") from exc
    fallback = base_script or PRESET_SCRIPTS.get(preset)
    if rules is None:
        if fallback is None:
            raise ErrorScriptValidationError("custom preset requires explicit rules or base_script")
        out_n: dict[str, Any] = {k: [_norm_step(s, cls_key=k) for s in fallback[k]] for k in ERROR_CLASSES if k in fallback}
        if fill_missing and "turn_limit" not in out_n:
            out_n["turn_limit"] = [{"action": "next_leg"}]
        merge_error_script_meta(out_n, None, fallback, fill_missing, _norm_step, ErrorScriptValidationError)
        return out_n
    out: dict[str, Any] = (
        {k: [_norm_step(s, cls_key=k) for s in fallback[k]] for k in ERROR_CLASSES if k in fallback}
        if (fill_missing and fallback) else {}
    )
    if isinstance(rules, Mapping):
        if unknown := set(rules.keys()) - (set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS):
            raise ErrorScriptValidationError(f"Unknown error classes: {sorted(unknown)}")
        for cls_key, steps in rules.items():
            if cls_key in ERROR_SCRIPT_META_KEYS:
                continue
            if not _is_seq(steps):
                raise ErrorScriptValidationError(f"Steps for {cls_key!r} must be a sequence")
            out[str(cls_key)] = [_norm_step(s, cls_key=str(cls_key)) for s in steps]
        if fill_missing and "turn_limit" not in rules and "turn_limit" not in out:
            out["turn_limit"] = [{"action": "next_leg"}]
        merge_error_script_meta(out, rules, base_script, fill_missing, _norm_step, ErrorScriptValidationError)
        return out
    if _is_seq(rules):
        if len(rules) == 0 and preset == "custom" and base_script is None:
            raise ErrorScriptValidationError("Empty rules list invalid for custom preset")
        if fill_missing and not out:
            out = {k: [dict(s) for s in v] for k, v in PRESET_SCRIPTS["standard"].items()}
        for item in rules:
            if not isinstance(item, Mapping):
                raise ErrorScriptValidationError("List rule item must be an object")
            on_cls = str(item.get("on") or "").strip()
            if on_cls not in ERROR_CLASSES:
                raise ErrorScriptValidationError(f"Invalid error class in 'on': {on_cls!r}")
            if "steps" in item:
                if not _is_seq(item["steps"]):
                    raise ErrorScriptValidationError(f"steps for {on_cls!r} must be a sequence")
                out[on_cls] = [_norm_step(s, cls_key=on_cls) for s in item["steps"]]
            else:
                built = [_norm_step({k: v for k, v in item.items() if k not in ("on", "then")}, cls_key=on_cls)]
                if (then_v := item.get("then")) is not None:
                    ext = [_norm_step(t, cls_key=on_cls) for t in then_v] if _is_seq(then_v) else [_norm_step(then_v, cls_key=on_cls)]
                    built.extend(ext)
                out[on_cls] = built
        if fill_missing and "turn_limit" not in out:
            out["turn_limit"] = [{"action": "next_leg"}]
        merge_error_script_meta(out, None, base_script, fill_missing, _norm_step, ErrorScriptValidationError)
        return out
    raise ErrorScriptValidationError(f"Unsupported rules type: {type(rules).__name__}")


def validate_error_script(script: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    if not isinstance(script, Mapping):
        return (["Error script phải là object"], [])
    allowed_keys = set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS
    errors = [f"Lớp lỗi không hợp lệ: {k}" for k in sorted(set(script.keys()) - allowed_keys)]
    warnings: list[str] = []
    for cls_key in ERROR_CLASSES:
        if cls_key == "turn_limit" and cls_key not in script:
            continue
        steps = script.get(cls_key)
        if not _is_seq(steps) or len(steps) == 0:
            errors.append(f"Lớp {cls_key} chưa có bước nào.")
            continue
        try:
            norm_steps = [_norm_step(s, cls_key=cls_key) for s in steps]
        except ErrorScriptValidationError as exc:
            errors.append(f"Lớp {cls_key}: {exc}")
            continue
        if cls_key == "turn_limit" and any(s["action"] not in {"next_leg", "stop"} for s in norm_steps):
            errors.append("Lớp turn_limit chỉ hỗ trợ hành động next_leg hoặc stop.")
            continue
        errors.extend(validate_step_chain_rules(f"Lớp {cls_key}", norm_steps))
        if cls_key == "stream_error" and any(s["action"] == "retry" for s in norm_steps):
            warnings.append("stream_error có bước retry: có nguy cơ trả trùng nội dung.")
    m_errs, m_warns = validate_error_script_meta(script, _norm_step, ErrorScriptValidationError)
    return [*errors, *m_errs], [*warnings, *m_warns]
