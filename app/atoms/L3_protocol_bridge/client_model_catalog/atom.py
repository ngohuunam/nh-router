"""[ATOM] L3_protocol_bridge/client_model_catalog — Client-scoped upstream discovery.
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: snapshot, authenticated Client -> Outputs: ordered OpenAI models
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields
from typing import Any

import anyio

from app.atoms.L1_persistence.snapshot_records import RoutingSnapshot, SnapshotClient
from app.atoms.L2_domain.chain_expander import expand_template_chain
from app.atoms.L2_domain.route_policy import iter_route_model_aliases
from app.atoms.L2_domain.route_policy.atom import REQUEST_TYPES, _valid_rule
from app.atoms.L2_domain.routing_overlay_view import iter_usable_credentials
from app.atoms.L3_protocol_bridge.outbound_translator import decrypt_credential_secret
from app.atoms.L3_protocol_bridge.upstream_model_catalog import list_upstream_models

MAX_LISTING_TIMEOUT_S = 30.0


class ClientModelCatalogError(Exception):
    """Safe public failure without upstream URLs, payloads or credential details."""

    def __init__(self, status_code: int, code: str) -> None:
        super().__init__("Unable to list Client models.")
        self.status_code = status_code
        self.code = code


def _mapping(record: Any) -> Mapping[str, Any]:
    if isinstance(record, Mapping):
        return record
    # Snapshot JSON fields are immutable mappings; asdict() cannot deepcopy them.
    return {field.name: getattr(record, field.name) for field in fields(record)}


def _template_ids(snapshot: RoutingSnapshot, client: SnapshotClient) -> tuple[str, ...]:
    selected: dict[str, None] = {}
    for request_type in ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO"):
        tid = snapshot.assignments.get((client.id, request_type), client.assignments.get(request_type))
        if tid in snapshot.templates_by_id:
            selected[tid] = None
    templates = set(snapshot.templates_by_id)
    policies = snapshot.route_policies.get(client.id, {})
    if isinstance(policies, Mapping):
        for request_type, rules in policies.items():
            if request_type not in REQUEST_TYPES or not isinstance(rules, (list, tuple)):
                continue
            for rule in rules:
                if _valid_rule(rule, templates) and rule.get("enabled", True):
                    selected[rule["template_id"]] = None
    return tuple(selected)


async def list_client_models(
    snapshot: RoutingSnapshot, client: SnapshotClient,
) -> list[dict[str, object]]:
    """List eligible sources concurrently, retaining healthy results and Client aliases."""
    try:
        results: list[tuple[str, ...]] = []

        async def fetch(
            index: int, provider: Any, leg: Any, cred: Mapping[str, Any], secret: str,
        ) -> None:
            try:
                result = await list_upstream_models(
                    _mapping(provider), _mapping(leg), cred, secret,
                    timeout_s=MAX_LISTING_TIMEOUT_S,
                )
                results[index] = result.models
            except Exception:
                pass

        with anyio.move_on_after(MAX_LISTING_TIMEOUT_S):
            sources: set[tuple[str, str, str]] = set()
            async with anyio.create_task_group() as group:
                for tid in _template_ids(snapshot, client):
                    for step in expand_template_chain(tid, snapshot.templates_by_id).steps:
                        leg = snapshot.legs_by_id.get(step.leg_id)
                        if not step.enabled or leg is None or not leg.enabled:
                            continue
                        provider = snapshot.providers_by_id.get(leg.provider_id)
                        if provider is None or provider.status != "active":
                            continue
                        for credential in iter_usable_credentials(leg, provider=provider):
                            await anyio.lowlevel.checkpoint()
                            cred = _mapping(credential)
                            try:
                                secret = "" if cred.get("auth_optional") else decrypt_credential_secret(cred)
                            except Exception:
                                continue
                            source = (provider.id, str(cred.get("cred_type") or "api_key"), secret)
                            if source in sources:
                                continue
                            sources.add(source)
                            results.append(())
                            group.start_soon(fetch, len(results) - 1, provider, leg, cred, secret)
        models: dict[str, None] = {}
        for result in results:
            models.update(dict.fromkeys(result))
        aliases = iter_route_model_aliases(snapshot.route_policies, client.id, snapshot.templates_by_id)
        models.update(dict.fromkeys(aliases))
        return [
            {"id": model, "object": "model", "created": 0, "owned_by": "nh-router"}
            for model in models
        ]
    except Exception:
        raise ClientModelCatalogError(502, "upstream_model_listing_failed") from None
