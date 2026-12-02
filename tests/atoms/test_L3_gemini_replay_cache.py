"""Unit tests for L3_protocol_bridge/gemini_replay_cache."""
from __future__ import annotations

import base64
import gzip
import json

from app.atoms.L3_protocol_bridge.gemini_replay_cache import (
    PLACEHOLDER_THOUGHT_SIGNATURE,
    GeminiReplayCache,
    ensure_gemini_wire_thought_signature,
    estimate_gemini_count_tokens,
    get_default_replay_cache,
    is_byom_synthetic_thought_signature,
    is_placeholder_thought_signature,
    sanitize_cloudcode_request_body,
    split_model_effort,
)


def test_split_model_effort_and_thought_signature_guards() -> None:
    assert split_model_effort("gpt-5-codex@high") == ("gpt-5-codex", "high")
    assert split_model_effort("qwen4-max@LOW") == ("qwen4-max", "low")
    assert split_model_effort("gemini-2.5-pro") == ("gemini-2.5-pro", "")
    assert split_model_effort("user@domain.com") == ("user@domain.com", "")

    assert is_placeholder_thought_signature("") is True
    assert is_placeholder_thought_signature(PLACEHOLDER_THOUGHT_SIGNATURE) is True
    assert is_placeholder_thought_signature("skip_thought_signature_validator") is True

    syn = base64.b64encode(b"agy-openai-reasoning-v1:opaque-blob").decode("ascii")
    assert is_byom_synthetic_thought_signature(syn) is True
    assert ensure_gemini_wire_thought_signature(syn) == PLACEHOLDER_THOUGHT_SIGNATURE
    assert ensure_gemini_wire_thought_signature("not-base64!") == PLACEHOLDER_THOUGHT_SIGNATURE

    native = base64.b64encode(b"native-google-signature-bytes").decode("ascii")
    assert is_byom_synthetic_thought_signature(native) is False
    assert ensure_gemini_wire_thought_signature(native) == native


def test_sanitize_cloudcode_request_body_strips_only_legacy_synthetic_and_fails_open() -> None:
    syn = base64.b64encode(b"agy-anthropic-sig-v1:secret").decode("ascii")
    native = base64.b64encode(b"native-sig-123").decode("ascii")
    doc = {
        "contents": [
            {
                "role": "model",
                "parts": [
                    {"thought": True, "text": "t", "thoughtSignature": syn},
                    {"functionCall": {"name": "read", "args": {}}, "thoughtSignature": syn},
                    {"functionCall": {"name": "write", "args": {}}, "thoughtSignature": native},
                ],
            }
        ]
    }
    raw_gz = gzip.compress(json.dumps(doc).encode("utf-8"))
    out, stripped, modified = sanitize_cloudcode_request_body(raw_gz, "gzip")
    assert (stripped, modified) == (True, True)
    parsed = json.loads(out.decode("utf-8"))
    parts = parsed["contents"][0]["parts"]
    assert "thoughtSignature" not in parts[0]
    assert parts[1]["thoughtSignature"] == PLACEHOLDER_THOUGHT_SIGNATURE
    assert parts[2]["thoughtSignature"] == native

    bad = b"{corrupt"
    assert sanitize_cloudcode_request_body(bad, "gzip") == (bad, False, False)
    assert sanitize_cloudcode_request_body(b'{"contents":[]}', "") == (b'{"contents":[]}', False, False)


def test_replay_cache_lru_ttl_and_count_tokens() -> None:
    cache = GeminiReplayCache(max_entries=2, max_bytes=4096, ttl_s=10.0)
    cache.put("k1", b"aaa", now=1.0)
    cache.put("k2", b"bbb", now=2.0)
    assert cache.get("k1", now=3.0) == b"aaa"
    cache.put("k3", b"ccc", now=4.0)
    assert cache.get("k2", now=5.0) is None
    assert cache.get("k1", now=5.0) == b"aaa"
    assert cache.get("k1", now=20.0) is None
    assert get_default_replay_cache() is not None

    toks = estimate_gemini_count_tokens({
        "systemInstruction": {"parts": [{"text": "abcd"}]},
        "contents": [{"role": "user", "parts": [{"text": "12345678"}, {"inlineData": {"mimeType": "image/png", "data": "x"}}]}],
    })
    assert toks == 261
