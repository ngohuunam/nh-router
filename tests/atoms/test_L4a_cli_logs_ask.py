"""Unit tests for L4a_cli/cli_logs_ask (Step 2 RED -> Step 4 GREEN)."""
from __future__ import annotations

import json
import time
from contextlib import closing
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.repo_routing_drafts import apply_routing_snapshot
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L4a_cli.cli_logs_ask import register_commands
from app.atoms.L4a_cli.cli_runtime import (
    EXIT_AUTH,
    EXIT_NOT_FOUND,
    EXIT_OK,
    EXIT_VALIDATION,
    open_cli_db,
    run_cli,
)


def _seed_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, with_logs: bool = True) -> Path:
    db_file = tmp_path / "logs_ask_test.db"
    monkeypatch.setenv("NH_ROUTER_DB", str(db_file))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-key-for-m3-logs-ask")
    monkeypatch.delenv("NH_CLI_DEFAULT_PRINCIPAL", raising=False)
    monkeypatch.delenv("NH_OUTPUT", raising=False)
    now = time.time()
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            create_provider(
                tx,
                {
                    "id": "prov-a",
                    "name": "Prov A",
                    "prefix": "A",
                    "base_url": "https://api.openai.com/v1",
                    "protocol": "openai",
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                },
            )
            create_leg(
                tx,
                {
                    "id": "A-1",
                    "provider_id": "prov-a",
                    "name": "Leg A-1",
                    "model_id": "gpt-5",
                    "max_context": 200000,
                    "allow_context_up_to": 200000,
                    "max_output": 32000,
                    "allow_output_up_to": 32000,
                },
            )
            create_leg(
                tx,
                {
                    "id": "C-1",
                    "provider_id": "prov-a",
                    "name": "Leg C-1",
                    "model_id": "gpt-5-mini",
                    "max_context": 200000,
                    "allow_context_up_to": 200000,
                    "max_output": 32000,
                    "allow_output_up_to": 32000,
                },
            )
            add_leg_credential(tx, "A-1", {"id": "cred-a1", "label": "K1", "secret": "sk-test-a1-1111"})
            add_leg_credential(tx, "C-1", {"id": "cred-c1", "label": "K2", "secret": "sk-test-c1-2222"})
            apply_routing_snapshot(
                tx,
                snapshot={"templates": [{"id": "tpl-chuan", "name": "Chuẩn", "sort_order": 0, "leg_ids": ["A-1", "C-1"]}]},
                new_version=2,
                diff_summary="Seed tpl-chuan",
                committed_by="seed",
            )
            create_client(tx, {"id": "cli-claude", "name": "Claude Code", "text_tool_template": "tpl-chuan"})
            if with_logs:
                record_request_log(
                    tx,
                    {
                        "request_id": "req-ok-1",
                        "timestamp": now - 60,
                        "session_id": "sess-1",
                        "turn_id": "turn-1",
                        "client_id": "cli-claude",
                        "client_label": "Claude Code",
                        "template_id": "tpl-chuan",
                        "template_name": "Chuẩn",
                        "provider_id": "prov-a",
                        "leg_id": "A-1",
                        "model_id": "gpt-5",
                        "request_type": "TEXT_TOOL",
                        "outcome_category": "success",
                        "status_code": 200,
                        "input_tokens": 1000,
                        "cached_tokens": 400,
                        "output_tokens": 200,
                        "cost_vnd": 120.5,
                        "official_cost_vnd": 200.0,
                        "saved_vnd": 79.5,
                        "latency_ms": 350.0,
                        "user_prompt": "hello router",
                    },
                    attempts=[{"leg_id": "A-1", "provider_id": "prov-a", "model_id": "gpt-5", "status_code": 200, "latency_ms": 350.0}],
                )
                record_request_log(
                    tx,
                    {
                        "request_id": "req-gate-2",
                        "timestamp": now - 30,
                        "session_id": "sess-1",
                        "turn_id": "turn-2",
                        "client_id": "cli-claude",
                        "client_label": "Claude Code",
                        "template_id": "tpl-chuan",
                        "template_name": "Chuẩn",
                        "provider_id": "prov-a",
                        "leg_id": "C-1",
                        "model_id": "gpt-5-mini",
                        "request_type": "VISION",
                        "outcome_category": "gate_blocked_all",
                        "status_code": 503,
                        "input_tokens": 500,
                        "cached_tokens": 0,
                        "output_tokens": 0,
                        "cost_vnd": 0.0,
                        "latency_ms": 12.0,
                        "user_prompt": "vision gate test",
                    },
                )
    return db_file


def test_logs_requests_turns_show_and_filters(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    assert callable(register_commands)

    c1, e1 = run_cli(["logs", "requests", "--limit", "50", "--page", "1", "--json"], emit=False)
    assert c1 == EXIT_OK and e1["data"]["total"] == 2

    # outcome=gate_blocked_only -> gate_blocked_all, outcome=200 -> status_code=200, --cache-status hit/miss, --q, --leg, --type, --client
    c_gb, e_gb = run_cli(["logs", "requests", "--outcome", "gate_blocked_only", "--json"], emit=False)
    assert c_gb == EXIT_OK and [it["request_id"] for it in e_gb["data"]["items"]] == ["req-gate-2"]

    c_200, e_200 = run_cli(
        [
            "logs", "requests", "--outcome", "200", "--cache-status", "hit", "--q", "gpt-5",
            "--leg", "A-1", "--type", "TEXT_TOOL", "--client", "cli-claude", "--json",
        ],
        emit=False,
    )
    assert c_200 == EXIT_OK and [it["request_id"] for it in e_200["data"]["items"]] == ["req-ok-1"]
    assert run_cli(["logs", "requests", "--q", "hello router", "--json"], emit=False)[1]["data"]["total"] == 0

    assert run_cli(["logs", "requests", "--cache-status", "bogus", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["logs", "requests", "--limit", "0", "--json"], emit=False)[0] == EXIT_VALIDATION

    # logs turns
    c_t, e_t = run_cli(["logs", "turns", "--limit", "20", "--page", "1", "--json"], emit=False)
    assert c_t == EXIT_OK and e_t["data"]["total"] == 2

    # logs show found & missing
    c_sh, e_sh = run_cli(["logs", "show", "req-ok-1", "--json"], emit=False)
    assert c_sh == EXIT_OK and e_sh["data"]["request_id"] == "req-ok-1" and len(e_sh["data"]["attempts"]) == 1
    assert run_cli(["logs", "show", "req-missing", "--json"], emit=False)[0] == EXIT_NOT_FOUND


def test_logs_tag_and_export_and_dashboard(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _seed_env(monkeypatch, tmp_path)

    # Tag add, filter by tag, remove, empty tag (2), missing req (3)
    c_ta, e_ta = run_cli(["logs", "tag", "req-ok-1", "--tag", "bug-429", "--json"], emit=False)
    assert c_ta == EXIT_OK and e_ta["data"]["action"] == "added" and e_ta["data"]["tag"]["tag"] == "bug-429"
    c_flt, e_flt = run_cli(["logs", "requests", "--tag", "bug-429", "--json"], emit=False)
    assert c_flt == EXIT_OK and [it["request_id"] for it in e_flt["data"]["items"]] == ["req-ok-1"]

    c_tr, e_tr = run_cli(["logs", "tag", "req-ok-1", "--tag", "bug-429", "--remove", "--json"], emit=False)
    assert c_tr == EXIT_OK and e_tr["data"]["action"] == "removed" and e_tr["data"]["removed"] is True

    assert run_cli(["logs", "tag", "req-ok-1", "--tag", "   ", "--json"], emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["logs", "tag", "req-missing", "--tag", "x", "--json"], emit=False)[0] == EXIT_NOT_FOUND

    # Export jsonl, csv, json, --out file, and empty non-json export must NOT leak JSON metadata
    for fmt in ("jsonl", "csv", "json"):
        c_ex, e_ex = run_cli(["logs", "export", "--format", fmt, "--view", "requests", "--json"], emit=False)
        assert c_ex == EXIT_OK and e_ex["data"]["format"] == fmt and len(e_ex["data"]["content"]) > 0
    out_file = tmp_path / "export.csv"
    c_out, e_out = run_cli(["logs", "export", "--format", "csv", "--view", "turns", "--out", str(out_file), "--json"], emit=False)
    assert c_out == EXIT_OK and e_out["data"]["out"] == str(out_file) and out_file.is_file()

    # Empty export without --json must NOT emit JSON envelope/metadata
    capsys.readouterr()
    c_emp, _ = run_cli(["logs", "export", "--format", "jsonl", "--q", "no-such-match-xyz"], emit=True)
    captured = capsys.readouterr().out
    assert c_emp == EXIT_OK and '"format"' not in captured and '"content"' not in captured

    # Dashboard metrics
    c_db, e_db = run_cli(["dashboard", "metrics", "--window", "86400", "--json"], emit=False)
    assert c_db == EXIT_OK and e_db["data"]["kpis"]["cache_hit"]["total_requests"] == 2
    assert run_cli(["dashboard", "metrics", "--window", "0", "--json"], emit=False)[0] == EXIT_VALIDATION


def test_ask_nl_and_rbac_matrix(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    reload_calls: list[httpx.Request] = []
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda *a, **kw: real_client(
            *a,
            **{
                **kw,
                "transport": httpx.MockTransport(lambda req: (reload_calls.append(req), httpx.Response(200, json={"ok": True}))[1]),
            },
        ),
    )

    # query_answer
    c_q, e_q = run_cli(["ask", "hệ thống đang dùng version nào?", "--json"], emit=False)
    assert c_q == EXIT_OK and e_q["data"]["kind"] == "query_answer"

    # draft_proposal (never auto-commits, never triggers daemon reload)
    c_p, e_p = run_cli(["ask", "bỏ C-1 khỏi template Chuẩn", "--json"], emit=False)
    assert c_p == EXIT_OK and e_p["data"]["kind"] == "draft_proposal" and e_p["data"]["draft_id"]
    assert run_cli(["state", "show", "--json"], emit=False)[1]["data"]["version"] == 2
    assert reload_calls == []

    # clarification (vague prompt + forbidden verbs commit/undo/reveal blocked)
    c_c, e_c = run_cli(["ask", "làm gì đó đi", "--json"], emit=False)
    assert c_c == EXIT_OK and e_c["data"]["kind"] == "clarification"
    for forbidden_prompt in ("hãy commit bản nháp này", "undo version", "reveal key A-1"):
        c_fb, e_fb = run_cli(["ask", forbidden_prompt, "--json"], emit=False)
        assert c_fb == EXIT_OK and e_fb["data"]["kind"] == "clarification" and "draft_id" not in e_fb["data"]

    # Empty prompt -> exit 2
    assert run_cli(["ask", "   ", "--json"], emit=False)[0] == EXIT_VALIDATION

    # RBAC matrix across principals
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "internal_assistant")
    assert run_cli(["logs", "requests", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["dashboard", "metrics", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["ask", "version nào?", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["logs", "tag", "req-ok-1", "--tag", "x", "--json"], emit=False)[0] == EXIT_AUTH
    assert run_cli(["logs", "export", "--json"], emit=False)[0] == EXIT_AUTH

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "external_agent")
    assert run_cli(["logs", "export", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["logs", "tag", "req-ok-1", "--tag", "x", "--json"], emit=False)[0] == EXIT_AUTH

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "proxy_client")
    for argv in (
        ["logs", "requests", "--json"],
        ["logs", "turns", "--json"],
        ["logs", "show", "req-ok-1", "--json"],
        ["logs", "tag", "req-ok-1", "--tag", "x", "--json"],
        ["logs", "export", "--json"],
        ["dashboard", "metrics", "--json"],
        ["ask", "version?", "--json"],
    ):
        assert run_cli(argv, emit=False)[0] == EXIT_AUTH


def test_internal_assistant_ask_owns_created_draft(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "internal_assistant")
    c_ask, e_ask = run_cli(["ask", "bỏ C-1 khỏi template Chuẩn", "--json"], emit=False)
    assert c_ask == EXIT_OK and e_ask["data"]["kind"] == "draft_proposal"
    did = e_ask["data"]["draft_id"]
    assert run_cli(["draft", "validate", did, "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["draft", "discard", did, "--json"], emit=False)[0] == EXIT_OK


def test_logs_extended_filters_ro_db(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _seed_env(monkeypatch, tmp_path)
    from contextlib import closing
    from app.atoms.L1_persistence.repo_logs_write import record_request_log
    from app.atoms.L1_persistence.sqlite_tx import transaction
    from app.atoms.L4a_cli.cli_runtime import EXIT_VALIDATION, open_cli_db

    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            record_request_log(
                tx,
                {"request_id": "req-ext-1", "trace_id": "trc-ext-1", "timestamp": 2000.0,
                 "outcome_category": "final_error", "status_code": 504, "final_error_class": "timeout"},
            )
    rc, env = run_cli(["logs", "requests", "--error-class", "timeout", "--trace-id", "trc-ext-1", "--since", "1900", "--json"], emit=False)
    assert rc == EXIT_OK and env["data"]["total"] == 1
    rc_bad, _ = run_cli(["logs", "requests", "--since", "not-a-timestamp", "--json"], emit=False)
    assert rc_bad == EXIT_VALIDATION


def test_rem19_logs_since_rejects_negative_and_non_finite(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _seed_env(monkeypatch, tmp_path)
    for argv in (
        ["logs", "requests", "--since", "-5", "--json"],
        ["logs", "turns", "--since", "-0.1", "--json"],
        ["logs", "export", "--since", "-1", "--json"],
        ["logs", "requests", "--since", "nan", "--json"],
        ["logs", "requests", "--since", "inf", "--json"],
        ["logs", "requests", "--since", "1960-01-01T00:00:00Z", "--json"],
    ):
        assert run_cli(argv, emit=False)[0] == EXIT_VALIDATION
    assert run_cli(["logs", "requests", "--since", "0", "--json"], emit=False)[0] == EXIT_OK
    assert run_cli(["logs", "requests", "--since", "-0.0", "--json"], emit=False)[0] == EXIT_OK


def test_cli_logs_facets_turn_requests_and_v050_filters(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    db_file = _seed_env(monkeypatch, tmp_path)
    from app.atoms.L0_foundation.log_correlation import utc_iso_ms
    from app.atoms.L1_persistence.repo_logs_diagnostics import insert_diagnostic_events, insert_system_events

    now = time.time()
    with closing(open_cli_db(db_file)) as conn:
        with transaction(conn) as tx:
            insert_diagnostic_events(
                tx,
                [{"ts_utc": utc_iso_ms(now - 5), "severity": "WARNING", "category": "response_drift",
                  "event_code": "CLI_DRIFT", "source": "pb", "request_id": "req-ok-1", "message_redacted": "drift"}],
            )
            insert_system_events(
                tx,
                [{"ts_utc": utc_iso_ms(now - 2), "severity": "INFO", "category": "lifecycle",
                  "event_code": "CLI_SYS", "component": "main", "message_redacted": "boot"}],
            )

    c_req, e_req = run_cli(
        ["logs", "requests", "--since", "24h", "--until", "1s", "--provider", "prov-a",
         "--status-code", "200,5xx", "--sort-by", "latency_ms", "--sort-dir", "asc", "--no-summary", "--json"],
        emit=False,
    )
    assert c_req == EXIT_OK and e_req["data"]["total"] == 2 and e_req["data"]["summary"] is None
    assert e_req["data"]["items"][0]["request_id"] == "req-gate-2"

    c_fac, e_fac = run_cli(["logs", "facets", "--since", "24h", "--outcome", "success", "--json"], emit=False)
    assert c_fac == EXIT_OK and e_fac["data"]["total"] == 1 and len(e_fac["data"]["outcomes"]) == 2
    assert "counters" in e_fac["data"] and "providers" in e_fac["data"]

    c_tr, e_tr = run_cli(["logs", "turn-requests", "sess-1", "turn-1", "--outcome", "200", "--leg-id", "A-1", "--json"], emit=False)
    assert c_tr == EXIT_OK and e_tr["data"]["turn_totals"]["cnt"] == 1
    assert e_tr["data"]["items"][0]["request_id"] == "req-ok-1"

    c_tn, e_tn = run_cli(["logs", "turns", "--turn-scope", "turns", "--min-turn-requests", "1", "--json"], emit=False)
    assert c_tn == EXIT_OK and e_tn["data"]["total"] == 2

    c_ed, e_ed = run_cli(["logs", "export", "--view", "diagnostics", "--format", "jsonl", "--event-code", "CLI_DRIFT", "--json"], emit=False)
    assert c_ed == EXIT_OK and "CLI_DRIFT" in e_ed["data"]["content"]

    c_es, e_es = run_cli(["logs", "export", "--view", "system", "--format", "json", "--component", "main", "--json"], emit=False)
    assert c_es == EXIT_OK and "CLI_SYS" in e_es["data"]["content"]

    monkeypatch.setenv("NH_CLI_DEFAULT_PRINCIPAL", "proxy_client")
    assert run_cli(["logs", "facets", "--json"], emit=False)[0] == EXIT_AUTH
    assert run_cli(["logs", "turn-requests", "sess-1", "turn-1", "--json"], emit=False)[0] == EXIT_AUTH

