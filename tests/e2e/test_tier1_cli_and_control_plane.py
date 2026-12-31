"""Tier 1 Opaque-Box E2E Tests: CLI (`nhctl`) & Control Plane (FA1-FA5).

Covers:
- FA1: CLI Runtime, Dual-Mode SSE reload, batch `draft apply`, & 22-Tool Parity (>=6 tests)
- FA2: Catalog (Providers, Legs, Keys, Probe, AEAD & Masking) (>=6 tests)
- FA3: Clients CRUD, Token Rotation, Enable/Disable & Delete Rules (>=5 tests)
- FA4: Routing State, Drafts, Studio Ops, `⌘K` Ask, Agent Tool & Undo (>=7 tests)
- FA5: Logs, Tags, Dashboard Metrics, Export, Health, SSE & Static UI (>=7 tests)
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

import httpx

from tests.e2e.conftest import (
    ROOT_DIR,
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
)


def _assert_cli_envelope(
    code: int,
    payload: dict[str, Any] | None,
    stdout: str,
    stderr: str,
    *,
    expected_ok: bool = True,
) -> dict[str, Any]:
    assert payload is not None, f"Expected JSON envelope, got code={code} stdout={stdout!r} stderr={stderr!r}"
    for key in ("ok", "command", "data", "error", "next_suggested_commands"):
        assert key in payload, f"Missing envelope key {key!r} in {payload}"
    assert isinstance(payload["next_suggested_commands"], list)
    if expected_ok:
        assert code == 0, f"Expected exit 0, got {code}: payload={payload} stderr={stderr!r}"
        assert payload["ok"] is True, payload
        assert payload["error"] is None, payload
    else:
        assert code != 0, f"Expected non-zero exit, got 0: payload={payload}"
        assert payload["ok"] is False, payload
        assert isinstance(payload["error"], dict) and payload["error"].get("code"), payload
    return payload


# ===========================================================================
# FA1 — CLI Runtime, Dual-Mode & 22-Tool Parity (>=6 tests)
# ===========================================================================


def test_fa1_cli_help_subprocess_smoke(nhctl_subprocess) -> None:
    code, _parsed, stdout, stderr = nhctl_subprocess(["--help"])
    assert code == 0, f"python -m app.cli --help failed: code={code} stderr={stderr!r}"
    lower = stdout.lower()
    assert "nhctl" in lower or "usage" in lower
    for sub in ("state", "catalog", "draft", "provider", "leg", "key", "client", "logs"):
        assert sub in lower, f"Expected subcommand {sub!r} in --help output"


def test_fa1_cli_map_schema_doctor_json_envelope(run_nhctl) -> None:
    for subcmd in ("map", "schema", "doctor"):
        code, payload, out, err = run_nhctl([subcmd, "--json"])
        env = _assert_cli_envelope(code, payload, out, err)
        assert isinstance(env["data"], dict) and env["data"], f"Empty data for {subcmd}: {env}"

    _code, schema_env, _out, _err = run_nhctl(["schema", "--json"])
    assert schema_env is not None
    schema_txt = json.dumps(schema_env["data"])
    for required_tool in ("get_route_state", "create_draft", "commit", "undo_version"):
        assert required_tool in schema_txt


def test_fa1_cli_catalog_provider_leg_key_and_leg_stats(run_nhctl, mock_upstream) -> None:
    c, p, o, e = run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "prov-a",
            "--name",
            "Provider A",
            "--prefix",
            "A",
            "--base-url",
            mock_upstream.base_url,
            "--protocol",
            "openai",
            "--auth-mode",
            "api_key",
            "--billing-mode",
            "topup",
            "--protocol-caps-json",
            '{"origin_protocol":"openai"}',
            "--json",
        ]
    )
    _assert_cli_envelope(c, p, o, e)

    c, p, o, e = run_nhctl(["leg", "add", "--id", "A-1", "--provider", "prov-a", "--name", "GPT-5", "--model", "gpt-5", "--json"])
    _assert_cli_envelope(c, p, o, e)

    c, p, o, e = run_nhctl(
        ["key", "add", "--leg", "A-1", "--type", "api_key", "--label", "Main", "--secret", "sk-cli-secret-9999", "--json"]
    )
    _assert_cli_envelope(c, p, o, e)

    c, p, o, e = run_nhctl(["catalog", "list", "--json"])
    cat = _assert_cli_envelope(c, p, o, e)["data"]
    assert any(pr["id"] == "prov-a" for pr in cat["providers"])
    assert any(lg["id"] == "A-1" for lg in cat["legs"])
    assert "sk-cli-secret-9999" not in json.dumps(cat), "list_catalog must never expose plaintext key secret"

    c, p, o, e = run_nhctl(["leg", "stats", "A-1", "--window", "86400", "--json"])
    stats = _assert_cli_envelope(c, p, o, e)["data"]
    assert isinstance(stats, dict)
    assert "requests" in stats or "leg_id" in stats


def test_fa1_cli_22_tools_full_walkthrough(run_nhctl, mock_upstream) -> None:
    """Exercise all 22 SKILL.md tools end-to-end via `nhctl` commands."""
    # Seed 1 provider, 2 legs, 1 initial template + 2 clients
    _assert_cli_envelope(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-main",
                "--name",
                "Main",
                "--prefix",
                "A",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_envelope(
        *run_nhctl(["leg", "add", "--id", "A-1", "--provider", "prov-main", "--name", "A-1", "--model", "gpt-5", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["leg", "add", "--id", "A-2", "--provider", "prov-main", "--name", "A-2", "--model", "gpt-5", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["key", "add", "--leg", "A-1", "--type", "api_key", "--label", "K1", "--secret", "sk-walk-1111", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["key", "add", "--leg", "A-2", "--type", "api_key", "--label", "K2", "--secret", "sk-walk-2222", "--json"])
    )

    # Read tools 1-3: get_route_state, list_catalog, get_leg_stats
    state0 = _assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]
    v0 = int(state0["version"])
    _assert_cli_envelope(*run_nhctl(["catalog", "list", "--json"]))
    _assert_cli_envelope(*run_nhctl(["leg", "stats", "A-1", "--json"]))

    # Tool 4: create_draft + Tool 5: create_template + Tool 12: add_leg + Tool 19: commit (bootstrap tpl-base)
    d0 = _assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v0), "--json"]))["data"]
    _assert_cli_envelope(
        *run_nhctl(["draft", "template", "create", d0["draft_id"], "--id", "tpl-base", "--name", "Chuan", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["draft", "leg", "add", d0["draft_id"], "--template", "tpl-base", "--leg", "A-1", "--json"])
    )
    _assert_cli_envelope(*run_nhctl(["draft", "validate", d0["draft_id"], "--json"]))
    _assert_cli_envelope(
        *run_nhctl(["draft", "commit", d0["draft_id"], "--base-version", str(v0), "--summary", "Bootstrap tpl-base", "--json"])
    )

    c1 = _assert_cli_envelope(*run_nhctl(["client", "add", "--name", "Cline", "--template", "tpl-base", "--json"]))["data"]
    c2 = _assert_cli_envelope(*run_nhctl(["client", "add", "--name", "OldBot", "--template", "tpl-base", "--json"]))["data"]
    c1_id = extract_id(c1, "client")
    c2_id = extract_id(c2, "client")
    _assert_cli_envelope(*run_nhctl(["client", "toggle", c2_id, "--enabled", "false", "--json"]))

    state1 = _assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]
    v1 = int(state1["version"])

    # Open main walkthrough draft covering all remaining Draft + Verify/Commit tools
    d1 = _assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v1), "--json"]))["data"]
    did = d1["draft_id"]

    # Tool 6: clone_template
    _assert_cli_envelope(
        *run_nhctl(["draft", "template", "clone", did, "--source", "tpl-base", "--new-id", "tpl-eco", "--name", "Tiet kiem", "--json"])
    )
    # Tool 7: rename_template
    _assert_cli_envelope(
        *run_nhctl(["draft", "template", "rename", did, "--id", "tpl-eco", "--name", "Eco Renamed", "--json"])
    )
    # Tool 5 again (temp template to delete later) + Tool 8: reorder_templates
    _assert_cli_envelope(
        *run_nhctl(["draft", "template", "create", did, "--id", "tpl-tmp", "--name", "Temp", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["draft", "template", "reorder", did, "--order", "tpl-eco,tpl-base,tpl-tmp", "--json"])
    )
    # Tool 9: delete_template (unused tpl-tmp)
    _assert_cli_envelope(*run_nhctl(["draft", "template", "delete", did, "--id", "tpl-tmp", "--json"]))
    # Tool 10: assign_template
    _assert_cli_envelope(
        *run_nhctl(["draft", "assign", did, "--client", c1_id, "--type", "TEXT_TOOL", "--template", "tpl-eco", "--json"])
    )
    # Tool 11: stage_client_changes (rename Cline + rename disabled OldBot so v1 undo remains clean)
    _assert_cli_envelope(
        *run_nhctl(["draft", "client-stage", did, "--client", c1_id, "--name", "Cline Pro", "--json"])
    )
    _assert_cli_envelope(
        *run_nhctl(["draft", "client-stage", did, "--client", c2_id, "--name", "OldBotRenamed", "--json"])
    )
    # Tool 12: add_leg, Tool 13: move_leg, Tool 14: set_attribute, Tool 15: set_error_script, Tool 16: remove_leg
    _assert_cli_envelope(*run_nhctl(["draft", "leg", "add", did, "--template", "tpl-eco", "--leg", "A-2", "--pos", "1", "--json"]))
    _assert_cli_envelope(*run_nhctl(["draft", "leg", "move", did, "--template", "tpl-eco", "--leg", "A-2", "--pos", "0", "--json"]))
    _assert_cli_envelope(*run_nhctl(["draft", "leg", "attr", did, "--leg", "A-2", "--attr", "TEXT", "--value", "block", "--json"]))
    _assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "leg",
                "error-script",
                did,
                "--leg",
                "A-2",
                "--preset",
                "custom",
                "--rules-json",
                '[{"on":"5xx","action":"retry","times":1,"then":"next_leg"}]',
                "--json",
            ]
        )
    )
    _assert_cli_envelope(*run_nhctl(["draft", "leg", "remove", did, "--template", "tpl-eco", "--leg", "A-2", "--json"]))

    # Tool 17: validate, Tool 18: simulate, Tool 19: diff, Tool 20: commit
    val = _assert_cli_envelope(*run_nhctl(["draft", "validate", did, "--json"]))["data"]
    assert val["valid"] is True, val
    sim = _assert_cli_envelope(*run_nhctl(["draft", "simulate", did, "--template", "tpl-eco", "--type", "TEXT_TOOL", "--json"]))["data"]
    assert sim["final_status"] == 200
    diff = _assert_cli_envelope(*run_nhctl(["draft", "diff", did, "--json"]))["data"]
    assert diff["changes_count"] >= 1
    committed = _assert_cli_envelope(
        *run_nhctl(
            ["draft", "commit", did, "--base-version", str(v1), "--revision", str(diff["draft_revision"]), "--summary", "Walkthrough 22 tools", "--json"]
        )
    )["data"]
    v2 = int(committed["version"])
    assert v2 > v1

    # Tool 21: discard_draft on a fresh throwaway draft
    d_throw = _assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v2), "--json"]))["data"]
    _assert_cli_envelope(*run_nhctl(["draft", "discard", d_throw["draft_id"], "--json"]))

    # Tool 22: undo_version
    undone = _assert_cli_envelope(*run_nhctl(["version", "undo", "--target-version", str(v1), "--json"]))["data"]
    assert int(undone["version"]) > v2

    # Also verify stage_client_changes --delete on disabled OldBot after v1 undo
    v_undone = int(undone["version"])
    d_del = _assert_cli_envelope(*run_nhctl(["draft", "create", "--base-version", str(v_undone), "--json"]))["data"]
    _assert_cli_envelope(
        *run_nhctl(["draft", "client-stage", d_del["draft_id"], "--client", c2_id, "--delete", "--json"])
    )
    _assert_cli_envelope(*run_nhctl(["draft", "validate", d_del["draft_id"], "--json"]))
    diff_del = _assert_cli_envelope(*run_nhctl(["draft", "diff", d_del["draft_id"], "--json"]))["data"]
    _assert_cli_envelope(
        *run_nhctl(
            [
                "draft",
                "commit",
                d_del["draft_id"],
                "--base-version",
                str(v_undone),
                "--revision",
                str(diff_del["draft_revision"]),
                "--summary",
                "Delete disabled OldBot via stage_client_changes",
                "--json",
            ]
        )
    )
    clients_after = _assert_cli_envelope(*run_nhctl(["client", "list", "--json"]))["data"]
    client_rows = clients_after if isinstance(clients_after, list) else clients_after.get("clients", [])
    assert all(c["id"] != c2_id for c in client_rows)


def test_fa1_cli_draft_apply_batch_plan_commit(run_nhctl, isolated_env, mock_upstream) -> None:
    _assert_cli_envelope(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-b",
                "--name",
                "Prov B",
                "--prefix",
                "B",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_envelope(
        *run_nhctl(["leg", "add", "--id", "B-1", "--provider", "prov-b", "--name", "B-1", "--model", "gpt-5", "--json"])
    )
    plan_file = isolated_env.tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps(
            {
                "summary": "Batch plan apply",
                "ops": [
                    {"tool": "create_template", "args": {"id": "tpl-batch", "name": "Batch Route"}},
                    {"tool": "add_leg", "args": {"template_id": "tpl-batch", "leg_id": "B-1"}},
                    {"tool": "set_attribute", "args": {"leg_id": "B-1", "attr": "max_context", "value": 128000}},
                ],
            }
        ),
        encoding="utf-8",
    )
    res = _assert_cli_envelope(*run_nhctl(["draft", "apply", "-f", str(plan_file), "--commit", "--json"]))
    assert int(res["data"]["version"]) >= 2

    state = _assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]
    assert any(t["id"] == "tpl-batch" and "B-1" in t["leg_ids"] for t in state["templates"])


def test_fa1_cli_dual_mode_commit_emits_sse_routing_committed(
    live_daemon, run_nhctl, isolated_env, mock_upstream
) -> None:
    base_url, _port = live_daemon

    # Seed provider & leg via CLI (Dual-Mode reload)
    _assert_cli_envelope(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-dm",
                "--name",
                "DualMode",
                "--prefix",
                "D",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_envelope(
        *run_nhctl(["leg", "add", "--id", "D-1", "--provider", "prov-dm", "--name", "D-1", "--model", "gpt-5", "--json"])
    )

    ticket_resp = httpx.post(f"{base_url}/api/sse/ticket", headers={"Origin": base_url}, json={}, trust_env=False, timeout=10.0)
    assert ticket_resp.status_code == 200, ticket_resp.text
    ticket = ticket_resp.json()["ticket"]

    plan_file = isolated_env.tmp_path / "dual_mode_plan.json"
    plan_file.write_text(
        json.dumps(
            {
                "summary": "Dual-Mode commit test",
                "ops": [
                    {"tool": "create_template", "args": {"id": "tpl-dm", "name": "DualMode Tpl"}},
                    {"tool": "add_leg", "args": {"template_id": "tpl-dm", "leg_id": "D-1"}},
                ],
            }
        ),
        encoding="utf-8",
    )

    seen_events: list[str] = []
    with httpx.stream("GET", f"{base_url}/api/events?ticket={ticket}", trust_env=False, timeout=10.0) as sse:
        assert sse.status_code == 200
        line_iter = sse.iter_lines()
        # Wait for initial `connected` event before triggering CLI commit
        for line in line_iter:
            if line.startswith("event:"):
                ev = line.split(":", 1)[1].strip()
                seen_events.append(ev)
                if ev == "connected":
                    break

        res = _assert_cli_envelope(*run_nhctl(["draft", "apply", "-f", str(plan_file), "--commit", "--json"]))
        assert res["data"].get("daemon_synced") is True, f"Expected daemon_synced=True: {res}"

        for line in line_iter:
            if line.startswith("event:"):
                ev = line.split(":", 1)[1].strip()
                seen_events.append(ev)
                if ev == "routing_committed":
                    break

    assert "connected" in seen_events
    assert "routing_committed" in seen_events, f"Expected SSE event 'routing_committed', got {seen_events}"


# ===========================================================================
# FA2 — Catalog: Providers, Legs, Keys, Probe (>=6 tests)
# ===========================================================================


def test_fa2_catalog_provider_crud_and_protocol_caps_http(app_client, mock_upstream) -> None:
    created = seed_provider_http(
        app_client,
        name="Anthropic Gateway",
        prefix="A",
        base_url=mock_upstream.base_url,
        protocol="anthropic",
        protocol_capabilities={"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive"},
    )
    pid = extract_id(created, "provider")

    cat = app_client.get("/api/routing/catalog")
    assert cat.status_code == 200
    prov = next((p for p in cat.json()["providers"] if p["id"] == pid), None)
    assert prov is not None
    assert prov["name"] == "Anthropic Gateway"
    assert prov["protocol"] == "anthropic"

    upd = app_client.patch(f"/api/providers/{pid}", json={"name": "Anthropic Gateway v2"})
    assert upd.status_code == 200, upd.text
    assert next(p for p in app_client.get("/api/routing/catalog").json()["providers"] if p["id"] == pid)["name"] == "Anthropic Gateway v2"

    deleted = app_client.delete(f"/api/providers/{pid}")
    assert deleted.status_code == 200, deleted.text
    assert all(p["id"] != pid for p in app_client.get("/api/routing/catalog").json()["providers"])


def test_fa2_catalog_provider_probe_returns_models_list_str(app_client, mock_upstream) -> None:
    mock_upstream.models = ["gpt-5", "gpt-5-mini", "claude-sonnet-4"]
    prov = seed_provider_http(
        app_client,
        name="OpenAI Probe",
        prefix="P",
        base_url=mock_upstream.base_url,
        protocol="openai",
    )
    pid = extract_id(prov, "provider")
    leg = seed_leg_http(app_client, provider_id=pid, model_id="gpt-5", name="GPT-5")
    seed_key_http(app_client, leg_id=extract_id(leg, "leg"), secret="sk-probe-secret-1234")

    probe = app_client.post(f"/api/providers/{pid}/probe", json={})
    assert probe.status_code == 200, probe.text
    data = probe.json()
    assert data["ok"] is True
    assert isinstance(data["models"], list) and len(data["models"]) >= 1
    assert all(isinstance(m, str) for m in data["models"]), f"Probe models must be list[str], got {data['models']}"
    assert "gpt-5" in data["models"]


def test_fa2_catalog_leg_crud_and_stats_parity(app_client, run_nhctl, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="Leg CRUD Prov",
        prefix="L",
        base_url=mock_upstream.base_url,
        protocol="openai",
    )
    pid = extract_id(prov, "provider")
    leg = seed_leg_http(
        app_client,
        provider_id=pid,
        leg_id="L-1",
        model_id="gpt-5",
        name="L-1 Initial",
        max_context=128000,
    )
    lid = extract_id(leg, "leg")

    patch_resp = app_client.patch(f"/api/legs/{lid}", json={"name": "L-1 Updated", "max_context": 200000})
    assert patch_resp.status_code == 200, patch_resp.text

    cat = app_client.get("/api/routing/catalog").json()
    found_leg = next((x for x in cat["legs"] if x["id"] == lid), None)
    assert found_leg is not None
    assert found_leg["name"] == "L-1 Updated"
    assert found_leg["max_context"] == 200000

    # Stats read via CLI `get_leg_stats` & `/api/agent/tool`
    c, p, o, e = run_nhctl(["leg", "stats", lid, "--json"])
    _assert_cli_envelope(c, p, o, e)
    tool_resp = app_client.post("/api/agent/tool", json={"tool": "get_leg_stats", "args": {"leg_id": lid}})
    assert tool_resp.status_code == 200, tool_resp.text

    del_resp = app_client.delete(f"/api/legs/{lid}")
    assert del_resp.status_code == 200, del_resp.text


def test_fa2_catalog_key_add_masked_test_reveal_delete(app_client, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="Key Lifecycle",
        prefix="K",
        base_url=mock_upstream.base_url,
        protocol="openai",
    )
    pid = extract_id(prov, "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")

    raw_secret = "sk-live-supersecret-9876x7f2"
    k_resp = seed_key_http(app_client, leg_id=lid, secret=raw_secret, label="Prod Key")
    cred_id = extract_id(k_resp, "credential", "key")

    cat = app_client.get("/api/routing/catalog").json()
    leg_entry = next(x for x in cat["legs"] if x["id"] == lid)
    cred_entry = next(c for c in leg_entry["credentials"] if c["id"] == cred_id)
    assert raw_secret not in json.dumps(cat), "Catalog must never return plaintext API key"
    assert "••••" in cred_entry["masked_value"] or "..." in cred_entry["masked_value"] or cred_entry["masked_value"].endswith("x7f2")

    test_resp = app_client.post(f"/api/keys/{cred_id}/test", json={})
    assert test_resp.status_code == 200, test_resp.text
    assert test_resp.json()["ok"] is True

    rev_resp = app_client.post(f"/api/keys/{cred_id}/reveal", json={"confirmed": True})
    assert rev_resp.status_code == 200, rev_resp.text
    assert rev_resp.json()["secret"] == raw_secret
    assert "no-store" in rev_resp.headers.get("cache-control", "").lower()

    del_resp = app_client.delete(f"/api/keys/{cred_id}")
    assert del_resp.status_code == 200, del_resp.text
    cat_after = app_client.get("/api/routing/catalog").json()
    leg_after = next(x for x in cat_after["legs"] if x["id"] == lid)
    assert all(c["id"] != cred_id for c in leg_after["credentials"])


def test_fa2_catalog_delete_provider_with_legs_rejected(app_client, run_nhctl, mock_upstream) -> None:
    prov = seed_provider_http(
        app_client,
        name="Locked Prov",
        prefix="Z",
        base_url=mock_upstream.base_url,
        protocol="openai",
    )
    pid = extract_id(prov, "provider")
    seed_leg_http(app_client, provider_id=pid, model_id="gpt-5")

    del_http = app_client.delete(f"/api/providers/{pid}")
    assert del_http.status_code in (400, 409), f"Expected 409/400 when deleting provider with legs, got {del_http.status_code}"
    assert any(p["id"] == pid for p in app_client.get("/api/routing/catalog").json()["providers"])

    c, p, o, e = run_nhctl(["provider", "delete", pid, "--json"])
    _assert_cli_envelope(c, p, o, e, expected_ok=False)


def test_fa2_catalog_cli_provider_leg_key_parity(run_nhctl, app_client, mock_upstream) -> None:
    _assert_cli_envelope(
        *run_nhctl(
            [
                "provider",
                "add",
                "--id",
                "prov-cli",
                "--name",
                "CLI Prov",
                "--prefix",
                "C",
                "--base-url",
                mock_upstream.base_url,
                "--protocol",
                "openai",
                "--auth-mode",
                "api_key",
                "--billing-mode",
                "topup",
                "--json",
            ]
        )
    )
    _assert_cli_envelope(
        *run_nhctl(["leg", "add", "--id", "C-1", "--provider", "prov-cli", "--name", "C-1", "--model", "gpt-5", "--json"])
    )
    key_env = _assert_cli_envelope(
        *run_nhctl(["key", "add", "--leg", "C-1", "--type", "api_key", "--label", "CLIKey", "--secret", "sk-cli-parity-4321", "--json"])
    )
    cred_id = extract_id(key_env["data"], "credential", "key")

    probe_env = _assert_cli_envelope(*run_nhctl(["provider", "probe", "prov-cli", "--json"]))
    assert probe_env["data"]["ok"] is True
    assert isinstance(probe_env["data"]["models"], list)

    test_env = _assert_cli_envelope(*run_nhctl(["key", "test", cred_id, "--json"]))
    assert test_env["data"]["ok"] is True

    rev_env = _assert_cli_envelope(*run_nhctl(["key", "reveal", cred_id, "--confirmed", "--json"]))
    assert rev_env["data"]["secret"] == "sk-cli-parity-4321"

    _assert_cli_envelope(*run_nhctl(["key", "delete", cred_id, "--json"]))
    _assert_cli_envelope(*run_nhctl(["leg", "delete", "C-1", "--json"]))
    _assert_cli_envelope(*run_nhctl(["provider", "delete", "prov-cli", "--json"]))


# ===========================================================================
# FA3 — Clients CRUD, Token Rotation, Enable/Disable & Delete (>=5 tests)
# ===========================================================================


def _bootstrap_template(app_client, mock_upstream, tpl_name: str = "Standard") -> str:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name=f"Seed-{tpl_name}",
        template_name=tpl_name,
    )
    return seeded["template_id"]


def test_fa3_clients_list_returns_decrypted_token_masked_and_4_assignments(app_client, mock_upstream) -> None:
    tpl_id = _bootstrap_template(app_client, mock_upstream, "ClientsList")
    c_data = seed_client_http(app_client, name="Cursor", text_tool_template=tpl_id)

    resp = app_client.get("/api/clients")
    assert resp.status_code == 200, resp.text
    row = next((c for c in resp.json()["clients"] if c["id"] == c_data["id"]), None)
    assert row is not None
    assert isinstance(row["token"], str) and len(row["token"]) >= 8
    assert isinstance(row["token_masked"], str) and row["token_masked"] != row["token"]
    assert set(row["assignments"].keys()) >= {"TEXT_TOOL", "VISION", "IMAGE", "VIDEO"}
    assert row["assignments"]["TEXT_TOOL"] == tpl_id


def test_fa3_clients_add_with_text_tool_template_http_and_cli(app_client, run_nhctl, mock_upstream) -> None:
    tpl_id = _bootstrap_template(app_client, mock_upstream, "ClientAdd")

    http_c = seed_client_http(app_client, name="Claude Code", text_tool_template=tpl_id)
    cli_env = _assert_cli_envelope(*run_nhctl(["client", "add", "--name", "Codex CLI", "--template", tpl_id, "--json"]))
    cli_c_id = extract_id(cli_env["data"], "client")

    listed = app_client.get("/api/clients").json()["clients"]
    by_id = {c["id"]: c for c in listed}
    assert http_c["id"] in by_id and cli_c_id in by_id
    assert by_id[http_c["id"]]["token"] != by_id[cli_c_id]["token"]


def test_fa3_clients_toggle_enabled_http_and_cli(app_client, run_nhctl, mock_upstream) -> None:
    tpl_id = _bootstrap_template(app_client, mock_upstream, "ClientToggle")
    c_data = seed_client_http(app_client, name="ToggleBot", text_tool_template=tpl_id)
    cid = c_data["id"]

    r1 = app_client.patch(f"/api/clients/{cid}", json={"enabled": False})
    assert r1.status_code == 200, r1.text
    assert next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == cid)["enabled"] is False

    _assert_cli_envelope(*run_nhctl(["client", "toggle", cid, "--enabled", "true", "--json"]))
    assert next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == cid)["enabled"] is True


def test_fa3_clients_rotate_token_http_and_cli(live_daemon, run_nhctl, mock_upstream) -> None:
    base_url, _port = live_daemon
    with httpx.Client(base_url=base_url, headers={"Origin": base_url}, trust_env=False, timeout=10.0) as client:
        seeded = seed_proxy_route_http(client, mock_upstream, client_name="RotateBot", template_name="RotateTpl")
        cid = seeded["client_id"]
        tok0 = seeded["client_token"]

        assert client.get("/v1/models", headers={"Authorization": f"Bearer {tok0}"}).status_code == 200
        listing = mock_upstream.last_request("models")
        assert listing is not None and listing.org_key == seeded["secret"]

        rot_http = client.post(f"/api/clients/{cid}/rotate-token", json={})
        assert rot_http.status_code == 200, rot_http.text
        tok1 = next(c for c in client.get("/api/clients").json()["clients"] if c["id"] == cid)["token"]
        assert tok1 != tok0
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {tok0}"}).status_code == 401
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {tok1}"}).status_code == 200

        rot_cli = _assert_cli_envelope(*run_nhctl(["client", "rotate-token", cid, "--json"]))
        assert rot_cli["data"].get("daemon_synced") is True, rot_cli
        tok2 = next(c for c in client.get("/api/clients").json()["clients"] if c["id"] == cid)["token"]
        assert tok2 not in (tok0, tok1)
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {tok1}"}).status_code == 401
        assert client.get("/v1/models", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200


def test_fa3_clients_delete_disabled_succeeds_and_enabled_rejected(app_client, run_nhctl, mock_upstream) -> None:
    tpl_id = _bootstrap_template(app_client, mock_upstream, "ClientDelete")
    c_http = seed_client_http(app_client, name="DelHTTP", text_tool_template=tpl_id)
    c_cli = seed_client_http(app_client, name="DelCLI", text_tool_template=tpl_id)

    # Deleting enabled client must return 409 (HTTP) / exit 4 (CLI)
    assert app_client.delete(f"/api/clients/{c_http['id']}").status_code == 409
    c_fail, p_fail, o_fail, e_fail = run_nhctl(["client", "delete", c_cli["id"], "--json"])
    _assert_cli_envelope(c_fail, p_fail, o_fail, e_fail, expected_ok=False)
    assert c_fail == 4

    # Disable then delete succeeds
    assert app_client.patch(f"/api/clients/{c_http['id']}", json={"enabled": False}).status_code == 200
    assert app_client.delete(f"/api/clients/{c_http['id']}").status_code == 200

    _assert_cli_envelope(*run_nhctl(["client", "toggle", c_cli["id"], "--enabled", "false", "--json"]))
    _assert_cli_envelope(*run_nhctl(["client", "delete", c_cli["id"], "--json"]))

    ids = {c["id"] for c in app_client.get("/api/clients").json()["clients"]}
    assert c_http["id"] not in ids and c_cli["id"] not in ids


# ===========================================================================
# FA4 — Routing State, Drafts, Studio Ops, `⌘K` Ask, Agent Tool & Undo (>=7 tests)
# ===========================================================================


def test_fa4_routing_state_and_draft_diff_discard(app_client) -> None:
    st = app_client.get("/api/routing/state")
    assert st.status_code == 200, st.text
    st_json = st.json()
    assert isinstance(st_json["version"], int)
    assert isinstance(st_json["templates"], list)
    assert isinstance(st_json["clients"], list)

    dr = app_client.post("/api/routing/drafts", json={"base_version": st_json["version"]})
    assert dr.status_code in (200, 201), dr.text
    dr_json = dr.json()
    assert dr_json["draft_id"] and isinstance(dr_json["draft_revision"], int)

    diff = app_client.get(f"/api/routing/drafts/{dr_json['draft_id']}/diff")
    assert diff.status_code == 200, diff.text
    assert "changes_count" in diff.json() and "summary_lines" in diff.json()

    disc = app_client.delete(f"/api/routing/drafts/{dr_json['draft_id']}")
    assert disc.status_code == 200, disc.text


def test_fa4_routing_draft_ops_aliases_and_create_clone_shape(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="AliasClient", template_name="BaseAlias")
    ver = app_client.get("/api/routing/state").json()["version"]
    draft = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()
    did = draft["draft_id"]

    # create_template must return {draft_revision, template: {id, ...}, template_id}
    ct = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "NewLane"}})
    assert ct.status_code == 200, ct.text
    ct_j = ct.json()
    assert isinstance(ct_j["draft_revision"], int)
    assert isinstance(ct_j.get("template"), dict) and ct_j["template"].get("id")
    assert ct_j.get("template_id") == ct_j["template"]["id"]

    # clone_template must also return {draft_revision, template: {id, ...}, template_id}
    cl = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "clone_template", "args": {"from_template": seeded["template_id"], "name": "ClonedLane"}},
    )
    assert cl.status_code == 200, cl.text
    cl_j = cl.json()
    assert isinstance(cl_j["draft_revision"], int)
    assert isinstance(cl_j.get("template"), dict) and cl_j["template"].get("id")
    assert cl_j.get("template_id") == cl_j["template"]["id"]

    # Both assign_template aliases: UI {client_id, type, template} and Agent {client, request_type, template_id}
    a1 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": "VISION", "template": cl_j["template_id"]}},
    )
    assert a1.status_code == 200, a1.text
    a2 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client": seeded["client_id"], "request_type": "IMAGE", "template_id": cl_j["template_id"]}},
    )
    assert a2.status_code == 200, a2.text

    # set_attribute & set_error_script
    sa = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "TEXT", "value": "allow"}},
    )
    assert sa.status_code == 200, sa.text
    ses = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": seeded["leg_id"], "preset": "standard"}},
    )
    assert ses.status_code == 200, ses.text


def test_fa4_routing_draft_validate_simulate_and_commit(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="SimClient", template_name="SimBase")
    ver0 = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver0}).json()["draft_id"]

    cl = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "clone_template", "args": {"from_template": seeded["template_id"], "name": "SimClone"}},
    ).json()
    op2 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": "TEXT_TOOL", "template": cl["template_id"]}},
    ).json()

    val = app_client.post(f"/api/routing/drafts/{did}/validate", json={})
    assert val.status_code == 200 and val.json()["valid"] is True, val.text

    # Simulate by client name (exact Studio UI behavior)
    sim = app_client.post(
        f"/api/routing/drafts/{did}/simulate",
        json={"client": "SimClient", "request_type": "TEXT_TOOL"},
    )
    assert sim.status_code == 200, sim.text
    sim_j = sim.json()
    assert sim_j["final_status"] == 200
    assert "path_summary" in sim_j and "path_full" in sim_j and isinstance(sim_j["steps"], list)

    com = app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver0, "draft_revision": op2["draft_revision"], "summary": "Studio commit"},
    )
    assert com.status_code == 200, com.text
    assert app_client.get("/api/routing/state").json()["version"] == ver0 + 1


def test_fa4_assistant_ask_three_result_kinds(app_client, mock_upstream) -> None:
    seed_proxy_route_http(app_client, mock_upstream, client_name="AskClient", template_name="AskTpl")

    # 1. query_answer
    q_resp = app_client.post("/api/assistant/ask", json={"prompt": "trạng thái hiện tại có bao nhiêu template?"})
    assert q_resp.status_code == 200, q_resp.text
    q_j = q_resp.json()
    assert q_j["kind"] == "query_answer"
    assert isinstance(q_j.get("message"), str) and q_j["message"]
    assert isinstance(q_j.get("state_summary"), dict)

    # 2. clarification
    c_resp = app_client.post("/api/assistant/ask", json={"prompt": "đổi route"})
    assert c_resp.status_code == 200, c_resp.text
    c_j = c_resp.json()
    assert c_j["kind"] == "clarification"
    assert isinstance(c_j.get("options"), list) and len(c_j["options"]) >= 1

    # 3. draft_proposal
    p_resp = app_client.post("/api/assistant/ask", json={"prompt": "tạo template mới tên FastRoute từ AskTpl"})
    assert p_resp.status_code == 200, p_resp.text
    p_j = p_resp.json()
    assert p_j["kind"] == "draft_proposal", p_j
    assert p_j.get("draft_id") and isinstance(p_j.get("base_version"), int)
    assert isinstance(p_j.get("validation"), dict) and isinstance(p_j.get("diff"), dict)


def test_fa4_assistant_cmdk_commit_without_draft_revision(app_client, mock_upstream) -> None:
    seed_proxy_route_http(app_client, mock_upstream, client_name="CmdkClient", template_name="CmdkBase")

    prop = app_client.post("/api/assistant/ask", json={"prompt": "tạo template mới tên CmdkRoute từ CmdkBase"}).json()
    assert prop["kind"] == "draft_proposal", prop
    ver_before = prop["base_version"]

    # Locked FE contract §3.2 #6: ui_admin commits ⌘K draft omitting `draft_revision`
    commit_resp = app_client.post(
        f"/api/routing/drafts/{prop['draft_id']}/commit",
        json={"base_version": ver_before, "summary": "Apply via Cmd+K"},
    )
    assert commit_resp.status_code == 200, f"⌘K commit without draft_revision failed: {commit_resp.status_code} {commit_resp.text}"
    assert app_client.get("/api/routing/state").json()["version"] == ver_before + 1


def test_fa4_agent_tool_gateway_read_draft_commit(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="AgentClient", template_name="AgentBase")

    st = app_client.post("/api/agent/tool", json={"tool": "get_route_state", "args": {}})
    assert st.status_code == 200, st.text
    ver = st.json()["version"]

    cat = app_client.post("/api/agent/tool", json={"tool": "list_catalog", "args": {}})
    assert cat.status_code == 200, cat.text
    assert seeded["secret"] not in cat.text

    dr = app_client.post("/api/agent/tool", json={"tool": "create_draft", "args": {"base_version": ver}}).json()
    did = dr["draft_id"]

    ct = app_client.post(
        "/api/agent/tool",
        json={"tool": "create_template", "args": {"draft_id": did, "name": "AgentLane"}},
    ).json()
    tid = ct.get("template_id") or ct["template"]["id"]
    app_client.post(
        "/api/agent/tool",
        json={"tool": "add_leg", "args": {"draft_id": did, "template_id": tid, "leg_id": seeded["leg_id"]}},
    )
    val = app_client.post("/api/agent/tool", json={"tool": "validate", "args": {"draft_id": did}}).json()
    assert val["valid"] is True
    diff = app_client.post("/api/agent/tool", json={"tool": "diff", "args": {"draft_id": did}}).json()

    com = app_client.post(
        "/api/agent/tool",
        json={
            "tool": "commit",
            "args": {
                "draft_id": did,
                "base_version": ver,
                "draft_revision": diff["draft_revision"],
                "summary": "Agent tool commit",
            },
        },
    )
    assert com.status_code == 200, com.text
    assert app_client.get("/api/routing/state").json()["version"] == ver + 1


def test_fa4_routing_undo_restores_topology_without_reverting_secrets(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="UndoClient", template_name="UndoOrig")
    ver_before = app_client.get("/api/routing/state").json()["version"]

    # Commit a routing change (add new template + assign to client)
    did = app_client.post("/api/routing/drafts", json={"base_version": ver_before}).json()["draft_id"]
    ct = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "UndoNext"}}).json()
    next_tid = ct.get("template_id") or ct["template"]["id"]
    app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "add_leg", "args": {"template_id": next_tid, "leg_id": seeded["leg_id"]}},
    )
    op3 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": "TEXT_TOOL", "template": next_tid}},
    ).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver_before, "draft_revision": op3["draft_revision"], "summary": "Switch to UndoNext"},
    )

    # Rotate client token AFTER routing commit
    assert app_client.post(f"/api/clients/{seeded['client_id']}/rotate-token", json={}).status_code == 200
    rotated_token = next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == seeded["client_id"])["token"]
    assert rotated_token != seeded["client_token"]

    # Undo routing version (UI Dashboard/Studio sends `{}`)
    undo_resp = app_client.post("/api/routing/undo", json={})
    assert undo_resp.status_code == 200, undo_resp.text

    st_after = app_client.get("/api/routing/state").json()
    assert st_after["version"] == ver_before + 2
    client_after = next(c for c in app_client.get("/api/clients").json()["clients"] if c["id"] == seeded["client_id"])
    assert client_after["assignments"]["TEXT_TOOL"] == seeded["template_id"]
    assert client_after["token"] == rotated_token, "Undo must NOT revert rotated client tokens"


# ===========================================================================
# FA5 — Logs, Tags, Dashboard Metrics, Export, Health, SSE & Static UI (>=7 tests)
# ===========================================================================


def test_fa5_health_endpoint_shape(app_client) -> None:
    resp = app_client.get("/health")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    for field in ("status", "version", "routing_version", "catalog_revision", "active_streams"):
        assert field in data, f"Missing /health field {field!r}: {data}"
    assert data["status"] in ("ok", "healthy")


def test_fa5_sse_ticket_single_use_and_connected_event(live_daemon) -> None:
    base_url, _port = live_daemon
    t_resp = httpx.post(f"{base_url}/api/sse/ticket", headers={"Origin": base_url}, json={}, trust_env=False, timeout=10.0)
    assert t_resp.status_code == 200, t_resp.text
    ticket = t_resp.json()["ticket"]
    assert isinstance(ticket, str) and len(ticket) >= 8

    with httpx.stream("GET", f"{base_url}/api/events?ticket={ticket}", trust_env=False, timeout=10.0) as sse:
        assert sse.status_code == 200
        assert "text/event-stream" in sse.headers.get("content-type", "")
        event_name = None
        for line in sse.iter_lines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
                if event_name == "connected":
                    break
        assert event_name == "connected"

    # Reusing the single-use ticket must be rejected
    reuse = httpx.get(f"{base_url}/api/events?ticket={ticket}", trust_env=False, timeout=10.0)
    assert reuse.status_code in (401, 403, 404), f"Expected ticket reuse rejection, got {reuse.status_code}"


def _send_openai_proxy_traffic(app_client, token: str, *, session_id: str | None = None, text: str = "Hello") -> Any:
    headers = {"Authorization": f"Bearer {token}"}
    if session_id:
        headers["X-Session-Id"] = session_id
    return app_client.post(
        "/v1/chat/completions",
        headers=headers,
        json={"model": "gpt-5", "messages": [{"role": "user", "content": text}], "stream": False},
    )


def test_fa5_dashboard_metrics_complete_shape(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="DashClient", template_name="DashTpl")
    r = _send_openai_proxy_traffic(app_client, seeded["client_token"])
    assert r.status_code == 200, r.text

    m = app_client.get("/api/dashboard/metrics?window_seconds=86400")
    assert m.status_code == 200, m.text
    d = m.json()
    for top in ("kpis", "token_summary", "live_activity", "by_client", "by_type", "by_provider", "top_legs", "chart_series", "recent_versions"):
        assert top in d, f"Missing dashboard field {top!r}"
    for kpi_key in ("cache_hit", "cost_today", "errors_24h", "cost_per_turn"):
        assert kpi_key in d["kpis"], f"Missing kpis.{kpi_key}"
    assert d["kpis"]["cache_hit"]["total_requests"] >= 1
    assert {"input", "output", "cache_read"} <= set(d["token_summary"].keys())


def test_fa5_logs_requests_detail_and_ascii_path_summary(app_client, mock_upstream) -> None:
    # Build a 2-leg chain where Leg 1 returns 500 -> Leg 2 recovers with 200, verifying ` -> ` path_summary
    p1 = extract_id(seed_provider_http(app_client, name="P1", prefix="A", base_url=mock_upstream.base_url, protocol="openai"), "provider")
    l1 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="A-1", model_id="gpt-5"), "leg")
    l2 = extract_id(seed_leg_http(app_client, provider_id=p1, leg_id="B-1", model_id="gpt-5"), "leg")
    seed_key_http(app_client, leg_id=l1, secret="sk-failover-1")
    seed_key_http(app_client, leg_id=l2, secret="sk-failover-2")

    st = app_client.get("/api/routing/state").json()
    did = app_client.post("/api/routing/drafts", json={"base_version": st["version"]}).json()["draft_id"]
    tpl_id = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "FailoverTpl"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tpl_id, "leg_id": l1}})
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tpl_id, "leg_id": l2}})
    op_es = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": l1, "preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]}},
    ).json()
    app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": st["version"], "draft_revision": op_es["draft_revision"], "summary": "2-leg failover"},
    )
    client = seed_client_http(app_client, name="LogsClient", text_tool_template=tpl_id)

    mock_upstream.script_responses("openai", [{"status_code": 500}, {"text": "recovered ok"}])
    resp = _send_openai_proxy_traffic(app_client, client["token"])
    assert resp.status_code == 200, resp.text

    logs = app_client.get("/api/logs/requests?page=1&page_size=50")
    assert logs.status_code == 200, logs.text
    lj = logs.json()
    assert lj["total"] >= 1 and len(lj["items"]) >= 1
    item = lj["items"][0]
    assert " -> " in item["path_summary"], f"path_summary must use ASCII ' -> ', got {item['path_summary']!r}"

    detail = app_client.get(f"/api/logs/requests/{item['request_id']}")
    assert detail.status_code == 200, detail.text
    dj = detail.json()
    assert len(dj["attempts"]) == 2
    assert dj["attempts"][0]["status_code"] == 500
    assert dj["attempts"][1]["status_code"] == 200


def test_fa5_logs_turns_and_turn_children_pagination(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="TurnClient", template_name="TurnTpl")
    assert _send_openai_proxy_traffic(app_client, seeded["client_token"], session_id="sess-e2e-1", text="Turn msg 1").status_code == 200
    assert _send_openai_proxy_traffic(app_client, seeded["client_token"], session_id="sess-e2e-1", text="Turn msg 2").status_code == 200

    turns = app_client.get("/api/logs/turns?page=1&page_size=25")
    assert turns.status_code == 200, turns.text
    tj = turns.json()
    assert tj["total"] >= 1 and len(tj["items"]) >= 1
    t0 = tj["items"][0]
    assert t0["session_id"] and t0["turn_id"]

    children = app_client.get(f"/api/logs/turns/{t0['session_id']}/{t0['turn_id']}/requests?offset=0&limit=10")
    assert children.status_code == 200, children.text
    cj = children.json()
    assert isinstance(cj["items"], list) and len(cj["items"]) >= 1
    assert cj["turn_totals"]["cnt"] >= len(cj["items"])


def test_fa5_logs_tags_and_export_formats_no_secrets(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="ExportClient",
        template_name="ExportTpl",
        secret="sk-never-leak-upstream-7777",
    )
    assert _send_openai_proxy_traffic(app_client, seeded["client_token"]).status_code == 200

    req_id = app_client.get("/api/logs/requests").json()["items"][0]["request_id"]
    add_tag = app_client.post(f"/api/logs/requests/{req_id}/tags", json={"tag": "e2e-smoke"})
    assert add_tag.status_code == 200, add_tag.text
    tags_resp = app_client.get("/api/logs/tags").json()
    assert any(t["tag"] == "e2e-smoke" for t in tags_resp["tags"])

    for fmt in ("csv", "jsonl", "json"):
        exp = app_client.get(f"/api/logs/export?format={fmt}&view=requests")
        assert exp.status_code == 200, f"Export format={fmt} failed: {exp.status_code} {exp.text}"
        body = exp.text
        assert seeded["secret"] not in body
        assert seeded["client_token"] not in body
        if fmt == "csv":
            rows = list(csv.reader(io.StringIO(body)))
            assert len(rows) >= 2
        elif fmt == "jsonl":
            lines = [json.loads(line) for line in body.splitlines() if line.strip()]
            assert len(lines) >= 1
        else:
            parsed = json.loads(body)
            assert isinstance(parsed, (list, dict))

    del_tag = app_client.delete(f"/api/logs/requests/{req_id}/tags/e2e-smoke")
    assert del_tag.status_code == 200, del_tag.text


def test_fa5_static_ui_root_serves_built_dist(app_client) -> None:
    dist_index = (ROOT_DIR / "ui" / "dist" / "index.html").read_text(encoding="utf-8")
    assert dist_index.strip()
    resp = app_client.get("/")
    assert resp.status_code == 200, resp.text
    assert "text/html" in resp.headers.get("content-type", "")
    assert "nh-app" in resp.text or "<title>" in resp.text


def test_fa5_cli_dashboard_metrics_and_ask_parity(app_client, run_nhctl, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="CliDashClient", template_name="CliDashTpl")
    assert _send_openai_proxy_traffic(app_client, seeded["client_token"], text="CLI metrics ping").status_code == 200

    # nhctl dashboard metrics --window 86400 --json
    c_m, p_m, o_m, e_m = run_nhctl(["dashboard", "metrics", "--window", "86400", "--json"])
    dash = _assert_cli_envelope(c_m, p_m, o_m, e_m)["data"]
    for top in ("kpis", "token_summary", "live_activity", "by_client", "by_type", "by_provider", "top_legs", "chart_series", "recent_versions"):
        assert top in dash, f"Missing CLI dashboard metrics field {top!r}: {dash}"
    assert dash["kpis"]["cache_hit"]["total_requests"] >= 1

    # nhctl ask "<prompt>" --json (query_answer + draft_proposal without auto-commit)
    ver_before = _assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"]

    c_q, p_q, o_q, e_q = run_nhctl(["ask", "trạng thái hiện tại có bao nhiêu template?", "--json"])
    q_data = _assert_cli_envelope(c_q, p_q, o_q, e_q)["data"]
    assert q_data["kind"] == "query_answer"
    assert isinstance(q_data.get("message"), str) and q_data["message"]

    c_p, p_p, o_p, e_p = run_nhctl(["ask", "tạo template mới tên CliAskRoute từ CliDashTpl", "--json"])
    p_data = _assert_cli_envelope(c_p, p_p, o_p, e_p)["data"]
    assert p_data["kind"] == "draft_proposal", p_data
    assert p_data.get("draft_id")
    assert _assert_cli_envelope(*run_nhctl(["state", "show", "--json"]))["data"]["version"] == ver_before
