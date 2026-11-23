"""Tests for L1_persistence/repo_routing_drafts (Atom #8)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.atoms.L0_foundation.crypto_aead import decrypt_secret
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
    get_leg,
    update_leg,
)
from app.atoms.L1_persistence.schema_ddl import ASSISTANT_CLIENT_ID, init_database
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L1_persistence.repo_routing_drafts import (
    DRAFT_STATUSES,
    REQUEST_TYPES,
    LiveRoutingState,
    RoutingConflictError,
    RoutingDraftRecord,
    RoutingNotFoundError,
    RoutingRepoError,
    RoutingStateMeta,
    RoutingVersionRecord,
    TemplateRecord,
    apply_routing_snapshot,
    build_initial_draft_state,
    create_draft,
    discard_draft,
    get_draft,
    get_live_routing_state,
    get_previous_version,
    get_routing_state_meta,
    get_version,
    invalidate_stale_open_drafts,
    list_drafts,
    list_recent_versions,
    list_templates,
    update_draft,
)


def _setup_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "routing.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-repo-routing-drafts-key")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    init_database(db_file)
    return db_file


def _seed_two_legs(conn: sqlite3.Connection) -> tuple[str, str]:
    create_provider(
        conn,
        {
            "id": "prov-r",
            "name": "Route Prov",
            "prefix": "R",
            "base_url": "https://api.example.com",
            "protocol": "openai",
            "auth_mode": "api_key",
            "billing_mode": "topup",
        },
        now=10.0,
    )
    l1 = create_leg(conn, {"id": "R-1", "provider_id": "prov-r", "name": "Leg 1", "model_id": "m1"}, now=10.0)
    l2 = create_leg(conn, {"id": "R-2", "provider_id": "prov-r", "name": "Leg 2", "model_id": "m2"}, now=10.0)
    add_leg_credential(conn, l1["id"], {"label": "k1", "secret": "sk-leg1-secret"}, now=10.0)
    return l1["id"], l2["id"]


def test_live_routing_state_and_initial_draft_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        meta = get_routing_state_meta(conn)
        assert isinstance(meta, RoutingStateMeta)
        assert meta.current_version == 1
        assert list_templates(conn) == ()

        live = get_live_routing_state(conn)
        assert isinstance(live, LiveRoutingState)
        assert live.client_assignments[ASSISTANT_CLIENT_ID] == {rt: None for rt in REQUEST_TYPES}
        api_dict = live.to_api_dict()
        assert api_dict["version"] == 1
        assert api_dict["templates"] == []
        assert api_dict["clients"] == [{"id": ASSISTANT_CLIENT_ID, "name": "Assistant"}]

        ver, init_state = build_initial_draft_state(conn)
        assert ver == 1
        assert init_state["templates"] == []
        assert init_state["leg_overrides"] == {}
        assert init_state["client_renames"] == {}
        assert init_state["deleted_client_ids"] == []

    # Verify row_factory=None compatibility
    raw = sqlite3.connect(str(db_file))
    try:
        assert raw.row_factory is None
        assert get_routing_state_meta(raw).current_version == 1
        assert get_live_routing_state(raw).meta.current_version == 1
    finally:
        raw.close()


def test_draft_lifecycle_revision_conflict_and_discard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)
    assert DRAFT_STATUSES == ("open", "committed", "discarded", "invalidated")

    with transaction(db_file) as conn:
        _, state = build_initial_draft_state(conn)
        d1 = create_draft(
            conn,
            base_version=1,
            owner_principal="ui_admin",
            state=state,
            created_by="admin",
            now=100.0,
        )
        assert isinstance(d1, RoutingDraftRecord)
        assert d1.draft_id.startswith("draft-")
        assert d1.draft_revision == 1
        assert d1.status == "open"

        d2 = create_draft(
            conn,
            draft_id="draft-agent",
            base_version=1,
            owner_principal="external_agent",
            state=state,
            now=105.0,
        )
        assert len(list_drafts(conn, status="open")) == 2
        assert len(list_drafts(conn, owner_principal="external_agent")) == 1

        with pytest.raises(RoutingRepoError):
            list_drafts(conn, status="bogus")

        upd = update_draft(
            conn,
            d1.draft_id,
            state={**state, "client_renames": {"x": "y"}},
            ops=[{"op": "rename_client"}],
            expected_revision=1,
            now=110.0,
        )
        assert upd.draft_revision == 2
        assert upd.ops == [{"op": "rename_client"}]

        with pytest.raises(RoutingConflictError):
            update_draft(conn, d1.draft_id, state=state, expected_revision=1)

        disc = discard_draft(conn, d2.draft_id, now=120.0)
        assert disc.status == "discarded"
        with pytest.raises(RoutingConflictError):
            discard_draft(conn, d2.draft_id)
        with pytest.raises(RoutingConflictError):
            update_draft(conn, d2.draft_id, state=state)
        with pytest.raises(RoutingNotFoundError):
            get_draft(conn, "draft-missing")


def test_apply_routing_snapshot_fk_safe_partial_merge_stale_rev_and_client_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        l1, l2 = _seed_two_legs(conn)

        # Version 2: create 2 templates + 2 clients + assignments via snapshot
        snap2 = {
            "templates": [
                {"id": "tpl-old", "name": "Old Chain", "sort_order": 0, "leg_ids": [l1, l2]},
                {"id": "tpl-alt", "name": "Alt Chain", "sort_order": 1, "leg_ids": [l2]},
            ],
            "leg_overrides": {},
            "client_assignments": {},
            "client_renames": {},
            "deleted_client_ids": [],
        }
        v2 = apply_routing_snapshot(
            conn,
            snapshot=snap2,
            new_version=2,
            diff_summary="Create chains",
            diff_lines=["+ tpl-old", "+ tpl-alt"],
            committed_by="admin",
            now=200.0,
        )
        assert isinstance(v2, RoutingVersionRecord)
        assert v2.version == 2
        tpl_old_created = list_templates(conn)[0].created_at

        c_active = create_client(conn, {"id": "cli-act", "name": "Active", "text_tool_template": "tpl-old"}, now=210.0)
        c_del = create_client(conn, {"id": "cli-del", "name": "ToDelete", "text_tool_template": "tpl-old", "enabled": False}, now=210.0)

        # Insert a request_log referencing cli-del to confirm deleting client does NOT break logs
        conn.execute(
            """
            INSERT INTO request_logs (request_id, timestamp, session_id, turn_id, client_id, client_label,
                request_type, outcome_category)
            VALUES ('req-keep', 215.0, 's1', 't1', 'cli-del', 'ToDelete', 'TEXT_TOOL', 'success')
            """
        )

        # Open two drafts on version 2
        d_win = create_draft(conn, draft_id="draft-win", base_version=2, owner_principal="ui_admin", state=snap2, now=220.0)
        d_stale = create_draft(conn, draft_id="draft-stale", base_version=1, owner_principal="external_agent", state=snap2, now=220.0)

        # Cannot delete enabled or internal client via snapshot
        with pytest.raises(RoutingConflictError):
            apply_routing_snapshot(
                conn,
                snapshot={**snap2, "deleted_client_ids": ["cli-act"]},
                new_version=3,
                diff_summary="bad",
                committed_by="admin",
            )
        with pytest.raises(RoutingConflictError):
            apply_routing_snapshot(
                conn,
                snapshot={**snap2, "deleted_client_ids": [ASSISTANT_CLIENT_ID]},
                new_version=3,
                diff_summary="bad",
                committed_by="admin",
            )

        # Concurrent leg edit bumps entity_revision -> stale base_entity_revision must conflict
        update_leg(conn, l1, {"allow_context_up_to": 100000}, now=225.0)
        stale_override_snap = {
            **snap2,
            "leg_overrides": {
                l1: {"base_entity_revision": 1, "fields": {"enabled": False}}
            },
        }
        with pytest.raises(RoutingConflictError):
            apply_routing_snapshot(
                conn,
                snapshot=stale_override_snap,
                new_version=3,
                diff_summary="stale",
                committed_by="admin",
                check_entity_revisions=True,
            )

        # Valid commit: deletes tpl-old (which cli-act previously referenced -> tests FK-safe order!),
        # deletes cli-del, renames cli-act, keeps tpl-alt created_at, merges partial capabilities on l1
        live_rev = get_leg(conn, l1)["entity_revision"]
        snap3 = {
            "templates": [
                {"id": "tpl-alt", "name": "Alt Chain", "sort_order": 0, "leg_ids": [l2, l1]},
            ],
            "leg_overrides": {
                l1: {
                    "base_entity_revision": live_rev,
                    "fields": {
                        "capabilities": {"TEXT": {"supported": True, "mode": "block"}},
                        "allow_output_up_to": 4096,
                    },
                }
            },
            "client_assignments": {
                c_active["id"]: {"TEXT_TOOL": "tpl-alt", "VISION": None, "IMAGE": None, "VIDEO": None},
            },
            "client_renames": {c_active["id"]: "Active Renamed"},
            "deleted_client_ids": [c_del["id"]],
        }
        v3 = apply_routing_snapshot(
            conn,
            snapshot=snap3,
            new_version=3,
            diff_summary="Replace templates & patch leg",
            committed_by="admin",
            draft_id=d_win.draft_id,
            now=250.0,
        )
        assert v3.version == 3
        assert get_draft(conn, d_win.draft_id).status == "committed"
        assert get_draft(conn, d_stale.draft_id).status == "invalidated"

        # Check created_at preserved on tpl-alt, tpl-old removed
        tpls = list_templates(conn)
        assert len(tpls) == 1
        assert tpls[0].id == "tpl-alt"
        assert tpls[0].leg_ids == (l2, l1)

        # Check partial capability merge kept TOOL/VISION/IMAGE/VIDEO intact
        leg1_after = get_leg(conn, l1)
        assert leg1_after["capabilities"]["TEXT"]["mode"] == "block"
        assert leg1_after["capabilities"]["TOOL"] == {"supported": True, "mode": "allow"}
        assert leg1_after["allow_output_up_to"] == 4096
        assert leg1_after["entity_revision"] == live_rev + 1

        # Check request_log for deleted client still intact & renamed client reflected
        assert conn.execute("SELECT client_id FROM request_logs WHERE request_id = 'req-keep'").fetchone()[0] == "cli-del"
        live_after = get_live_routing_state(conn)
        assert {c["id"]: c["name"] for c in live_after.clients}[c_active["id"]] == "Active Renamed"
        assert c_del["id"] not in live_after.client_assignments

        # Snapshot parity check
        ram = rebuild_snapshot_from_db(conn)
        assert ram.version == 3
        assert ram.templates_by_id["tpl-alt"].leg_ids == (l2, l1)
        assert ram.legs_by_id[l1].capabilities["TEXT"]["mode"] == "block"
        assert ram.legs_by_id[l1].allow_output_up_to == 4096

        # Invalidating manually returns 0 since already invalidated
        assert invalidate_stale_open_drafts(conn, active_version=3) == 0


def test_undo_version_and_transaction_rollback_atomicity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = _setup_db(tmp_path, monkeypatch)

    with transaction(db_file) as conn:
        l1, _ = _seed_two_legs(conn)

        snap2 = {
            "templates": [{"id": "tpl-1", "name": "T1", "sort_order": 0, "leg_ids": [l1]}],
            "leg_overrides": {},
            "client_assignments": {},
        }
        apply_routing_snapshot(conn, snapshot=snap2, new_version=2, diff_summary="v2", committed_by="admin", now=10.0)
        cli = create_client(conn, {"id": "cli-u", "name": "Undo Cli", "text_tool_template": "tpl-1"}, now=11.0)
        tok_before = cli["token"]

        snap3 = {
            "templates": [{"id": "tpl-2", "name": "T2", "sort_order": 0, "leg_ids": [l1]}],
            "leg_overrides": {},
            "client_assignments": {cli["id"]: {"TEXT_TOOL": "tpl-2", "VISION": None, "IMAGE": None, "VIDEO": None}},
        }
        apply_routing_snapshot(conn, snapshot=snap3, new_version=3, diff_summary="v3", committed_by="admin", now=20.0)

        prev = get_previous_version(conn, 3)
        assert prev.version == 2
        recent = list_recent_versions(conn, limit=5)
        assert [v.version for v in recent] == [3, 2, 1]

        # Undo back to v2 snapshot (creates v4) while ignoring missing leg overrides / entity revs
        v4 = apply_routing_snapshot(
            conn,
            snapshot={**prev.snapshot, "leg_overrides": {"deleted-leg": {"fields": {"enabled": False}}}},
            new_version=4,
            diff_summary="undo to v2",
            committed_by="admin",
            check_entity_revisions=False,
            ignore_missing_leg_overrides=True,
            now=30.0,
        )
        assert v4.version == 4
        assert [t.id for t in list_templates(conn)] == ["tpl-1"]
        # Client token ciphertext untouched
        ct = conn.execute("SELECT token_ciphertext FROM clients WHERE id = ?", (cli["id"],)).fetchone()[0]
        assert decrypt_secret(ct) == tok_before

    # Transaction rollback check
    with pytest.raises(RuntimeError, match="boom"):
        with transaction(db_file) as conn:
            apply_routing_snapshot(
                conn,
                snapshot={"templates": [], "leg_overrides": {}, "client_assignments": {}},
                new_version=5,
                diff_summary="bad",
                committed_by="admin",
            )
            raise RuntimeError("boom")

    with read_connection(db_file) as conn:
        assert get_routing_state_meta(conn).current_version == 4
        with pytest.raises(RoutingNotFoundError):
            get_version(conn, 5)


def test_list_versions_after_handles_purged_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import list_versions_after

    db_file = _setup_db(tmp_path, monkeypatch)
    with transaction(db_file) as conn:
        l1, _ = _seed_two_legs(conn)
        snap = {"templates": [{"id": "tpl-1", "name": "T1", "sort_order": 0, "leg_ids": [l1]}], "leg_overrides": {}, "client_assignments": {}}
        apply_routing_snapshot(conn, snapshot=snap, new_version=2, diff_summary="v2", committed_by="admin", now=10.0)
        apply_routing_snapshot(conn, snapshot=snap, new_version=3, diff_summary="v3", committed_by="admin", now=20.0)
        conn.execute("DELETE FROM routing_versions WHERE version = 2")
        vers = list_versions_after(conn, 1, 3)
        assert [v.version for v in vers] == [3]
