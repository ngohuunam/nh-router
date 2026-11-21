"""[ATOM] core/classify_atoms/classify_request_type — Phân loại TEXT_TOOL / VISION / IMAGE / VIDEO ở đầu vào.
CLI: internal (via proxy & nhctl draft simulate) | Tool: none | Spec: DESIGN.md §1, BACKEND-PLAN.md §5.1
Tx: none | Inputs: (endpoint_path: str, payload: dict) -> Outputs: RequestProfile"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.core.classify_atoms.extract_token_and_output_limits import (
    estimate_context_tokens,
    extract_requested_max_output,
)

RequestType = Literal["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"]


@dataclass(frozen=True)
class RequestProfile:
    """Hồ sơ phân loại dùng chung cho Data Plane và Simulate."""

    request_type: RequestType
    required_capabilities: frozenset[str]
    estimated_context_tokens: int
    requested_max_output: int | None
    has_tool: bool


def _block_has_image(block: Any) -> bool:
    if not isinstance(block, dict):
        return False
    btype = str(block.get("type") or "").lower()
    if btype in ("image", "image_url", "input_image"):
        return True
    if "image_url" in block:
        return True
    src = block.get("source")
    if isinstance(src, dict) and str(src.get("type") or "").lower() in ("base64", "url"):
        return True
    return False


def _payload_contains_image(payload: dict[str, Any]) -> bool:
    for msg_key in ("messages", "input"):
        msgs = payload.get(msg_key)
        if not isinstance(msgs, list):
            continue
        for msg in msgs:
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if isinstance(content, list) and any(_block_has_image(b) for b in content):
                return True
            if _block_has_image(msg):
                return True
    return False


def classify_request(endpoint_path: str, payload: dict[str, Any]) -> RequestProfile:
    """Phân loại request tại đầu vào theo quy tắc loại hiếm thắng (DESIGN §1)."""
    path = (endpoint_path or "").lower()
    if "/images/generations" in path:
        return RequestProfile("IMAGE", frozenset({"IMAGE"}), 0, None, False)
    if "/videos/generations" in path:
        return RequestProfile("VIDEO", frozenset({"VIDEO"}), 0, None, False)

    has_image = _payload_contains_image(payload)
    has_tool = bool(payload.get("tools") or payload.get("functions"))
    if has_image:
        caps = frozenset({"VISION"} | ({"TOOL"} if has_tool else set()))
        req_type: RequestType = "VISION"
    else:
        caps = frozenset({"TEXT"} | ({"TOOL"} if has_tool else set()))
        req_type = "TEXT_TOOL"

    return RequestProfile(
        request_type=req_type,
        required_capabilities=caps,
        estimated_context_tokens=estimate_context_tokens(payload),
        requested_max_output=extract_requested_max_output(payload),
        has_tool=has_tool,
    )
