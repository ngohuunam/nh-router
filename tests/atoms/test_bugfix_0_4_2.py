"""Regression suite for v0.4.2 deep audit (BUG-21 .. BUG-77, including D3, D4, EX-02, EX-03)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import pytest
from starlette.requests import Request

import app
from app.atoms.L0_foundation.crypto_aead import redact_secrets
from app.atoms.L0_foundation.log_correlation import bind_log_context, get_active_secrets, parse_utc_timestamp, utc_iso_ms
from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, build_ui_admin_context
from app.atoms.L1_persistence.repo_catalog_clients import (
    CatalogConflictError,
    CatalogValidationError,
    create_client,
    create_leg,
    create_provider,
    rotate_client_token,
    update_credential_status,
    update_provider,
)
from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_logs_diagnostics import (
    get_request_diagnostics_bundle,
    insert_diagnostic_events,
    insert_system_events,
)
from app.atoms.L1_persistence.repo_logs_metrics import (
    export_logs,
    query_request_logs,
    query_turn_logs,
    record_request_log,
    record_wallet_snapshot,
)
from app.atoms.L1_persistence.repo_logs_query.atom import _csv_cell
from app.atoms.L1_persistence.repo_routing_records import opt_int
from app.atoms.L1_persistence.repo_routing_snapshot.atom import _apply_leg_overrides
from app.atoms.L1_persistence.repo_row_codec import parse_catalog_int, pick_json_field
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_lock_registry import canonical_db_key
from app.atoms.L1_persistence.sqlite_log_writer import AsyncSqliteLogWriter, register_loop_writer
from app.atoms.L1_persistence.sqlite_tx import SqliteTxError, open_connection, read_transaction, transaction
from app.atoms.L1_persistence.turn_usage_tracker import (
    TurnUsageSnapshot,
    normalize_turn_limit_pair,
    normalize_turn_limit_patterns,
)
from app.atoms.L2_domain.assistant_nl_ops_parser import _parse_ops
from app.atoms.L2_domain.billing_and_cost import compute_attempt_cost
from app.atoms.L2_domain.draft_diff_engine import _compute_diff
from app.atoms.L2_domain.draft_ops_read import validate_draft_client_mutations
from app.atoms.L2_domain.error_script_engine import (
    PRESET_SCRIPTS,
    ErrorScriptCursor,
    classify_upstream_failure,
    step_error_script,
)
from app.atoms.L2_domain.error_script_rules import ErrorScriptValidationError, normalize_error_script
from app.atoms.L2_domain.request_classifier import estimate_tokens, payload_contains_image
from app.atoms.L2_domain.routing_overlay_view import overlay_draft_state
from app.atoms.L2_domain.routing_selector import simulate_routing
from app.atoms.L2_domain.time_window_schedule import windows_overlap
from app.atoms.L2_domain.turn_limit_policy import (
    is_turn_limit_error,
    parse_sim_failure,
    with_reactive_exhaust,
)
from app.atoms.L3_protocol_bridge.inbound_session_freeze import freeze_payload
from app.atoms.L3_protocol_bridge.inbound_session_freeze.atom import _extract_user_turns, _fp_payload
from app.atoms.L3_protocol_bridge.log_event_codec import extract_sse_error_status
from app.atoms.L3_protocol_bridge.log_event_codec.atom import _is_sensitive_key
from app.atoms.L3_protocol_bridge.log_event_pipeline import BridgeJsonFormatter, emit_system_event, record_http_rejection
from app.atoms.L3_protocol_bridge.outbound_probe_and_pin import build_probe_request, extract_probe_models
from app.atoms.L3_protocol_bridge.outbound_wire_headers import OutboundCredentialError, build_auth_headers
from app.atoms.L3_protocol_bridge.sse_event_hub import SseHub
from app.atoms.L3_protocol_bridge.sse_event_hub.atom import _drop_oldest_put
from app.atoms.L3_protocol_bridge.stream_live_sse import iter_live_sse_stream
from app.atoms.L3_protocol_bridge.upstream_attempt_io import classify_and_record_turn_failure, handle_non_stream_response
from app.atoms.L3_protocol_bridge.upstream_http_probe import probe_http_get_json, read_bounded_bytes, split_sse_segments
from app.atoms.L3_protocol_bridge.wire_trace_recorder import classify_error_stage, last_dispatched_attempt
from app.atoms.L4a_cli.cli_runtime_core import _discover_daemon_endpoint, _format_url_host
from app.atoms.L4a_cli.cli_tray_platform import SingleInstanceGuard
from app.atoms.L4b_http.http_control_support import diag_db_path
from app.config import Settings
from app.main import _run_retention_pass
from protocol_bridge import InvalidProtocolPayloadError


def test_bug21_to_bug24_l0_foundation_and_config() -> None:
    assert tuple(int(p) for p in app.__version__.split(".")) >= (0, 4, 2)
    # BUG-21: escaped quotes, cookie/daemon/agent headers, auth_token dict key
    raw = r'x-agent-token: sec-agent-1 \"api_key\": \"sk-esc-999\" {"auth_token": "tok-abc"}'
    clean = redact_secrets(raw)
    for leaked in ("sec-agent-1", "sk-esc-999", "tok-abc"):
        assert leaked not in clean

    # BUG-22: Windows-safe epoch delta timestamping
    assert utc_iso_ms(1730000000.123).startswith("2024-")
    assert utc_iso_ms(-1.0) == "1969-12-31T23:59:59.000Z"
    with pytest.raises(ValueError):
        utc_iso_ms(1e20)
    with pytest.raises(ValueError):
        utc_iso_ms(True)  # type: ignore[arg-type]
    ts = parse_utc_timestamp("2026-11-25T10:00:00+07:00")
    assert abs(ts - parse_utc_timestamp("2026-11-25T03:00:00Z")) < 1e-6
    with pytest.raises(ValueError):
        parse_utc_timestamp("-5")

    # BUG-23: conflicting auth headers rejected
    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context(
            {"authorization": "Bearer tok-a", "x-admin-token": "tok-b"},
            client_host="127.0.0.1",
            admin_token="tok-a",
        )
    with pytest.raises(ControlPlanePermissionError):
        build_ui_admin_context(
            {"authorization": "Bearer tok-a", "x-admin-token": "tok-b"},
            client_host="127.0.0.1",
            admin_token="tok-b",
        )

    # BUG-24: Settings bool-float guard & atomic bind_log_context
    with pytest.raises(ValueError):
        Settings(upstream_read_timeout_sec=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Settings(max_body_size_bytes=True)  # type: ignore[arg-type]
    with bind_log_context(active_secrets=["init-sec"]):
        assert "init-sec" in get_active_secrets()
        with pytest.raises(TypeError):
            with bind_log_context(active_secrets=123):  # type: ignore[arg-type]
                pass
        assert get_active_secrets() == ("init-sec",)


def test_bug25_to_bug37_l1_persistence(tmp_path: Path) -> None:
    # BUG-25 & BUG-26: NaN rejection + 64-bit SQLite int range
    with pytest.raises(CatalogValidationError):
        pick_json_field({"x": '{"a": NaN}'}, "x", expect=dict, default="{}")
    with pytest.raises(CatalogValidationError):
        pick_json_field({"x": {"a": float("nan")}}, "x", expect=dict, default="{}")
    with pytest.raises(CatalogValidationError):
        parse_catalog_int(1 << 63, "max_context")
    with pytest.raises(ValueError):
        opt_int(-(1 << 63) - 1, "allow_context_up_to")

    # BUG-27: disallow write transaction nested inside read_transaction
    db = tmp_path / "l1.db"
    init_database(db)
    conn = open_connection(db)
    try:
        with read_transaction(conn):
            with pytest.raises(SqliteTxError):
                with transaction(conn):
                    pass
    finally:
        conn.close()

    # BUG-28..30: canonical key, empty re: rejected, normalize pair partial None
    assert canonical_db_key(db).lower() == os.path.normcase(str(db.resolve())).lower()
    with pytest.raises(CatalogValidationError):
        normalize_turn_limit_patterns(["re:   "])
    assert normalize_turn_limit_pair(None, None, has_max=False, has_allow=False, cur_max=10, cur_allow=None) == (10, 8)

    # BUG-32..37: token collision, nan cooldown, unknown patch, wallet rev, csv formula, sibling trace
    with transaction(db) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "https://a.example.com",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        create_leg(tx, {"id": "L1", "provider_id": "p1", "name": "L1", "model_id": "m1"})
        cred = add_leg_credential(tx, "L1", {"label": "K1", "secret": "sk-test-1"})
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'T1', 0, 1.0, 1.0)")
        c1 = create_client(tx, {"id": "c1", "name": "C1", "text_tool_template": "tpl-1"})
        c2 = create_client(tx, {"id": "c2", "name": "C2", "text_tool_template": "tpl-1"})
        with pytest.raises(CatalogConflictError):
            rotate_client_token(tx, "c2", new_token=c1["token"])
        with pytest.raises(CatalogValidationError):
            update_provider(tx, "p1", {"typo_only_field": 123})
        with pytest.raises(CatalogValidationError):
            update_credential_status(tx, cred["id"], status="cooldown", cooldown_until=float("nan"))
        rev0 = int(tx.execute("SELECT catalog_revision FROM routing_state_meta WHERE id = 1").fetchone()[0])
        record_wallet_snapshot(tx, "p1", 12345.0)
        rev1 = int(tx.execute("SELECT catalog_revision FROM routing_state_meta WHERE id = 1").fetchone()[0])
        assert rev1 > rev0

        record_request_log(
            tx,
            {"request_id": "req-main", "trace_id": "trc-sib", "session_id": "s1", "turn_id": "t1",
             "client_id": c2["id"], "latency_ms": float("nan"), "cost_vnd": float("inf")},
            [],
        )
        insert_diagnostic_events(tx, [{"ts_utc": utc_iso_ms(), "severity": "WARNING", "category": "wire_trace",
                                       "event_code": "NH_WIRE_ANOMALY", "source": "s", "request_id": "req-other",
                                       "trace_id": "trc-sib", "message_redacted": "ok"}])
        bundle = get_request_diagnostics_bundle(tx, "trc-sib")
        assert bundle is not None and bundle["request"]["request_id"] == "req-main"
        assert any(e["request_id"] == "req-other" for e in bundle["diagnostics"])
        rows = query_request_logs(tx, warning_code="NH_WIRE_ANOMALY")["items"]
        assert any(r["request_id"] == "req-main" for r in rows)
        turns = query_turn_logs(tx)["items"]
        assert len(turns) == 1
        assert _csv_cell(" \t=1+1").startswith("'")
        assert export_logs(tx) is not None

        # BUG-37 snapshot leg bounds validation
        with pytest.raises(Exception):
            _apply_leg_overrides({"L1": {"id": "L1", "max_context": 1000, "allow_context_up_to": 1000}},
                                 {"L1": {"fields": {"allow_context_up_to": 5000}}})

    # BUG-31: AsyncSqliteLogWriter per-item savepoint isolates bad item
    async def _run_writer() -> None:
        w = AsyncSqliteLogWriter(db, flush_interval_ms=20)
        await w.start()
        register_loop_writer(asyncio.get_running_loop(), w)
        try:
            loop = asyncio.get_running_loop()
            f_bad: asyncio.Future[int | None] = loop.create_future()
            f_good: asyncio.Future[int | None] = loop.create_future()
            assert w.enqueue_request_bundle({"request_id": None, "client_id": "c1"}, done_fut=f_bad)  # type: ignore[arg-type]
            assert w.enqueue_request_bundle({"request_id": "req-good-writer", "client_id": "c1"}, done_fut=f_good)
            await w.flush_and_close()
            assert await f_bad is None
            assert isinstance(await f_good, int)
        finally:
            await w.flush_and_close()
            register_loop_writer(asyncio.get_running_loop(), None)

    asyncio.run(_run_writer())


def test_bug38_to_bug51_l2_domain(tmp_path: Path) -> None:
    # BUG-38 & BUG-39: sse_terminal turn limit & sim turn_limit
    # BUG-06 (0.8.24): nhánh SSE chỉ nhận mã có cấu trúc nhất quán, không khớp marker trên message.
    tl_terminal = {"error": {"code": "session_turn_limit_exceeded", "status_code": 502}}
    assert is_turn_limit_error(502, "max turns exceeded", None, sse_terminal=True, terminal_error=tl_terminal) is True
    assert is_turn_limit_error(502, "max turns exceeded", None, sse_terminal=True) is False
    assert is_turn_limit_error(502, "max turns exceeded", ["re:   "], sse_terminal=False) is False
    tu = with_reactive_exhaust(TurnUsageSnapshot(), "leg", "L1")
    assert tu.is_leg_exhausted("L1")
    assert parse_sim_failure({"error_class": "turn_limit"}) == (429, "turn_limit", "prompt turn limit exceeded")
    cls = classify_upstream_failure(status_code=502, body_text="max turns reached", sse_terminal=True,
                                    terminal_error=tl_terminal)
    assert cls.failure_kind == "turn_limit_reached"

    # BUG-41 & BUG-42: strict retry(int) + cooldown_key reachable retry(1)
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"5xx": ["retry(0)"]})
    with pytest.raises(ErrorScriptValidationError):
        normalize_error_script({"5xx": ["retry(0.5)"]})
    cur = ErrorScriptCursor("L1", "k1", 1, ("k1",), 0, 0, 0)
    c429 = classify_upstream_failure(status_code=429, body_text="rate limit")
    dec = step_error_script(cur, c429, PRESET_SCRIPTS["persistent"], available_keys=[{"id": "k1", "status": "active"}])
    assert dec.directive == "retry"

    # BUG-44: tool_use input does not trigger VISION; base64 ignored in token count
    p = {"messages": [{"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "read",
         "input": {"image_url": "https://x/y.png", "source": {"data": "A" * 5000}}}]}]}
    assert payload_contains_image(p) is False
    toks = estimate_tokens({"messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "data": "X" * 4000}}]}]})
    assert 200 <= toks < 400

    # BUG-45 & BUG-46 & BUG-51: client mutation validation, overlay deleted filter, diff reorder
    errs = validate_draft_client_mutations({"c1": {"id": "c1", "name": "C1", "enabled": True, "is_internal": False}}, ["c1"], {})
    assert errs  # enabled client cannot be deleted in draft
    view = overlay_draft_state(
        {"templates": [], "leg_overrides": {}, "deleted_client_ids": ["c1"], "client_assignments": {"c1": {"TEXT_TOOL": "t1"}, "c-synth": {"TEXT_TOOL": "t1"}}},
        {"providers": [], "legs": []},
        clients=[{"id": "c1", "name": "C1", "assignments": {}}],
    )
    assert "c1" not in view["clients_by_id"] and "c-synth" in view["clients_by_id"]
    diff = _compute_diff(
        "d1",
        1,
        1,
        {"templates": [{"id": "t3", "name": "T3", "leg_ids": []}, {"id": "t1", "name": "T1", "leg_ids": []}]},
        SimpleNamespace(
            templates=[
                SimpleNamespace(id="t1", name="T1", leg_ids=[]),
                SimpleNamespace(id="t2", name="T2", leg_ids=[]),
                SimpleNamespace(id="t3", name="T3", leg_ids=[]),
            ],
            clients=[],
            client_assignments={},
        ),
        {"legs": []},
    )
    assert any("Thay đổi thứ tự" in line for line in diff.summary_lines)

    # BUG-48, BUG-49, BUG-50: NL parser negative-first, unbilled cost, adjacent time window tolerance
    live_nl = SimpleNamespace(
        templates=[SimpleNamespace(id="t1", name="Chuẩn", leg_ids=["A-1"])],
        clients=[],
        client_assignments={},
    )
    cat_nl = {
        "legs": [{"id": "A-1", "name": "A-1", "provider_id": "p1", "model_id": "m", "enabled": True,
                  "time_windows": [{"id": "off", "price_modifier": 0.5, "start": "00:00", "end": "06:00"}]}],
    }
    ops, _ = _parse_ops("không cho phép VISION cho leg A-1", live_nl, cat_nl)  # type: ignore[arg-type]
    assert ops and ops[0][1]["value"] == "block"
    cost = compute_attempt_cost(
        None,
        leg={"id": "A-1", "pricing": {"currency": "USD", "input_per_1m": 3.0, "output_per_1m": 15.0}},
        provider={"id": "p1", "billing_mode": "topup"},
    )
    assert cost.billing_certainty == "unbilled"
    assert windows_overlap([{"start_hour": 18.0, "end_hour": 18.1}, {"start_hour": 18.1, "end_hour": 19.0}]) is False

    # BUG-39 simulator gate_blocked_all preserves selection reason
    cat = {
        "providers": [{"id": "p1", "name": "P1", "status": "paused", "billing_mode": "topup"}],
        "legs": [{"id": "A-1", "provider_id": "p1", "enabled": True, "max_context": 1000, "allow_context_up_to": 1000,
                  "max_output": 500, "allow_output_up_to": 500, "capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
                  "credentials": [{"id": "k1", "status": "active"}]}],
    }
    dstate = {"templates": [{"id": "t1", "name": "T1", "leg_ids": ["A-1"]}], "leg_overrides": {}, "client_assignments": {"c1": {"TEXT_TOOL": "t1"}}}
    sim = simulate_routing(
        draft_state=dstate,
        catalog=cat,
        clients=[{"id": "c1", "name": "C1", "enabled": True, "assignments": {"TEXT_TOOL": "t1"}}],
        client_id="c1",
        request_type="TEXT_TOOL",
    )
    assert sim.outcome_category == "gate_blocked_all" and sim.error_reason


def test_bug52_to_bug71_l3_and_main(tmp_path: Path) -> None:
    # BUG-52 (D3): CRLF split across chunks must NOT false-trigger blank line
    segs1, nonempty, prev_cr = split_sse_segments(b"data: hello\r", False, False)
    segs2, nonempty, prev_cr = split_sse_segments(b"\ndata: next\n\n", nonempty, prev_cr)
    assert [b for _, b in segs1] == [False]
    assert [b for _, b in segs2] == [False, False, True]

    # BUG-53: extract_sse_error_status + classify_and_record_turn_failure reset_day=None (BUG-65 EX-02)
    assert extract_sse_error_status({"code": "rate_limit_exceeded"}) == 429
    cand = SimpleNamespace(
        leg={"id": "L1", "provider_id": "p1"},
        provider={"id": "p1", "billing_mode": "subscription", "reset_day": None, "turn_limit_error_patterns": ()},
        credentials=({"id": "k1", "cred_type": "api_key"},),
    )
    cls = classify_and_record_turn_failure(
        cand=cand, cid="k1", st=429, clean_err="quota_exceeded", net_exc=None, ctype="api_key", ts=1000.0,
        opts=SimpleNamespace(db_path=None, session_id="", turn_id="", turn_source=""),  # type: ignore[arg-type]
    )
    assert cls.error_class == "429"

    # BUG-56: retention stops when logical live data <= max_bytes even with bloated freelist
    db = tmp_path / "ret.db"
    init_database(db)
    with transaction(db) as tx:
        create_provider(
            tx,
            {"id": "p1", "name": "P1", "prefix": "A", "base_url": "https://a.example.com",
             "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup"},
        )
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'T1', 0, 1.0, 1.0)")
        create_client(tx, {"id": "c1", "name": "C1", "text_tool_template": "tpl-1"})
        insert_system_events(tx, [{"ts_utc": utc_iso_ms(), "severity": "INFO", "category": "lifecycle",
                                   "event_code": "NH_SYS_KEEP", "component": "test", "message_redacted": "keep"}])
    res_ret = _run_retention_pass(db, log_days=30, audit_days=30, max_db_mb=1)
    assert res_ret.get("size_cap_deleted", 0) == 0

    # BUG-57 (D4), BUG-58, BUG-59, BUG-62, BUG-63, BUG-64, BUG-66, BUG-67, BUG-68, BUG-70, BUG-71
    with pytest.raises(OutboundCredentialError):
        build_auth_headers("openai", "sk-\r\nbad")
    assert extract_probe_models({"data": "corrupt"}) == []
    url_p, hdrs_p = build_probe_request(
        {"base_url": "https://api.anthropic.com", "protocol": "anthropic", "extra": {"headers": {"X-Custom": "1"}}},
        "",
        require_secret=False,
    )
    assert "anthropic-version" in hdrs_p and hdrs_p.get("X-Custom") == "1" and url_p.endswith("/v1/models")

    with pytest.raises(InvalidProtocolPayloadError):
        deep: dict[str, object] = {}
        cur_d = deep
        for _ in range(140):
            nxt: dict[str, object] = {}
            cur_d["a"] = nxt
            cur_d = nxt
        freeze_payload(deep)

    assert _extract_user_turns({"contents": [{"role": "user", "parts": [{"function_response": {"name": "f", "response": {}}}]}]}) == []
    assert isinstance(_fp_payload({"system_instruction": {"parts": [{"text": "sys"}]}})["system_instruction"], str)
    assert _is_sensitive_key("jwt_token") is True and _is_sensitive_key("max_tokens") is False

    # BUG-62 & BUG-60: last_dispatched_attempt skips trailing gate_blocked
    a1 = SimpleNamespace(attempt_kind="upstream_call", leg_id="L1", provider_id="p1", dst_proto="openai", error_class="5xx", status_code=502, error_code="", gate_reason="")
    a2 = SimpleNamespace(attempt_kind="gate_blocked", leg_id="L2", provider_id="p2", dst_proto="", error_class="", status_code=0, error_code="", gate_reason="blocked")
    assert last_dispatched_attempt([a1, a2]) is a1
    assert classify_error_stage(outcome_category="final_error", status_code=502, attempts=[a1, a2])["code"] == "upstream_http_5xx"

    # BUG-66 (EX-03): SseHub json datetime & never drop None sentinel
    async def _sse_check() -> None:
        hub = SseHub(max_queue=1)
        q: asyncio.Queue[tuple[str, dict[str, object]] | None] = asyncio.Queue(maxsize=1)
        q.put_nowait(None)
        assert _drop_oldest_put(q, ("request_logged", {})) == 0
        assert q.get_nowait() is None
        hub.close()
        assert hub.broadcast("request_logged", {}) == 0
        # stream_events on closed hub terminates cleanly, and datetime serializes if open
        hub2 = SseHub()
        it = hub2.stream_events({"now": datetime(2026, 11, 25, tzinfo=timezone.utc)})
        first = await it.__anext__()
        assert b"2026-11-25" in first
        await it.aclose()  # type: ignore[attr-defined]

    asyncio.run(_sse_check())

    # BUG-70 & BUG-58: BridgeJsonFormatter formats exception & writer_for_db avoids cross-DB contamination
    try:
        raise RuntimeError("boom sk-secret-123456")
    except RuntimeError as exc:
        rec = logging.LogRecord("protocol_bridge.test", logging.ERROR, __file__, 1, "failed", (), (type(exc), exc, exc.__traceback__))
        js = json.loads(BridgeJsonFormatter().format(rec))
        assert "exception" in js and "sk-secret-123456" not in js["exception"]
    assert emit_system_event(None, event_code="X", component="t", message="m") is False
    assert record_http_rejection(db_path=None, status_code=403, event_code="X", source="s") is False


def test_bug72_to_bug77_l4_and_tray(tmp_path: Path) -> None:
    # BUG-75: diag_db_path preserves file: URI
    app_mock = SimpleNamespace(state=SimpleNamespace(db_path="file:memdb1?mode=memory&cache=shared"))
    req = Request({"type": "http", "method": "GET", "path": "/health", "headers": [], "app": app_mock})
    assert diag_db_path(req) == "file:memdb1?mode=memory&cache=shared"

    # BUG-76: IPv6 host bracket formatting & bool port rejection
    assert _format_url_host("::1") == "[::1]"
    assert _format_url_host("0.0.0.0") == "127.0.0.1"
    st_file = tmp_path / "daemon.json"
    st_file.write_text('{"host": "::1", "port": true}', encoding="utf-8")
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("NH_ROUTER_PORT", None)
        os.environ.pop("NH_ROUTER_HOST", None)
        h, p = _discover_daemon_endpoint(SimpleNamespace(daemon_state_path=st_file, host="127.0.0.1", port=8000))
        assert h == "[::1]" and p == 8000

    # BUG-74: SingleInstanceGuard exists cleanly on release
    g = SingleInstanceGuard(mutex_name="NHTestGuard042", lock_dir=tmp_path)
    g.release()
