"""Facade mỏng (<= 100 dòng) điều phối upstream execution (stream, non-stream, media)."""

from __future__ import annotations

from typing import Any, AsyncIterator

from app.adapters.upstream_atoms import (
    active_stream_count,
    build_leg_execution_plan,
    close_shared_client,
    execute_media_or_embedding,
    execute_non_streaming,
    execute_streaming,
)
from app.core.classify_atoms.classify_request_type import RequestProfile
from app.db.db_atoms.snapshot_store import RoutingSnapshot
from app.db.storage import StorageManager


def prepare_execution_plan(
    snapshot: RoutingSnapshot,
    storage: StorageManager,
    client_id: str,
    profile: RequestProfile,
) -> dict[str, Any]:
    """Lập kế hoạch leg hợp lệ qua Cổng AND cho một request."""
    return build_leg_execution_plan(snapshot, storage, client_id, profile)


async def run_upstream_non_stream(
    storage: StorageManager,
    *,
    plan: dict[str, Any],
    profile: RequestProfile,
    client_id: str,
    client_protocol: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    """Chạy non-streaming hoặc media/embedding tùy request_type."""
    if profile.request_type in ("IMAGE", "MEDIA"):
        return await execute_media_or_embedding(
            storage, plan=plan, profile=profile, client_id=client_id, original_payload=payload
        )
    return await execute_non_streaming(
        storage,
        plan=plan,
        profile=profile,
        client_id=client_id,
        client_protocol=client_protocol,
        original_payload=payload,
        incoming_headers=headers,
    )


def run_upstream_stream(
    storage: StorageManager,
    *,
    plan: dict[str, Any],
    profile: RequestProfile,
    client_id: str,
    client_protocol: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    max_concurrent_streams: int = 32,
) -> AsyncIterator[str]:
    """Chạy SSE streaming với B95 capacity guard và B94 heartbeat."""
    return execute_streaming(
        storage,
        plan=plan,
        profile=profile,
        client_id=client_id,
        client_protocol=client_protocol,
        original_payload=payload,
        incoming_headers=headers,
        max_concurrent_streams=max_concurrent_streams,
    )


__all__ = [
    "active_stream_count",
    "close_shared_client",
    "prepare_execution_plan",
    "run_upstream_non_stream",
    "run_upstream_stream",
]
