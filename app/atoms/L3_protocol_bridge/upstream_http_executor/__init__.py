"""L3_protocol_bridge/upstream_http_executor public exports."""
from __future__ import annotations

from app.atoms.L3_protocol_bridge.outbound_translator import PinnedOutboundTarget, build_pinned_request_args, prepare_pinned_target
from app.atoms.L3_protocol_bridge.upstream_http_probe import probe_http_get_json, probe_target_http
from app.atoms.L3_protocol_bridge.upstream_http_executor.atom import execute_media_passthrough, execute_upstream_request
from app.atoms.L3_protocol_bridge.upstream_exec_types import (
    AttemptTrace,
    ExecutionOptions,
    OpenUpstreamStream,
    StreamConcurrencyError,
    StreamConsumerResult,
    UpstreamExecutionOutcome,
    acquire_stream_slot,
    get_active_stream_count,
    reset_stream_semaphores,
)

__all__ = [
    "StreamConcurrencyError",
    "PinnedOutboundTarget",
    "ExecutionOptions",
    "AttemptTrace",
    "OpenUpstreamStream",
    "StreamConsumerResult",
    "UpstreamExecutionOutcome",
    "get_active_stream_count",
    "reset_stream_semaphores",
    "acquire_stream_slot",
    "prepare_pinned_target",
    "build_pinned_request_args",
    "probe_http_get_json",
    "probe_target_http",
    "execute_upstream_request",
    "execute_media_passthrough",
]
