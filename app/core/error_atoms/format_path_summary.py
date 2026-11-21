"""[ATOM] core/error_atoms/format_path_summary — Tạo path_summary rút gọn (<= 3 leg) & path_full.
CLI: internal (via routing_engine & simulate) | Tool: none | Spec: COMPONENTS.md §V, BACKEND-PLAN.md §5.4
Tx: none | Inputs: (segments: list[str]) -> Outputs: tuple[str, str]"""
from __future__ import annotations


def format_leg_token(leg_id: str, kind: str, detail: str = "") -> str:
    """Định dạng một chặng trên đường đi theo COMPONENTS §V."""
    if kind == "success":
        return leg_id
    if kind == "gate_blocked":
        return f"{leg_id} ⛔ cổng: {detail}" if detail else f"{leg_id} ⛔ cổng"
    return f"{leg_id} ✕ {detail}" if detail else f"{leg_id} ✕"


def format_path_summary(segments: list[str]) -> tuple[str, str]:
    """Trả về (path_summary tối đa 3 leg, path_full đầy đủ)."""
    cleaned = [s for s in segments if s]
    if not cleaned:
        return "", ""
    path_full = " → ".join(cleaned)
    if len(cleaned) <= 3:
        return path_full, path_full
    hidden = len(cleaned) - 2
    path_summary = f"{cleaned[0]} → … (+{hidden} leg) → {cleaned[-1]}"
    return path_summary, path_full
