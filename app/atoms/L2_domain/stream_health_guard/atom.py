"""[ATOM] L2_domain/stream_health_guard — Upstream relay-pool error matcher and bounded mid-stream burst cooldown tracker
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: body_text, leg_id, cred_id, timestamps -> Outputs: bool, (int, float), float
"""
from __future__ import annotations

import threading
import time

DEFAULT_STREAM_BURST_WINDOW_S: float = 900.0
DEFAULT_STREAM_BURST_THRESHOLD: int = 3
DEFAULT_STREAM_BURST_COOLDOWN_S: float = 45.0
DEFAULT_STREAM_BURST_MAX_COOLDOWN_S: float = 180.0
DEFAULT_STREAM_RECOVERY_MIN_DURATION_S: float = 60.0
DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT: int = 3

_MAX_HEALTH_ENTRIES: int = 4096

_RELAY_POOL_MARKERS: tuple[str, ...] = (
    "this account only supports",
    "requires responses for tool calls",
    "unable to forward upstream stream",
    "our servers are currently overloaded",
    "upstream request failed",
    "upstream_error",
)

_HEALTH_LOCK = threading.Lock()
_HEALTH_STATE: dict[tuple[str, str], tuple[list[float], float, int]] = {}


def is_upstream_relay_pool_error(body_text: str) -> bool:
    low = str(body_text or "").lower()
    if not low.strip():
        return False
    if any(marker in low for marker in _RELAY_POOL_MARKERS):
        return True
    if "encrypted content" in low and (
        "could not be verified" in low or "could not be decrypted" in low
    ):
        return True
    return False


def _norm_key(leg_id: str, cred_id: str) -> tuple[str, str] | None:
    lid = str(leg_id or "").strip()
    cid = str(cred_id or "").strip()
    if not lid or not cid:
        return None
    return (lid, cid)


def record_mid_stream_failure(
    leg_id: str,
    cred_id: str,
    *,
    now: float | None = None,
    window_s: float = DEFAULT_STREAM_BURST_WINDOW_S,
    threshold: int = DEFAULT_STREAM_BURST_THRESHOLD,
    cooldown_s: float = DEFAULT_STREAM_BURST_COOLDOWN_S,
    max_cooldown_s: float = DEFAULT_STREAM_BURST_MAX_COOLDOWN_S,
) -> tuple[int, float]:
    key = _norm_key(leg_id, cred_id)
    if key is None:
        return (0, 0.0)
    ts = time.time() if now is None else float(now)
    win = max(0.0, float(window_s))
    thresh = max(1, int(threshold))
    cd_dur = max(0.0, float(cooldown_s))
    cutoff = ts - win
    with _HEALTH_LOCK:
        entry = _HEALTH_STATE.pop(key, None)
        if entry is None:
            if len(_HEALTH_STATE) >= _MAX_HEALTH_ENTRIES:
                _HEALTH_STATE.pop(next(iter(_HEALTH_STATE)), None)
            timestamps, existing_cd = [], 0.0
        else:
            timestamps, existing_cd, _ = entry
        kept = [t for t in timestamps if t >= cutoff]
        kept.append(ts)
        cd_until = existing_cd if existing_cd > ts else 0.0
        if len(kept) >= thresh and cd_dur > 0.0:
            max_cd = max(cd_dur, float(max_cooldown_s))
            eff_cd = min(max_cd, cd_dur * (2 ** (len(kept) - thresh)))
            cd_until = max(cd_until, ts + eff_cd)
        active_cd = cd_until if cd_until > ts else 0.0
        _HEALTH_STATE[key] = (kept, active_cd, 0)
        return (len(kept), active_cd)


def record_mid_stream_success(
    leg_id: str,
    cred_id: str,
    *,
    duration_s: float | None = None,
    min_recovery_duration_s: float = DEFAULT_STREAM_RECOVERY_MIN_DURATION_S,
    recovery_successes: int = DEFAULT_STREAM_RECOVERY_SUCCESS_COUNT,
    now: float | None = None,
) -> None:
    key = _norm_key(leg_id, cred_id)
    if key is None:
        return
    if duration_s is None or float(duration_s) >= max(0.0, float(min_recovery_duration_s)):
        with _HEALTH_LOCK:
            _HEALTH_STATE.pop(key, None)
        return
    ts = time.time() if now is None else float(now)
    needed = max(1, int(recovery_successes))
    with _HEALTH_LOCK:
        entry = _HEALTH_STATE.get(key)
        if entry is None:
            return
        timestamps, cd_until, ok_streak = entry
        if cd_until > ts:
            return
        next_ok = ok_streak + 1
        if next_ok >= needed:
            _HEALTH_STATE.pop(key, None)
        else:
            _HEALTH_STATE[key] = (timestamps, 0.0, next_ok)


def get_mid_stream_cooldown_until(
    leg_id: str,
    cred_id: str,
    *,
    now: float | None = None,
) -> float:
    key = _norm_key(leg_id, cred_id)
    if key is None:
        return 0.0
    ts = time.time() if now is None else float(now)
    with _HEALTH_LOCK:
        entry = _HEALTH_STATE.get(key)
        if entry is None:
            return 0.0
        timestamps, cd_until, ok_streak = entry
        if cd_until > ts:
            return cd_until
        if cd_until > 0.0:
            if timestamps:
                _HEALTH_STATE[key] = (timestamps, 0.0, ok_streak)
            else:
                _HEALTH_STATE.pop(key, None)
        elif not timestamps:
            _HEALTH_STATE.pop(key, None)
        return 0.0


def clear_stream_health_state() -> None:
    with _HEALTH_LOCK:
        _HEALTH_STATE.clear()
