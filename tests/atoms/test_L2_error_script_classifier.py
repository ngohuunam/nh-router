"""Unit tests for L2_domain/error_script_classifier."""
from __future__ import annotations

from pathlib import Path

from app.atoms.L1_persistence.repo_catalog_creds import add_leg_credential
from app.atoms.L1_persistence.repo_catalog_legs import create_leg
from app.atoms.L1_persistence.repo_catalog_providers import create_provider
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.error_script_classifier import (
    classify_upstream_failure,
    persist_credential_success,
    persist_script_mutations,
    read_live_key_generation,
    sanitize_error_message,
)
from app.atoms.L2_domain.error_script_rules import ErrorScriptCursor, ErrorScriptDecision, KeyMutation


def test_classify_upstream_failure_and_sanitize() -> None:
    sub = classify_upstream_failure(status_code=402, billing_mode="subscription", reset_day=15, now=1_700_000_000.0)
    assert sub.error_class == "key_exhausted"
    assert sub.force_next_leg is True
    assert sub.quota_exhausted_until is not None

    oauth = classify_upstream_failure(status_code=401, is_oauth=True)
    assert oauth.failure_kind == "credential_failure" and oauth.is_oauth is True
    assert "sk-secret12345678" not in sanitize_error_message("Bearer sk-secret12345678", known_secrets=("sk-secret12345678",))


def test_persist_script_mutations_and_success(tmp_path: Path) -> None:
    db = tmp_path / "es_cls.db"
    init_database(db)
    with transaction(db) as conn:
        create_provider(
            conn,
            {
                "id": "p1",
                "name": "P1",
                "prefix": "P",
                "base_url": "https://api.example.com",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        create_leg(conn, {"id": "P-1", "provider_id": "p1", "name": "Fast", "model_id": "gpt-4o"})
        cred = add_leg_credential(conn, "P-1", {"label": "k1", "secret": "sk-test-abcdef12345"})
    assert read_live_key_generation(db, cred["id"], 1) == 2

    dec = ErrorScriptDecision(
        "next_leg",
        ErrorScriptCursor("P-1", cred["id"], 2, (cred["id"],)),
        mutations=(KeyMutation(cred["id"], "cooldown", 999999.0, 2, True, False),),
    )
    persist_script_mutations(db, dec, "p1", "rate limit", 100.0, False)
    persist_credential_success(db, cred["id"], 101.0)
    with transaction(db) as conn:
        st, reqs = conn.execute(
            "SELECT status, total_requests FROM leg_credentials WHERE id = ?",
            (cred["id"],),
        ).fetchone()
        assert st == "cooldown"
        assert reqs == 1
