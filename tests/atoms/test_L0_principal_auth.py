"""Unit tests for L0_foundation/principal_auth."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import pytest

from app.atoms.L0_foundation.principal_auth import (
    ControlPlanePermissionError,
    InvocationContext,
    Permission,
    SseTicketRecord,
    SseTicketStore,
    SseTicketError,
    build_ui_admin_context,
    has_permission,
    is_loopback_client,
    require_daemon_token,
    require_draft_access,
    require_permission,
    require_tool_permission,
    requires_strict_draft_revision,
    verify_same_origin_csrf,
)

EXPECTED_22_TOOLS = (
    "get_route_state",
    "list_catalog",
    "get_leg_stats",
    "create_draft",
    "create_template",
    "clone_template",
    "rename_template",
    "reorder_templates",
    "delete_template",
    "assign_template",
    "stage_client_changes",
    "add_leg",
    "remove_leg",
    "move_leg",
    "set_attribute",
    "set_error_script",
    "discard_draft",
    "validate",
    "simulate",
    "diff",
    "commit",
    "undo_version",
)


def test_deny_by_default_unknown_principal_and_unknown_tool() -> None:
    with pytest.raises(ValueError):
        InvocationContext(principal="ui_admin", actor_id="   ")  # type: ignore[arg-type]

    unknown_ctx = InvocationContext(principal="rogue_principal", actor_id="x")  # type: ignore[arg-type]
    assert has_permission(unknown_ctx, Permission.STATE_READ) is False
    assert has_permission(unknown_ctx, "nonexistent:perm") is False

    with pytest.raises(ControlPlanePermissionError) as exc_info:
        require_permission(unknown_ctx, Permission.STATE_READ)
    assert exc_info.value.http_status == 403
    assert exc_info.value.cli_exit_code == 5

    admin_ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    with pytest.raises(ControlPlanePermissionError):
        require_tool_permission(admin_ctx, "unknown_dangerous_tool")


def test_proxy_client_restricted_to_data_plane() -> None:
    ctx = InvocationContext("proxy_client", "client:cursor")
    assert has_permission(ctx, Permission.PROXY_INVOKE) is True
    for forbidden in (
        Permission.PROXY_INVOKE_INTERNAL,
        Permission.STATE_READ,
        Permission.CATALOG_READ,
        Permission.DRAFT_READ,
        Permission.DRAFT_WRITE,
        Permission.DRAFT_COMMIT,
        Permission.VERSION_UNDO,
        Permission.CATALOG_MUTATE,
        Permission.CLIENT_MUTATE,
        Permission.KEY_REVEAL,
        Permission.SSE_TICKET,
        Permission.SSE_STREAM,
        Permission.ASSISTANT_ASK,
    ):
        assert has_permission(ctx, forbidden) is False


def test_internal_assistant_hard_blocked_from_commit_undo_reveal_and_mutations() -> None:
    ctx = InvocationContext("internal_assistant", "assistant:cmdk", csrf_verified=True)
    for allowed in (
        Permission.PROXY_INVOKE_INTERNAL,
        Permission.STATE_READ,
        Permission.CATALOG_READ,
        Permission.LEG_STATS_READ,
        Permission.DASHBOARD_READ,
        Permission.LOGS_READ,
        Permission.CLIENTS_READ_MASKED,
        Permission.DRAFT_READ,
        Permission.DRAFT_WRITE,
        Permission.ASSISTANT_ASK,
    ):
        assert has_permission(ctx, allowed) is True

    for blocked in ("commit", "undo_version", "undo", "reveal", "reveal_key", "catalog_mutate", "client_mutate"):
        with pytest.raises(ControlPlanePermissionError):
            require_tool_permission(ctx, blocked)

    for blocked_perm in (
        Permission.DRAFT_COMMIT,
        Permission.VERSION_UNDO,
        Permission.KEY_REVEAL,
        Permission.CATALOG_MUTATE,
        Permission.CLIENT_MUTATE,
        Permission.CLIENTS_READ_TOKENS,
        Permission.SSE_TICKET,
        Permission.SSE_STREAM,
        Permission.LOGS_EXPORT,
        Permission.LOGS_TAG,
        Permission.PROXY_INVOKE,
    ):
        assert has_permission(ctx, blocked_perm) is False


def test_external_agent_22_tools_allowed_and_privileged_admin_denied() -> None:
    ctx = InvocationContext("external_agent", "agent:nhctl")
    for tool_name in EXPECTED_22_TOOLS:
        require_tool_permission(ctx, tool_name)

    assert has_permission(ctx, Permission.SSE_TICKET) is True
    assert has_permission(ctx, Permission.SSE_STREAM) is True
    assert has_permission(ctx, Permission.LOGS_EXPORT) is True
    assert has_permission(ctx, Permission.ASSISTANT_ASK) is True

    for denied in (
        Permission.KEY_REVEAL,
        Permission.CLIENTS_READ_TOKENS,
        Permission.CATALOG_MUTATE,
        Permission.CLIENT_MUTATE,
        Permission.LOGS_TAG,
        Permission.PROXY_INVOKE,
        Permission.DAEMON_RELOAD,
    ):
        assert has_permission(ctx, denied) is False


def test_ui_admin_csrf_gate_and_optional_draft_revision() -> None:
    read_ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=False)
    for perm in (
        Permission.STATE_READ,
        Permission.CATALOG_READ,
        Permission.CLIENTS_READ_TOKENS,
        Permission.DRAFT_READ,
        Permission.SSE_STREAM,
    ):
        assert has_permission(read_ctx, perm) is True
    for mut_perm in (
        Permission.DRAFT_WRITE,
        Permission.DRAFT_COMMIT,
        Permission.VERSION_UNDO,
        Permission.CATALOG_MUTATE,
        Permission.CLIENT_MUTATE,
        Permission.KEY_REVEAL,
        Permission.SSE_TICKET,
        Permission.LOGS_TAG,
    ):
        assert has_permission(read_ctx, mut_perm) is False

    write_ctx = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    assert has_permission(write_ctx, Permission.KEY_REVEAL) is True
    assert has_permission(write_ctx, Permission.DRAFT_COMMIT) is True

    assert requires_strict_draft_revision(write_ctx) is False
    assert requires_strict_draft_revision(InvocationContext("external_agent", "agent:1")) is True


def test_draft_ownership_isolation_and_ui_admin_cmdk_handoff() -> None:
    agent_a = InvocationContext("external_agent", "agent:a")
    agent_b = InvocationContext("external_agent", "agent:b")
    assistant = InvocationContext("internal_assistant", "assistant:cmdk")
    ui_write = InvocationContext("ui_admin", "ui:local", csrf_verified=True)
    ui_read = InvocationContext("ui_admin", "ui:local", csrf_verified=False)

    require_draft_access(agent_a, "agent:a", mutate=True)
    with pytest.raises(ControlPlanePermissionError):
        require_draft_access(agent_b, "agent:a", mutate=False)
    with pytest.raises(ControlPlanePermissionError):
        require_draft_access(assistant, "agent:a", mutate=True)

    # ui_admin can read, simulate, commit, or discard drafts created by assistant:cmdk
    require_draft_access(ui_read, "assistant:cmdk", mutate=False)
    require_draft_access(ui_write, "assistant:cmdk", mutate=True)
    with pytest.raises(ControlPlanePermissionError):
        require_draft_access(ui_read, "assistant:cmdk", mutate=True)


def test_same_origin_csrf_mutating_vs_safe_methods_and_attack_vectors() -> None:
    assert verify_same_origin_csrf({}, method="GET") is True
    assert verify_same_origin_csrf({"Origin": "https://evil.com"}, method="GET") is False
    assert verify_same_origin_csrf({"Sec-Fetch-Site": "cross-site"}, method="GET") is False

    assert verify_same_origin_csrf({}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "null", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "https://evil.com", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "http://localhost:3000", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Sec-Fetch-Site": "same-site", "Host": "127.0.0.1:8000"}, method="DELETE") is False

    assert verify_same_origin_csrf(
        {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin", "Host": "127.0.0.1:8000"},
        method="POST",
    ) is True
    assert verify_same_origin_csrf(
        {"Referer": "http://127.0.0.1:8000/studio", "Host": "127.0.0.1:8000"},
        method="PATCH",
    ) is True
    assert verify_same_origin_csrf(
        {"Origin": "http://127.0.0.1:8000", "Host": "testserver"},
        method="POST",
        client_host="testclient",
    ) is True
    assert verify_same_origin_csrf(
        {"Origin": "http://127.0.0.1:8000", "Host": "testserver"},
        method="POST",
        client_host="127.0.0.1",
    ) is False


def test_build_ui_admin_context_loopback_and_explicit_admin_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    assert is_loopback_client("127.0.0.1") is True
    assert is_loopback_client("::1") is True
    assert is_loopback_client("::ffff:127.0.0.1") is True
    assert is_loopback_client("testclient") is True
    assert is_loopback_client("203.0.113.10") is False

    ctx_get = build_ui_admin_context({}, method="GET", client_host="127.0.0.1")
    assert ctx_get.principal == "ui_admin"
    assert ctx_get.csrf_verified is False

    ctx_post = build_ui_admin_context(
        {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"},
        method="POST",
        client_host="127.0.0.1",
    )
    assert ctx_post.csrf_verified is True

    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context({}, method="POST", client_host="127.0.0.1")
    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context({}, method="GET", client_host="203.0.113.10")

    # Explicit admin token allows remote admin with token and blocks missing/wrong token even on loopback
    ctx_tok = build_ui_admin_context(
        {"X-Admin-Token": "adm-secret"}, method="POST", client_host="203.0.113.10", admin_token="adm-secret"
    )
    assert ctx_tok.csrf_verified is True
    ctx_bearer = build_ui_admin_context(
        {"Authorization": "Bearer adm-secret"}, method="POST", client_host="127.0.0.1", admin_token="adm-secret"
    )
    assert ctx_bearer.csrf_verified is True
    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context(
            {"Origin": "http://127.0.0.1:8000", "Host": "127.0.0.1:8000"},
            method="POST",
            client_host="127.0.0.1",
            admin_token="adm-secret",
        )


def test_require_daemon_token_constant_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_DAEMON_TOKEN", "custom-daemon-tok")
    require_daemon_token("custom-daemon-tok")
    require_daemon_token("explicit", expected_token="explicit")
    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token("wrong-tok")
    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token(None)


def test_sse_ticket_store_issue_single_use_ttl_eviction_and_concurrency() -> None:
    now = [100.0]
    store = SseTicketStore(ttl_seconds=30.0, max_tickets=3, clock=lambda: now[0])

    with pytest.raises(ControlPlanePermissionError):
        store.issue("proxy_client", "client:1")
    with pytest.raises(ControlPlanePermissionError):
        store.issue("internal_assistant", "assistant:cmdk")

    t1 = store.issue("ui_admin", "ui:local")
    assert store.active_count() == 1
    rec = store.require_consume(t1)
    assert isinstance(rec, SseTicketRecord)
    assert rec.principal == "ui_admin"
    assert store.active_count() == 0

    # Single-use: second consume fails with 401 SseTicketError
    assert store.consume(t1) is None
    with pytest.raises(SseTicketError) as exc_used:
        store.require_consume(t1)
    assert exc_used.value.http_status == 401
    assert exc_used.value.code == "INVALID_SSE_TICKET"

    # Missing / empty ticket fails
    with pytest.raises(SseTicketError):
        store.require_consume(None)

    # TTL expiration
    t_exp = store.issue("external_agent", "agent:1")
    now[0] += 31.0
    assert store.consume(t_exp) is None
    assert store.purge_expired() == 0

    # Bounded max_tickets=3 eviction
    tk_a = store.issue("ui_admin", "ui:1")
    now[0] += 1.0
    tk_b = store.issue("ui_admin", "ui:2")
    now[0] += 1.0
    tk_c = store.issue("ui_admin", "ui:3")
    now[0] += 1.0
    tk_d = store.issue("ui_admin", "ui:4")
    assert store.active_count() == 3
    assert store.consume(tk_a) is None
    assert store.consume(tk_b) is not None
    assert store.consume(tk_c) is not None
    assert store.consume(tk_d) is not None

    # Concurrent race: exactly 1 caller wins
    race_ticket = store.issue("ui_admin", "ui:race")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store.consume(race_ticket), range(16)))
    assert sum(1 for r in results if r is not None) == 1


def test_csrf_dns_rebinding_malformed_origin_and_sse_ticket_bounds() -> None:
    # DNS rebinding against local_origin_regex must be rejected on both POST and GET
    assert verify_same_origin_csrf({"Origin": "http://rebind.evil.com:8000", "Host": "rebind.evil.com:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Host": "rebind.evil.com:8000"}, method="GET") is False
    assert verify_same_origin_csrf({"Sec-Fetch-Site": "same-origin", "Host": "rebind.evil.com:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000", "Host": "rebind.evil.com:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Host": "127.0.0.1:8000"}, method="GET") is True
    assert verify_same_origin_csrf({"Host": "testserver"}, method="GET", client_host="testclient") is True
    assert verify_same_origin_csrf({"Host": "testserver"}, method="GET", client_host="127.0.0.1") is False
    assert verify_same_origin_csrf({"Host": "testserver"}, method="GET", client_host=None) is False

    # Loopback reverse proxy (Tailscale Serve) X-Forwarded-Host must match allowlist regex and loopback client_host
    ts_regex = r"^https?://(127\.0\.0\.1|localhost|\[::1\]|my-pc\.tailnet\.example\.ts\.net)(:\d+)?$"
    ts_hdrs = {
        "Host": "127.0.0.1:8000",
        "X-Forwarded-Host": "my-pc.tailnet.example.ts.net:8000",
        "Origin": "https://my-pc.tailnet.example.ts.net:8000",
    }
    assert verify_same_origin_csrf(ts_hdrs, method="POST", local_origin_regex=ts_regex, client_host="127.0.0.1") is True
    assert verify_same_origin_csrf(ts_hdrs, method="POST", local_origin_regex=ts_regex, client_host="203.0.113.10") is False
    assert verify_same_origin_csrf(
        {"Host": "127.0.0.1:8000", "X-Forwarded-Host": "evil.ts.net:8000", "Origin": "https://evil.ts.net:8000"},
        method="POST",
        local_origin_regex=ts_regex,
        client_host="127.0.0.1",
    ) is False

    # Malformed Origin/Referer IPv6 URLs must return False (403) instead of raising ValueError
    assert verify_same_origin_csrf({"Origin": "http://[invalid]/", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Referer": "http://[invalid]/studio", "Host": "127.0.0.1:8000"}, method="POST") is False

    # SseTicketStore bounds validation
    with pytest.raises(ValueError):
        SseTicketStore(max_tickets=0)
    with pytest.raises(ValueError):
        SseTicketStore(ttl_seconds=0)
    with pytest.raises(ValueError):
        SseTicketStore(ttl_seconds=-1.0)
    with pytest.raises(ValueError):
        SseTicketStore(max_tickets=True)  # type: ignore[arg-type]


def test_non_ascii_tokens_ipv6_mapped_loopback_origin_path_and_sse_finite_bounds() -> None:
    # 1. Non-ASCII tokens must fail closed with ControlPlanePermissionError / False (never TypeError)
    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token("tên-unicode-🔑", expected_token="nh-local-daemon")
    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token("nh-local-daemon", expected_token="tên-unicode-🔑")
    require_daemon_token("tên-unicode-🔑", expected_token="tên-unicode-🔑")

    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context({"X-Admin-Token": "café-🔑"}, method="POST", client_host="127.0.0.1", admin_token="secret")
    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context(
            {"Authorization": "Bearer café-🔑"}, method="POST", client_host="127.0.0.1", admin_token="secret"
        )
    assert (
        verify_same_origin_csrf({"X-Admin-Token": "café-🔑"}, method="POST", admin_token="secret")
        is False
    )
    assert (
        verify_same_origin_csrf({"Authorization": "Bearer café-🔑"}, method="POST", admin_token="café-🔑")
        is True
    )

    # 2. SseTicketStore rejects NaN/inf/bool/non-numeric ttl_seconds and bool/float/non-int max_tickets
    for bad_ttl in (float("nan"), float("inf"), float("-inf"), True, "30"):
        with pytest.raises(ValueError):
            SseTicketStore(ttl_seconds=bad_ttl)  # type: ignore[arg-type]
    for bad_max in (1.5, float("nan"), False, "10"):
        with pytest.raises(ValueError):
            SseTicketStore(max_tickets=bad_max)  # type: ignore[arg-type]

    # 3. Canonical IPv6-mapped IPv4 loopback ::ffff:7f00:1 accepted; non-loopback mapped rejected
    assert is_loopback_client("::ffff:7f00:1") is True
    assert is_loopback_client("[::ffff:7f00:1]") is True
    assert is_loopback_client("::ffff:0a00:1") is False

    # 4. Origin rejects path/query/fragment per RFC 6454 while Referer permits them
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000/evil", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000/", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000?q=1", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000#frag", "Host": "127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Referer": "http://127.0.0.1:8000/screen?tab=1#top", "Host": "127.0.0.1:8000"}, method="POST") is True


def test_m7_r2_duplicate_headers_missing_host_sse_ctx_and_daemon_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    from starlette.datastructures import Headers

    dup_origin = Headers(raw=[(b"origin", b"http://127.0.0.1:8000"), (b"origin", b"https://evil.com"), (b"host", b"127.0.0.1:8000")])
    assert verify_same_origin_csrf(dup_origin, method="POST") is False
    dup_host = Headers(raw=[(b"host", b"127.0.0.1:8000"), (b"host", b"evil.com")])
    assert verify_same_origin_csrf(dup_host, method="GET") is False
    dup_sfs = Headers(raw=[(b"sec-fetch-site", b"same-origin"), (b"sec-fetch-site", b"cross-site"), (b"host", b"127.0.0.1:8000")])
    assert verify_same_origin_csrf(dup_sfs, method="POST") is False

    # Imp 5: Origin/Referer requires non-empty Host; allow_missing_origin still checks Sec-Fetch-Site != none on POST
    assert verify_same_origin_csrf({"Origin": "http://127.0.0.1:8000"}, method="POST") is False
    assert verify_same_origin_csrf({"Host": "127.0.0.1:8000"}, method="POST", allow_missing_origin=True) is True
    assert verify_same_origin_csrf({"Host": "127.0.0.1:8000", "Sec-Fetch-Site": "none"}, method="POST", allow_missing_origin=True) is False

    # Imp 5: SseTicketStore.issue enforces ctx.csrf_verified when ctx passed
    store = SseTicketStore()
    unverified_ui = InvocationContext("ui_admin", "ui:local", csrf_verified=False)
    with pytest.raises(ControlPlanePermissionError):
        store.issue("ui_admin", "ui:local", ctx=unverified_ui)
    assert store.issue("ui_admin", "ui:local", ctx=InvocationContext("ui_admin", "ui:local", csrf_verified=True))

    # Bug 9: default daemon token rejects non-loopback client_host
    monkeypatch.delenv("NH_ROUTER_DAEMON_TOKEN", raising=False)
    require_daemon_token("nh-local-daemon", client_host="127.0.0.1")
    with pytest.raises(ControlPlanePermissionError):
        require_daemon_token("nh-local-daemon", client_host="203.0.113.10")
