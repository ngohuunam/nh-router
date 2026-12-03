"""Opt-in JSON gateway compatibility through the existing router/SDK boundary.

Official Chat Completions remains the default. These are isolated synthetic
responses; no live provider calls or secret material are used.
"""
from copy import deepcopy

import pytest
from protocol_bridge import InvalidProtocolPayloadError

from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    resolve_client_capabilities, resolve_leg_capabilities, validate_protocol_capabilities,
)
from app.atoms.L3_protocol_bridge.stream_sse_consumer import translate_non_stream_response


def _body():
    return {
        "id": "chatcmpl-fixture", "object": "chat.completion", "model": "fixture-model",
        "choices": [{"index": 0, "message": {
            "role": "assistant", "content": "ok",
            "tool_calls": [{"id": "call-fixture", "type": "function", "function": {
                "name": "inspect", "arguments": '{"path":"sample"}',
            }}],
        }, "finish_reason": "tool_calls"}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 7, "total_tokens": 107,
                  "prompt_tokens_details": {"cached_tokens": 80}},
    }


def _translate(body, enabled, client_proto):
    caps = {"chat_response_envelope": "data"} if enabled else {}
    validate_protocol_capabilities(caps, base_protocol="openai")
    resolved = resolve_leg_capabilities(
        {"id": "provider-fixture", "protocol": "openai"},
        {"id": "leg-fixture", "model_id": "fixture-model", "protocol_capabilities": caps},
        strict_config=True,
    )
    return translate_non_stream_response(
        body, up_proto="openai", src_proto=client_proto, target_model="fixture-model",
        issuer_id="leg-fixture:key-fixture", session_id="fixture-session", sidecar=None,
        unalias_tools=None, dst_caps=resolved.capabilities,
        client_caps=resolve_client_capabilities(client_proto),
    )


@pytest.mark.parametrize("client_proto", ["openai", "openai_responses", "anthropic", "gemini_v1beta"])
def test_opt_in_envelope_preserves_router_usage_and_response(client_proto):
    wrapped = {"success": True, "data": _body()}
    original = deepcopy(wrapped)
    out, usage, _ = _translate(wrapped, True, client_proto)
    expected, expected_usage, _ = _translate(_body(), False, client_proto)
    assert out == expected
    assert usage == expected_usage
    assert usage.input_tokens == 100
    assert usage.cached_tokens == 80
    assert usage.output_tokens == 7
    assert usage.total_tokens == 107
    assert wrapped == original


def test_envelope_default_off_and_other_leg_isolated():
    wrapped = {"success": True, "data": _body()}
    with pytest.raises(InvalidProtocolPayloadError) as exc:
        _translate(wrapped, False, "openai_responses")
    assert exc.value.code == "missing_choices"
    _translate(wrapped, True, "openai_responses")
    with pytest.raises(InvalidProtocolPayloadError):
        _translate(wrapped, False, "openai_responses")


def test_standard_response_identical_even_with_opt_in():
    body = _body()
    body["data"] = {"unrelated": True}
    before = deepcopy(body)
    enabled = _translate(body, True, "openai_responses")
    default = _translate(body, False, "openai_responses")
    assert enabled == default
    assert body == before


def test_cli_persists_capability_for_one_leg_only(monkeypatch, tmp_path):
    import importlib
    from app.atoms.L4a_cli.cli_runtime import run_cli

    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "isolated-catalog.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "isolated-envelope-test-key")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    for module_name in ("cli_catalog_legs_keys", "cli_catalog_providers"):
        module = importlib.import_module(f"app.atoms.L4a_cli.{module_name}.atom")
        monkeypatch.setattr(module, "notify_daemon_reload", lambda: {"daemon_synced": False})

    def cli(*args):
        code, result = run_cli([*args, "--json"], emit=False)
        assert code == 0, result
        return result["data"]

    provider = cli("provider", "add", "--name", "Fixture", "--prefix", "FIX",
                   "--base-url", "https://example.com/v1", "--protocol", "openai")["provider"]
    for leg_id in ("FIX-1", "FIX-2"):
        cli("leg", "add", "--id", leg_id, "--provider", provider["id"], "--model", "fixture-model")
    cli("leg", "update", "FIX-1", "--protocol-caps-json", '{"chat_response_envelope":"data"}')
    legs = {leg["id"]: leg for leg in cli("leg", "list")["legs"]}
    assert legs["FIX-1"]["protocol_capabilities"]["chat_response_envelope"] == "data"
    assert legs["FIX-2"]["protocol_capabilities"] == {}
    cli("leg", "update", "FIX-1", "--protocol-caps-json", "{}")
    legs = {leg["id"]: leg for leg in cli("leg", "list")["legs"]}
    assert legs["FIX-1"]["protocol_capabilities"] == {}


def test_standard_chat_accounting_with_legacy_sdk_capabilities(monkeypatch):
    import importlib

    module = importlib.import_module("app.atoms.L3_protocol_bridge.stream_sse_consumer.atom")
    modern_caps = resolve_client_capabilities("openai")
    real_translate = module.translate_response

    class LegacyCapabilities:
        def __getattr__(self, name):
            if name == "chat_response_envelope":
                raise AttributeError(name)
            return getattr(modern_caps, name)

    legacy_caps = LegacyCapabilities()

    def legacy_translate(*args, **kwargs):
        assert kwargs["capabilities"] is legacy_caps
        # The installed SDK is newer; emulate its old boundary without changing accounting.
        kwargs["capabilities"] = modern_caps
        return real_translate(*args, **kwargs)

    monkeypatch.setattr(module, "translate_response", legacy_translate)
    out, usage, _ = translate_non_stream_response(
        _body(), up_proto="openai", src_proto="openai", target_model="fixture-model",
        issuer_id="fixture:key", session_id="fixture", sidecar=None, unalias_tools=None,
        dst_caps=legacy_caps, client_caps=modern_caps,
    )
    assert out["choices"][0]["message"]["content"] == "ok"
    assert (usage.input_tokens, usage.cached_tokens, usage.output_tokens) == (100, 80, 7)


@pytest.mark.parametrize("success", [False, None, 1, "true"])
def test_invalid_envelope_does_not_become_success(success):
    with pytest.raises(InvalidProtocolPayloadError):
        _translate({"success": success, "data": _body()}, True, "openai_responses")
