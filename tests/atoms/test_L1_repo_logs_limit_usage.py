"""Unit tests for L1_persistence/repo_logs_limit_usage."""
from __future__ import annotations

from pathlib import Path

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_logs_limit_usage import (
    enrich_request_limit_usage,
    enrich_session_limit_usage,
    enrich_turn_limit_usage,
    load_catalog_limit_rules,
)
from app.atoms.L1_persistence.repo_logs_query import get_request_detail, get_turn_requests, query_request_logs, query_turn_logs
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def _seed_base(conn, *, prov_id: str = "prov-x", prov_name: str = "Xingchi", leg_id: str = "X-1",
               p_lim: tuple[int, int, str] | None = None, l_lim: tuple[int, int, str] | None = None,
               c_lim: tuple[int, int, str] | None = None, cred_secret: str = "sk-test-secret-1111") -> dict[str, str]:
    p_payload = {
        "id": prov_id, "name": prov_name, "prefix": prov_id[-1].upper(),
        "base_url": "https://api.example.com", "protocol": "openai",
        "auth_mode": "api_key", "billing_mode": "topup",
    }
    if p_lim is not None:
        p_payload.update({"max_requests_per_turn": p_lim[1], "allow_requests_per_turn": p_lim[0], "turn_limit_scope": p_lim[2]})
    create_provider(conn, p_payload, now=1.0)
    l_payload = {"id": leg_id, "provider_id": prov_id, "name": f"{prov_name} Leg", "model_id": "gpt-4o"}
    if l_lim is not None:
        l_payload.update({"max_requests_per_turn": l_lim[1], "allow_requests_per_turn": l_lim[0], "turn_limit_scope": l_lim[2]})
    create_leg(conn, l_payload, now=1.0)
    c_payload = {"cred_type": "api_key", "label": "Primary", "secret": cred_secret}
    if c_lim is not None:
        c_payload.update({"max_requests_per_turn": c_lim[1], "allow_requests_per_turn": c_lim[0], "turn_limit_scope": c_lim[2]})
    cred = add_leg_credential(conn, leg_id, c_payload, now=1.0)
    return {"cred_id": cred["id"], "fp": cred["key_fingerprint"], "masked": cred["masked_value"]}


def test_fast_path_no_limits_configured(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-1")
    db = tmp_path / "nolim.db"
    init_database(db)
    with transaction(db) as conn:
        _seed_base(conn)
        record_request_log(conn, {"request_id": "r1", "session_id": "s1", "turn_id": "t1", "timestamp": 10.0,
                                  "provider_id": "prov-x", "leg_id": "X-1", "status_code": 200})
        assert load_catalog_limit_rules(conn) is None
        reqs = query_request_logs(conn)["items"]
        assert reqs[0]["limit_usage"] == []
        turns = query_turn_logs(conn)["items"]
        assert turns[0]["limit_usage"] == []
        assert enrich_session_limit_usage(conn, [{"session_id": "s1"}])[0]["limit_usage"] == []


def test_session_scope_cumulative_and_failed_requests_do_not_increment(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-2")
    db = tmp_path / "sess.db"
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, p_lim=(105, 105, "session"))
        # Turn 1: 5 successful 2xx + 1 failed 502
        for i in range(1, 6):
            record_request_log(conn, {
                "request_id": f"r-t1-{i}", "session_id": "s1", "turn_id": "t1", "timestamp": 100.0 + i,
                "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
                "status_code": 200, "outcome_category": "success",
            })
        record_request_log(conn, {
            "request_id": "r-t1-err", "session_id": "s1", "turn_id": "t1", "timestamp": 106.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 502, "outcome_category": "final_error", "final_error_class": "5xx",
        })
        # Turn 2: 2 more successful 2xx -> cumulative 6 and 7
        for i in range(1, 3):
            record_request_log(conn, {
                "request_id": f"r-t2-{i}", "session_id": "s1", "turn_id": "t2", "timestamp": 200.0 + i,
                "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
                "status_code": 200, "outcome_category": "success",
            })
        reqs = {r["request_id"]: r for r in query_request_logs(conn)["items"]}
        assert reqs["r-t1-1"]["limit_usage"] == [{
            "level": "provider", "scope": "session", "target_id": "prov-x", "target_label": "Xingchi",
            "used": 1, "allow": 105, "max": 105, "exceeded": False,
        }]
        assert reqs["r-t1-5"]["limit_usage"][0]["used"] == 5
        assert reqs["r-t1-err"]["limit_usage"][0]["used"] == 5
        assert reqs["r-t1-err"]["limit_usage"][0]["exceeded"] is False
        assert reqs["r-t2-2"]["limit_usage"][0]["used"] == 7

        detail = get_request_detail(conn, "r-t2-1")
        assert detail is not None and detail["limit_usage"][0]["used"] == 6

        children = get_turn_requests(conn, "s1", "t2")["items"]
        assert [c["limit_usage"][0]["used"] for c in children] == [6, 7]

        turns = {t["turn_id"]: t for t in query_turn_logs(conn)["items"]}
        assert turns["t1"]["limit_usage"][0]["used"] == 5
        assert turns["t2"]["limit_usage"][0]["used"] == 7

        sess = enrich_session_limit_usage(conn, [{"session_id": "s1"}])[0]
        assert sess["limit_usage"][0]["used"] == 7


def test_turn_scope_and_fallback_semantics(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-3")
    db = tmp_path / "fallback.db"
    init_database(db)
    with transaction(db) as conn:
        _seed_base(conn, p_lim=(105, 105, "session"), l_lim=(18, 20, "turn"))
        # Real turn: both session (provider) and turn (leg) apply
        record_request_log(conn, {
            "request_id": "r-real", "session_id": "s1", "turn_id": "t1", "timestamp": 10.0,
            "provider_id": "prov-x", "leg_id": "X-1", "status_code": 200,
            "session_source": "header", "turn_source": "header",
        })
        # Fallback turn with valid session: session scope STILL counts (2/105), turn scope skipped!
        record_request_log(conn, {
            "request_id": "r-fb-turn", "session_id": "s1", "turn_id": "single_fb", "timestamp": 20.0,
            "provider_id": "prov-x", "leg_id": "X-1", "status_code": 200,
            "session_source": "header", "turn_source": "fallback",
        })
        # Fallback session: session scope skipped too!
        record_request_log(conn, {
            "request_id": "r-fb-sess", "session_id": "sess_fb", "turn_id": "single_fb2", "timestamp": 30.0,
            "provider_id": "prov-x", "leg_id": "X-1", "status_code": 200,
            "session_source": "fallback", "turn_source": "fallback",
        })
        reqs = {r["request_id"]: r["limit_usage"] for r in query_request_logs(conn)["items"]}
        assert {(e["level"], e["scope"], e["used"]) for e in reqs["r-real"]} == {
            ("leg", "turn", 1), ("provider", "session", 1),
        }
        assert reqs["r-fb-turn"] == [{
            "level": "provider", "scope": "session", "target_id": "prov-x", "target_label": "Xingchi",
            "used": 2, "allow": 105, "max": 105, "exceeded": False,
        }]
        assert reqs["r-fb-sess"] == []


def test_three_level_sorting_and_reactive_exceeded_precision(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-4")
    db = tmp_path / "three.db"
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, p_lim=(105, 105, "session"), l_lim=(3, 5, "turn"), c_lim=(4, 6, "turn"))
        for i in range(1, 4):
            record_request_log(conn, {
                "request_id": f"ok-{i}", "session_id": "s1", "turn_id": "t1", "timestamp": 10.0 + i,
                "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"], "status_code": 200,
            })
        # Blocked request when Leg is at 3/3 (exceeded), Cred at 3/4 (not exceeded), Provider at 3/105 (not exceeded)
        record_request_log(conn, {
            "request_id": "blk-leg", "session_id": "s1", "turn_id": "t1", "timestamp": 14.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 400, "outcome_category": "client_4xx", "final_error_class": "turn_limit",
        })
        # Reactive early cap in turn 2 when used=1 (< all allows): ONLY provider (reactive target) marked exceeded
        record_request_log(conn, {
            "request_id": "t2-ok", "session_id": "s1", "turn_id": "t2", "timestamp": 20.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"], "status_code": 200,
        })
        record_request_log(conn, {
            "request_id": "t2-react", "session_id": "s1", "turn_id": "t2", "timestamp": 21.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 400, "outcome_category": "client_4xx", "final_error_class": "turn_limit",
        })
        reqs = {r["request_id"]: r["limit_usage"] for r in query_request_logs(conn)["items"]}
        # blk-leg: leg exceeded first, then cred (3/4=75%), then provider (3/105=2.8%) — provider NOT exceeded!
        assert [(e["level"], e["used"], e["exceeded"]) for e in reqs["blk-leg"]] == [
            ("leg", 3, True), ("credential", 3, False), ("provider", 3, False),
        ]
        # t2-react: reactive hit early -> ONLY provider marked exceeded (matches resolve_reactive_exhaust_target)
        assert [(e["level"], e["exceeded"]) for e in reqs["t2-react"]] == [
            ("provider", True), ("leg", False), ("credential", False),
        ]


def test_gate_blocked_empty_fp_surfaces_exhausted_cred_and_multi_leg_turn(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-5")
    db = tmp_path / "cred_gate.db"
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, prov_id="prov-a", prov_name="ProvA", leg_id="A-1", c_lim=(2, 2, "turn"))
        create_leg(conn, {"id": "A-2", "provider_id": "prov-a", "name": "Leg A2", "model_id": "gpt-4o-mini",
                          "max_requests_per_turn": 10, "allow_requests_per_turn": 8, "turn_limit_scope": "turn"}, now=1.0)
        for i in range(1, 3):
            record_request_log(conn, {
                "request_id": f"ca-{i}", "session_id": "s1", "turn_id": "t1", "timestamp": 10.0 + i,
                "provider_id": "prov-a", "leg_id": "A-1", "key_fingerprint": meta["fp"], "status_code": 200,
            })
        record_request_log(conn, {
            "request_id": "ca-blk", "session_id": "s1", "turn_id": "t1", "timestamp": 13.0,
            "provider_id": "prov-a", "leg_id": "A-1", "key_fingerprint": "",
            "status_code": 503, "outcome_category": "gate_blocked_all",
        })
        record_request_log(conn, {
            "request_id": "ca-a2", "session_id": "s1", "turn_id": "t1", "timestamp": 14.0,
            "provider_id": "prov-a", "leg_id": "A-2", "status_code": 200,
        })
        reqs = {r["request_id"]: r["limit_usage"] for r in query_request_logs(conn)["items"]}
        assert len(reqs["ca-blk"]) == 1 and reqs["ca-blk"][0]["level"] == "credential"
        assert reqs["ca-blk"][0]["used"] == 2 and reqs["ca-blk"][0]["exceeded"] is True

        turn = query_turn_logs(conn)["items"][0]
        assert [(e["level"], e["target_id"], e["used"], e["exceeded"]) for e in turn["limit_usage"]] == [
            ("credential", meta["cred_id"], 2, True), ("leg", "A-2", 1, False),
        ]
        # Verify turn-scope peak on session row when t2 has 1 hit and t1 has 2 hits
        record_request_log(conn, {
            "request_id": "t2-ca", "session_id": "s1", "turn_id": "t2", "timestamp": 30.0,
            "provider_id": "prov-a", "leg_id": "A-1", "key_fingerprint": meta["fp"], "status_code": 200,
        })
        sess = enrich_session_limit_usage(conn, [{"session_id": "s1"}])[0]
        assert sess["limit_usage"][0]["target_id"] == meta["cred_id"]
        assert sess["limit_usage"][0]["used"] == 2
        assert enrich_request_limit_usage(conn, []) == []
        assert enrich_turn_limit_usage(conn, []) == []


def test_prior_session_turns_telemetry_resumed_monotonic_and_immediate_400_block(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-usage-key-6")
    db = tmp_path / "prior_tel.db"
    init_database(db)
    with transaction(db) as conn:
        meta = _seed_base(conn, p_lim=(104, 105, "session"), l_lim=(18, 20, "turn"))
        # Resumed session s-res: prior=80, 1 router 2xx -> 81/105 (turn scope stays 1/20)
        record_request_log(conn, {
            "request_id": "res-1", "session_id": "s-res", "turn_id": "t1", "timestamp": 100.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 200, "outcome_category": "success", "prior_session_turns": 80,
            "session_source": "header:x-session-id", "turn_source": "payload:user_turn",
        })
        # External gap jump on t2: prior=95, 2nd router 2xx -> 97/105
        record_request_log(conn, {
            "request_id": "res-2", "session_id": "s-res", "turn_id": "t2", "timestamp": 110.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 200, "outcome_category": "success", "prior_session_turns": 95,
            "session_source": "header:x-session-id", "turn_source": "payload:user_turn",
        })
        # /compact drop still records monotonic 95 (or even if older row had 0, prefix-max keeps 95) -> 98/105
        record_request_log(conn, {
            "request_id": "res-3", "session_id": "s-res", "turn_id": "t3", "timestamp": 120.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 200, "outcome_category": "success", "prior_session_turns": 0,
            "session_source": "header:x-session-id", "turn_source": "payload:user_turn",
        })
        # Immediate 400 block on resumed session s-blk (0 2xx rows, prior=105) -> 105/105 exceeded=True
        record_request_log(conn, {
            "request_id": "blk-1", "session_id": "s-blk", "turn_id": "t1", "timestamp": 200.0,
            "provider_id": "prov-x", "leg_id": "X-1", "key_fingerprint": meta["fp"],
            "status_code": 400, "outcome_category": "client_4xx", "final_error_class": "turn_limit",
            "prior_session_turns": 105, "session_source": "header:x-session-id", "turn_source": "payload:user_turn",
        })

        reqs = {r["request_id"]: r["limit_usage"] for r in query_request_logs(conn)["items"]}
        r1_map = {(e["level"], e["scope"]): e for e in reqs["res-1"]}
        assert r1_map[("provider", "session")]["used"] == 81
        assert r1_map[("provider", "session")]["max"] == 105
        assert r1_map[("provider", "session")]["exceeded"] is False
        assert r1_map[("leg", "turn")]["used"] == 1

        r2_p = next(e for e in reqs["res-2"] if e["scope"] == "session")
        r3_p = next(e for e in reqs["res-3"] if e["scope"] == "session")
        assert r2_p["used"] == 97 and r3_p["used"] == 98

        blk_p = next(e for e in reqs["blk-1"] if e["scope"] == "session")
        assert blk_p["used"] == 105 and blk_p["max"] == 105 and blk_p["exceeded"] is True

        sess_res = enrich_session_limit_usage(conn, [{"session_id": "s-res"}, {"session_id": "s-blk"}])
        assert sess_res[0]["limit_usage"][0]["used"] == 98
        assert sess_res[1]["limit_usage"][0]["used"] == 105 and sess_res[1]["limit_usage"][0]["exceeded"] is True
