"""Request-scoped issuer binding for native Responses ciphertext."""
import copy

import pytest

from app.atoms.L3_protocol_bridge.issuer_fence import IssuerFence


@pytest.mark.parametrize("kind", ["reasoning", "compaction"])
def test_native_ciphertext_binds_once_and_preserves_payload(kind):
    payload = {"input": [{"type": "message"}, {"type": kind, "encrypted_content": "synthetic"}]}
    original = copy.deepcopy(payload)
    fence = IssuerFence(payload)
    assert fence.restricted
    assert not fence.allow("") and not fence.allow("  ")
    assert fence.allow("leg:key")
    assert not fence.allow("leg:secondary") and not fence.allow("backup:key")
    assert fence.allow("leg:key")
    assert payload == original
    assert IssuerFence(payload).allow("backup:key")


def test_exact_shared_scope_includes_organization():
    fence = IssuerFence({"input": [{"encrypted_content": "synthetic"}]})
    assert fence.allow("provider:shared@orgA")
    assert not fence.allow("provider:shared@orgB")
    assert not fence.allow("provider:shared")
    assert fence.allow("provider:shared@orgA")


@pytest.mark.parametrize("payload", [
    {"messages": [{"role": "assistant", "content": "encrypted_content"}]},
    {"include": ["reasoning.encrypted_content"], "input": "encrypted_content"},
    {"input": [None, {"encrypted_content": ""}, {"encrypted_content": None}]},
    {"input": [{"type": "function_call_output", "output": [{"encrypted_content": "ordinary value"}]}]},
    {"input": [{"type": "function_call", "id": "fc_same", "call_id": "call_original"}]},
])
def test_ordinary_request_allows_independent_fallback(payload):
    fence = IssuerFence(payload)
    assert not fence.restricted
    assert fence.allow("leg:key") and fence.allow("other:key")


@pytest.mark.parametrize("payload", [
    {"input": "continue", "previous_response_id": "resp_1"},
    {"input": "continue", "conversation": {"id": "conv_1"}},
    {"input": [{"type": "item_reference", "id": "msg_1"}]},
    {"input": [{"role": "user", "content": [{"type": "input_file", "encrypted_content": "cipher"}]}]},
    {"input": [{"type": "additional_tools", "config": {"items": [{"encrypted_content": "cipher"}]}}]},
    {"input": [{"type": "function_call_output", "output": [{"type": "input_file", "encrypted_content": "cipher"}]}]},
    {"input": [{"type": "message", "content": [{"type": "input_image", "file_id": "file_1"}]}]},
])
def test_stateful_or_nested_references_cannot_cross_issuer(payload):
    original = copy.deepcopy(payload)
    fence = IssuerFence(payload)
    assert fence.restricted and not fence.allow("")
    assert fence.allow("provider:shared@one") and not fence.allow("provider:shared@two")
    assert fence.allow("provider:shared@one")
    assert payload == original
