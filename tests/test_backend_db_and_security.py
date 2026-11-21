"""Kiểm thử Wave 1: SQLite 13+3 bảng, AEAD, SSRF Guard, Snapshot & Retention 60 ngày."""
from __future__ import annotations

import time
import pytest

from app.db.db_atoms.crypto_aead import (
    decrypt_secret,
    encrypt_secret,
    hash_token,
    mask_secret_4_tail,
)
from app.db.db_atoms.maintenance_retention_60d import purge_expired_logs
from app.db.db_atoms.repo_legs_and_credentials import (
    get_credential,
    insert_credential,
    insert_leg,
)
from app.db.db_atoms.repo_logs_query_and_turns import (
    query_requests_paginated,
    query_turn_children_batch,
    query_turns_paginated,
)
from app.db.db_atoms.repo_providers_and_wallets import insert_provider
from app.db.db_atoms.repo_sessions_and_attempts import insert_request_with_attempts
from app.db.db_atoms.repo_tags_and_export import add_log_tag, export_logs_content
from app.db.db_atoms.snapshot_store import SnapshotStore, build_snapshot_from_conn
from app.db.db_atoms.ssrf_outbound_guard import validate_outbound_url
from app.db.storage import StorageManager


def test_schema_seed_and_fk_constraints() -> None:
    storage = StorageManager(":memory:")
    with storage.read_conn() as conn:
        tables = {
            r["name"]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        expected = {
            "providers", "legs", "leg_credentials", "key_reveal_logs", "wallet_snapshots",
            "templates", "template_legs", "clients", "client_assignments",
            "routing_state_meta", "routing_drafts", "routing_versions",
            "sessions", "request_logs", "request_attempts", "log_tags",
        }
        assert expected.issubset(tables)

        # BR-08: leg_credentials không còn cột provider_id dư thừa
        cred_cols = {r["name"] for r in conn.execute("PRAGMA table_info(leg_credentials)").fetchall()}
        assert "provider_id" not in cred_cols
        assert "secret_ciphertext" in cred_cols

        # BR-02: request_logs không còn cột client_token
        log_cols = {r["name"] for r in conn.execute("PRAGMA table_info(request_logs)").fetchall()}
        assert "client_token" not in log_cols

        # Seed mặc định có template Chuẩn và client nội bộ Assistant
        assert conn.execute("SELECT name FROM templates WHERE id='tpl-chuan'").fetchone()["name"] == "Chuẩn"
        assistant = conn.execute("SELECT is_internal FROM clients WHERE id='cli-assistant'").fetchone()
        assert assistant is not None and assistant["is_internal"] == 1
    storage.close()


def test_aead_crypto_and_ssrf_guard() -> None:
    ct = encrypt_secret("sk-real-secret-123456abcd", secret_key="unit-test-master-key")
    assert "sk-real-secret" not in ct
    assert decrypt_secret(ct, secret_key="unit-test-master-key") == "sk-real-secret-123456abcd"
    assert mask_secret_4_tail("sk-real-secret-123456abcd") == "sk-••••••••abcd"
    assert len(hash_token("sk-client-abc")) == 64

    with pytest.raises(ValueError, match="SSRF"):
        validate_outbound_url("https://127.0.0.1:8080/v1")
    with pytest.raises(ValueError, match="SSRF"):
        validate_outbound_url("http://169.254.169.254/latest/meta-data", allow_insecure_local=True)
    with pytest.raises(ValueError, match="Scheme"):
        validate_outbound_url("http://example.com/v1", allow_insecure_local=False)
    assert (
        validate_outbound_url(
            "http://127.0.0.1:11434/v1",
            allow_insecure_local=True,
            allowed_local_hosts=("127.0.0.1",),
        )
        == "http://127.0.0.1:11434/v1"
    )


def test_transaction_rollback_snapshot_and_logs_accounting() -> None:
    storage = StorageManager(":memory:")
    # Transaction rollback khi lỗi ở bước 2 -> provider cũng không được lưu
    with pytest.raises(RuntimeError):
        with storage.transaction() as conn:
            insert_provider(
                conn,
                {
                    "id": "prov-a", "name": "Provider A", "prefix": "A",
                    "base_url": "https://api.example.com", "protocol": "openai",
                    "auth_mode": "api_key", "billing_mode": "topup",
                },
            )
            raise RuntimeError("boom")

    with storage.read_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM providers").fetchone()[0] == 0

    with storage.transaction() as conn:
        insert_provider(
            conn,
            {
                "id": "prov-a", "name": "Provider A", "prefix": "A",
                "base_url": "https://api.example.com", "protocol": "openai",
                "auth_mode": "api_key", "billing_mode": "topup",
            },
        )
        insert_leg(
            conn,
            {
                "id": "A-1", "provider_id": "prov-a", "name": "A-1", "model_id": "gpt-4o",
                "catalog_capabilities": {"TEXT": {"supported": True, "mode": "allow"}},
            },
        )
        insert_credential(
            conn,
            {
                "id": "cred-1", "leg_id": "A-1", "cred_type": "api_key", "label": "k1",
                "secret_ciphertext": encrypt_secret("sk-test-key-9999"),
                "masked_value": mask_secret_4_tail("sk-test-key-9999"),
                "key_fingerprint": "fp1",
            },
        )
        cred = get_credential(conn, "cred-1")
        assert cred is not None and cred["provider_id"] == "prov-a"

    store = SnapshotStore()
    snap = store.rebuild_from_storage(storage)
    assert snap.version == 1 and "A-1" in snap.legs
    assert store.publish_if_newer(snap) is False  # same version -> monotonic reject

    with storage.read_conn() as conn:
        snap2 = build_snapshot_from_conn(conn)
    assert snap2.version == 1

    # BI-05: request_logs cộng dồn chi phí từ attempts; BI-08: turn_id không rỗng
    with storage.transaction() as conn:
        insert_request_with_attempts(
            conn,
            {
                "request_id": "req-1", "timestamp": time.time(), "session_id": "", "turn_id": "",
                "client_id": "cli-assistant", "client_label": "Assistant",
                "request_type": "TEXT_TOOL", "outcome_category": "recovered",
                "input_tokens": 100, "cached_tokens": 50, "output_tokens": 20,
            },
            [
                {"attempt_no": 1, "leg_id": "A-1", "attempt_kind": "upstream_call", "status_code": 502, "cost_vnd": 10.0, "official_cost_vnd": 15.0},
                {"attempt_no": 2, "leg_id": "A-1", "attempt_kind": "upstream_call", "status_code": 200, "cost_vnd": 40.0, "official_cost_vnd": 60.0},
            ],
        )
        add_log_tag(conn, "request", "req-1", "kiem-tra")

    with storage.read_conn() as conn:
        res = query_requests_paginated(conn, {"tags": ["kiem-tra"]})
        assert res["total"] == 1
        assert res["items"][0]["cost_vnd"] == 50.0
        assert res["items"][0]["turn_id"] == "single_req-1"
        turns = query_turns_paginated(conn, {})
        assert turns["total"] == 1
        children = query_turn_children_batch(conn, turns["items"][0]["session_id"], turns["items"][0]["turn_id"])
        assert len(children["items"]) == 1
        exported = export_logs_content(conn, {}, view="requests", fmt="jsonl")
        assert "sk-client-assistant" not in exported

    # Retention 60 ngày: chèn 1 log 65 ngày trước và purge
    old_ts = time.time() - 65 * 86400
    with storage.transaction() as conn:
        insert_request_with_attempts(
            conn,
            {"request_id": "req-old", "timestamp": old_ts, "request_type": "TEXT_TOOL", "outcome_category": "success"},
            [{"attempt_no": 1, "leg_id": "A-1", "attempt_kind": "upstream_call", "status_code": 200}],
        )
    purge_res = purge_expired_logs(storage, retention_days=60, batch_size=10)
    assert purge_res["deleted_request_logs"] == 1
    storage.close()
