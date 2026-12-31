"""Shared opaque-box E2E test infrastructure for nh-router (v0.3.0-greenfield).

Strictly follows opaque-box rules:
- Never imports `app.atoms.*` internals.
- Imports `app.cli.__main__` for in-process CLI invocation.
- Lazily imports `app.main` inside `app_client` so `pytest --collect-only tests/e2e`
  succeeds cleanly before Phase 5 finishes.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import importlib
import io
import itertools
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import httpx
import pytest

import app.cli.__main__ as cli_main

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
_DETERMINISTIC_FERNET_KEY = base64.urlsafe_b64encode(b"nh-router-e2e-secret-key-32bytes").decode("ascii")
_GEMINI_ACTION_RE = re.compile(r"^(?:/v1beta)?/models/([^/:]+):(generateContent|streamGenerateContent)$")
_SEED_COUNTER = itertools.count(1)


def collect_sse_text(raw: str) -> str:
    """Aggregate delta text across SSE frames for all 4 protocols."""
    parts: list[str] = []
    for line in raw.splitlines():
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            ev = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if not isinstance(ev, dict):
            continue
        for ch in ev.get("choices") or ():
            if isinstance(ch, dict) and isinstance((delta := ch.get("delta")), dict) and isinstance((txt := delta.get("content")), str):
                parts.append(txt)
        if ev.get("type") == "response.output_text.delta" and isinstance((d_txt := ev.get("delta")), str):
            parts.append(d_txt)
        if ev.get("type") == "content_block_delta" and isinstance((cb := ev.get("delta")), dict) and isinstance((c_txt := cb.get("text")), str):
            parts.append(c_txt)
        for cand in ev.get("candidates") or ():
            if isinstance(cand, dict) and isinstance((cont := cand.get("content")), dict):
                for p in cont.get("parts") or ():
                    if isinstance(p, dict) and isinstance((p_txt := p.get("text")), str):
                        parts.append(p_txt)
    return "".join(parts)


@dataclass(frozen=True)
class IsolatedEnv:
    tmp_path: Path
    db_path: Path
    data_dir: Path
    daemon_file: Path
    secret_key: str
    daemon_token: str
    env: dict[str, str]


def _parse_json_stdout(stdout_text: str) -> dict[str, Any] | None:
    text = stdout_text.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        # Handle possible leading log lines by checking last JSON object line
        for line in reversed(text.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    parsed = json.loads(line)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue
        return None


def run_nhctl_subprocess(
    argv: Sequence[str],
    *,
    env_overrides: Mapping[str, str] | None = None,
    timeout: float = 20.0,
) -> tuple[int, dict[str, Any] | None, str, str]:
    """Invoke `python -m app.cli ...` in a fresh subprocess and return (code, json, stdout, stderr)."""
    env = dict(os.environ)
    if env_overrides:
        env.update({k: str(v) for k, v in env_overrides.items()})
    proc = subprocess.run(
        [sys.executable, "-m", "app.cli", *[str(a) for a in argv]],
        cwd=str(ROOT_DIR),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    parsed = _parse_json_stdout(proc.stdout)
    return proc.returncode, parsed, proc.stdout, proc.stderr


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> IsolatedEnv:
    """Create an isolated temp DB/data_dir/daemon_file and clean env vars per test."""
    db_path = tmp_path / "nh_router.db"
    data_dir = tmp_path / "data"
    daemon_file = data_dir / "daemon.json"
    data_dir.mkdir(parents=True, exist_ok=True)
    ephemeral_port = _find_free_port()

    env_map = {
        "NH_ROUTER_DB": str(db_path),
        "NH_ROUTER_DB_PATH": str(db_path),
        "NH_ROUTER_DATA_DIR": str(data_dir),
        "NH_ROUTER_DAEMON_FILE": str(daemon_file),
        "NH_ROUTER_PORT": str(ephemeral_port),
        "NH_ROUTER_SECRET_KEY": _DETERMINISTIC_FERNET_KEY,
        "NH_ROUTER_DAEMON_TOKEN": "test-daemon-token",
        "NH_ALLOW_LOOPBACK_UPSTREAM": "1",
        "NH_PASSTHROUGH_MOCK_HEADERS": "1",
        "NH_ROUTER_USD_TO_VND": "25400.0",
    }
    for k, v in env_map.items():
        monkeypatch.setenv(k, v)
    for k in (
        "NH_OUTPUT",
        "NH_MASTER_KEY",
        "ROUTER_MASTER_KEY",
        "NH_CLI_DEFAULT_PRINCIPAL",
        "NH_ADMIN_TOKEN",
        "ALLOW_LOOPBACK_UPSTREAM",
        "ALLOW_INSECURE_LOCAL_UPSTREAM",
        "ALLOWED_LOCAL_UPSTREAM_HOSTS",
        "NH_ROUTER_HOST",
    ):
        monkeypatch.delenv(k, raising=False)

    return IsolatedEnv(
        tmp_path=tmp_path,
        db_path=db_path,
        data_dir=data_dir,
        daemon_file=daemon_file,
        secret_key=_DETERMINISTIC_FERNET_KEY,
        daemon_token="test-daemon-token",
        env=env_map,
    )


@pytest.fixture
def run_nhctl(isolated_env: IsolatedEnv, monkeypatch: pytest.MonkeyPatch):
    """In-process CLI runner calling `app.cli.__main__.main(argv)` with stdout/stderr capture."""
    _ = isolated_env

    def _runner(
        argv: Sequence[str],
        *,
        env_overrides: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, Any] | None, str, str]:
        saved: dict[str, str | None] = {}
        if env_overrides:
            for k, v in env_overrides.items():
                saved[k] = os.environ.get(k)
                os.environ[k] = str(v)

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                try:
                    code = int(cli_main.main([str(a) for a in argv]))
                except SystemExit as exc:
                    raw_code = exc.code
                    code = raw_code if isinstance(raw_code, int) else (0 if raw_code is None else 1)
        finally:
            for k, old in saved.items():
                if old is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = old

        stdout_text = out_buf.getvalue()
        stderr_text = err_buf.getvalue()
        parsed = _parse_json_stdout(stdout_text) if ("--json" in argv or stdout_text.lstrip().startswith("{")) else None
        return code, parsed, stdout_text, stderr_text

    _runner.subprocess = run_nhctl_subprocess  # type: ignore[attr-defined]
    return _runner


@pytest.fixture
def nhctl_subprocess(isolated_env: IsolatedEnv):
    """Subprocess CLI runner bound to `isolated_env`."""
    _ = isolated_env
    return run_nhctl_subprocess


# ---------------------------------------------------------------------------
# Loopback Multi-Protocol Mock Upstream Server
# ---------------------------------------------------------------------------


def _sse_frame(event_name: str | None, data: Any) -> bytes:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    if event_name:
        return f"event: {event_name}\ndata: {payload}\n\n".encode("utf-8")
    return f"data: {payload}\n\n".encode("utf-8")


@dataclass
class RecordedRequest:
    method: str
    path: str
    raw_path: str
    query: dict[str, list[str]]
    headers_lower_and_raw: tuple[dict[str, str], list[tuple[str, str]]]
    json_body: Any
    raw_body: bytes
    route_key: str
    org_key: str
    sequence: int

    @property
    def headers_lower(self) -> dict[str, str]:
        return self.headers_lower_and_raw[0]

    @property
    def raw_headers(self) -> list[tuple[str, str]]:
        return self.headers_lower_and_raw[1]

    def as_tuple(self) -> tuple[str, str, dict[str, list[str]], tuple[dict[str, str], list[tuple[str, str]]], Any]:
        return (self.method, self.path, self.query, self.headers_lower_and_raw, self.json_body)


def _extract_org_key(headers_lower: Mapping[str, str], query: Mapping[str, list[str]]) -> str:
    auth = headers_lower.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    if headers_lower.get("x-api-key"):
        return headers_lower["x-api-key"].strip()
    if headers_lower.get("x-goog-api-key"):
        return headers_lower["x-goog-api-key"].strip()
    if "key" in query and query["key"]:
        return query["key"][0].strip()
    return ""


def _classify_upstream_route(method: str, path: str, query: Mapping[str, list[str]]) -> tuple[str, str, bool]:
    """Return (route_key, gemini_model, is_gemini_stream)."""
    norm = path
    if norm in ("/models", "/v1/models", "/v1beta/models"):
        return "models", "", False
    if norm in ("/v1/chat/completions", "/chat/completions"):
        return "openai", "", False
    if norm in ("/v1/responses", "/responses"):
        return "openai_responses", "", False
    if norm in ("/v1/messages", "/messages"):
        return "anthropic", "", False
    if norm in ("/v1/images/generations", "/images/generations"):
        return "images", "", False
    if norm in ("/v1/videos/generations", "/videos/generations"):
        return "videos", "", False
    m = _GEMINI_ACTION_RE.match(norm)
    if m:
        model_name, action = m.group(1), m.group(2)
        is_stream = action == "streamGenerateContent" or (query.get("alt") == ["sse"])
        return "gemini_v1beta", model_name, is_stream
    return f"unknown:{method}:{path}", "", False


def _build_rc11_error_body(kind: str) -> tuple[int, dict[str, Any]]:
    if kind == "anthropic_thinking":
        return 400, {
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "message": "The thinking block is bound to a different conversation (org mismatch)",
            },
        }
    if kind == "anthropic_prefix":
        return 400, {
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "message": "thinking or redacted_thinking blocks cannot be modified (prefix_mismatch)",
            },
        }
    if kind in ("responses_org", "responses_encrypted"):
        return 400, {
            "error": {
                "message": "organization_id did not match encrypted_content issuer",
                "type": "invalid_request_error",
                "code": "organization_mismatch",
            }
        }
    if kind == "gemini_thought_signature":
        return 400, {
            "error": {
                "code": "missing_thought_signature",
                "type": "invalid_request_error",
                "message": "Function call is missing a thought_signature (MISSING_THOUGHT_SIGNATURE)",
            }
        }
    return 400, {"error": {"message": f"Injected 400 error: {kind}", "type": "invalid_request_error"}}


def _build_quota_error_body(kind: str) -> tuple[int, dict[str, Any]]:
    if kind == "402":
        return 402, {"error": {"message": "Insufficient quota / balance exhausted", "type": "insufficient_quota", "code": "insufficient_quota"}}
    if kind == "401_quota":
        return 401, {"error": {"message": "Insufficient funds for subscription quota", "type": "authentication_error", "code": "quota_exceeded"}}
    return 403, {"error": {"message": "Monthly subscription quota exhausted", "type": "permission_error", "code": "insufficient_quota"}}


def _build_openai_chat_response(req: RecordedRequest, spec: Mapping[str, Any]) -> tuple[int, dict[str, str], bytes | list[bytes]]:
    body = req.json_body if isinstance(req.json_body, Mapping) else {}
    model = str(spec.get("model") or body.get("model") or "gpt-5")
    seq = req.sequence
    resp_id = f"chatcmpl_mock_{seq}"
    text = str(spec.get("text", "ok"))
    thinking = spec.get("thinking")
    tool_calls = list(spec.get("tool_calls") or [])
    usage_ov = dict(spec.get("usage") or {})
    prompt_tok = int(usage_ov.get("prompt_tokens", usage_ov.get("input_tokens", 18)))
    cached_tok = int(usage_ov.get("cached_tokens", 0))
    comp_tok = int(usage_ov.get("completion_tokens", usage_ov.get("output_tokens", 9)))
    reason_tok = int(usage_ov.get("reasoning_tokens", 0))
    usage_obj: dict[str, Any] = {
        "prompt_tokens": prompt_tok,
        "completion_tokens": comp_tok,
        "total_tokens": prompt_tok + comp_tok,
        "prompt_tokens_details": {"cached_tokens": cached_tok},
    }
    if reason_tok > 0:
        usage_obj["completion_tokens_details"] = {"reasoning_tokens": reason_tok}

    wire_tcs: list[dict[str, Any]] = []
    for idx, tc in enumerate(tool_calls):
        cid = tc.get("id") or f"call_chat_{seq}_{idx}"
        raw_args = tc["args"] if isinstance(tc.get("args"), str) else json.dumps(tc.get("args") or {}, ensure_ascii=False)
        wire_tcs.append({"id": cid, "type": "function", "function": {"name": tc["name"], "arguments": raw_args}})

    if body.get("stream") is True:
        chunks: list[bytes] = [
            _sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
        ]
        if spec.get("mid_stream_error"):
            chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"content": "Partial "}, "finish_reason": None}]}))
            chunks.append(_sse_frame(None, {"error": {"message": "Injected chat stream error", "type": "server_error", "code": "mid_stream_error"}}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, chunks
        if spec.get("abrupt_eof"):
            chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"content": "Truncated "}, "finish_reason": None}]}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, chunks
        if thinking:
            chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"reasoning_content": str(thinking)}, "finish_reason": None}]}))
        if wire_tcs:
            for idx, tc in enumerate(wire_tcs):
                chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": idx, "id": tc["id"], "type": "function", "function": {"name": tc["function"]["name"], "arguments": ""}}]}, "finish_reason": None}]}))
                chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"tool_calls": [{"index": idx, "function": {"arguments": tc["function"]["arguments"]}}]}, "finish_reason": None}]}))
            fr = "tool_calls"
        else:
            mid = max(1, len(text) // 2)
            for part in (text[:mid], text[mid:]):
                if part:
                    chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"content": part}, "finish_reason": None}]}))
            fr = "stop"
        chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {}, "finish_reason": fr}]}))
        so = body.get("stream_options")
        if isinstance(so, Mapping) and so.get("include_usage"):
            chunks.append(_sse_frame(None, {"id": resp_id, "object": "chat.completion.chunk", "model": model, "choices": [], "usage": usage_obj}))
        chunks.append(b"data: [DONE]\n\n")
        return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, chunks

    msg_out: dict[str, Any] = {"role": "assistant", "content": None if wire_tcs else text}
    if thinking:
        msg_out["reasoning_content"] = str(thinking)
    if wire_tcs:
        msg_out["tool_calls"] = wire_tcs
    finish = "tool_calls" if wire_tcs else "stop"
    out_body = {
        "id": resp_id,
        "object": "chat.completion",
        "model": model,
        "choices": [{"index": 0, "message": msg_out, "finish_reason": finish}],
        "usage": usage_obj,
    }
    return 200, {"Content-Type": "application/json"}, json.dumps(out_body, ensure_ascii=False).encode("utf-8")


def _build_openai_responses_response(req: RecordedRequest, spec: Mapping[str, Any]) -> tuple[int, dict[str, str], bytes | list[bytes]]:
    body = req.json_body if isinstance(req.json_body, Mapping) else {}
    model = str(spec.get("model") or body.get("model") or "gpt-5")
    seq = req.sequence
    resp_id = f"resp_mock_{seq}"
    text = str(spec.get("text", "ok"))
    thinking = str(spec.get("thinking") or "summary")
    tool_calls = list(spec.get("tool_calls") or [])
    usage_ov = dict(spec.get("usage") or {})
    in_tok = int(usage_ov.get("input_tokens", 24))
    cached_tok = int(usage_ov.get("cached_tokens", 0))
    out_tok = int(usage_ov.get("output_tokens", 14))
    reason_tok = int(usage_ov.get("reasoning_tokens", 8))

    usage_obj: dict[str, Any] = {
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "input_tokens_details": {"cached_tokens": cached_tok},
    }
    if reason_tok > 0:
        usage_obj["output_tokens_details"] = {"reasoning_tokens": reason_tok}

    rs_item = {
        "id": f"rs_{seq}",
        "type": "reasoning",
        "encrypted_content": "ENC_MOCK",
        "summary": [{"type": "summary_text", "text": thinking}],
    }
    msg_item = (
        None
        if tool_calls and spec.get("omit_text_on_tools")
        else {
            "id": f"msg_{seq}",
            "type": "message",
            "role": "assistant",
            "phase": "final_answer",
            "content": [{"type": "output_text", "text": text}],
        }
    )
    fc_items: list[dict[str, Any]] = []
    for idx, tc in enumerate(tool_calls):
        cid = tc.get("id") or f"call_resp_{seq}_{idx}"
        raw_args = tc["args"] if isinstance(tc.get("args"), str) else json.dumps(tc.get("args") or {}, ensure_ascii=False)
        fc_items.append({"id": f"fc_{seq}_{idx}", "type": "function_call", "call_id": cid, "name": tc["name"], "arguments": raw_args})

    output_items: list[dict[str, Any]] = [rs_item]
    if msg_item is not None:
        output_items.append(msg_item)
    output_items.extend(fc_items)

    if body.get("stream") is True:
        seq_no = 0

        def frame(ev: str, data: dict[str, Any]) -> bytes:
            nonlocal seq_no
            chunk = _sse_frame(ev, {**data, "type": ev, "sequence_number": seq_no})
            seq_no += 1
            return chunk

        frames: list[bytes] = [
            frame("response.created", {"response": {"id": resp_id, "model": model, "status": "in_progress"}}),
            frame("response.in_progress", {"response": {"id": resp_id, "model": model, "status": "in_progress"}}),
        ]
        if spec.get("mid_stream_error"):
            frames.append(frame("response.output_item.added", {"output_index": 0, "item": {"id": "msg_err", "type": "message", "role": "assistant", "content": []}}))
            frames.append(frame("response.output_text.delta", {"output_index": 0, "delta": "Partial before fail"}))
            frames.append(_sse_frame("error", {"type": "error", "error": {"message": "Injected mid-stream error", "type": "server_error", "code": "mid_stream_error"}}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames
        if spec.get("abrupt_eof"):
            frames.append(frame("response.output_item.added", {"output_index": 0, "item": {"id": "msg_eof", "type": "message", "role": "assistant", "content": []}}))
            frames.append(frame("response.output_text.delta", {"output_index": 0, "delta": "Truncated stream"}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames

        out_idx = 0
        frames.append(frame("response.output_item.added", {"output_index": out_idx, "item": {"id": rs_item["id"], "type": "reasoning", "summary": []}}))
        frames.append(frame("response.reasoning_summary_part.added", {"output_index": out_idx, "summary_index": 0, "part": {"type": "summary_text", "text": ""}}))
        frames.append(frame("response.reasoning_summary_text.delta", {"output_index": out_idx, "summary_index": 0, "delta": thinking}))
        frames.append(frame("response.reasoning_summary_text.done", {"output_index": out_idx, "summary_index": 0, "text": thinking}))
        frames.append(frame("response.reasoning_summary_part.done", {"output_index": out_idx, "summary_index": 0, "part": {"type": "summary_text", "text": thinking}}))
        frames.append(frame("response.output_item.done", {"output_index": out_idx, "item": rs_item}))
        out_idx += 1

        if msg_item is not None:
            frames.append(frame("response.output_item.added", {"output_index": out_idx, "item": {"id": msg_item["id"], "type": "message", "role": "assistant", "phase": "final_answer", "content": []}}))
            frames.append(frame("response.content_part.added", {"output_index": out_idx, "content_index": 0, "part": {"type": "output_text", "text": ""}}))
            mid = max(1, len(text) // 2)
            for part in (text[:mid], text[mid:]):
                if part:
                    frames.append(frame("response.output_text.delta", {"output_index": out_idx, "item_id": msg_item["id"], "content_index": 0, "delta": part}))
            frames.append(frame("response.output_text.done", {"output_index": out_idx, "content_index": 0, "text": text}))
            frames.append(frame("response.content_part.done", {"output_index": out_idx, "content_index": 0, "part": {"type": "output_text", "text": text}}))
            frames.append(frame("response.output_item.done", {"output_index": out_idx, "item": msg_item}))
            out_idx += 1

        for fc in fc_items:
            frames.append(frame("response.output_item.added", {"output_index": out_idx, "item": {**fc, "arguments": ""}}))
            frames.append(frame("response.function_call_arguments.delta", {"output_index": out_idx, "item_id": fc["id"], "delta": fc["arguments"]}))
            frames.append(frame("response.function_call_arguments.done", {"output_index": out_idx, "item_id": fc["id"], "arguments": fc["arguments"]}))
            frames.append(frame("response.output_item.done", {"output_index": out_idx, "item": fc}))
            out_idx += 1

        frames.append(frame("response.completed", {"response": {"id": resp_id, "object": "response", "model": model, "status": "completed", "output": output_items, "usage": usage_obj}}))
        return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames

    out_body = {"id": resp_id, "object": "response", "model": model, "status": "completed", "output": output_items, "usage": usage_obj}
    return 200, {"Content-Type": "application/json"}, json.dumps(out_body, ensure_ascii=False).encode("utf-8")


def _build_anthropic_response(req: RecordedRequest, spec: Mapping[str, Any]) -> tuple[int, dict[str, str], bytes | list[bytes]]:
    body = req.json_body if isinstance(req.json_body, Mapping) else {}
    model = str(spec.get("model") or body.get("model") or "claude-sonnet-4")
    seq = req.sequence
    msg_id = f"msg_mock_{seq}"
    text = str(spec.get("text", "ok"))
    thinking = spec.get("thinking")
    tool_calls = list(spec.get("tool_calls") or [])
    usage_ov = dict(spec.get("usage") or {})

    in_tok = int(usage_ov.get("input_tokens", 12))
    cache_read = int(usage_ov.get("cache_read_input_tokens", usage_ov.get("cached_tokens", 8)))
    cache_write = int(usage_ov.get("cache_creation_input_tokens", usage_ov.get("cache_write_tokens", 4)))
    out_tok = int(usage_ov.get("output_tokens", 15))
    think_tok = int(usage_ov.get("thinking_tokens", usage_ov.get("reasoning_tokens", 7)))
    usage_obj: dict[str, Any] = {
        "input_tokens": in_tok,
        "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write,
        "output_tokens": out_tok,
    }
    if think_tok > 0:
        usage_obj["output_tokens_details"] = {"thinking_tokens": think_tok}

    blocks: list[dict[str, Any]] = []
    if thinking:
        blocks.append({"type": "thinking", "thinking": str(thinking), "signature": f"sig_mock_{seq}"})
    if text or not tool_calls:
        blocks.append({"type": "text", "text": text})
    for idx, tc in enumerate(tool_calls):
        cid = tc.get("id") or f"toolu_mock_{seq}_{idx}"
        args = tc.get("args") if isinstance(tc.get("args"), Mapping) else json.loads(tc.get("args") or "{}")
        blocks.append({"type": "tool_use", "id": cid, "name": tc["name"], "input": dict(args)})
    stop_reason = "tool_use" if tool_calls else "end_turn"

    if body.get("stream") is True:
        start_usage = {
            "input_tokens": in_tok,
            "cache_read_input_tokens": cache_read,
            "cache_creation_input_tokens": cache_write,
            "output_tokens": 1,
        }
        frames: list[bytes] = [
            _sse_frame("message_start", {"type": "message_start", "message": {"id": msg_id, "type": "message", "role": "assistant", "model": model, "content": [], "stop_reason": None, "stop_sequence": None, "usage": start_usage}}),
            _sse_frame("ping", {"type": "ping"}),
        ]
        if spec.get("mid_stream_error"):
            frames.append(_sse_frame("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}))
            frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Partial "}}))
            frames.append(_sse_frame("error", {"type": "error", "error": {"type": "overloaded_error", "message": "Injected Anthropic stream error"}}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames
        if spec.get("abrupt_eof"):
            frames.append(_sse_frame("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}))
            frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Truncated"}}))
            return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames

        for idx, blk in enumerate(blocks):
            btype = blk["type"]
            if btype == "thinking":
                frames.append(_sse_frame("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "thinking", "thinking": ""}}))
                frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "thinking_delta", "thinking": blk["thinking"]}}))
                frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "signature_delta", "signature": blk["signature"]}}))
                frames.append(_sse_frame("content_block_stop", {"type": "content_block_stop", "index": idx}))
            elif btype == "text":
                frames.append(_sse_frame("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "text", "text": ""}}))
                txt = blk["text"]
                mid = max(1, len(txt) // 2)
                for part in (txt[:mid], txt[mid:]):
                    if part:
                        frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "text_delta", "text": part}}))
                frames.append(_sse_frame("content_block_stop", {"type": "content_block_stop", "index": idx}))
            elif btype == "tool_use":
                frames.append(_sse_frame("content_block_start", {"type": "content_block_start", "index": idx, "content_block": {"type": "tool_use", "id": blk["id"], "name": blk["name"], "input": {}}}))
                frames.append(_sse_frame("content_block_delta", {"type": "content_block_delta", "index": idx, "delta": {"type": "input_json_delta", "partial_json": json.dumps(blk["input"], ensure_ascii=False)}}))
                frames.append(_sse_frame("content_block_stop", {"type": "content_block_stop", "index": idx}))

        frames.append(_sse_frame("message_delta", {"type": "message_delta", "delta": {"stop_reason": stop_reason, "stop_sequence": None}, "usage": dict(usage_obj)}))
        frames.append(_sse_frame("message_stop", {"type": "message_stop"}))
        return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, frames

    out_body = {
        "id": msg_id,
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": usage_obj,
    }
    return 200, {"Content-Type": "application/json"}, json.dumps(out_body, ensure_ascii=False).encode("utf-8")


def _build_gemini_response(req: RecordedRequest, model_from_path: str, is_stream: bool, spec: Mapping[str, Any]) -> tuple[int, dict[str, str], bytes | list[bytes]]:
    seq = req.sequence
    resp_id = f"gem_mock_{seq}"
    model = str(spec.get("model") or model_from_path or "gemini-2.5-pro")
    text = str(spec.get("text", "ok"))
    thinking = spec.get("thinking")
    tool_calls = list(spec.get("tool_calls") or [])
    usage_ov = dict(spec.get("usage") or {})

    prompt_tok = int(usage_ov.get("promptTokenCount", usage_ov.get("input_tokens", 16)))
    cand_tok = int(usage_ov.get("candidatesTokenCount", usage_ov.get("output_tokens", 11)))
    cached_tok = usage_ov.get("cachedContentTokenCount", usage_ov.get("cached_tokens"))
    thoughts_tok = int(usage_ov.get("thoughtsTokenCount", usage_ov.get("reasoning_tokens", 0)))
    tool_use_tok = int(usage_ov.get("toolUsePromptTokenCount", usage_ov.get("tool_use_prompt_tokens", 0)))

    usage_meta: dict[str, Any] = {
        "promptTokenCount": prompt_tok,
        "candidatesTokenCount": cand_tok,
        "totalTokenCount": prompt_tok + tool_use_tok + cand_tok + thoughts_tok,
    }
    if tool_use_tok > 0:
        usage_meta["toolUsePromptTokenCount"] = tool_use_tok
    if cached_tok is not None:
        usage_meta["cachedContentTokenCount"] = int(cached_tok)
    if thoughts_tok > 0:
        usage_meta["thoughtsTokenCount"] = thoughts_tok

    out_parts: list[dict[str, Any]] = []
    if thinking:
        out_parts.append({"text": str(thinking), "thought": True})
    if text or not tool_calls:
        out_parts.append({"text": text, "thoughtSignature": f"SIG_{seq}"})
    for tc in tool_calls:
        args = tc.get("args") if isinstance(tc.get("args"), Mapping) else json.loads(tc.get("args") or "{}")
        out_parts.append({"functionCall": {"name": tc["name"], "args": dict(args)}, "thoughtSignature": f"SIG_FC_{seq}"})

    if is_stream:
        if spec.get("mid_stream_error"):
            return (
                200,
                {"Content-Type": "text/event-stream; charset=utf-8"},
                [
                    _sse_frame(None, {"responseId": resp_id, "modelVersion": model, "candidates": [{"index": 0, "content": {"role": "model", "parts": [{"text": "Partial "}]}}]}),
                    _sse_frame(None, {"error": {"code": 500, "message": "Injected Gemini stream error", "status": "INTERNAL"}}),
                ],
            )
        if spec.get("abrupt_eof"):
            return (
                200,
                {"Content-Type": "text/event-stream; charset=utf-8"},
                [_sse_frame(None, {"responseId": resp_id, "modelVersion": model, "candidates": [{"index": 0, "content": {"role": "model", "parts": [{"text": "Truncated"}]}}]})],
            )
        chunks: list[bytes] = []
        early_usage = dict(usage_meta)
        early_usage["candidatesTokenCount"] = max(1, usage_meta["candidatesTokenCount"] // 2)
        early_usage["totalTokenCount"] = (
            usage_meta["promptTokenCount"]
            + usage_meta.get("toolUsePromptTokenCount", 0)
            + early_usage["candidatesTokenCount"]
            + usage_meta.get("thoughtsTokenCount", 0)
        )
        for idx, part in enumerate(out_parts):
            is_last = idx == len(out_parts) - 1
            cand: dict[str, Any] = {"index": 0, "content": {"role": "model", "parts": [part]}}
            if is_last:
                cand["finishReason"] = "STOP"
            chunks.append(
                _sse_frame(
                    None,
                    {
                        "responseId": resp_id,
                        "modelVersion": model,
                        "candidates": [cand],
                        "usageMetadata": usage_meta if is_last else early_usage,
                    },
                )
            )
        return 200, {"Content-Type": "text/event-stream; charset=utf-8"}, chunks

    out_body = {
        "responseId": resp_id,
        "modelVersion": model,
        "candidates": [{"index": 0, "content": {"role": "model", "parts": out_parts}, "finishReason": "STOP"}],
        "usageMetadata": usage_meta,
    }
    return 200, {"Content-Type": "application/json"}, json.dumps(out_body, ensure_ascii=False).encode("utf-8")


class MockUpstreamController:
    """Thread-safe controller for the loopback mock upstream server."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: list[RecordedRequest] = []
        self.models: list[str] = ["gpt-5", "claude-sonnet-4", "gemini-2.5-pro", "gpt-image-1", "sora-2"]
        self._queues: dict[tuple[str, str | None], list[dict[str, Any] | Callable[[RecordedRequest], dict[str, Any]]]] = {}
        self._defaults: dict[str, dict[str, Any]] = {}
        self._seq = 0
        self.server: ThreadingHTTPServer | None = None
        self.port: int = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def v1_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def clear(self) -> None:
        with self._lock:
            self.requests.clear()
            self._queues.clear()

    def last_request(self, route_key: str | None = None) -> RecordedRequest | None:
        with self._lock:
            if route_key is None:
                return self.requests[-1] if self.requests else None
            for req in reversed(self.requests):
                if req.route_key == route_key:
                    return req
            return None

    def enqueue(
        self,
        route_key: str,
        spec: dict[str, Any] | Callable[[RecordedRequest], dict[str, Any]],
        *,
        org_key: str | None = None,
    ) -> None:
        with self._lock:
            self._queues.setdefault((route_key, org_key), []).append(spec)

    def script_responses(
        self,
        route_key: str,
        specs: Sequence[dict[str, Any] | Callable[[RecordedRequest], dict[str, Any]]],
        *,
        org_key: str | None = None,
    ) -> None:
        with self._lock:
            self._queues[(route_key, org_key)] = list(specs)

    def set_default(self, route_key: str, **kwargs: Any) -> None:
        with self._lock:
            self._defaults[route_key] = dict(kwargs)

    def _next_spec(self, req: RecordedRequest) -> dict[str, Any]:
        with self._lock:
            for key in ((req.route_key, req.org_key), (req.route_key, None), ("*", None)):
                q = self._queues.get(key)
                if q:
                    item = q.pop(0)
                    return item(req) if callable(item) else copy.deepcopy(item)
            return copy.deepcopy(self._defaults.get(req.route_key, {}))

    def _record_and_respond(
        self,
        *,
        method: str,
        raw_path: str,
        raw_headers: list[tuple[str, str]],
        raw_body: bytes,
    ) -> tuple[int, dict[str, str], bytes | list[bytes], dict[str, Any]]:
        parsed_url = urllib.parse.urlsplit(raw_path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query, keep_blank_values=True)
        headers_lower = {k.lower(): v for k, v in raw_headers}
        try:
            json_body = json.loads(raw_body.decode("utf-8")) if raw_body else None
        except Exception:
            json_body = None

        route_key, gem_model, is_gem_stream = _classify_upstream_route(method, path, query)
        org_key = _extract_org_key(headers_lower, query)

        with self._lock:
            self._seq += 1
            seq = self._seq
            rec = RecordedRequest(
                method=method,
                path=path,
                raw_path=raw_path,
                query=query,
                headers_lower_and_raw=(headers_lower, list(raw_headers)),
                json_body=json_body,
                raw_body=raw_body,
                route_key=route_key,
                org_key=org_key,
                sequence=seq,
            )
            self.requests.append(rec)

        spec = self._next_spec(rec)
        if spec.get("delay_ms"):
            time.sleep(float(spec["delay_ms"]) / 1000.0)
        if spec.get("close_immediately"):
            return 0, {}, b"", spec

        # Reject duplicate anthropic-version headers on /v1/messages (RC07 guard)
        if route_key == "anthropic":
            av_count = sum(1 for k, _ in raw_headers if k.lower() == "anthropic-version")
            if av_count > 1:
                err = {"type": "error", "error": {"type": "invalid_request_error", "message": "Duplicate anthropic-version header"}}
                return 400, {"Content-Type": "application/json"}, json.dumps(err).encode("utf-8"), spec

        # Gemini body must not contain "stream"
        if route_key == "gemini_v1beta" and isinstance(json_body, Mapping) and "stream" in json_body:
            err = {"error": {"code": 400, "message": "Invalid JSON payload: unknown field 'stream'", "status": "INVALID_ARGUMENT"}}
            return 400, {"Content-Type": "application/json"}, json.dumps(err).encode("utf-8"), spec

        if spec.get("rc11_error"):
            st, err_obj = _build_rc11_error_body(str(spec["rc11_error"]))
            return st, {"Content-Type": "application/json"}, json.dumps(err_obj, ensure_ascii=False).encode("utf-8"), spec

        if spec.get("quota_error"):
            st, err_obj = _build_quota_error_body(str(spec["quota_error"]))
            return st, {"Content-Type": "application/json"}, json.dumps(err_obj, ensure_ascii=False).encode("utf-8"), spec

        if spec.get("status_code") and int(spec["status_code"]) != 200:
            st = int(spec["status_code"])
            if "raw_body" in spec:
                raw_val = spec["raw_body"]
                payload_bytes = raw_val.encode("utf-8") if isinstance(raw_val, str) else bytes(raw_val)
                extra_hdrs = {"Content-Type": "text/plain; charset=utf-8", **dict(spec.get("headers") or {})}
                return st, extra_hdrs, payload_bytes, spec
            err_body = spec.get("json_body") or {"error": {"message": f"Injected HTTP {st}", "type": "upstream_error", "code": str(st)}}
            extra_hdrs = {"Content-Type": "application/json", **dict(spec.get("headers") or {})}
            return st, extra_hdrs, json.dumps(err_body, ensure_ascii=False).encode("utf-8"), spec

        if "sse_chunks" in spec:
            hdrs = {"Content-Type": "text/event-stream; charset=utf-8", **dict(spec.get("headers") or {})}
            return 200, hdrs, list(spec["sse_chunks"]), spec

        if "json_body" in spec:
            hdrs = {"Content-Type": "application/json", **dict(spec.get("headers") or {})}
            return 200, hdrs, json.dumps(spec["json_body"], ensure_ascii=False).encode("utf-8"), spec

        if route_key == "models":
            models = list(spec.get("models") or self.models)
            if path == "/v1beta/models":
                body = {"models": [{"name": f"models/{m}"} for m in models]}
            else:
                body = {"object": "list", "data": [{"id": m, "object": "model"} for m in models]}
            return 200, {"Content-Type": "application/json"}, json.dumps(body).encode("utf-8"), spec
        if route_key == "openai":
            st, hdrs, payload = _build_openai_chat_response(rec, spec)
            return st, {**hdrs, **dict(spec.get("headers") or {})}, payload, spec
        if route_key == "openai_responses":
            st, hdrs, payload = _build_openai_responses_response(rec, spec)
            return st, {**hdrs, **dict(spec.get("headers") or {})}, payload, spec
        if route_key == "anthropic":
            st, hdrs, payload = _build_anthropic_response(rec, spec)
            return st, {**hdrs, **dict(spec.get("headers") or {})}, payload, spec
        if route_key == "gemini_v1beta":
            st, hdrs, payload = _build_gemini_response(rec, gem_model, is_gem_stream, spec)
            return st, {**hdrs, **dict(spec.get("headers") or {})}, payload, spec
        if route_key == "images":
            req_b = json_body if isinstance(json_body, Mapping) else {}
            img_body = {
                "created": 1700000000,
                "model": req_b.get("model", "gpt-image-1"),
                "data": [{"url": "https://example.com/mock-image.png", "revised_prompt": req_b.get("prompt", "")}],
            }
            return 200, {"Content-Type": "application/json"}, json.dumps(img_body).encode("utf-8"), spec
        if route_key == "videos":
            req_b = json_body if isinstance(json_body, Mapping) else {}
            vid_body = {
                "id": f"vid_mock_{seq}",
                "object": "video",
                "status": "completed",
                "model": req_b.get("model", "sora-2"),
                "data": [{"url": "https://example.com/mock-video.mp4"}],
            }
            return 200, {"Content-Type": "application/json"}, json.dumps(vid_body).encode("utf-8"), spec

        return 404, {"Content-Type": "application/json"}, json.dumps({"error": {"message": f"Unknown route: {path}"}}).encode("utf-8"), spec


def _make_handler(ctrl: MockUpstreamController):
    class _Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            _ = (format, args)

        def _handle(self, method: str) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            raw_body = self.rfile.read(length) if length > 0 else b""
            raw_headers = list(self.headers.items())
            status, hdrs, payload, _spec = ctrl._record_and_respond(
                method=method,
                raw_path=self.path,
                raw_headers=raw_headers,
                raw_body=raw_body,
            )
            if status == 0:
                self.close_connection = True
                return
            self.send_response(status)
            for k, v in hdrs.items():
                self.send_header(k, v)
            if isinstance(payload, list):
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                for chunk in payload:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                self.close_connection = True
            else:
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                self.wfile.flush()

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._handle("POST")

    return _Handler


@pytest.fixture
def mock_upstream() -> MockUpstreamController:
    """Start a local loopback multi-protocol mock upstream HTTP server."""
    ctrl = MockUpstreamController()
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(ctrl))
    ctrl.server = server
    ctrl.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield ctrl
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)


# ---------------------------------------------------------------------------
# FastAPI TestClient & Live Uvicorn Daemon Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def app_client(isolated_env: IsolatedEnv):
    """Lazily import `app.main` inside fixture and yield `TestClient` with lifespan."""
    _ = isolated_env
    from fastapi.testclient import TestClient
    import app.main as app_mod

    app_obj = app_mod.create_app() if hasattr(app_mod, "create_app") else importlib.reload(app_mod).app
    with TestClient(app_obj) as client:
        client.headers["Origin"] = "http://127.0.0.1:8000"
        yield client


@contextlib.contextmanager
def open_fresh_app_client(isolated_env: IsolatedEnv):
    """Open a fresh TestClient against `isolated_env` to simulate app restart."""
    _ = isolated_env
    from fastapi.testclient import TestClient
    import app.main as app_mod

    app_obj = app_mod.create_app() if hasattr(app_mod, "create_app") else importlib.reload(app_mod).app
    with TestClient(app_obj) as client:
        client.headers["Origin"] = "http://127.0.0.1:8000"
        yield client


@contextlib.contextmanager
def open_live_daemon_process(
    isolated_env: IsolatedEnv,
    *,
    monkeypatch: pytest.MonkeyPatch | None = None,
    log_name: str = "live_daemon_uvicorn.log",
):
    """Spawn a real uvicorn daemon subprocess against `isolated_env` and yield `(base_url, port)`."""
    port = _find_free_port()
    if monkeypatch is not None:
        monkeypatch.setenv("NH_ROUTER_HOST", "127.0.0.1")
        monkeypatch.setenv("NH_ROUTER_PORT", str(port))

    env = dict(os.environ)
    env.update(isolated_env.env)
    env["NH_ROUTER_HOST"] = "127.0.0.1"
    env["NH_ROUTER_PORT"] = str(port)

    uvicorn_log_path = isolated_env.tmp_path / log_name
    proc: subprocess.Popen[str] | None = None
    uvicorn_log_fp: Any = None
    base_url = f"http://127.0.0.1:{port}"
    try:
        uvicorn_log_fp = uvicorn_log_path.open("w", encoding="utf-8")
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=uvicorn_log_fp,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.monotonic() + 45.0
        healthy = False
        with httpx.Client(trust_env=False, timeout=2.0) as hc:
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    proc.wait(timeout=2)
                    uvicorn_log_fp.flush()
                    log_txt = uvicorn_log_path.read_text(encoding="utf-8", errors="replace") if uvicorn_log_path.is_file() else ""
                    raise RuntimeError(f"uvicorn exited early ({proc.returncode}): log={log_txt}")
                try:
                    resp = hc.get(f"{base_url}/health")
                    if resp.status_code == 200:
                        healthy = True
                        break
                except Exception:
                    pass
                time.sleep(0.1)

        if not healthy:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            uvicorn_log_fp.flush()
            log_txt = uvicorn_log_path.read_text(encoding="utf-8", errors="replace") if uvicorn_log_path.is_file() else ""
            raise RuntimeError(
                f"uvicorn failed to become healthy on {base_url} within 45.0s: "
                f"log={log_txt}"
            )

        if not isolated_env.daemon_file.exists():
            isolated_env.daemon_file.write_text(
                json.dumps({"host": "127.0.0.1", "port": port, "pid": proc.pid}),
                encoding="utf-8",
            )

        yield base_url, port
    finally:
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
        if uvicorn_log_fp is not None:
            uvicorn_log_fp.close()
        isolated_env.daemon_file.unlink(missing_ok=True)


@pytest.fixture
def live_daemon(isolated_env: IsolatedEnv, monkeypatch: pytest.MonkeyPatch):
    """Spawn a real uvicorn daemon on a free 127.0.0.1 port for SSE/Dual-Mode/UI tests."""
    with open_live_daemon_process(isolated_env, monkeypatch=monkeypatch) as daemon_info:
        yield daemon_info


# ---------------------------------------------------------------------------
# Opaque-Box Seeding Helpers (HTTP & CLI)
# ---------------------------------------------------------------------------


def extract_id(payload: Mapping[str, Any], *nested_keys: str) -> str:
    """Extract entity id from either flat `{id}` or nested `{key: {id}}` responses."""
    if isinstance(payload.get("id"), str) and payload["id"]:
        return payload["id"]
    for nk in nested_keys:
        sub = payload.get(nk)
        if isinstance(sub, Mapping) and isinstance(sub.get("id"), str) and sub["id"]:
            return sub["id"]
    raise AssertionError(f"Expected id in payload keys={nested_keys}: {payload}")


def seed_provider_http(
    client: Any,
    *,
    name: str,
    prefix: str,
    base_url: str,
    protocol: str = "openai",
    auth_mode: str = "api_key",
    billing_mode: str = "topup",
    provider_id: str | None = None,
    protocol_capabilities: Mapping[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": name,
        "prefix": prefix,
        "base_url": base_url,
        "protocol": protocol,
        "auth_mode": auth_mode,
        "billing_mode": billing_mode,
        **extra,
    }
    if provider_id:
        body["id"] = provider_id
    if protocol_capabilities is not None:
        body["protocol_capabilities_json"] = dict(protocol_capabilities)
    resp = client.post("/api/providers", json=body)
    assert resp.status_code in (200, 201), f"seed_provider_http failed: {resp.status_code} {resp.text}"
    return resp.json()


def seed_leg_http(
    client: Any,
    *,
    provider_id: str,
    model_id: str,
    name: str | None = None,
    leg_id: str | None = None,
    max_context: int = 200000,
    capabilities: Mapping[str, Any] | None = None,
    protocol_capabilities: Mapping[str, Any] | None = None,
    pricing: Mapping[str, Any] | None = None,
    time_windows_json: Sequence[Mapping[str, Any]] | None = None,
    time_windows: Sequence[Mapping[str, Any]] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "provider_id": provider_id,
        "name": name or model_id,
        "model_id": model_id,
        "max_context": max_context,
        **extra,
    }
    if leg_id:
        body["id"] = leg_id
    if capabilities is not None:
        body["capabilities_json"] = dict(capabilities)
    if protocol_capabilities is not None:
        body["protocol_capabilities_json"] = dict(protocol_capabilities)
    if pricing is not None:
        body["pricing_json"] = dict(pricing)
    resolved_time_windows = time_windows_json if time_windows_json is not None else time_windows
    if resolved_time_windows is not None:
        body["time_windows_json"] = [dict(w) for w in resolved_time_windows]
    resp = client.post("/api/legs", json=body)
    assert resp.status_code in (200, 201), f"seed_leg_http failed: {resp.status_code} {resp.text}"
    return resp.json()


def seed_key_http(
    client: Any,
    *,
    leg_id: str,
    secret: str = "sk-e2e-upstream-secret-1234",
    label: str = "Primary",
    cred_type: str = "api_key",
    status: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    body: dict[str, Any] = {"cred_type": cred_type, "label": label, "secret": secret, **extra}
    if status is not None:
        body["status"] = status
    resp = client.post(
        f"/api/legs/{leg_id}/keys",
        json=body,
    )
    assert resp.status_code in (200, 201), f"seed_key_http failed: {resp.status_code} {resp.text}"
    return resp.json()


def seed_client_http(
    client: Any,
    *,
    name: str,
    text_tool_template: str,
) -> dict[str, Any]:
    resp = client.post("/api/clients", json={"name": name, "text_tool_template": text_tool_template})
    assert resp.status_code in (200, 201), f"seed_client_http failed: {resp.status_code} {resp.text}"
    data = resp.json()
    if "token" not in data:
        # Fallback lookup via GET /api/clients
        clist = client.get("/api/clients").json()["clients"]
        matched = next((c for c in clist if c["name"] == name), None)
        assert matched is not None, f"Created client {name!r} not found in /api/clients"
        return matched
    return data


def commit_routing_ops_http(
    client: Any,
    *,
    ops: Sequence[tuple[str, dict[str, Any]]],
    summary: str = "E2E seed routing",
) -> dict[str, Any]:
    state = client.get("/api/routing/state")
    assert state.status_code == 200, state.text
    base_version = state.json()["version"]
    draft_resp = client.post("/api/routing/drafts", json={"base_version": base_version})
    assert draft_resp.status_code in (200, 201), draft_resp.text
    draft = draft_resp.json()
    draft_id = draft["draft_id"]
    draft_rev = draft["draft_revision"]
    for tool, args in ops:
        op_resp = client.post(f"/api/routing/drafts/{draft_id}/ops", json={"tool": tool, "args": args})
        assert op_resp.status_code == 200, f"op {tool} failed: {op_resp.status_code} {op_resp.text}"
        draft_rev = op_resp.json().get("draft_revision", draft_rev + 1)
    val_resp = client.post(f"/api/routing/drafts/{draft_id}/validate", json={})
    assert val_resp.status_code == 200, val_resp.text
    val = val_resp.json()
    assert val.get("valid") is True, f"Validation failed: {val}"
    com_resp = client.post(
        f"/api/routing/drafts/{draft_id}/commit",
        json={"base_version": base_version, "draft_revision": draft_rev, "summary": summary},
    )
    assert com_resp.status_code == 200, f"Commit failed: {com_resp.status_code} {com_resp.text}"
    return com_resp.json()


def seed_proxy_route_http(
    client: Any,
    mock_upstream: MockUpstreamController,
    *,
    provider_protocol: str = "openai",
    provider_name: str | None = None,
    model_id: str = "gpt-5",
    client_name: str = "E2E Client",
    template_name: str = "E2E Route",
    secret: str = "sk-e2e-upstream-1234",
    protocol_capabilities: Mapping[str, Any] | None = None,
    leg_capabilities: Mapping[str, Any] | None = None,
    assign_slots: Sequence[str] = ("TEXT_TOOL",),
) -> dict[str, Any]:
    """Opaque-box helper seeding provider + leg + key + template + client ready for proxy calls."""
    prov_resp = seed_provider_http(
        client,
        name=provider_name or f"Prov-{provider_protocol}-{next(_SEED_COUNTER)}",
        prefix="P",
        base_url=mock_upstream.base_url,
        protocol=provider_protocol,
        protocol_capabilities=protocol_capabilities,
    )
    provider_id = extract_id(prov_resp, "provider")
    leg_resp = seed_leg_http(
        client,
        provider_id=provider_id,
        model_id=model_id,
        name=f"Leg-{model_id}",
        capabilities=leg_capabilities,
        protocol_capabilities=protocol_capabilities,
    )
    leg_id = extract_id(leg_resp, "leg")
    key_resp = seed_key_http(client, leg_id=leg_id, secret=secret, label="Primary")
    cred_id = extract_id(key_resp, "credential", "key")

    state = client.get("/api/routing/state").json()
    base_ver = state["version"]
    draft = client.post("/api/routing/drafts", json={"base_version": base_ver}).json()
    draft_id = draft["draft_id"]

    ct_resp = client.post(
        f"/api/routing/drafts/{draft_id}/ops",
        json={"tool": "create_template", "args": {"name": template_name}},
    )
    assert ct_resp.status_code == 200, ct_resp.text
    ct_data = ct_resp.json()
    template_id = ct_data.get("template_id") or ct_data["template"]["id"]

    add_resp = client.post(
        f"/api/routing/drafts/{draft_id}/ops",
        json={"tool": "add_leg", "args": {"template_id": template_id, "leg_id": leg_id}},
    )
    assert add_resp.status_code == 200, add_resp.text
    draft_rev = add_resp.json()["draft_revision"]

    val_resp = client.post(f"/api/routing/drafts/{draft_id}/validate", json={})
    assert val_resp.status_code == 200 and val_resp.json().get("valid") is True, val_resp.text
    com_resp = client.post(
        f"/api/routing/drafts/{draft_id}/commit",
        json={"base_version": base_ver, "draft_revision": draft_rev, "summary": f"Create {template_name}"},
    )
    assert com_resp.status_code == 200, com_resp.text

    c_data = seed_client_http(client, name=client_name, text_tool_template=template_id)
    extra_slots = [s for s in assign_slots if s != "TEXT_TOOL"]
    if extra_slots:
        commit_routing_ops_http(
            client,
            ops=[
                ("assign_template", {"client_id": c_data["id"], "type": slot, "template": template_id})
                for slot in extra_slots
            ],
            summary=f"Assign extra slots {extra_slots}",
        )

    return {
        "provider_id": provider_id,
        "leg_id": leg_id,
        "cred_id": cred_id,
        "template_id": template_id,
        "client_id": c_data["id"],
        "client_token": c_data["token"],
        "client_name": client_name,
        "secret": secret,
    }


def assert_cli_envelope(
    code: int,
    payload: dict[str, Any] | None,
    stdout: str,
    stderr: str,
    *,
    expected_ok: bool = True,
    expected_exit: int | tuple[int, ...] | None = None,
) -> dict[str, Any]:
    """Assert standard `nhctl --json` envelope structure and exit code."""
    assert payload is not None, f"Expected JSON envelope, got code={code} stdout={stdout!r} stderr={stderr!r}"
    for key in ("ok", "command", "data", "error", "next_suggested_commands"):
        assert key in payload, f"Missing envelope key {key!r} in {payload}"
    assert isinstance(payload["next_suggested_commands"], list)
    if expected_exit is not None:
        allowed = (expected_exit,) if isinstance(expected_exit, int) else tuple(expected_exit)
        assert code in allowed, f"Expected exit {allowed}, got {code}: payload={payload} stderr={stderr!r}"
    if expected_ok:
        if expected_exit is None:
            assert code == 0, f"Expected exit 0, got {code}: payload={payload} stderr={stderr!r}"
        assert payload["ok"] is True, payload
        assert payload["error"] is None, payload
    else:
        if expected_exit is None:
            assert code != 0, f"Expected non-zero exit, got 0: payload={payload}"
        assert payload["ok"] is False, payload
        assert isinstance(payload["error"], dict) and payload["error"].get("code"), payload
    return payload


def reload_app_snapshot(client: Any, isolated_env: IsolatedEnv) -> dict[str, Any]:
    """Refresh `app_client`'s RAM RoutingSnapshot after out-of-band CLI mutations."""
    resp = client.post(
        "/api/internal/reload-snapshot",
        headers={"X-Daemon-Token": isolated_env.daemon_token},
        json={},
    )
    assert resp.status_code == 200, f"reload_app_snapshot failed: {resp.status_code} {resp.text}"
    return resp.json()


def send_chat_proxy_http(
    client: Any,
    token: str,
    *,
    prompt: str = "hi",
    model: str = "gpt-5",
    session_id: str | None = None,
    turn_id: str | None = None,
    user_agent: str | None = None,
    omit_user_agent: bool = False,
    extra_headers: Mapping[str, str] | None = None,
    stream: bool = False,
    path: str = "/v1/chat/completions",
) -> Any:
    """Send an OpenAI-compatible chat request via proxy with optional session/turn/UA headers."""
    headers: dict[str, str] = {"Authorization": f"Bearer {token}"}
    if session_id is not None:
        headers["X-Session-Id"] = session_id
    if turn_id is not None:
        headers["X-Turn-Id"] = turn_id
    if user_agent is not None:
        headers["User-Agent"] = user_agent
    if extra_headers:
        headers.update(dict(extra_headers))

    body: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": stream,
    }
    saved_ua: str | None = None
    had_ua = False
    if omit_user_agent and hasattr(client, "headers"):
        for k in list(client.headers.keys()):
            if k.lower() == "user-agent":
                had_ua = True
                saved_ua = client.headers.pop(k)
                break
    try:
        return client.post(path, headers=headers, json=body)
    finally:
        if had_ua and saved_ua is not None and hasattr(client, "headers"):
            client.headers["user-agent"] = saved_ua
