"""Unit tests for L3_protocol_bridge/bridge_client_pool (Atom #23)."""
from __future__ import annotations

import asyncio, threading, time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from protocol_bridge import CapabilityViolationError, DiagnosticWarning, InMemoryLRUSidecar

from app.atoms.L1_persistence.snapshot_ram_cache import SnapshotLeg, SnapshotProvider
from app.atoms.L3_protocol_bridge.bridge_client_pool import (
    BridgeClientPool,
    BridgePoolConfig,
    SIDECAR_DEFAULT_TTL_S,
    SIDECAR_MAX_ENTRIES,
    SIDECAR_MAX_TOTAL_BYTES,
    atom as pool_atom,
    close_bridge_pool,
    get_async_http_client,
    get_protocol_sidecar,
    init_bridge_pool,
    make_catalog_caps_validator,
    normalize_provider_protocol,
    parse_protocol_capabilities_layer,
    reset_bridge_pool,
    resolve_client_capabilities,
    resolve_leg_capabilities,
    validate_protocol_capabilities,
    warmup_bridge_pool,
)


def _sample_provider(**overrides: object) -> SnapshotProvider:
    base: dict[str, object] = {
        "id": "prov_1",
        "name": "Prov 1",
        "prefix": "p1",
        "base_url": "https://api.example.com/v1",
        "protocol": "openai",
        "auth_mode": "api_key",
        "billing_mode": "topup",
        "status": "active",
        "balance_api_path": "",
        "poll_interval_sec": 300,
        "last_balance_vnd": 0.0,
        "quota_unit": "",
        "quota_limit": 0.0,
        "reset_day": 1,
        "quota_exhausted_until": 0.0,
        "protocol_capabilities": {},
        "extra": {},
    }
    base.update(overrides)
    return SnapshotProvider(**base)  # type: ignore[arg-type]


def _sample_leg(**overrides: object) -> SnapshotLeg:
    base: dict[str, object] = {
        "id": "leg_1",
        "provider_id": "prov_1",
        "name": "Leg 1",
        "model_id": "gpt-4o",
        "enabled": True,
        "entity_revision": 1,
        "key_generation": 1,
        "max_context": 128000,
        "allow_context_up_to": 128000,
        "max_output": 8192,
        "allow_output_up_to": 8192,
        "capabilities": {},
        "catalog_capabilities": {},
        "protocol_capabilities": {},
        "time_windows": (),
        "error_script_preset": "standard",
        "error_script": {},
        "pricing": {},
        "credentials": (),
    }
    base.update(overrides)
    return SnapshotLeg(**base)  # type: ignore[arg-type]


def test_sidecar_singleton_rc10_defaults_and_thread_safety() -> None:
    reset_bridge_pool(reset_sidecar=True)
    s1 = get_protocol_sidecar()
    s2 = get_protocol_sidecar()
    assert isinstance(s1, InMemoryLRUSidecar)
    assert s1 is s2
    assert SIDECAR_MAX_ENTRIES == 4096
    assert SIDECAR_MAX_TOTAL_BYTES == 64 * 1024 * 1024
    assert SIDECAR_DEFAULT_TTL_S == 3600.0
    assert s1._max_entries == 4096
    assert s1._max_total_bytes == 67_108_864
    assert s1._default_ttl_s == 3600.0

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(lambda _: get_protocol_sidecar(), range(12)))
    assert all(item is s1 for item in results)

    s1.set_bytes("pb:sc:sess_keep:leg_1:cred_1:rs_1", b"enc_abc")
    reset_bridge_pool(reset_sidecar=False)
    assert get_protocol_sidecar() is s1
    assert s1.get_bytes("pb:sc:sess_keep:leg_1:cred_1:rs_1") == b"enc_abc"

    reset_bridge_pool(reset_sidecar=True)
    s3 = get_protocol_sidecar()
    assert s3 is not s1
    assert s3.get_bytes("pb:sc:sess_keep:leg_1:cred_1:rs_1") is None


async def test_async_http_client_pool_config_reuse_and_lifecycle() -> None:
    seen_urls: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    reset_bridge_pool(reset_sidecar=True)
    init_bridge_pool(
        BridgePoolConfig(connect_timeout_s=5.0, read_timeout_s=45.0),
        transport=httpx.MockTransport(_handler),
        reset_sidecar=True,
    )
    c1 = get_async_http_client()
    c2 = get_async_http_client()
    assert c1 is c2
    assert c1.follow_redirects is False
    assert c1._trust_env is False
    assert c1.timeout.connect == 5.0
    assert c1.timeout.read == 45.0

    resp = await c1.get("https://example.test/v1/models")
    assert resp.status_code == 200
    assert seen_urls == ["https://example.test/v1/models"]

    await close_bridge_pool(reset_sidecar=False)
    assert c1.is_closed is True

    c3 = get_async_http_client()
    assert c3 is not c1
    assert c3.is_closed is False
    await close_bridge_pool(reset_sidecar=True)


async def test_async_http_client_survives_new_event_loop() -> None:
    client = get_async_http_client()
    assert client.is_closed is False
    assert client.follow_redirects is False
    await close_bridge_pool(reset_sidecar=True)


def test_protocol_alias_mapping_and_origin_override() -> None:
    assert normalize_provider_protocol("gemini") == "gemini_v1beta"
    assert normalize_provider_protocol("other") == "openai"
    assert normalize_provider_protocol("other", {"origin_protocol": "anthropic"}) == "anthropic"
    assert normalize_provider_protocol("other", '{"default_protocol": "openai_responses"}') == "openai_responses"
    for p in ("openai", "anthropic", "openai_responses", "gemini_v1beta"):
        assert normalize_provider_protocol(p) == p

    for bad in ("bedrock", "", "   "):
        with pytest.raises(CapabilityViolationError) as exc_info:
            normalize_provider_protocol(bad)
        assert exc_info.value.code == "unsupported_protocol"

    with pytest.raises(CapabilityViolationError) as exc_info2:
        normalize_provider_protocol("other", {"origin_protocol": "bad_proto"})
    assert exc_info2.value.code == "unsupported_protocol"


def test_n_tier_resolve_capabilities_and_protocol_scoped_reset() -> None:
    prov = _sample_provider(
        protocol="other",
        protocol_capabilities={
            "origin_protocol": "openai_responses",
            "supported_efforts": ["minimal", "low", "medium", "high"],
            "supports_sampling_params": True,
            "reserved_tool_names": ["web_search"],
        },
    )
    leg = _sample_leg(
        model_id="claude-sonnet-4-5",
        protocol_capabilities={
            "origin_protocol": "anthropic",
            "thinking_api_style": "anthropic_adaptive",
            "models": {
                "claude-sonnet-4-5": {"default_effort": "high"},
            },
        },
    )
    resolved = resolve_leg_capabilities(prov, leg)
    assert resolved.up_proto == "anthropic"
    assert resolved.capabilities.origin_protocol == "anthropic"
    assert "minimal" not in resolved.capabilities.supported_efforts
    assert resolved.capabilities.supports_sampling_params is False
    assert resolved.capabilities.reserved_tool_names == ()
    assert resolved.capabilities.default_effort == "high"

    # Also verify dict inputs
    resolved_dict = resolve_leg_capabilities(
        {"protocol": "gemini", "protocol_capabilities_json": '{"default_effort": "medium"}'},
        {"model_id": "gemini-2.5-pro", "protocol_capabilities_json": "{}"},
    )
    assert resolved_dict.up_proto == "gemini_v1beta"
    assert resolved_dict.capabilities.default_effort == "medium"


def test_strict_separation_from_ui_gate_capabilities_json() -> None:
    prov = _sample_provider(protocol="openai", protocol_capabilities={})
    leg = _sample_leg(
        capabilities={
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": False, "mode": "block"},
            "VISION": {"supported": True, "mode": "allow"},
        },
        catalog_capabilities={"IMAGE": {"supported": False}},
        protocol_capabilities={"default_effort": "high"},
    )
    resolved = resolve_leg_capabilities(prov, leg)
    assert resolved.up_proto == "openai"
    assert resolved.capabilities.default_effort == "high"

    with pytest.raises(CapabilityViolationError) as exc_info:
        validate_protocol_capabilities({"TEXT": {"supported": True}}, base_protocol="openai", strict_config=True)
    assert exc_info.value.code == "unknown_capability_key"

    validator = make_catalog_caps_validator()
    with pytest.raises(CapabilityViolationError):
        validator({"VISION": {"supported": True}}, "openai")


def test_edge_cases_invalid_json_typo_keys_empty_layers_and_models_validation() -> None:
    with pytest.raises(CapabilityViolationError) as exc_typo:
        validate_protocol_capabilities({"support_prefill": True}, strict_config=True)
    assert exc_typo.value.code == "unknown_capability_key"

    warnings = validate_protocol_capabilities({"support_prefill": True}, strict_config=False)
    assert any(isinstance(w, DiagnosticWarning) and w.code == "unknown_capability_key" for w in warnings)

    # Nested models typo must be caught even when model_id=""
    with pytest.raises(CapabilityViolationError) as exc_nested:
        validate_protocol_capabilities(
            {"origin_protocol": "openai", "models": {"m1": {"typo_nested": 1}}},
            model_id="",
            strict_config=True,
        )
    assert exc_nested.value.code == "unknown_capability_key"

    with pytest.raises(CapabilityViolationError) as exc_models_type:
        validate_protocol_capabilities({"models": []}, strict_config=True)
    assert exc_models_type.value.code == "invalid_capability_layer"

    for bad_json in ("{not-json", "[1, 2]"):
        with pytest.raises(CapabilityViolationError) as exc_json:
            parse_protocol_capabilities_layer(bad_json, strict=True)
        assert exc_json.value.code == "invalid_capability_layer"

    # Non-strict runtime fallback safely ignores corrupt JSON
    fallback = resolve_leg_capabilities(
        {"protocol": "openai", "protocol_capabilities_json": "{not-json"},
        {"model_id": "gpt-4o", "protocol_capabilities_json": "[1,2]"},
        strict_config=False,
    )
    assert fallback.up_proto == "openai"

    for p in ("openai", "anthropic", "openai_responses", "gemini_v1beta", "gemini"):
        ccaps = resolve_client_capabilities(p)
        assert ccaps.origin_protocol == ("gemini_v1beta" if p == "gemini" else p)


def test_models_key_and_tuple_field_validation_and_warning_dedup() -> None:
    for bad_models in ({"": {"TEXT": {"supported": True}}}, {"   ": {"default_effort": "high"}}, {123: {"typo_nested": 1}}):
        with pytest.raises(CapabilityViolationError) as exc_mk:
            validate_protocol_capabilities({"models": bad_models}, strict_config=True)
        assert exc_mk.value.code == "invalid_capability_layer"
        assert exc_mk.value.http_status == 400

    validator = make_catalog_caps_validator()
    with pytest.raises(CapabilityViolationError) as exc_cat:
        validator({"models": {"": {"TEXT": {"supported": True}}}}, "openai")
    assert exc_cat.value.code == "invalid_capability_layer"

    bad_tuple_layers = [
        {"supported_efforts": 123},
        {"supported_efforts": "high"},
        {"supported_protocols": b"openai"},
        {"reserved_tool_names": {"a": 1}},
        {"supported_efforts": [123]},
        {"models": {"m1": {"reserved_tool_names": 123}}},
        {"models": {"m1": {"supported_efforts": "high"}}},
    ]
    for bad_layer in bad_tuple_layers:
        with pytest.raises(CapabilityViolationError) as exc_tv:
            validate_protocol_capabilities(bad_layer, strict_config=True)
        assert exc_tv.value.code == "invalid_capability_layer"
        assert exc_tv.value.http_status == 400

    # Non-strict mode across multiple layers defining the same model must not duplicate warnings
    warnings = validate_protocol_capabilities(
        {"root_typo": 1, "models": {"m1": {"m1_typo_a": 1}}},
        {"models": {"m1": {"m1_typo_b": 2}}},
        model_id="",
        strict_config=False,
    )
    assert [w.field for w in warnings] == ["root_typo", "m1_typo_a", "m1_typo_b"]


async def test_pool_transport_preservation_on_close_bridge_pool() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"url": str(request.url)})

    transport = httpx.MockTransport(_handler)
    reset_bridge_pool(reset_sidecar=True)
    init_bridge_pool(BridgePoolConfig(), transport=transport, reset_sidecar=True)
    c1 = get_async_http_client()
    await close_bridge_pool(reset_sidecar=True)
    assert c1.is_closed is True
    c2 = get_async_http_client()
    resp = await c2.get("https://example.test/ping")
    assert resp.status_code == 200
    assert resp.json() == {"url": "https://example.test/ping"}
    await close_bridge_pool(reset_sidecar=True)


def test_pool_per_loop_lifecycle_lock_sep_and_8thread_concurrency() -> None:
    pool = BridgeClientPool()
    l1 = asyncio.new_event_loop()
    l2 = asyncio.new_event_loop()
    try:
        async def _grab() -> httpx.AsyncClient:
            return pool.get_http_client()

        cl1 = l1.run_until_complete(_grab())
        cl2 = l2.run_until_complete(_grab())
        assert cl1 is not cl2
        assert cl1 is l1.run_until_complete(_grab())
        assert cl1.is_closed is False and cl2.is_closed is False
        l1.run_until_complete(pool.aclose())
        assert cl1.is_closed is True
        assert cl2.is_closed is True

        # reset() closes prior open client too
        cl3 = l1.run_until_complete(_grab())
        assert cl3.is_closed is False
        pool.reset(reset_sidecar=False)
        assert cl3.is_closed is True
    finally:
        l1.close()
        l2.close()

    # Sidecar lock is independent of HTTP lock
    with pool._http_lock:
        fut_sc: list[InMemoryLRUSidecar] = []
        t = threading.Thread(target=lambda: fut_sc.append(pool.get_sidecar()))
        t.start()
        t.join(timeout=0.5)
        assert not t.is_alive()
        assert len(fut_sc) == 1

    # 8-thread asyncio.run concurrency stress must complete well under 3s
    reset_bridge_pool(reset_sidecar=True)
    t0 = time.perf_counter()

    def _thread_job(_: int) -> tuple[bool, bool]:
        async def _inner() -> tuple[bool, bool]:
            sc = get_protocol_sidecar()
            cl = get_async_http_client()
            return isinstance(sc, InMemoryLRUSidecar), isinstance(cl, httpx.AsyncClient) and not cl.is_closed
        return asyncio.run(_inner())

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(_thread_job, range(8)))
    elapsed = time.perf_counter() - t0
    assert elapsed < 3.0, f"8-thread concurrency stress took too long: {elapsed:.2f}s"
    assert all(ok_sc and ok_cl for ok_sc, ok_cl in results)
    asyncio.run(close_bridge_pool(reset_sidecar=True))


async def test_warmup_bridge_pool_prewarms_ssl_sidecar_and_http_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_bridge_pool(reset_sidecar=True)
    monkeypatch.setattr(pool_atom, "_SHARED_SSL_CTX", None)
    main_tid = threading.get_ident()
    ssl_create_tids: list[int] = []
    real_create_ssl = httpx.create_ssl_context

    def _tracked_create_ssl(*args: object, **kwargs: object) -> object:
        ssl_create_tids.append(threading.get_ident())
        return real_create_ssl(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "create_ssl_context", _tracked_create_ssl)
    init_bridge_pool(
        BridgePoolConfig(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
        reset_sidecar=True,
    )
    try:
        pool = await warmup_bridge_pool()
        assert len(ssl_create_tids) == 1
        assert ssl_create_tids[0] != main_tid
        assert pool_atom._SHARED_SSL_CTX is not None
        assert pool._sidecar is not None
        assert get_protocol_sidecar() is pool._sidecar
        loop_key = id(asyncio.get_running_loop())
        assert loop_key in pool._http_clients
        c1 = get_async_http_client()
        assert c1 is pool._http_clients[loop_key][1]
        assert not c1.is_closed

        # Second warmup reuses existing SSL context, sidecar, and AsyncClient
        await warmup_bridge_pool()
        assert len(ssl_create_tids) == 1
        assert get_async_http_client() is c1
    finally:
        await close_bridge_pool(reset_sidecar=True)


def test_reset_closes_clients_from_stopped_loop_inside_new_running_loop() -> None:
    pool = BridgeClientPool()

    async def _grab() -> httpx.AsyncClient:
        return pool.get_http_client()

    cl1 = asyncio.run(_grab())
    assert cl1.is_closed is False

    async def _reset_in_new_loop() -> None:
        pool.reset(reset_sidecar=False)

    asyncio.run(_reset_in_new_loop())
    assert cl1.is_closed is True


def test_m7_r1_caps_validator_base_layers_and_startup_audit() -> None:
    from app.atoms.L1_persistence.snapshot_ram_cache import RoutingSnapshot, SnapshotLeg, SnapshotProvider
    from app.atoms.L3_protocol_bridge.bridge_client_pool import audit_snapshot_capabilities

    # Improvement #3: base_layers merged into catalog capability validator
    validator = make_catalog_caps_validator("gpt-4o", base_layers=({"origin_protocol": "anthropic"},))
    validator({"default_effort": "medium"}, "other")
    with pytest.raises(CapabilityViolationError):
        validator({"TEXT": True}, "other")

    # Improvement #6: audit_snapshot_capabilities returns non-fatal warnings and violations
    snap = RoutingSnapshot(
        version=1,
        catalog_rev=1,
        built_at=1.0,
        providers_by_id={
            "p1": SnapshotProvider("p1", "P1", "P1", "https://api.example.com", "openai", "api_key", "topup", "active", "", 300, None, "tokens", 0.0, 1, 0.0, {}, {}),
        },
        legs_by_id={
            "L1": SnapshotLeg("L1", "p1", "L1", "gpt-4o", True, 1, 1, {}, {}, {"unknown_warn_key": 1}, 128000, 128000, 8192, 8192, (), "standard", {}, {}, ()),
            "L2": SnapshotLeg("L2", "p1", "L2", "gpt-4o", True, 1, 1, {}, {}, {"supported_efforts": "not-a-list"}, 128000, 128000, 8192, 8192, (), "standard", {}, {}, ()),
        },
        credentials_by_id={},
        templates=(),
        templates_by_id={},
        template_legs={},
        clients_by_id={},
        token_hash_map={},
        assignments={},
    )
    issues = audit_snapshot_capabilities(snap)
    assert any("L1" in item and "unknown_capability_key" in item for item in issues)
    assert any("L2" in item and "invalid_capability_layer" in item for item in issues)


def test_default_read_timeout_300s_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    assert BridgePoolConfig().read_timeout_s == 300.0
    monkeypatch.delenv("NH_ROUTER_UPSTREAM_READ_TIMEOUT", raising=False)
    assert get_settings().upstream_read_timeout_sec == 300.0

    monkeypatch.setenv("NH_ROUTER_UPSTREAM_READ_TIMEOUT", "420.5")
    assert get_settings().upstream_read_timeout_sec == 420.5

    for invalid in ("0", "-1", "nan"):
        monkeypatch.setenv("NH_ROUTER_UPSTREAM_READ_TIMEOUT", invalid)
        with pytest.raises(ValueError):
            get_settings()

    reset_bridge_pool(reset_sidecar=True)
    init_bridge_pool()
    try:
        async def _grab_timeout() -> float | None:
            return get_async_http_client().timeout.read

        assert asyncio.run(_grab_timeout()) == 300.0
    finally:
        reset_bridge_pool(reset_sidecar=True)
