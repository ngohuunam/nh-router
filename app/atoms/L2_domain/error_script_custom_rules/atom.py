"""[ATOM] L2_domain/error_script_custom_rules — Custom error rules, step backoff/threshold params, Retry-After, and streak tracker
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: custom_rules, step mapping, headers, failure context -> Outputs: normalized rules, matched rule, delay/streak
"""
from __future__ import annotations

import email.utils
import math
import re
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import timezone
from typing import Any

ERROR_SCRIPT_META_KEYS: frozenset[str] = frozenset({"custom_rules", "auto_lock_keys"})
_CORE_ERROR_CLASSES: frozenset[str] = frozenset({"5xx", "429", "4xx", "timeout", "stream_error", "key_exhausted"})
_REDOS_RE = re.compile(r"\([^()]*([+*]|\{\d+,\})[^()]*\)\s*([+*]|\{\d+,\})")
MAX_CUSTOM_RULES = 30
MAX_RETRY_DELAY_MS = 30000
MAX_AFTER_FAILURES = 20
VALID_BACKOFFS: frozenset[str] = frozenset({"fixed", "exponential"})
_STREAK_LOCK = threading.Lock()
_FAILURE_STREAKS: dict[tuple[str, str], int] = {}
_MAX_STREAK_ENTRIES = 4096

def _is_seq(v: Any) -> bool:
    return isinstance(v, Sequence) and not isinstance(v, (str, bytes))

def normalize_step_extras(step: dict[str, Any], raw: Mapping[str, Any], err_cls: type[Exception]) -> dict[str, Any]:
    act = step.get("action")
    if act == "retry":
        if (d := raw.get("delay_ms")) is not None:
            if isinstance(d, bool) or not isinstance(d, int) or not (0 <= d <= MAX_RETRY_DELAY_MS):
                raise err_cls(f"retry.delay_ms must be int in 0..{MAX_RETRY_DELAY_MS}, got {d!r}")
            if d > 0:
                step["delay_ms"] = d
        if (b_raw := raw.get("backoff")) is not None:
            b = str(b_raw).strip().lower()
            if b not in VALID_BACKOFFS:
                raise err_cls(f"retry.backoff must be fixed or exponential, got {b_raw!r}")
            if b == "exponential" and step.get("delay_ms", 0) > 0:
                step["backoff"] = "exponential"
    elif act in ("cooldown_key", "mark_key_dead"):
        if act == "cooldown_key" and (ra := raw.get("respect_retry_after")) is not None:
            if not isinstance(ra, bool):
                raise err_cls(f"cooldown_key.respect_retry_after must be bool, got {ra!r}")
            if ra:
                step["respect_retry_after"] = True
        if (af := raw.get("after_failures")) is not None:
            if isinstance(af, bool) or not isinstance(af, int) or not (1 <= af <= MAX_AFTER_FAILURES):
                raise err_cls(f"{act}.after_failures must be int in 1..{MAX_AFTER_FAILURES}, got {af!r}")
            if af > 1:
                step["after_failures"] = af
    return step

def _norm_status_codes(raw_codes: Any, err_cls: type[Exception]) -> list[int | str]:
    if raw_codes is None or raw_codes == "":
        return []
    if isinstance(raw_codes, (int, str)) and not isinstance(raw_codes, bool):
        items: Sequence[Any] = [p.strip() for p in str(raw_codes).split(",") if p.strip()] if isinstance(raw_codes, str) else [raw_codes]
    elif _is_seq(raw_codes):
        items = raw_codes
    else:
        raise err_cls("custom_rules[].status_codes must be a list or comma-separated string")
    out: list[int | str] = []
    for item in items:
        if isinstance(item, bool):
            raise err_cls(f"Invalid status code in custom_rules: {item!r}")
        s = str(item).strip().lower()
        if not s or s in ("any", "*"):
            continue
        if s in ("4xx", "5xx") and not isinstance(item, int):
            if s not in out:
                out.append(s)
            continue
        try:
            code_i = item if isinstance(item, int) else int(s)
        except ValueError as exc:
            raise err_cls(f"Invalid status code token in custom_rules: {item!r}") from exc
        if not (100 <= code_i <= 599):
            raise err_cls(f"HTTP status code out of range 100..599: {code_i}")
        if code_i not in out:
            out.append(code_i)
    return out

def validate_step_chain_rules(label: str, norm_steps: Sequence[Mapping[str, Any]]) -> list[str]:
    errs: list[str] = []
    for idx, step in enumerate(norm_steps):
        if step["action"] == "mark_key_dead":
            if idx == len(norm_steps) - 1:
                errs.append(f"{label}: mark_key_dead không thể đứng cuối chuỗi.")
            elif norm_steps[idx + 1]["action"] not in {"next_key", "next_leg", "stop"}:
                errs.append(f"{label}: sau mark_key_dead phải là next_key/next_leg/stop.")
    if norm_steps[-1]["action"] not in {"next_leg", "stop"}:
        errs.append(f"{label} phải kết thúc bằng next_leg hoặc stop.")
    return errs

def normalize_custom_rules(raw: Any, norm_step_fn: Callable[..., dict[str, Any]], err_cls: type[Exception]) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not _is_seq(raw) or len(raw) > MAX_CUSTOM_RULES:
        raise err_cls(f"custom_rules must be a list of at most {MAX_CUSTOM_RULES} rule objects")
    out: list[dict[str, Any]] = []
    for idx, item in enumerate(raw):
        if not isinstance(item, Mapping):
            raise err_cls(f"custom_rules[{idx}] must be an object")
        rid = str(item.get("id") or f"cr-{idx + 1}").strip() or f"cr-{idx + 1}"
        enabled, pat_raw = item.get("enabled", True), item.get("body_pattern", "")
        if not isinstance(enabled, bool):
            raise err_cls(f"custom_rules[{idx}].enabled must be a boolean")
        if pat_raw is not None and not isinstance(pat_raw, str):
            raise err_cls(f"custom_rules[{idx}].body_pattern must be a string")
        codes, pat = _norm_status_codes(item.get("status_codes"), err_cls), str(pat_raw or "").strip()
        if len(pat) > 256:
            raise err_cls(f"custom_rules[{idx}].body_pattern exceeds 256 chars")
        if pat.startswith("re:"):
            if not (rx_src := pat[3:].strip()):
                raise err_cls(f"custom_rules[{idx}].body_pattern has empty regex after 're:'")
            if _REDOS_RE.search(rx_src):
                raise err_cls(f"custom_rules[{idx}].body_pattern unsafe nested quantifier regex")
            try:
                re.compile(rx_src, re.IGNORECASE)
            except re.error as exc:
                raise err_cls(f"custom_rules[{idx}].body_pattern invalid regex: {exc}") from exc
        if not codes and not pat:
            raise err_cls(f"custom_rules[{idx}] must specify status_codes or body_pattern")
        if not _is_seq(raw_steps := item.get("steps")) or len(raw_steps) == 0:
            raise err_cls(f"custom_rules[{idx}].steps must be a non-empty list")
        steps = [norm_step_fn(s, cls_key=f"custom:{rid}") for s in raw_steps]
        def_name = f"HTTP {','.join(str(c) for c in codes)}" if codes else pat[:32]
        name = (str(item.get("name") or "").strip() or def_name)[:80]
        out.append({"id": rid, "name": name, "enabled": enabled, "status_codes": codes, "body_pattern": pat, "steps": steps})
    return out

def merge_error_script_meta(out: dict[str, Any], rules: Any, base_script: Mapping[str, Any] | None,
    fill_missing: bool, norm_step_fn: Callable[..., dict[str, Any]], err_cls: type[Exception]) -> None:
    src = rules if isinstance(rules, Mapping) else {}
    full_rep = _CORE_ERROR_CLASSES <= set(src)
    base = base_script if (fill_missing and not full_rep and isinstance(base_script, Mapping)) else {}
    if "auto_lock_keys" in src and src["auto_lock_keys"] is not None:
        if not isinstance(src["auto_lock_keys"], bool):
            raise err_cls("auto_lock_keys must be a boolean")
        if src["auto_lock_keys"] is False:
            out["auto_lock_keys"] = False
    elif base.get("auto_lock_keys") is False:
        out["auto_lock_keys"] = False
    raw_cr = src["custom_rules"] if "custom_rules" in src else base.get("custom_rules")
    if raw_cr is not None and (cr := normalize_custom_rules(raw_cr, norm_step_fn, err_cls)):
        out["custom_rules"] = cr

def validate_custom_rules(raw: Any, norm_step_fn: Callable[..., dict[str, Any]], err_cls: type[Exception]) -> tuple[list[str], list[str]]:
    if raw is None:
        return [], []
    try:
        norm = normalize_custom_rules(raw, norm_step_fn, err_cls)
    except Exception as exc:
        return [f"Kịch bản tùy chỉnh: {exc}"], []
    return [e for i, r in enumerate(norm) for e in validate_step_chain_rules(f"Kịch bản tùy chỉnh #{i + 1} ({r['name']})", r["steps"])], []

def validate_error_script_meta(script: Mapping[str, Any], norm_step_fn: Callable[..., dict[str, Any]],
    err_cls: type[Exception]) -> tuple[list[str], list[str]]:
    al = script.get("auto_lock_keys")
    errs = ["auto_lock_keys phải là kiểu boolean."] if (al is not None and not isinstance(al, bool)) else []
    c_errs, c_warns = validate_custom_rules(script.get("custom_rules"), norm_step_fn, err_cls)
    return [*errs, *c_errs], c_warns

def match_custom_error_rule(script: Mapping[str, Any] | None, *, status_code: int | None,
    body_text: str = "", stream_started: bool = False) -> dict[str, Any] | None:
    if stream_started or not isinstance(script, Mapping) or not _is_seq(rules := script.get("custom_rules")):
        return None
    code, text = (0 if status_code is None else int(status_code)), str(body_text or "")[:4096]
    low = text.lower()
    for rule in rules:
        if not isinstance(rule, Mapping) or rule.get("enabled", True) is False:
            continue
        codes, pat, steps = (rule.get("status_codes") or ()), str(rule.get("body_pattern") or "").strip(), rule.get("steps")
        if not codes and not pat:
            continue
        if codes and not any(
            (isinstance(c, int) and not isinstance(c, bool) and c == code)
            or (str(c).lower() == "4xx" and 400 <= code <= 499)
            or (str(c).lower() == "5xx" and 500 <= code <= 599)
            or str(c).lower() in ("any", "*")
            for c in codes
        ):
            continue
        if pat:
            if pat.startswith("re:"):
                try:
                    if not (rx := pat[3:].strip()) or not re.search(rx, text, re.IGNORECASE):
                        continue
                except re.error:
                    continue
            elif pat.lower() not in low:
                continue
        if _is_seq(steps) and len(steps) > 0:
            return dict(rule)
    return None

def parse_retry_after_seconds(headers: Mapping[str, str] | None, *, now: float | None = None,
    min_s: float = 1.0, max_s: float = 3600.0) -> float | None:
    if not isinstance(headers, Mapping):
        return None
    raw_val = next((v for k, v in headers.items() if str(k).lower() == "retry-after" and v is not None), None)
    if raw_val is None or not (s := str(raw_val).strip()):
        return None
    ts = time.time() if now is None else float(now)
    try:
        secs = float(s)
    except ValueError:
        try:
            dt = email.utils.parsedate_to_datetime(s)
            secs = (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).timestamp() - ts
        except (TypeError, ValueError, OverflowError):
            return None
    return max(min_s, min(max_s, secs)) if (math.isfinite(secs) and secs > 0) else None

def compute_retry_delay_ms(step: Mapping[str, Any], retry_index: int) -> int:
    raw = step.get("delay_ms", 0)
    if isinstance(raw, bool) or not isinstance(raw, (int, float)) or raw <= 0:
        return 0
    base, is_exp = int(raw), str(step.get("backoff") or "fixed").lower() == "exponential"
    return min(MAX_RETRY_DELAY_MS, base * (2 ** max(0, min(10, int(retry_index)))) if is_exp else base)

def record_cred_failure(cred_id: str, scope_key: str = "") -> int:
    if not cred_id:
        return 1
    k = (str(cred_id), str(scope_key or ""))
    with _STREAK_LOCK:
        if len(_FAILURE_STREAKS) >= _MAX_STREAK_ENTRIES and k not in _FAILURE_STREAKS:
            _FAILURE_STREAKS.pop(next(iter(_FAILURE_STREAKS)), None)
        _FAILURE_STREAKS[k] = _FAILURE_STREAKS.get(k, 0) + 1
        return _FAILURE_STREAKS[k]

def peek_cred_failures(cred_id: str, scope_key: str = "") -> int:
    with _STREAK_LOCK:
        return _FAILURE_STREAKS.get((str(cred_id), str(scope_key or "")), 0) if cred_id else 0

def reset_cred_failures(cred_id: str) -> None:
    if cred_id:
        with _STREAK_LOCK:
            for k in [k for k in _FAILURE_STREAKS if k[0] == str(cred_id)]:
                _FAILURE_STREAKS.pop(k, None)

def clear_all_failure_streaks() -> None:
    with _STREAK_LOCK:
        _FAILURE_STREAKS.clear()
