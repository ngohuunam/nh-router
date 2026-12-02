"""Unit tests for L3_protocol_bridge/local_llm_detector and auth_optional runtime."""
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider, list_catalog
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.request_classifier import profile_for_request_type
from app.atoms.L2_domain.routing_candidate_picker import select_candidate_legs
from app.atoms.L3_protocol_bridge.local_llm_detector import (
    DEFAULT_LOCAL_TARGETS,
    detect_local_llms,
    provision_detected_local_llms,
)
from app.atoms.L3_protocol_bridge.outbound_translator import translate_for_attempt


@pytest.mark.parametrize(
    "models",
    [("org/model", "org:model"), ("shared-" + "a" * 80 + "/one", "shared-" + "a" * 80 + "/two")],
    ids=["same-slug", "long-prefix"],
)
def test_provision_local_model_id_collisions_and_rescan(
    tmp_path: Path, models: tuple[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db = tmp_path / "collision.db"
    init_database(db)
    detected = [{
        "kind": "ollama", "name": "Synthetic Ollama", "prefix": "OLLAMA",
        "base_url": "http://127.0.0.1:11434/v1", "models": list(models),
    }]
    with transaction(db) as tx:
        first = provision_detected_local_llms(tx, detected)
        assert len(first["created_providers"]) == 1
        assert len(first["created_legs"]) == 2
        identities = {leg["model_id"]: leg["id"] for leg in first["created_legs"]}
        assert set(identities) == set(models) and len(set(identities.values())) == 2
        assert all(len(lid) <= 64 for lid in identities.values())
        assert identities[models[0]] == ("leg-local-ollama-" + models[0].replace("/", "-"))[:64]

    # Reopen the temporary DB and reverse discovery order: stored identities must win.
    with transaction(db) as tx:
        detected[0]["models"] = list(reversed(models))
        again = provision_detected_local_llms(tx, detected)
        assert again == {"created_providers": [], "created_legs": []}
        catalog = list_catalog(tx)
        assert {leg["model_id"]: leg["id"] for leg in catalog["legs"]} == identities
        assert all(leg["credentials"] == [] for leg in catalog["legs"])


def test_provision_local_existing_leg_ids_preserves_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db = tmp_path / "occupied.db"
    init_database(db)
    detected = [{
        "kind": "ollama", "name": "Synthetic Ollama", "prefix": "OLLAMA",
        "base_url": "http://127.0.0.1:11434/v1", "models": ["qwen3:32b", "existing:model"],
    }]
    with transaction(db) as tx:
        local = create_provider(tx, {
            "id": "local-ollama", "name": "Stored Local", "prefix": "OLLAMA",
            "base_url": detected[0]["base_url"], "protocol": "openai", "extra": {"auth_optional": True},
            "auth_mode": "api_key", "billing_mode": "subscription",
        })
        other = create_provider(tx, {
            "id": "other", "name": "Other", "prefix": "OTHER", "base_url": "https://other.test", "protocol": "openai",
            "auth_mode": "api_key", "billing_mode": "topup",
        })
        occupied = create_leg(tx, {
            "id": "leg-local-ollama-qwen3-32b", "provider_id": other["id"], "name": "Unrelated", "model_id": "other",
        })
        preserved = create_leg(tx, {
            "id": "my-sticky-local-id", "provider_id": local["id"], "name": "Existing", "model_id": "existing:model",
        })
        first = provision_detected_local_llms(tx, detected)
        assert first["created_providers"] == [] and len(first["created_legs"]) == 1
        new_leg = first["created_legs"][0]
        assert new_leg["model_id"] == "qwen3:32b" and new_leg["provider_id"] == local["id"]
        assert new_leg["id"] not in (occupied["id"], preserved["id"]) and len(new_leg["id"]) <= 64
        assert provision_detected_local_llms(tx, detected) == {"created_providers": [], "created_legs": []}
        catalog = list_catalog(tx)
        by_id = {leg["id"]: leg for leg in catalog["legs"]}
        assert len(by_id) == 3
        assert by_id[occupied["id"]] == occupied
        assert by_id[preserved["id"]] == preserved


def test_detect_local_llms_and_skip_self_nh_router() -> None:
    def _h(req: httpx.Request) -> httpx.Response:
        if req.url.port == 11434:
            return httpx.Response(200, json={"models": [{"name": "qwen3:32b"}]})
        if req.url.port == 1234:
            return httpx.Response(200, json={"data": [{"id": "deepseek-r1"}]})
        if req.url.port == 8000:
            return httpx.Response(200, json={"data": [{"id": "fake"}]}, headers={"x-nh-router": "1"})
        raise httpx.ConnectError("refused", request=req)

    cli = httpx.AsyncClient(transport=httpx.MockTransport(_h))
    detected = asyncio.run(detect_local_llms(1.0, http_client=cli, targets=DEFAULT_LOCAL_TARGETS))
    assert [d["kind"] for d in detected] == ["ollama", "lmstudio"]
    assert detected[0]["models"] == ["qwen3:32b"]
    assert detected[1]["models"] == ["deepseek-r1"]


def test_provision_detected_local_llms_and_auth_optional_routing_translate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-local-secret")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    db = tmp_path / "local.db"
    init_database(db)
    detected = [{"kind": "ollama", "name": "Ollama (Local)", "prefix": "OLLAMA", "base_url": "http://127.0.0.1:11434/v1", "models": ["qwen3:32b"]}]
    with transaction(db) as tx:
        res1 = provision_detected_local_llms(tx, detected, enable_antigravity=True)
        res2 = provision_detected_local_llms(tx, detected, enable_antigravity=True)
        assert len(res1["created_providers"]) == 1 and len(res1["created_legs"]) == 1
        assert len(res2["created_providers"]) == 0 and len(res2["created_legs"]) == 0
        lg = res1["created_legs"][0]
        assert lg["antigravity_config"]["enabled"] is True

        # Create template + client to verify auth_optional runtime routing + translation without keys
        tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-loc', 'Local', 1, 1.0, 1.0)")
        tx.execute("INSERT INTO template_legs (template_id, position, leg_id) VALUES ('tpl-loc', 0, ?)", (lg["id"],))
        tx.execute("INSERT INTO template_items (template_id, position, item_type, leg_id) VALUES ('tpl-loc', 0, 'leg', ?)", (lg["id"],))
        tx.execute("INSERT INTO clients (id, name, token_hash, token_ciphertext, token_masked, enabled, is_internal, created_at, updated_at) VALUES ('cli-loc', 'LocCli', 'h', 'c', 'm', 1, 0, 1.0, 1.0)")
        tx.execute("INSERT INTO client_assignments (client_id, request_type, template_id) VALUES ('cli-loc', 'TEXT_TOOL', 'tpl-loc')")
        snap = rebuild_snapshot_from_db(tx)

    sel = select_candidate_legs(snap, profile_for_request_type("TEXT_TOOL"), client="cli-loc")
    assert sel.status_code == 200 and len(sel.usable_legs) == 1
    cand = sel.usable_legs[0]
    assert cand.initial_cred is not None and cand.initial_cred["auth_optional"] is True

    tr = translate_for_attempt(
        original_payload={"model": "qwen3:32b", "messages": [{"role": "user", "content": "hi"}]},
        src_proto="openai", up_proto="openai",
        leg=cand.leg, provider=cand.provider, cred=cand.initial_cred,
        session_id="sess-loc", sidecar=None, aead_key="test-local-secret",
    )
    assert "Authorization" not in tr.headers
