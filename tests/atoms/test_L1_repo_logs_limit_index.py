"""Unit tests for L1_persistence/repo_logs_limit_index."""
from __future__ import annotations

from pathlib import Path

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_logs_limit_index import (
    build_group_entries,
    chunks,
    fetch_2xx_index,
    load_catalog_limit_rules,
    sort_limit_entries,
)
from app.atoms.L1_persistence.repo_logs_write import record_request_log
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction


def test_load_rules_legacy_allow_fallback_and_sorting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-limit-index-key")
    db = tmp_path / "lidx.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(conn, {
            "id": "prov-i", "name": "IndexProv", "prefix": "I", "base_url": "https://api.example.com",
            "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup",
            "max_requests_per_turn": 20, "turn_limit_scope": "session",
        }, now=1.0)
        create_leg(conn, {"id": "I-1", "provider_id": "prov-i", "name": "Leg I1", "model_id": "gpt-4o",
                          "max_requests_per_turn": 10, "allow_requests_per_turn": 8, "turn_limit_scope": "turn"}, now=1.0)
        cred = add_leg_credential(conn, "I-1", {
            "cred_type": "api_key", "label": "K1", "secret": "sk-idx-12345678",
            "max_requests_per_turn": 10, "allow_requests_per_turn": 8, "turn_limit_scope": "turn",
        }, now=1.0)
        # Simulate legacy row with only max_requests_per_turn populated
        conn.execute("UPDATE providers SET allow_requests_per_turn = NULL WHERE id = 'prov-i'")

        rules = load_catalog_limit_rules(conn)
        assert rules is not None
        assert rules["prov"]["prov-i"]["allow"] == 18 and rules["prov"]["prov-i"]["max"] == 20
        assert "K1" in rules["cred"][("I-1", cred["key_fingerprint"])]["target_label"]

        record_request_log(conn, {
            "request_id": "i1", "session_id": "s1", "turn_id": "t1", "timestamp": 10.0,
            "provider_id": "", "leg_id": "I-1", "key_fingerprint": cred["key_fingerprint"], "status_code": 200,
        })
        idx = fetch_2xx_index(conn, ["s1"], rules)
        assert len(idx["sp"][("s1", "prov-i")]) == 1
        entries = build_group_entries(
            rules, idx, sid="s1", tid="t1", pid="prov-i", lid="I-1", kfp=cred["key_fingerprint"],
            real_turn=True, real_sess=True, has_tl=False, has_gb=False, cutoff=None,
        )
        # Tie-breaker: cred before leg when equal used/allow (1/8)
        sorted_req = sort_limit_entries(list(entries))
        assert [e["level"] for e in sorted_req] == ["credential", "leg", "provider"]
        # Session view prefers scope == "session" first
        sorted_sess = sort_limit_entries(list(entries), prefer_session=True)
        assert sorted_sess[0]["scope"] == "session"
        assert list(chunks(["a", "b", "c"], 2)) == [["a", "b"], ["c"]]
