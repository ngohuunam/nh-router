"""[ATOM] L4b_http/http_flight_policy — Scope authenticated retries and allow only completed text JSON for replay
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: Request, SnapshotClient, RoutingSnapshot, bytes or Response -> Outputs: digests or replay bytes
"""
import json
import re
from hashlib import sha256
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotClient

_KEYS = {b"idempotency-key", b"x-nh-idempotency-key"}
_IGNORE = _KEYS | {b"x-nh-singleflight", b"x-request-id", b"x-trace-id"}
_MAX_BYTES = 64 * 1024


def flight_identity(
    request: Request, client: SnapshotClient, snapshot: RoutingSnapshot, raw_body: bytearray,
) -> tuple[bytes, bytes] | None:
    if not client.enabled or request.headers.getlist("x-nh-singleflight") != ["1"]:
        return None
    raw = request.headers.raw
    keys = [value for name, value in raw if name.lower() in _KEYS]
    if not keys:
        return None
    if len(keys) != 1 or not re.fullmatch(rb"[A-Za-z0-9._:~-]{1,128}", keys[0]):
        raise ValueError("Invalid idempotency key")
    principal = [client.id, client.token_hash, client.is_internal, keys[0].decode("ascii")]
    slot = sha256(json.dumps(principal).encode()).digest()
    scope = request.scope
    identity = [snapshot.version, snapshot.catalog_rev, request.method, scope.get("scheme", "http"), scope.get("server"),
                scope.get("root_path"), scope["path"], scope.get("raw_path", b"").hex(), scope.get("query_string", b"").hex()]
    digest = sha256(json.dumps(identity).encode())
    digest.update(sha256(raw_body).digest())
    # A stable sort preserves repeated field order. Length framing prevents delimiter collisions.
    for name, value in sorted(raw, key=lambda pair: pair[0].lower()):
        if name.lower() not in _IGNORE:
            for part in (name.lower(), value):
                digest.update(len(part).to_bytes(8, "big"))
                digest.update(part)
    return slot, digest.digest()


def _text_only(data: Any) -> bool:
    if not isinstance(data, dict) or data.get("error") is not None or data.get("incomplete_details") is not None:
        return False
    if data.keys() & {"tool_calls", "function_call", "functionCall", "tool_use", "reasoning_content", "encrypted_content"}:
        return False
    match data:
        case {"object": "chat.completion", "choices": [{"finish_reason": "stop", "message": msg} as choice]}:
            return (data.keys() <= {"object", "id", "choices", "model", "created", "usage", "service_tier", "system_fingerprint"}
                    and isinstance(msg, dict) and msg.get("role") == "assistant" and isinstance(msg.get("content"), str)
                    and bool(msg["content"]) and msg.keys() <= {"role", "content"}
                    and choice.keys() <= {"index", "message", "finish_reason", "logprobs"})
        case {"type": "message", "role": "assistant", "stop_reason": "end_turn", "content": [part]}:
            return (data.keys() <= {"type", "id", "model", "role", "content", "usage", "stop_reason", "stop_sequence"}
                    and _text_part(part, "text"))
        case {"object": "response", "status": "completed", "output": [item]}:
            if data.keys() & {"choices", "content", "candidates", "required_action"}:
                return False
            match item:
                case {"type": "message", "status": "completed", "role": "assistant", "content": [part]}:
                    return item.keys() <= {"type", "role", "status", "content", "id"} and _text_part(part, "output_text")
        case {"candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [part]} as content} as candidate]}:
            return (data.keys() <= {"candidates", "usageMetadata", "responseId", "modelVersion", "createTime"}
                    and candidate.keys() <= {"finishReason", "content", "index", "safetyRatings", "avgLogprobs"}
                    and content.keys() == {"role", "parts"} and isinstance(part, dict) and part.keys() == {"text"}
                    and isinstance(part["text"], str) and bool(part["text"]))
    return False


def _text_part(part: Any, kind: str) -> bool:
    return (isinstance(part, dict) and part.get("type") == kind and isinstance(part.get("text"), str) and bool(part["text"])
            and part.keys() <= {"type", "text", "annotations"} and part.get("annotations", []) == [])


def replay_body(response: Response) -> bytes | None:
    if not isinstance(response, JSONResponse) or response.status_code != 200 or len(response.body) > _MAX_BYTES:
        return None
    if response.headers.get("content-type") != "application/json":
        return None
    try:
        data = json.loads(response.body)
    except (ValueError, RecursionError):
        return None
    return response.body if _text_only(data) else None
