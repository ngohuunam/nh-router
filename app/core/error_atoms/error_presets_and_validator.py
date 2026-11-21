"""[ATOM] core/error_atoms/error_presets_and_validator — 3 preset kịch bản lỗi & kiểm chứng chuỗi bước.
CLI: internal (via draft validate / set-error-script) | Tool: none | Spec: UI-SPEC.md §11, BACKEND-PLAN.md §5.4
Tx: none | Inputs: (preset_name | error_script) -> Outputs: dict | tuple[list[str], list[str]]"""
from __future__ import annotations

import copy
from typing import Any

ERROR_CLASSES = ("5xx", "429", "timeout", "stream_error", "key_exhausted", "4xx")
TERMINAL_ACTIONS = ("next_leg", "stop")

PRESET_SCRIPTS: dict[str, dict[str, list[dict[str, Any]]]] = {
    "standard": {
        "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    },
    "persistent": {
        "5xx": [{"action": "retry", "times": 2}, {"action": "next_key"}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "retry", "times": 1}, {"action": "next_leg"}],
        "timeout": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    },
    "fail_fast": {cls_name: [{"action": "stop"}] for cls_name in ERROR_CLASSES},
}


def get_preset_script(preset: str) -> dict[str, list[dict[str, Any]]]:
    """Trả về bản sao sâu của preset kịch bản lỗi."""
    if preset not in PRESET_SCRIPTS:
        raise ValueError(f"Preset kịch bản lỗi không hợp lệ: '{preset}'")
    return copy.deepcopy(PRESET_SCRIPTS[preset])


def validate_error_script(script: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Kiểm chứng 6 lớp lỗi đều kết thúc bằng next_leg/stop; trả về (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    for err_cls in ERROR_CLASSES:
        steps = script.get(err_cls)
        if not isinstance(steps, list) or len(steps) == 0:
            errors.append(f"Lớp lỗi '{err_cls}' thiếu chuỗi bước xử lý")
            continue
        last_action = str(steps[-1].get("action") or "")
        if last_action not in TERMINAL_ACTIONS:
            errors.append(
                f"Lớp lỗi '{err_cls}' phải kết thúc bằng 'next_leg' hoặc 'stop' (hiện tại: '{last_action}')"
            )
        if last_action == "mark_key_dead":
            errors.append(f"Lớp lỗi '{err_cls}': 'mark_key_dead' không được đứng cuối chuỗi")

        if err_cls == "stream_error" and any(s.get("action") == "retry" for s in steps):
            warnings.append("Lớp lỗi 'stream_error' có 'retry': không nên thử lại khi stream đứt để tránh lặp chữ")

    return errors, warnings
