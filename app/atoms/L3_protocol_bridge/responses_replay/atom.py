"""[ATOM] L3_protocol_bridge/responses_replay — Validate a stateless native Responses replay for a new issuer
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: original Responses payload -> Outputs: isolated replay payload or refusal reason
"""
from collections.abc import Mapping
from copy import deepcopy
from typing import Any


def _present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_reference(value: Any, *, schema: bool = False) -> bool:
    if isinstance(value, list):
        return any(_has_reference(x, schema=schema) for x in value)
    if not isinstance(value, Mapping):
        return False
    if value.get("type") in ("item_reference", "compaction", "reasoning"):
        return True
    if value.keys() & {"encrypted_content", "item_id", "previous_response_id", "response_id", "file_id", "vector_store_ids"}:
        return True
    for key, child in value.items():
        # Property names are user data. Their declarations still need to be traversed.
        if schema and key in ("properties", "$defs", "definitions") and isinstance(child, Mapping):
            if any(_has_reference(field, schema=True) for field in child.values()):
                return True
        else:
            is_schema = (value.get("type"), key) in (("function", "parameters"), ("json_schema", "schema"))
            if _has_reference(child, schema=schema or is_schema):
                return True
    return False


def _content_error(value: Any, role: str) -> str:
    if isinstance(value, str):
        return "" if value.strip() or role == "tool" else "invalid_history"
    if not isinstance(value, list) or not value:
        return "invalid_history"
    for part in value:
        if not isinstance(part, Mapping):
            return "invalid_history"
        if part.get("file_id") is not None or part.get("type") == "item_reference":
            return "stateful_reference"
        kind = part.get("type")
        if kind in ("input_text", "output_text", "text"):
            if not _present(part.get("text")):
                return "invalid_history"
            if part.get("annotations") or part.get("logprobs") or part.keys() - {"type", "text", "annotations", "logprobs"}:
                return "opaque_history"
        elif kind == "input_image" and role in ("user", "tool"):
            if not _present(part.get("image_url")) or part.keys() - {"type", "image_url"}:
                return "opaque_history"
        elif kind == "input_file" and role in ("user", "tool"):
            if not _present(part.get("file_data")) or not isinstance(part.get("filename", ""), str):
                return "opaque_history"
            if part.keys() - {"type", "file_data", "filename"}:
                return "opaque_history"
        else:
            return "opaque_history"
    return ""


def _tool_error(item: Mapping[str, Any], seen: set[str], pending: set[str]) -> str:
    call_id = item.get("call_id")
    if not _present(call_id) or item.get("status", "completed") != "completed":
        return "invalid_tool_history"
    keys = {"type", "id", "status", "call_id"}
    if item["type"] == "function_call":
        if call_id in seen or not _present(item.get("name")) or not _present(item.get("arguments")):
            return "invalid_tool_history"
        if item.keys() - keys - {"name", "arguments"}:
            return "opaque_history"
        seen.add(call_id)
        pending.add(call_id)
    else:
        if call_id not in pending:
            return "invalid_tool_history"
        if item.keys() - keys - {"output"}:
            return "opaque_history"
        error = _content_error(item.get("output"), "tool")
        if error:
            return "invalid_tool_history" if error == "invalid_history" else error
        pending.remove(call_id)
    return ""


def _history(items: list[Any], *, resume_interrupted: bool, drop_ciphertext: bool = False) -> tuple[list[dict[str, Any]], str]:
    history = []
    seen: set[str] = set()
    pending: set[str] = set()
    has_user = False
    omitted_summary = False
    dropped_ciphertext = False
    needs_response = False
    for item in items:
        if not isinstance(item, Mapping):
            return [], "invalid_history"
        kind = item.get("type", "message")
        if kind == "item_reference":
            return [], "stateful_reference"
        if kind == "reasoning":
            # The SDK omits summary-only reasoning. Never convert it into an invented assistant message.
            summary = item.get("summary")
            if summary not in (None, []):
                if not has_user or not isinstance(summary, list) or not all(
                    isinstance(p, Mapping) and p.get("type") == "summary_text" and isinstance(p.get("text"), str)
                    and not p.keys() - {"type", "text"} for p in summary
                ):
                    return [], "unsupported_summary"
                omitted_summary = needs_response = True
            if item.keys() - {"type", "id", "encrypted_content", "summary", "content", "status"} or item.get("content"):
                return [], "opaque_history"
            missing_ciphertext = not _present(item.get("encrypted_content"))
            if item.get("status", "completed") != "completed" or (missing_ciphertext and not drop_ciphertext):
                return [], "invalid_history"
            if missing_ciphertext:
                omitted_summary = needs_response = True
                dropped_ciphertext = True
            continue
        if kind == "message":
            if pending:
                return [], "invalid_tool_history"
            role = item.get("role")
            if role not in ("system", "developer", "user", "assistant") or item.get("status", "completed") != "completed":
                return [], "invalid_history"
            if item.keys() - {"type", "id", "role", "status", "phase", "content"}:
                return [], "opaque_history"
            if item.get("phase") is not None and (role != "assistant" or item["phase"] not in ("commentary", "final_answer")):
                return [], "opaque_history"
            if error := _content_error(item.get("content"), role):
                return [], error
            if needs_response and role != "assistant" and not resume_interrupted:
                return [], "unsupported_summary"
            # DSH can insert context updates before the user resumes an interrupted turn.
            if role in ("user", "assistant"):
                needs_response = False
            has_user = has_user or role == "user"
        elif kind in ("function_call", "function_call_output"):
            if not has_user:
                return [], "missing_history"
            if error := _tool_error(item, seen, pending):
                return [], error
            if kind == "function_call":
                needs_response = False
        else:
            return [], "opaque_history"
        history.append({k: v for k, v in item.items() if k != "id"})
    if pending or any(isinstance(item.get("id"), str) and item["id"] in seen for item in items):
        return [], "invalid_tool_history"
    if needs_response and not (resume_interrupted and history and history[-1].get("type") == "function_call_output"):
        return [], "unsupported_summary"
    if not has_user:
        return [], "missing_history"
    if dropped_ciphertext:
        return history, "cold_resume"
    return history, "compatible_without_summary" if omitted_summary else "compatible"


def compatible_payload(payload: Mapping[str, Any], *, resume_interrupted: bool = False,
                       drop_ciphertext: bool = False) -> tuple[dict[str, Any] | None, str]:
    """Validate the original history before translation can silently omit unsupported items."""
    if any(payload.get(key) is not None for key in ("previous_response_id", "conversation", "prompt")):
        return None, "stateful_reference"
    if payload.get("store") or payload.get("background"):
        return None, "stateful_reference"
    items = payload.get("input")
    if not isinstance(items, list):
        return None, "invalid_history"
    tools = payload.get("tools", [])
    if not isinstance(tools, list) or any(not isinstance(t, Mapping) or t.get("type") != "function" for t in tools):
        return None, "opaque_history"
    result = dict(payload)
    result.pop("previous_response_id", None)
    result.pop("conversation", None)
    result.pop("input")
    if "id" in result or _has_reference(result):
        return None, "opaque_history"
    history, reason = _history(items, resume_interrupted=resume_interrupted, drop_ciphertext=drop_ciphertext)
    if not history:
        return None, reason
    result["input"] = history
    return deepcopy(result), reason
