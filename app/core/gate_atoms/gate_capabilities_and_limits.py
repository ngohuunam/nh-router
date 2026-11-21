"""[ATOM] core/gate_atoms/gate_capabilities_and_limits — Kiểm tra capability Allow/Block & context/output.
CLI: internal (via gate & simulate) | Tool: none | Spec: DESIGN.md §2, BACKEND-PLAN.md §5.3 (BR-09)
Tx: none | Inputs: (leg, profile: RequestProfile) -> Outputs: tuple[bool, str]"""
from __future__ import annotations

from typing import Any

from app.core.classify_atoms.classify_request_type import RequestProfile


def check_capabilities_and_limits(
    leg: dict[str, Any],
    profile: RequestProfile,
) -> tuple[bool, str]:
    """Kiểm tra toàn bộ năng lực yêu cầu và ngưỡng max_context / max_output."""
    caps = leg.get("capabilities") or {}
    for cap in sorted(profile.required_capabilities):
        entry = caps.get(cap) or {"supported": False, "mode": "block"}
        if not entry.get("supported", False):
            return False, f"Không có {cap}"
        if entry.get("mode", "block") == "block":
            return False, f"{cap} Block"

    allow_ctx = int(leg.get("allow_context_up_to") or 0)
    if profile.estimated_context_tokens > allow_ctx:
        return False, f"Context {profile.estimated_context_tokens} > {allow_ctx}"

    if profile.requested_max_output is not None:
        allow_out = int(leg.get("allow_output_up_to") or 0)
        if profile.requested_max_output > allow_out:
            return False, f"Max output {profile.requested_max_output} > {allow_out}"

    return True, ""
