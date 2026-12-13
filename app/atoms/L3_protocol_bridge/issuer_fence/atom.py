"""[ATOM] L3_protocol_bridge/issuer_fence — Bind native Responses ciphertext to one issuer per request
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: original payload, effective issuer ID -> Outputs: dispatch eligibility
"""
from collections.abc import Mapping
from typing import Any


class IssuerFence:
    """Prevent retries from carrying client-supplied ciphertext across issuers."""

    __slots__ = ("restricted", "_issuer")

    def __init__(self, payload: Mapping[str, Any]) -> None:
        items = payload.get("input")
        self.restricted = isinstance(items, list) and any(
            isinstance(item, Mapping) and item.get("encrypted_content") for item in items
        )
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
