"""[ATOM] L3_protocol_bridge/issuer_fence — Bind native Responses ciphertext to one issuer per request
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: original payload, effective issuer ID -> Outputs: dispatch eligibility
"""
from collections.abc import Mapping
from typing import Any


def _bound_input(value: Any) -> bool:
    if isinstance(value, list):
        return any(_bound_input(part) for part in value)
    if not isinstance(value, Mapping):
        return False
    kind = value.get("type")
    if value.get("encrypted_content") or value.get("file_id") or kind in ("item_reference", "compaction"):
        return True
    for key, child in value.items():
        if key == "output" and kind == "function_call_output":
            # Arbitrary tool data is not protocol state. Only typed content blocks go on the wire.
            if isinstance(child, list) and any(_bound_input(p) for p in child if isinstance(p, Mapping) and p.get("type")):
                return True
        elif _bound_input(child):
            return True
    return False


class IssuerFence:
    """Prevent retries from carrying client-supplied ciphertext across issuers."""

    __slots__ = ("restricted", "_issuer")

    def __init__(self, payload: Mapping[str, Any]) -> None:
        self.restricted = (payload.get("previous_response_id") is not None or payload.get("conversation") is not None
                           or _bound_input(payload.get("input")))
        self._issuer: str | None = None

    def allow(self, issuer_id: str) -> bool:
        """Bind on the first valid issuer and compare subsequent IDs exactly."""
        if not self.restricted:
            return True
        if not issuer_id or not issuer_id.strip():
            return False
        if self._issuer is None:
            self._issuer = issuer_id
        return self._issuer == issuer_id
