"""Tier 2 Opaque-Box E2E Tests: Boundaries, Error Paths & RC01-RC12 (FA1-FA6).

Covers (>=43 tests):
- FA1: CLI Exit Codes (0, 2, 3, 4, 5, 6) & Invalid Inputs (>=6 tests)
- FA2: Catalog, Secret Reveal Boundaries, Strict `protocol_capabilities_json` & Deletes (>=6 tests)
- FA3: Auth, Client Delete/Rotate `409`, SSRF & `internal_assistant` Restrictions (>=6 tests)
- FA4: Draft Optimistic Locking vs `ui_admin` `⌘K`, Aliases, Validation & Simulation (>=7 tests)
- FA5: Logs (`gate_blocked_only`), Pagination/Filters, Exports, Metrics & SSE Tickets (>=6 tests)
- FA6: Proxy Gates, Overnight `time_windows`, Error Scripts, Quota & `RC01-RC12` (>=12 tests)
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import socket
import sqlite3
from typing import Any

import httpx
import pytest

from tests.e2e.conftest import (
    extract_id,
    seed_client_http,
    seed_key_http,
    seed_leg_http,
    seed_provider_http,
    seed_proxy_route_http,
)


def _assert_cli_error(
    code: int,
    payload: dict[str, Any] | None,
    stdout: str,
    stderr: str,
    *,
    expected_code: int | tuple[int, ...],
) -> dict[str, Any] | None:
    allowed = (expected_code,) if isinstance(expected_code, int) else expected_code
    assert code in allowed, f"Expected exit {allowed}, got {code}: stdout={stdout!r} stderr={stderr!r}"
    if payload is not None:
        assert payload.get("ok") is False, f"Expected ok=false on error: {payload}"
        assert isinstance(payload.get("error"), dict), f"Expected error object: {payload}"
    return payload


def _find_unused_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _seed_two_leg_chain_http(
    client: Any,
    mock_upstream: Any,
    *,
    leg1_proto: str = "openai",
    leg1_model: str = "gpt-5",
    leg1_billing: str = "topup",
    leg1_caps: dict[str, Any] | None = None,
    leg1_proto_caps: dict[str, Any] | None = None,
    leg1_pricing: dict[str, Any] | None = None,
    leg1_extra: dict[str, Any] | None = None,
    leg1_error_script: Any = None,
    leg2_proto: str = "openai",
    leg2_model: str = "gpt-5",
    leg2_caps: dict[str, Any] | None = None,
    leg2_proto_caps: dict[str, Any] | None = None,
    client_name: str = "ChainClient",
    template_name: str = "ChainTpl",
    assign_slots: tuple[str, ...] = ("TEXT_TOOL",),
) -> dict[str, Any]:
    p1 = extract_id(
        seed_provider_http(
            client,
            name=f"P1-{template_name}",
            prefix="A",
            base_url=mock_upstream.base_url,
            protocol=leg1_proto,
            billing_mode=leg1_billing,
            protocol_capabilities=leg1_proto_caps,
            **({"reset_day": 1} if leg1_billing == "subscription" else {}),
        ),
        "provider",
    )
    p2 = extract_id(
        seed_provider_http(
            client,
            name=f"P2-{template_name}",
            prefix="B",
            base_url=mock_upstream.base_url,
            protocol=leg2_proto,
            billing_mode="topup",
            protocol_capabilities=leg2_proto_caps,
        ),
        "provider",
    )
    l1 = extract_id(
        seed_leg_http(
            client,
            provider_id=p1,
            leg_id=f"A-{template_name[:6]}",
            model_id=leg1_model,
            name=f"Leg1-{template_name}",
            capabilities=leg1_caps,
            protocol_capabilities=leg1_proto_caps,
            pricing=leg1_pricing,
            **(leg1_extra or {}),
        ),
        "leg",
    )
    l2 = extract_id(
        seed_leg_http(
            client,
            provider_id=p2,
            leg_id=f"B-{template_name[:6]}",
            model_id=leg2_model,
            name=f"Leg2-{template_name}",
            capabilities=leg2_caps,
            protocol_capabilities=leg2_proto_caps,
        ),
        "leg",
    )
    k1 = extract_id(seed_key_http(client, leg_id=l1, secret="sk-chain-leg1-secret"), "credential", "key")
    k2 = extract_id(seed_key_http(client, leg_id=l2, secret="sk-chain-leg2-secret"), "credential", "key")

    ver = client.get("/api/routing/state").json()["version"]
    did = client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    ct = client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": template_name}}).json()
    tid = ct.get("template_id") or ct["template"]["id"]
    client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l1}})
    op_res = client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l2}}).json()
    draft_rev = op_res["draft_revision"]
    if leg1_error_script is not None:
        es_args = {"leg_id": l1, **leg1_error_script}
        es_resp = client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "set_error_script", "args": es_args})
        assert es_resp.status_code == 200, es_resp.text
        draft_rev = es_resp.json()["draft_revision"]
    val = client.post(f"/api/routing/drafts/{did}/validate", json={})
    assert val.status_code == 200 and val.json()["valid"] is True, val.text
    com = client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": draft_rev, "summary": f"Seed {template_name}"},
    )
    assert com.status_code == 200, com.text

    c_data = seed_client_http(client, name=client_name, text_tool_template=tid)
    extra_slots = [s for s in assign_slots if s != "TEXT_TOOL"]
    if extra_slots:
        ver2 = client.get("/api/routing/state").json()["version"]
        d2 = client.post("/api/routing/drafts", json={"base_version": ver2}).json()["draft_id"]
        rev2 = 1
        for slot in extra_slots:
            r = client.post(
                f"/api/routing/drafts/{d2}/ops",
                json={"tool": "assign_template", "args": {"client_id": c_data["id"], "type": slot, "template": tid}},
            )
            assert r.status_code == 200, r.text
            rev2 = r.json()["draft_revision"]
        c2 = client.post(
            f"/api/routing/drafts/{d2}/commit",
            json={"base_version": ver2, "draft_revision": rev2, "summary": "Assign slots"},
        )
        assert c2.status_code == 200, c2.text

    return {
        "provider1_id": p1,
        "provider2_id": p2,
        "leg1_id": l1,
        "leg2_id": l2,
        "cred1_id": k1,
        "cred2_id": k2,
        "template_id": tid,
        "client_id": c_data["id"],
        "client_token": c_data["token"],
    }


# ===========================================================================
# FA1 — CLI Exit Codes & Invalid Inputs (>=6 tests)
# ===========================================================================


def test_fa1_exit_0_success_and_json_envelope(run_nhctl) -> None:
    code, payload, out, err = run_nhctl(["state", "show", "--json"])
    assert code == 0, f"Expected exit 0, got {code}: out={out!r} err={err!r}"
    assert payload is not None and payload["ok"] is True
    assert payload["error"] is None
    assert isinstance(payload["data"].get("version"), int)


def test_fa1_exit_2_validation_failure_invalid_args_and_bad_json(run_nhctl, isolated_env) -> None:
    # Invalid protocol / validation failure
    c1, p1, o1, e1 = run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "bad-proto-p",
            "--name",
            "BadProto",
            "--prefix",
            "B",
            "--base-url",
            "https://api.openai.com/v1",
            "--protocol",
            "not_a_real_protocol",
            "--auth-mode",
            "api_key",
            "--billing-mode",
            "topup",
            "--json",
        ]
    )
    _assert_cli_error(c1, p1, o1, e1, expected_code=2)
    assert c1 == 2

    # Malformed JSON file passed to `nhctl draft apply -f`
    bad_plan = isolated_env.tmp_path / "broken_plan.json"
    bad_plan.write_text("{not-valid-json", encoding="utf-8")
    c2, p2, o2, e2 = run_nhctl(["draft", "apply", "-f", str(bad_plan), "--json"])
    _assert_cli_error(c2, p2, o2, e2, expected_code=2)
    assert c2 == 2

    # Malformed --rules-json in `draft leg error-script`
    st = run_nhctl(["state", "show", "--json"])[1]["data"]
    dr = run_nhctl(["draft", "create", "--base-version", str(st["version"]), "--json"])[1]["data"]
    c3, p3, o3, e3 = run_nhctl(
        [
            "draft",
            "leg",
            "error-script",
            dr["draft_id"],
            "--leg",
            "missing-leg",
            "--preset",
            "custom",
            "--rules-json",
            "{bad-json",
            "--json",
        ]
    )
    _assert_cli_error(c3, p3, o3, e3, expected_code=2)
    assert c3 == 2


def test_fa1_exit_3_not_found_draft_leg_client_request(run_nhctl) -> None:
    for argv in (
        ["draft", "validate", "draft-does-not-exist", "--json"],
        ["leg", "stats", "leg-does-not-exist", "--json"],
        ["client", "toggle", "client-does-not-exist", "--enabled", "false", "--json"],
        ["logs", "show", "req-does-not-exist", "--json"],
    ):
        c, p, o, e = run_nhctl(argv)
        _assert_cli_error(c, p, o, e, expected_code=3)
        assert c == 3


def test_fa1_exit_4_conflict_base_version_and_draft_revision_mismatch(run_nhctl, mock_upstream) -> None:
    assert run_nhctl(
        [
            "provider", "add", "--id", "p-conf", "--name", "Conf", "--prefix", "C",
            "--base-url", mock_upstream.base_url, "--protocol", "openai",
            "--auth-mode", "api_key", "--billing-mode", "topup", "--json",
        ]
    )[0] == 0
    assert run_nhctl(["leg", "add", "--id", "C-1", "--provider", "p-conf", "--name", "C-1", "--model", "gpt-5", "--json"])[0] == 0

    v0 = run_nhctl(["state", "show", "--json"])[1]["data"]["version"]
    d1 = run_nhctl(["draft", "create", "--base-version", str(v0), "--json"])[1]["data"]
    d2 = run_nhctl(["draft", "create", "--base-version", str(v0), "--json"])[1]["data"]

    assert run_nhctl(["draft", "template", "create", d1["draft_id"], "--id", "t-c1", "--name", "T1", "--json"])[0] == 0
    assert run_nhctl(["draft", "leg", "add", d1["draft_id"], "--template", "t-c1", "--leg", "C-1", "--json"])[0] == 0
    assert run_nhctl(["draft", "template", "create", d2["draft_id"], "--id", "t-c2", "--name", "T2", "--json"])[0] == 0
    assert run_nhctl(["draft", "leg", "add", d2["draft_id"], "--template", "t-c2", "--leg", "C-1", "--json"])[0] == 0
    assert run_nhctl(["draft", "commit", d1["draft_id"], "--base-version", str(v0), "--summary", "First", "--json"])[0] == 0

    # d2 now has stale base_version -> exit 4
    c_bv, p_bv, o_bv, e_bv = run_nhctl(
        ["draft", "commit", d2["draft_id"], "--base-version", str(v0), "--summary", "Stale base", "--json"]
    )
    _assert_cli_error(c_bv, p_bv, o_bv, e_bv, expected_code=4)

    # Fresh draft with wrong --revision -> exit 4
    v1 = run_nhctl(["state", "show", "--json"])[1]["data"]["version"]
    d3 = run_nhctl(["draft", "create", "--base-version", str(v1), "--json"])[1]["data"]
    assert run_nhctl(["draft", "template", "create", d3["draft_id"], "--id", "t-c3", "--name", "T3", "--json"])[0] == 0
    assert run_nhctl(["draft", "leg", "add", d3["draft_id"], "--template", "t-c3", "--leg", "C-1", "--json"])[0] == 0
    c_rv, p_rv, o_rv, e_rv = run_nhctl(
        ["draft", "commit", d3["draft_id"], "--base-version", str(v1), "--revision", "999", "--summary", "Wrong rev", "--json"]
    )
    _assert_cli_error(c_rv, p_rv, o_rv, e_rv, expected_code=4)


def test_fa1_exit_4_conflict_delete_enabled_and_internal_client(run_nhctl, mock_upstream) -> None:
    assert run_nhctl(
        [
            "provider", "add", "--id", "p-delc", "--name", "DelC", "--prefix", "D",
            "--base-url", mock_upstream.base_url, "--protocol", "openai",
            "--auth-mode", "api_key", "--billing-mode", "topup", "--json",
        ]
    )[0] == 0
    assert run_nhctl(["leg", "add", "--id", "D-1", "--provider", "p-delc", "--name", "D-1", "--model", "gpt-5", "--json"])[0] == 0
    v0 = run_nhctl(["state", "show", "--json"])[1]["data"]["version"]
    did = run_nhctl(["draft", "create", "--base-version", str(v0), "--json"])[1]["data"]["draft_id"]
    run_nhctl(["draft", "template", "create", did, "--id", "t-delc", "--name", "DelCTpl", "--json"])
    run_nhctl(["draft", "leg", "add", did, "--template", "t-delc", "--leg", "D-1", "--json"])
    run_nhctl(["draft", "commit", did, "--base-version", str(v0), "--summary", "T", "--json"])

    c_add = run_nhctl(["client", "add", "--name", "EnabledCli", "--template", "t-delc", "--json"])[1]["data"]
    cid = extract_id(c_add, "client")
    c_en, p_en, o_en, e_en = run_nhctl(["client", "delete", cid, "--json"])
    _assert_cli_error(c_en, p_en, o_en, e_en, expected_code=4)

    # Internal Assistant client cannot be deleted (even if checked via list)
    clients = run_nhctl(["client", "list", "--json"])[1]["data"]["clients"]
    internal = next((c for c in clients if c.get("is_internal")), None)
    assert internal is not None, f"Expected seeded internal Assistant client in {clients}"
    c_int, p_int, o_int, e_int = run_nhctl(["client", "delete", internal["id"], "--json"])
    _assert_cli_error(c_int, p_int, o_int, e_int, expected_code=4)


def test_fa1_exit_5_permission_denied_internal_assistant(run_nhctl, mock_upstream) -> None:
    assert run_nhctl(
        [
            "provider", "add", "--id", "p-perm", "--name", "Perm", "--prefix", "P",
            "--base-url", mock_upstream.base_url, "--protocol", "openai",
            "--auth-mode", "api_key", "--billing-mode", "topup", "--json",
        ]
    )[0] == 0
    assert run_nhctl(["leg", "add", "--id", "P-1", "--provider", "p-perm", "--name", "P-1", "--model", "gpt-5", "--json"])[0] == 0
    k_res = run_nhctl(["key", "add", "--leg", "P-1", "--type", "api_key", "--label", "K", "--secret", "sk-perm-secret-1", "--json"])[1]["data"]
    cred_id = extract_id(k_res, "credential", "key")

    v0 = run_nhctl(["state", "show", "--json"])[1]["data"]["version"]
    did = run_nhctl(["draft", "create", "--base-version", str(v0), "--json"])[1]["data"]["draft_id"]
    run_nhctl(["draft", "template", "create", did, "--id", "t-perm", "--name", "PermTpl", "--json"])
    run_nhctl(["draft", "leg", "add", did, "--template", "t-perm", "--leg", "P-1", "--json"])

    env_asst = {"NH_CLI_DEFAULT_PRINCIPAL": "internal_assistant"}
    c_com, p_com, o_com, e_com = run_nhctl(
        ["draft", "commit", did, "--base-version", str(v0), "--summary", "Illegal", "--json"],
        env_overrides=env_asst,
    )
    _assert_cli_error(c_com, p_com, o_com, e_com, expected_code=5)

    c_undo, p_undo, o_undo, e_undo = run_nhctl(["version", "undo", "--json"], env_overrides=env_asst)
    _assert_cli_error(c_undo, p_undo, o_undo, e_undo, expected_code=5)

    c_rev, p_rev, o_rev, e_rev = run_nhctl(["key", "reveal", cred_id, "--confirmed", "--json"], env_overrides=env_asst)
    _assert_cli_error(c_rev, p_rev, o_rev, e_rev, expected_code=5)
    assert "sk-perm-secret-1" not in o_rev


def test_fa1_exit_6_ssrf_block_and_unreachable_probe(run_nhctl) -> None:
    # SSRF URL blocked -> exit 6
    c_ssrf, p_ssrf, o_ssrf, e_ssrf = run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "p-ssrf6",
            "--name",
            "SSRF6",
            "--prefix",
            "S",
            "--base-url",
            "http://169.254.169.254/latest/meta-data",
            "--protocol",
            "openai",
            "--auth-mode",
            "api_key",
            "--billing-mode",
            "topup",
            "--json",
        ]
    )
    _assert_cli_error(c_ssrf, p_ssrf, o_ssrf, e_ssrf, expected_code=6)

    # Unreachable probe -> exit 6
    dead_port = _find_unused_local_port()
    assert run_nhctl(
        [
            "provider",
            "add",
            "--id",
            "p-unreach",
            "--name",
            "Unreach",
            "--prefix",
            "U",
            "--base-url",
            f"http://127.0.0.1:{dead_port}",
            "--protocol",
            "openai",
            "--auth-mode",
            "api_key",
            "--billing-mode",
            "topup",
            "--json",
        ]
    )[0] == 0
    c_pr, p_pr, o_pr, e_pr = run_nhctl(["provider", "probe", "p-unreach", "--json"])
    _assert_cli_error(c_pr, p_pr, o_pr, e_pr, expected_code=6)


# ===========================================================================
# FA2 — Catalog & Secret Boundaries (>=6 tests)
# ===========================================================================


def test_fa2_reveal_requires_confirmed_true_sets_no_store_and_logs_audit(
    app_client, isolated_env, mock_upstream
) -> None:
    pid = extract_id(seed_provider_http(app_client, name="RevProv", prefix="R", base_url=mock_upstream.base_url), "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    raw_secret = "sk-reveal-audit-secret-5566"
    cid = extract_id(seed_key_http(app_client, leg_id=lid, secret=raw_secret), "credential", "key")

    r_false = app_client.post(f"/api/keys/{cid}/reveal", json={"confirmed": False})
    assert r_false.status_code in (400, 403, 422), r_false.text
    assert raw_secret not in r_false.text

    r_empty = app_client.post(f"/api/keys/{cid}/reveal", json={})
    assert r_empty.status_code in (400, 403, 422), r_empty.text
    assert raw_secret not in r_empty.text

    r_ok = app_client.post(f"/api/keys/{cid}/reveal", json={"confirmed": True})
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["secret"] == raw_secret
    assert "no-store" in r_ok.headers.get("cache-control", "").lower()

    with sqlite3.connect(isolated_env.db_path) as conn:
        rows = conn.execute(
            "SELECT cred_id, leg_id, confirmed FROM key_reveal_logs WHERE cred_id = ?",
            (cid,),
        ).fetchall()
    assert len(rows) == 1, f"Expected 1 reveal audit row, got {rows}"
    assert rows[0][0] == cid and rows[0][1] == lid and rows[0][2] == 1


def test_fa2_reveal_rejects_oauth_credential(app_client, mock_upstream) -> None:
    pid = extract_id(seed_provider_http(app_client, name="OAuthProv", prefix="O", base_url=mock_upstream.base_url, auth_mode="oauth"), "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")
    oauth_secret = "oauth-refresh-secret-token-9999"
    k_resp = seed_key_http(app_client, leg_id=lid, secret=oauth_secret, label="OAuthMain", cred_type="oauth")
    cid = extract_id(k_resp, "credential", "key")

    rev = app_client.post(f"/api/keys/{cid}/reveal", json={"confirmed": True})
    assert rev.status_code in (400, 403), f"OAuth reveal must be rejected, got {rev.status_code} {rev.text}"
    assert oauth_secret not in rev.text


def test_fa2_secrets_never_appear_in_logs_even_when_upstream_401_echoes_bearer(
    app_client, mock_upstream
) -> None:
    echoed_secret = "sk-echoed-upstream-secret-4242"
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="LeakCheckClient",
        template_name="LeakCheckTpl",
        secret=echoed_secret,
    )
    mock_upstream.enqueue(
        "openai",
        {
            "status_code": 401,
            "json_body": {"error": {"message": f"Invalid key provided: Bearer {echoed_secret}", "type": "auth_error"}},
        },
    )
    proxy_resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "Trigger 401"}], "stream": False},
    )
    assert proxy_resp.status_code >= 400

    reqs = app_client.get("/api/logs/requests?page=1&page_size=20")
    assert reqs.status_code == 200
    assert echoed_secret not in reqs.text
    assert seeded["client_token"] not in reqs.text
    req_id = reqs.json()["items"][0]["request_id"]

    detail = app_client.get(f"/api/logs/requests/{req_id}")
    assert detail.status_code == 200
    assert echoed_secret not in detail.text
    assert seeded["client_token"] not in detail.text

    for fmt in ("json", "jsonl", "csv"):
        exp = app_client.get(f"/api/logs/export?format={fmt}&view=requests")
        assert exp.status_code == 200
        assert echoed_secret not in exp.text
        assert seeded["client_token"] not in exp.text


def test_fa2_protocol_capabilities_strict_rejects_gate_keys_and_typos(app_client, mock_upstream) -> None:
    # Reject mixing Routing Gate keys (TEXT/TOOL) into protocol_capabilities_json on provider
    bad_prov = app_client.post(
        "/api/providers",
        json={
            "name": "MixedCapsProv",
            "prefix": "M",
            "base_url": mock_upstream.base_url,
            "protocol": "openai",
            "auth_mode": "api_key",
            "billing_mode": "topup",
            "protocol_capabilities_json": {"TEXT": {"supported": True, "mode": "allow"}},
        },
    )
    assert bad_prov.status_code in (400, 422), f"Expected strict rejection for gate key in protocol_capabilities_json: {bad_prov.status_code} {bad_prov.text}"

    # Reject typo key on leg protocol_capabilities_json
    pid = extract_id(seed_provider_http(app_client, name="ValidCapsProv", prefix="V", base_url=mock_upstream.base_url), "provider")
    bad_leg = app_client.post(
        "/api/legs",
        json={
            "provider_id": pid,
            "name": "TypoLeg",
            "model_id": "gpt-5",
            "protocol_capabilities_json": {"support_prefill": True},
        },
    )
    assert bad_leg.status_code in (400, 422), f"Expected strict rejection for typo key: {bad_leg.status_code} {bad_leg.text}"


def test_fa2_delete_leg_used_in_active_template_rejected_vs_unused_allowed(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="LegDelCli", template_name="LegDelTpl")
    used_leg_id = seeded["leg_id"]
    unused_leg_id = extract_id(
        seed_leg_http(app_client, provider_id=seeded["provider_id"], model_id="gpt-5-mini", name="UnusedLeg"),
        "leg",
    )

    del_used = app_client.delete(f"/api/legs/{used_leg_id}")
    assert del_used.status_code in (400, 409), f"Active template leg delete must fail: {del_used.status_code} {del_used.text}"

    del_unused = app_client.delete(f"/api/legs/{unused_leg_id}")
    assert del_unused.status_code == 200, del_unused.text


def test_fa2_delete_provider_with_legs_returns_409_or_400(app_client, mock_upstream) -> None:
    pid = extract_id(seed_provider_http(app_client, name="OwnerProv", prefix="W", base_url=mock_upstream.base_url), "provider")
    lid = extract_id(seed_leg_http(app_client, provider_id=pid, model_id="gpt-5"), "leg")

    r_fail = app_client.delete(f"/api/providers/{pid}")
    assert r_fail.status_code in (400, 409), r_fail.text

    assert app_client.delete(f"/api/legs/{lid}").status_code == 200
    assert app_client.delete(f"/api/providers/{pid}").status_code == 200


# ===========================================================================
# FA3 — Auth, Client & SSRF Boundaries (>=6 tests)
# ===========================================================================


def test_fa3_delete_enabled_and_internal_assistant_client_returns_409(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="ActiveCli", template_name="ActiveCliTpl")
    assert app_client.delete(f"/api/clients/{seeded['client_id']}").status_code == 409

    clients = app_client.get("/api/clients").json()["clients"]
    internal = next((c for c in clients if c.get("is_internal")), None)
    assert internal is not None
    assert app_client.delete(f"/api/clients/{internal['id']}").status_code == 409


def test_fa3_rotate_token_on_disabled_client_returns_409(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="DisabledRot", template_name="DisabledRotTpl")
    cid = seeded["client_id"]
    assert app_client.patch(f"/api/clients/{cid}", json={"enabled": False}).status_code == 200

    rot = app_client.post(f"/api/clients/{cid}/rotate-token", json={})
    assert rot.status_code == 409, f"Expected 409 rotating disabled client token, got {rot.status_code} {rot.text}"


def test_fa3_ssrf_always_blocks_metadata_private_unspecified_and_file_with_loopback_on(
    app_client, monkeypatch
) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    blocked_urls = (
        "http://169.254.169.254/latest/meta-data",
        "http://0.0.0.0:8080/v1",
        "http://10.0.0.1/v1",
        "http://192.168.1.1/v1",
        "http://172.16.0.1/v1",
        "file:///etc/passwd",
    )
    for bad_url in blocked_urls:
        r = app_client.post(
            "/api/providers",
            json={
                "name": f"SSRF-{bad_url}",
                "prefix": "X",
                "base_url": bad_url,
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
        )
        assert r.status_code in (400, 403, 422), f"SSRF URL {bad_url!r} must always be blocked, got {r.status_code}"


def test_fa3_ssrf_loopback_blocked_when_disabled_and_allowed_when_enabled(app_client, monkeypatch) -> None:
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    r_blk = app_client.post(
        "/api/providers",
        json={
            "name": "LoopbackBlocked",
            "prefix": "L",
            "base_url": "http://127.0.0.1:9999/v1",
            "protocol": "openai",
            "auth_mode": "api_key",
            "billing_mode": "topup",
        },
    )
    assert r_blk.status_code in (400, 403, 422), f"127.0.0.1 must be blocked when NH_ALLOW_LOOPBACK_UPSTREAM=0: {r_blk.status_code}"

    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    r_ok = app_client.post(
        "/api/providers",
        json={
            "name": "LoopbackAllowed",
            "prefix": "L",
            "base_url": "http://127.0.0.1:9999/v1",
            "protocol": "openai",
            "auth_mode": "api_key",
            "billing_mode": "topup",
        },
    )
    assert r_ok.status_code in (200, 201), f"127.0.0.1 must be allowed when NH_ALLOW_LOOPBACK_UPSTREAM=1: {r_ok.status_code} {r_ok.text}"


def test_fa3_internal_assistant_ask_never_auto_commits_and_cannot_undo_or_reveal(
    app_client, run_nhctl, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="AsstGuard", template_name="AsstBase")
    ver_before = app_client.get("/api/routing/state").json()["version"]

    # Ask producing a draft proposal must leave active routing version untouched
    ask_resp = app_client.post("/api/assistant/ask", json={"prompt": "tạo template mới tên AsstDraft từ AsstBase"})
    assert ask_resp.status_code == 200, ask_resp.text
    assert app_client.get("/api/routing/state").json()["version"] == ver_before

    # internal_assistant principal cannot commit, undo, or reveal via CLI
    asst_env = {"NH_CLI_DEFAULT_PRINCIPAL": "internal_assistant"}
    if ask_resp.json().get("draft_id"):
        c_com, _, _, _ = run_nhctl(
            ["draft", "commit", ask_resp.json()["draft_id"], "--base-version", str(ver_before), "--summary", "x", "--json"],
            env_overrides=asst_env,
        )
        assert c_com == 5
    c_undo, _, _, _ = run_nhctl(["version", "undo", "--json"], env_overrides=asst_env)
    assert c_undo == 5
    c_rev, _, out_rev, _ = run_nhctl(["key", "reveal", seeded["cred_id"], "--confirmed", "--json"], env_overrides=asst_env)
    assert c_rev == 5 and seeded["secret"] not in out_rev


def test_fa3_external_agent_allowed_undo_denied_key_reveal_and_client_tokens(
    app_client, run_nhctl, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="ExtIso",
        template_name="ExtIsoTpl",
        secret="sk-ext-iso-secret-8899",
    )
    ext_env = {"NH_CLI_DEFAULT_PRINCIPAL": "external_agent"}

    # (a) external_agent cannot reveal upstream keys (exit 5) or read raw client tokens
    c_rev, p_rev, o_rev, e_rev = run_nhctl(
        ["key", "reveal", seeded["cred_id"], "--confirmed", "--json"],
        env_overrides=ext_env,
    )
    _assert_cli_error(c_rev, p_rev, o_rev, e_rev, expected_code=5)
    assert seeded["secret"] not in o_rev

    c_list, p_list, o_list, _e_list = run_nhctl(["client", "list", "--json"], env_overrides=ext_env)
    assert c_list in (0, 5), f"Unexpected exit {c_list} for external_agent client list: {o_list!r}"
    assert seeded["client_token"] not in o_list, "external_agent must never disclose plaintext client token"
    if c_list == 0:
        assert p_list is not None and p_list.get("ok") is True
        for row in p_list["data"]["clients"]:
            assert not row.get("token"), f"external_agent must only see masked tokens: {row}"
            assert row.get("token_masked")

    # (b) external_agent IS allowed version undo (22/22 tools), while internal_assistant is denied (exit 5)
    c_asst_undo, p_au, o_au, e_au = run_nhctl(
        ["version", "undo", "--json"],
        env_overrides={"NH_CLI_DEFAULT_PRINCIPAL": "internal_assistant"},
    )
    _assert_cli_error(c_asst_undo, p_au, o_au, e_au, expected_code=5)

    c_ext_undo, p_eu, o_eu, e_eu = run_nhctl(["version", "undo", "--json"], env_overrides=ext_env)
    assert c_ext_undo == 0, f"external_agent must be allowed version undo: code={c_ext_undo} out={o_eu!r} err={e_eu!r}"
    assert p_eu is not None and p_eu.get("ok") is True

    # proxy_client cannot invoke /api/routing/undo or /api/agent/tool
    hdrs = {"Authorization": f"Bearer {seeded['client_token']}"}
    assert app_client.post("/api/routing/undo", headers=hdrs, json={}).status_code in (401, 403)
    assert app_client.post("/api/agent/tool", headers=hdrs, json={"tool": "get_route_state", "args": {}}).status_code in (401, 403)


# ===========================================================================
# FA4 — Draft, Studio, Ask & Gate Boundaries (>=7 tests)
# ===========================================================================


def test_fa4_commit_draft_revision_mismatch_vs_ui_admin_cmdk_omit_revision(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="RevClient", template_name="RevBase")
    ver0 = app_client.get("/api/routing/state").json()["version"]

    # 1. Stale draft_revision returns 409 when provided
    d1 = app_client.post("/api/routing/drafts", json={"base_version": ver0}).json()["draft_id"]
    op1 = app_client.post(f"/api/routing/drafts/{d1}/ops", json={"tool": "create_template", "args": {"name": "RevLane"}}).json()
    tid1 = op1["template_id"]
    op2 = app_client.post(f"/api/routing/drafts/{d1}/ops", json={"tool": "add_leg", "args": {"template_id": tid1, "leg_id": seeded["leg_id"]}}).json()
    stale_rev = op1["draft_revision"]
    assert op2["draft_revision"] > stale_rev

    r_stale_rev = app_client.post(
        f"/api/routing/drafts/{d1}/commit",
        json={"base_version": ver0, "draft_revision": stale_rev, "summary": "Stale rev"},
    )
    assert r_stale_rev.status_code == 409, r_stale_rev.text

    # 2. external_agent /api/agent/tool draft opened via /api/agent/tool: stale or missing draft_revision -> 400/409
    d_agent = app_client.post("/api/agent/tool", json={"tool": "create_draft", "args": {"base_version": ver0}})
    assert d_agent.status_code == 200, d_agent.text
    d_agent_id = d_agent.json()["draft_id"]
    ag_op1 = app_client.post(
        "/api/agent/tool",
        json={"tool": "create_template", "args": {"draft_id": d_agent_id, "name": "AgentRevLane"}},
    )
    assert ag_op1.status_code == 200, ag_op1.text
    ag_tid = ag_op1.json()["template_id"]
    ag_stale_rev = ag_op1.json()["draft_revision"]
    ag_op2 = app_client.post(
        "/api/agent/tool",
        json={"tool": "add_leg", "args": {"draft_id": d_agent_id, "template_id": ag_tid, "leg_id": seeded["leg_id"]}},
    )
    assert ag_op2.status_code == 200, ag_op2.text
    assert ag_op2.json()["draft_revision"] > ag_stale_rev

    r_agent_stale = app_client.post(
        "/api/agent/tool",
        json={"tool": "commit", "args": {"draft_id": d_agent_id, "base_version": ver0, "draft_revision": ag_stale_rev, "summary": "Agent stale"}},
    )
    assert r_agent_stale.status_code in (400, 409), r_agent_stale.text

    r_agent_missing = app_client.post(
        "/api/agent/tool",
        json={"tool": "commit", "args": {"draft_id": d_agent_id, "base_version": ver0, "summary": "Agent missing rev"}},
    )
    assert r_agent_missing.status_code in (400, 409), r_agent_missing.text
    app_client.post("/api/agent/tool", json={"tool": "discard_draft", "args": {"draft_id": d_agent_id}})

    # 3. ui_admin ⌘K commit omitting draft_revision succeeds when base_version matches
    r_cmdk_ok = app_client.post(
        f"/api/routing/drafts/{d1}/commit",
        json={"base_version": ver0, "summary": "UI Admin Cmd+K commit"},
    )
    assert r_cmdk_ok.status_code == 200, r_cmdk_ok.text

    # 4. ui_admin omitting draft_revision still fails 409 when base_version is stale
    d2 = app_client.post("/api/routing/drafts", json={"base_version": ver0 + 1}).json()["draft_id"]
    app_client.post(f"/api/routing/drafts/{d2}/ops", json={"tool": "create_template", "args": {"name": "StaleBaseLane"}})
    r_cmdk_stale_bv = app_client.post(
        f"/api/routing/drafts/{d2}/commit",
        json={"base_version": ver0, "summary": "Stale base_version"},
    )
    assert r_cmdk_stale_bv.status_code == 409, r_cmdk_stale_bv.text


def test_fa4_clone_template_accepts_both_from_template_and_source_new_id(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="CloneCli", template_name="CloneSrc")
    ver0 = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver0}).json()["draft_id"]

    # Style 1: UI {from_template, name} omitting id
    c1 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "clone_template", "args": {"from_template": seeded["template_id"], "name": "CloneUI"}},
    )
    assert c1.status_code == 200, c1.text
    j1 = c1.json()
    assert j1["template"]["id"] and j1["template_id"] == j1["template"]["id"]

    # Style 2: CLI/Agent {source, new_id, name}
    c2 = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "clone_template", "args": {"source": seeded["template_id"], "new_id": "tpl-custom-clone", "name": "CloneAgent"}},
    )
    assert c2.status_code == 200, c2.text
    j2 = c2.json()
    assert j2["template"]["id"] == "tpl-custom-clone" and j2["template_id"] == "tpl-custom-clone"


def test_fa4_set_error_script_accepts_ui_dict_and_cli_list_rejects_invalid(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="ScriptCli", template_name="ScriptTpl")
    ver0 = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver0}).json()["draft_id"]

    # Valid UI dict form
    ui_rules = {
        "5xx": [{"action": "retry", "times": 1}, {"action": "next_leg"}],
        "429": [{"action": "cooldown_key", "seconds": 15}, {"action": "next_key"}, {"action": "next_leg"}],
        "timeout": [{"action": "next_leg"}],
        "stream_error": [{"action": "stop"}],
        "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
        "4xx": [{"action": "stop"}],
    }
    r_dict = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_error_script", "args": {"leg_id": seeded["leg_id"], "preset": "custom", "rules": ui_rules}},
    )
    assert r_dict.status_code == 200, r_dict.text

    # Valid CLI list shorthand
    r_list = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_error_script",
            "args": {
                "leg_id": seeded["leg_id"],
                "preset": "custom",
                "rules": [{"on": "5xx", "action": "retry", "times": 1, "then": "next_leg"}],
            },
        },
    )
    assert r_list.status_code == 200, r_list.text

    # Invalid error scripts: empty class, missing terminal next_leg/stop, mark_key_dead at end
    for bad_rules in (
        {"5xx": [], "429": [{"action": "next_leg"}], "timeout": [{"action": "next_leg"}], "stream_error": [{"action": "stop"}], "key_exhausted": [{"action": "stop"}], "4xx": [{"action": "stop"}]},
        {"5xx": [{"action": "retry", "times": 1}]},
        {"key_exhausted": [{"action": "next_key"}, {"action": "mark_key_dead"}]},
    ):
        r_bad = app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={"tool": "set_error_script", "args": {"leg_id": seeded["leg_id"], "preset": "custom", "rules": bad_rules}},
        )
        if r_bad.status_code == 200:
            val = app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()
            assert val["valid"] is False, f"Invalid error_script {bad_rules} must fail ops or validate"
        else:
            assert r_bad.status_code in (400, 422)


def test_fa4_assign_template_null_blocked_for_text_tool_allowed_for_modalities(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="SlotCli",
        template_name="SlotTpl",
        assign_slots=("TEXT_TOOL", "VISION", "IMAGE", "VIDEO"),
    )
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    # Unassigning VISION/IMAGE/VIDEO must succeed and validate cleanly
    for slot in ("VISION", "IMAGE", "VIDEO"):
        r = app_client.post(
            f"/api/routing/drafts/{did}/ops",
            json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": slot, "template": None}},
        )
        assert r.status_code == 200, f"Nulling {slot} failed: {r.status_code} {r.text}"
    assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is True

    # Unassigning TEXT_TOOL must either be rejected at op time or fail validate()
    r_tt = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "assign_template", "args": {"client_id": seeded["client_id"], "type": "TEXT_TOOL", "template": None}},
    )
    if r_tt.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{did}/validate", json={}).json()["valid"] is False
    else:
        assert r_tt.status_code in (400, 422)


def test_fa4_simulate_resolves_client_and_template_by_name_or_id_and_ascii_arrow(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        client_name="SimNameCli",
        template_name="SimNameTpl",
    )
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]

    failures = [{"leg_id": chain["leg1_id"], "error_class": "5xx"}]
    for payload in (
        {"client": "SimNameCli", "request_type": "TEXT_TOOL", "simulated_failures": failures},
        {"client": chain["client_id"], "request_type": "TEXT_TOOL", "simulated_failures": failures},
        {"template_id": "SimNameTpl", "request_type": "TEXT_TOOL", "simulated_failures": failures},
        {"template_id": chain["template_id"], "request_type": "TEXT_TOOL", "simulated_failures": failures},
    ):
        sim = app_client.post(f"/api/routing/drafts/{did}/simulate", json=payload)
        assert sim.status_code == 200, f"Simulate failed for {payload}: {sim.status_code} {sim.text}"
        sj = sim.json()
        assert sj["final_status"] == 200
        assert " -> " in sj["path_summary"], f"Expected ASCII ' -> ' in path_summary, got {sj['path_summary']!r}"


def test_fa4_validate_rejects_empty_chain_bad_time_windows_warns_stream_error_retry(
    app_client, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="ValCli", template_name="ValTpl")
    ver = app_client.get("/api/routing/state").json()["version"]

    # 1. Empty template chain
    d_empty = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    app_client.post(f"/api/routing/drafts/{d_empty}/ops", json={"tool": "create_template", "args": {"name": "EmptyChain"}})
    v_empty = app_client.post(f"/api/routing/drafts/{d_empty}/validate", json={}).json()
    assert v_empty["valid"] is False and len(v_empty["errors"]) >= 1

    # 2. time_windows with start_hour == end_hour (rejected eagerly by set_attribute AND by draft validate if seeded directly)
    import json as _json
    import sqlite3 as _sqlite3

    def _seed_raw_tw(draft_id: str, tw: list[dict]) -> None:
        with _sqlite3.connect(app_client.app.state.db_path) as _conn:
            row = _conn.execute("SELECT state_json FROM routing_drafts WHERE draft_id = ?", (draft_id,)).fetchone()
            st_d = _json.loads(row[0])
            st_d.setdefault("leg_overrides", {}).setdefault(seeded["leg_id"], {})["time_windows"] = tw
            _conn.execute("UPDATE routing_drafts SET state_json = ? WHERE draft_id = ?", (_json.dumps(st_d), draft_id))
            _conn.commit()

    d_eq = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tw_eq = [{"id": "tw1", "label": "Zero", "start_hour": 10, "end_hour": 10, "tz_offset": 7, "modifier": 1.0, "mode": "block"}]
    r_eq_op = app_client.post(
        f"/api/routing/drafts/{d_eq}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "time_windows", "value": tw_eq}},
    )
    assert r_eq_op.status_code == 400
    _seed_raw_tw(d_eq, tw_eq)
    v_eq = app_client.post(f"/api/routing/drafts/{d_eq}/validate", json={}).json()
    assert v_eq["valid"] is False

    # 3. Overlapping time_windows (rejected eagerly by set_attribute AND by draft validate if seeded directly)
    d_ov = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tw_ov = [
        {"id": "tw1", "label": "A", "start_hour": 9, "end_hour": 14, "tz_offset": 7, "modifier": 1.5, "mode": "allow"},
        {"id": "tw2", "label": "B", "start_hour": 13, "end_hour": 18, "tz_offset": 7, "modifier": 1.0, "mode": "block"},
    ]
    r_ov_op = app_client.post(
        f"/api/routing/drafts/{d_ov}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "time_windows", "value": tw_ov}},
    )
    assert r_ov_op.status_code == 400
    _seed_raw_tw(d_ov, tw_ov)
    v_ov = app_client.post(f"/api/routing/drafts/{d_ov}/validate", json={}).json()
    assert v_ov["valid"] is False

    # 4. Warning on stream_error retry
    d_warn = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    app_client.post(
        f"/api/routing/drafts/{d_warn}/ops",
        json={
            "tool": "set_error_script",
            "args": {
                "leg_id": seeded["leg_id"],
                "preset": "custom",
                "rules": {
                    "5xx": [{"action": "next_leg"}],
                    "429": [{"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "retry", "times": 1}, {"action": "stop"}],
                    "key_exhausted": [{"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
            },
        },
    )
    v_warn = app_client.post(f"/api/routing/drafts/{d_warn}/validate", json={}).json()
    assert v_warn["valid"] is True and len(v_warn["warnings"]) >= 1


def test_fa4_validate_blocks_unsupported_cap_allow_and_out_of_bounds_context(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="BoundCli",
        template_name="BoundTpl",
        leg_capabilities={
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": False, "mode": "block"},
            "IMAGE": {"supported": False, "mode": "block"},
            "VIDEO": {"supported": False, "mode": "block"},
        },
    )
    ver = app_client.get("/api/routing/state").json()["version"]

    d1 = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    r_unsup = app_client.post(
        f"/api/routing/drafts/{d1}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "VISION", "value": "allow"}},
    )
    if r_unsup.status_code == 200:
        assert app_client.post(f"/api/routing/drafts/{d1}/validate", json={}).json()["valid"] is False
    else:
        assert r_unsup.status_code in (400, 422)

    d2 = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    app_client.post(
        f"/api/routing/drafts/{d2}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "max_context", "value": 9999999}},
    )
    assert app_client.post(f"/api/routing/drafts/{d2}/validate", json={}).json()["valid"] is False


def test_fa4_draft_entity_revision_conflict_when_catalog_leg_mutated_concurrently(
    app_client, mock_upstream
) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="EntRevCli", template_name="EntRevTpl")
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={"tool": "set_attribute", "args": {"leg_id": seeded["leg_id"], "attr": "max_context", "value": 64000}},
    ).json()

    # Concurrent catalog mutation on same leg bumps entity_revision
    upd = app_client.patch(f"/api/legs/{seeded['leg_id']}", json={"max_context": 128000})
    assert upd.status_code == 200, upd.text

    com = app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "Should conflict"},
    )
    assert com.status_code in (400, 409), f"Expected entity_revision conflict, got {com.status_code} {com.text}"


# ===========================================================================
# FA5 — Logs & Metrics Boundaries (>=6 tests)
# ===========================================================================


def test_fa5_logs_requests_outcome_gate_blocked_only_alias(app_client, mock_upstream) -> None:
    # Seed one normal route (200) and one TEXT-blocked route (503 gate_blocked_all)
    ok_seeded = seed_proxy_route_http(
        app_client, mock_upstream, client_name="OkOutcomeCli", template_name="OkOutcomeTpl"
    )
    blk_seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="BlkOutcomeCli",
        template_name="BlkOutcomeTpl",
        leg_capabilities={
            "TEXT": {"supported": True, "mode": "block"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": False, "mode": "block"},
            "VIDEO": {"supported": False, "mode": "block"},
        },
    )

    assert app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {ok_seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "ok"}], "stream": False},
    ).status_code == 200
    assert app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {blk_seeded['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "blocked"}], "stream": False},
    ).status_code == 503

    filtered = app_client.get("/api/logs/requests?outcome=gate_blocked_only&page=1&page_size=25")
    assert filtered.status_code == 200, filtered.text
    fj = filtered.json()
    assert fj["total"] >= 1 and len(fj["items"]) >= 1
    assert all(item["outcome_category"] == "gate_blocked_all" for item in fj["items"]), fj["items"]


def test_fa5_logs_requests_and_turns_pagination_search_leg_and_type_filters(app_client, mock_upstream) -> None:
    s1 = seed_proxy_route_http(
        app_client,
        mock_upstream,
        client_name="FilterCli",
        template_name="FilterTpl",
        leg_capabilities={
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": True, "mode": "allow"},
            "VIDEO": {"supported": False, "mode": "block"},
        },
        assign_slots=("TEXT_TOOL", "IMAGE"),
    )
    hdr1 = {"Authorization": f"Bearer {s1['client_token']}", "X-Session-Id": "sess-flt-1"}
    hdr2 = {"Authorization": f"Bearer {s1['client_token']}", "X-Session-Id": "sess-flt-2"}
    hdr3 = {"Authorization": f"Bearer {s1['client_token']}", "X-Session-Id": "sess-flt-3"}

    assert app_client.post(
        "/v1/chat/completions",
        headers=hdr1,
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "alpha-needle-term"}], "stream": False},
    ).status_code == 200
    assert app_client.post(
        "/v1/chat/completions",
        headers=hdr2,
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "beta-other-term"}], "stream": False},
    ).status_code == 200
    assert app_client.post(
        "/v1/images/generations",
        headers=hdr3,
        json={"model": "gpt-image-1", "prompt": "draw router"},
    ).status_code == 200

    # Pagination on requests (page_size=2 -> page 1 has 2 items, page 2 has >=1)
    p1 = app_client.get("/api/logs/requests?page=1&page_size=2").json()
    p2 = app_client.get("/api/logs/requests?page=2&page_size=2").json()
    assert p1["total"] >= 3 and len(p1["items"]) == 2
    assert len(p2["items"]) >= 1
    assert p1["items"][0]["request_id"] != p2["items"][0]["request_id"]

    # Pagination on turns
    tp1 = app_client.get("/api/logs/turns?page=1&page_size=2").json()
    tp2 = app_client.get("/api/logs/turns?page=2&page_size=2").json()
    assert tp1["total"] >= 3 and len(tp1["items"]) == 2
    assert len(tp2["items"]) >= 1

    # Search `q` (matches metadata like session_id; v0.4.0 G01 Zero-Content never indexes user_prompt)
    q_res = app_client.get("/api/logs/requests?q=sess-flt-1").json()
    assert q_res["total"] == 1 and q_res["items"][0]["session_id"] == "sess-flt-1"
    assert app_client.get("/api/logs/requests?q=alpha-needle-term").json()["total"] == 0
    assert app_client.get(f"/api/logs/requests?leg_id={s1['leg_id']}").json()["total"] >= 3
    img_res = app_client.get("/api/logs/requests?request_type=IMAGE").json()
    assert img_res["total"] >= 1 and all(x["request_type"] == "IMAGE" for x in img_res["items"])


def test_fa5_logs_export_csv_jsonl_json_for_requests_and_turns(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="ExpViewCli", template_name="ExpViewTpl")
    assert app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}", "X-Session-Id": "sess-exp-views"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "export me"}], "stream": False},
    ).status_code == 200

    for view in ("requests", "turns"):
        for fmt in ("csv", "jsonl", "json"):
            resp = app_client.get(f"/api/logs/export?format={fmt}&view={view}")
            assert resp.status_code == 200, f"Export {view}/{fmt} failed: {resp.status_code} {resp.text}"
            body = resp.text
            if fmt == "csv":
                rows = list(csv.reader(io.StringIO(body)))
                assert len(rows) >= 2, f"Expected header + data row for {view}/csv"
            elif fmt == "jsonl":
                lines = [json.loads(line) for line in body.splitlines() if line.strip()]
                assert len(lines) >= 1
            else:
                parsed = json.loads(body)
                assert isinstance(parsed, (list, dict))


def test_fa5_dashboard_metrics_edge_windows_and_empty_db_zeroed_kpis(app_client) -> None:
    for ws in (1, 60, 86400, 31536000):
        r = app_client.get(f"/api/dashboard/metrics?window_seconds={ws}")
        assert r.status_code == 200, f"window_seconds={ws} failed: {r.status_code} {r.text}"
        d = r.json()
        assert d["kpis"]["cache_hit"]["total_requests"] == 0
        assert d["kpis"]["cost_today"]["actual_cost_vnd"] == 0
        assert d["kpis"]["cost_per_turn"]["total_turns"] == 0
        assert d["token_summary"] == {"input": 0, "output": 0, "cache_read": 0}

    r_zero = app_client.get("/api/dashboard/metrics?window_seconds=0")
    assert r_zero.status_code in (200, 422)


def test_fa5_sse_events_rejects_missing_invalid_and_reused_ticket(live_daemon) -> None:
    base_url, _port = live_daemon
    assert httpx.get(f"{base_url}/api/events", trust_env=False, timeout=10.0).status_code in (401, 403, 422)
    assert httpx.get(f"{base_url}/api/events?ticket=not-a-valid-ticket", trust_env=False, timeout=10.0).status_code in (401, 403)

    t_resp = httpx.post(f"{base_url}/api/sse/ticket", json={}, headers={"Origin": base_url}, trust_env=False, timeout=10.0)
    assert t_resp.status_code == 200
    ticket = t_resp.json()["ticket"]

    saw_connected = False
    with httpx.stream("GET", f"{base_url}/api/events?ticket={ticket}", trust_env=False, timeout=10.0) as sse:
        assert sse.status_code == 200
        for line in sse.iter_lines():
            if line.startswith("event:") and line.split(":", 1)[1].strip() == "connected":
                saw_connected = True
                break
    assert saw_connected is True, "Expected initial 'connected' SSE event"

    reuse = httpx.get(f"{base_url}/api/events?ticket={ticket}", trust_env=False, timeout=10.0)
    assert reuse.status_code in (401, 403), f"Reused ticket must be rejected, got {reuse.status_code}"


def test_fa5_logs_request_detail_404_and_turn_children_offset_limit(app_client, mock_upstream) -> None:
    assert app_client.get("/api/logs/requests/nonexistent-req-999").status_code == 404

    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="TurnPagCli", template_name="TurnPagTpl")
    hdr = {"Authorization": f"Bearer {seeded['client_token']}", "X-Session-Id": "sess-pag-child"}
    for i in range(2):
        assert app_client.post(
            "/v1/chat/completions",
            headers=hdr,
            json={"model": "gpt-5", "messages": [{"role": "user", "content": f"child-{i}"}], "stream": False},
        ).status_code == 200

    turns = app_client.get("/api/logs/turns?page=1&page_size=10").json()["items"]
    t0 = next(t for t in turns if "sess-pag-child" in t["session_id"] or t["request_count"] >= 1)
    page_child = app_client.get(f"/api/logs/turns/{t0['session_id']}/{t0['turn_id']}/requests?offset=0&limit=1")
    assert page_child.status_code == 200, page_child.text
    cj = page_child.json()
    assert len(cj["items"]) <= 1
    assert cj["turn_totals"]["cnt"] >= len(cj["items"])


# ===========================================================================
# FA6 — Proxy, Gate, Error Script & RC01–RC12 Boundaries (>=12 tests)
# ===========================================================================


def test_fa6_gate_max_output_tokens_zero_vs_none_and_aliases(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai_responses",
        leg1_extra={"allow_output_up_to": 100},
        leg2_proto="openai_responses",
        client_name="OutGateCli",
        template_name="OutGateTpl",
    )
    hdr = {"Authorization": f"Bearer {chain['client_token']}"}
    mock_upstream.set_default("openai_responses", text="ok")

    # 1. max_output_tokens=0 (distinct from None) <= 100 -> Leg 1 serves
    r_zero = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={"model": "gpt-5", "store": False, "max_output_tokens": 0, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "zero"}]}]},
    )
    assert r_zero.status_code == 200, r_zero.text
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg1-secret"

    # 2. Omitted (None) -> Leg 1 serves
    r_none = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={"model": "gpt-5", "store": False, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "none"}]}]},
    )
    assert r_none.status_code == 200
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg1-secret"

    # 3. Exact boundary == 100 -> Leg 1 serves
    r_eq = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={"model": "gpt-5", "store": False, "max_output_tokens": 100, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "eq"}]}]},
    )
    assert r_eq.status_code == 200
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg1-secret"

    # 4. Over boundary +1 (101) via max_output_tokens -> gate-skips Leg 1 -> Leg 2 serves
    r_over1 = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={"model": "gpt-5", "store": False, "max_output_tokens": 101, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "over"}]}]},
    )
    assert r_over1.status_code == 200
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg2-secret"

    # 5. Alias `max_completion_tokens=101` on /v1/chat/completions -> gate-skips Leg 1 -> Leg 2 serves
    r_over2 = app_client.post(
        "/v1/chat/completions",
        headers=hdr,
        json={"model": "gpt-5", "max_completion_tokens": 101, "messages": [{"role": "user", "content": "over2"}], "stream": False},
    )
    assert r_over2.status_code == 200
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg2-secret"

    # 6. Alias `max_tokens=101` on /v1/messages -> gate-skips Leg 1 -> Leg 2 serves
    r_over3 = app_client.post(
        "/v1/messages",
        headers={"x-api-key": chain["client_token"], "anthropic-version": "2023-06-01"},
        json={"model": "claude-sonnet-4", "max_tokens": 101, "messages": [{"role": "user", "content": [{"type": "text", "text": "over3"}]}], "stream": False},
    )
    assert r_over3.status_code == 200
    assert mock_upstream.last_request("openai_responses").org_key == "sk-chain-leg2-secret"


def test_fa6_gate_allow_context_up_to_exact_boundary(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_extra={"allow_context_up_to": 1},
        client_name="CtxBoundCli",
        template_name="CtxBoundTpl",
    )
    hdr = {"Authorization": f"Bearer {chain['client_token']}"}
    probe_body = {
        "model": "gpt-5",
        "messages": [{"role": "user", "content": "Context boundary exactness check payload with sufficient tokens"}],
        "stream": False,
    }

    # Probe exact estimated_context_tokens reported by gate_reason
    r_probe = app_client.post("/v1/chat/completions", headers=hdr, json=probe_body)
    assert r_probe.status_code == 200, r_probe.text
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg2-secret"

    req_id = app_client.get("/api/logs/requests?page=1&page_size=5").json()["items"][0]["request_id"]
    attempts = app_client.get(f"/api/logs/requests/{req_id}").json()["attempts"]
    gate_reason = attempts[0]["gate_reason"]
    m = re.search(r"(\d+)", gate_reason)
    assert m is not None, f"Expected numeric token estimate in gate_reason={gate_reason!r}"
    est_tokens = int(m.group(1))
    assert est_tokens >= 2

    # Exact == boundary passes Leg 1
    assert app_client.patch(f"/api/legs/{chain['leg1_id']}", json={"allow_context_up_to": est_tokens}).status_code == 200
    r_eq = app_client.post("/v1/chat/completions", headers=hdr, json=probe_body)
    assert r_eq.status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg1-secret"

    # Over by +1 (est_tokens == allow_context_up_to + 1) gate-skips Leg 1 to Leg 2
    assert app_client.patch(f"/api/legs/{chain['leg1_id']}", json={"allow_context_up_to": est_tokens - 1}).status_code == 200
    r_over = app_client.post("/v1/chat/completions", headers=hdr, json=probe_body)
    assert r_over.status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg2-secret"


def test_fa6_time_windows_overnight_wrap_and_peak_modifier_billing(app_client, mock_upstream) -> None:
    utc_hour = dt.datetime.now(dt.timezone.utc).hour
    # Deterministic tz_offset in [-12, 11] mapping current UTC hour to local hour 23 (inside overnight 22..6)
    tz_active = ((23 - utc_hour + 12) % 24) - 12

    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_pricing={"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0, "flat_per_request_vnd": 0.0},
        leg1_extra={
            "time_windows_json": [
                {"id": "tw-night-peak", "label": "NightPeak", "start_hour": 22, "end_hour": 6, "tz_offset": tz_active, "modifier": 2.0, "mode": "allow"}
            ]
        },
        client_name="TimeWinCli",
        template_name="TimeWinTpl",
    )
    mock_upstream.enqueue("openai", {"text": "night-ok", "usage": {"prompt_tokens": 1000, "cached_tokens": 0, "completion_tokens": 500}})
    r1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "peak billing"}], "stream": False},
    )
    assert r1.status_code == 200, r1.text
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg1-secret"

    log0 = app_client.get("/api/logs/requests?page=1&page_size=5").json()["items"][0]
    # Base USD = (1000*10 + 500*20)/1e6 = 0.02; modifier 2.0 => 0.04 * 25400 = 1016.0 VND
    assert log0["peak_multiplier"] == pytest.approx(2.0)
    assert log0["cost_vnd"] == pytest.approx(1016.0, rel=1e-3)

    # Overnight mode="block" on Leg 1 skips to Leg 2
    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    op = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_attribute",
            "args": {
                "leg_id": chain["leg1_id"],
                "attr": "time_windows",
                "value": [{"id": "tw-blk", "label": "NightBlock", "start_hour": 22, "end_hour": 6, "tz_offset": tz_active, "modifier": 1.0, "mode": "block"}],
            },
        },
    ).json()
    assert app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": op["draft_revision"], "summary": "Night block"},
    ).status_code == 200

    r2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "night block"}], "stream": False},
    )
    assert r2.status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg2-secret"


def test_fa6_rc01_session_id_invariant_across_protocol_switch(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(app_client, mock_upstream, client_name="Rc01Cli", template_name="Rc01Tpl")
    tok = seeded["client_token"]

    # 1. Explicit X-Session-Id across OpenAI Chat and Anthropic Messages
    assert app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok}", "X-Session-Id": "sess-rc01-explicit"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "h1"}], "stream": False},
    ).status_code == 200
    assert app_client.post(
        "/v1/messages",
        headers={"x-api-key": tok, "anthropic-version": "2023-06-01", "X-Session-Id": "sess-rc01-explicit"},
        json={"model": "claude-sonnet-4", "max_tokens": 256, "messages": [{"role": "user", "content": [{"type": "text", "text": "h2"}]}], "stream": False},
    ).status_code == 200

    # 2. prompt_cache_key & metadata.session_id
    assert app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "gpt-5", "store": False, "prompt_cache_key": "pck-rc01-stable", "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "pck"}]}]},
    ).status_code == 200
    assert app_client.post(
        "/v1/messages",
        headers={"x-api-key": tok, "anthropic-version": "2023-06-01"},
        json={"model": "claude-sonnet-4", "max_tokens": 256, "metadata": {"session_id": "meta-rc01-stable"}, "messages": [{"role": "user", "content": [{"type": "text", "text": "meta"}]}], "stream": False},
    ).status_code == 200

    # 3. Prefix fingerprint fallback across protocol switch (/v1/chat/completions -> /v1/responses)
    assert app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {tok}"},
        json={"model": "gpt-5", "messages": [{"role": "system", "content": "RC01 fixed sys"}, {"role": "user", "content": "First user prompt"}], "stream": False},
    ).status_code == 200
    assert app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "model": "gpt-5",
            "store": False,
            "input": [
                {"type": "message", "role": "system", "content": [{"type": "input_text", "text": "RC01 fixed sys"}]},
                {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "First user prompt"}]},
                {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "ok"}]},
                {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Second turn"}]},
            ],
        },
    ).status_code == 200

    items = app_client.get("/api/logs/requests?page=1&page_size=20").json()["items"]
    explicit_items = [it for it in items if "sess-rc01-explicit" in (it.get("session_id") or "")]
    pck_items = [it for it in items if "pck-rc01-stable" in (it.get("session_id") or "")]
    meta_items = [it for it in items if "meta-rc01-stable" in (it.get("session_id") or "")]
    fp_items = [
        it
        for it in items
        if not any(
            tok in (it.get("session_id") or "")
            for tok in ("sess-rc01-explicit", "pck-rc01-stable", "meta-rc01-stable")
        )
    ]
    assert len(explicit_items) == 2 and explicit_items[0]["session_id"] == explicit_items[1]["session_id"]
    assert len(pck_items) == 1
    assert len(meta_items) == 1
    assert len(fp_items) == 2 and fp_items[0]["session_id"] and fp_items[0]["session_id"] == fp_items[1]["session_id"]


def test_fa6_rc03_original_payload_and_tools_order_preserved_across_failover(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai",
        leg1_error_script={"preset": "custom", "rules": [{"on": "5xx", "action": "next_leg"}]},
        leg2_proto="openai_responses",
        client_name="Rc03Cli",
        template_name="Rc03Tpl",
    )
    mock_upstream.enqueue("openai", {"status_code": 500})
    mock_upstream.enqueue("openai_responses", {"text": "rc03-ok"})

    unsorted_names = ["z_last_tool", "a_first_tool", "m_mid_tool"]
    tools = [
        {"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": {}}}}
        for n in unsorted_names
    ]
    resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "Preserve tools"}], "tools": tools, "stream": False},
    )
    assert resp.status_code == 200, resp.text
    assert len(mock_upstream.requests) == 2

    req1_tools = [t["function"]["name"] for t in mock_upstream.requests[0].json_body["tools"]]
    req2_tools = [t["name"] for t in mock_upstream.requests[1].json_body["tools"] if t.get("type") == "function"]
    assert req1_tools == unsorted_names
    assert req2_tools == unsorted_names


@pytest.mark.parametrize(
    "bad_body",
    [
        {"model": "gpt-5", "previous_response_id": "resp_prev_1", "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "x"}]}]},
        {"model": "gpt-5", "store": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "x"}]}]},
        {"model": "gpt-5", "store": False, "background": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "x"}]}]},
        {"model": "gpt-5", "store": False, "conversation": "conv_1", "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "x"}]}]},
        {"model": "gpt-5", "store": False, "input": [{"type": "item_reference", "id": "rs_item_1"}]},
    ],
)
def test_fa6_rc04_rc06_stateless_guard_rejects_400_without_failover(
    app_client, mock_upstream, bad_body: dict[str, Any]
) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai_responses",
        leg2_proto="openai",
        client_name="Rc04Cli",
        template_name="Rc04Tpl",
    )
    resp = app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json=bad_body,
    )
    assert resp.status_code == 400, f"StatelessGuard must return 400 immediately, got {resp.status_code} {resp.text}"
    assert len(mock_upstream.requests) == 0, "StatelessGuardError must NOT hit upstream or failover to Leg 2"


def test_fa6_rc07_headers_case_insensitive_beta_union_and_gemini_suffix(app_client, mock_upstream) -> None:
    # 1. Anthropic case-insensitive anthropic-version override & comma-union anthropic-beta
    anth = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="anthropic",
        model_id="claude-sonnet-4",
        client_name="Rc07AnthCli",
        template_name="Rc07AnthTpl",
        protocol_capabilities={"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive"},
    )
    r_anth = app_client.post(
        "/v1/messages",
        headers={
            "x-api-key": anth["client_token"],
            "Anthropic-Version": "2023-06-01",
            "anthropic-beta": "custom-router-beta-2026",
        },
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 512,
            "thinking": {"type": "adaptive"},
            "messages": [{"role": "user", "content": [{"type": "text", "text": "Check headers"}]}],
            "stream": False,
        },
    )
    assert r_anth.status_code == 200, r_anth.text
    up_anth = mock_upstream.last_request("anthropic")
    assert up_anth is not None
    av_headers = [v for k, v in up_anth.raw_headers if k.lower() == "anthropic-version"]
    assert len(av_headers) == 1, f"Duplicate anthropic-version header detected: {av_headers}"
    beta_val = up_anth.headers_lower.get("anthropic-beta", "")
    assert "custom-router-beta-2026" in [b.strip() for b in beta_val.split(",") if b.strip()]

    # 2. Gemini action_suffix (:generateContent vs :streamGenerateContent?alt=sse) and zero "stream" body field
    gem = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="gemini_v1beta",
        model_id="gemini-2.5-pro",
        client_name="Rc07GemCli",
        template_name="Rc07GemTpl",
        protocol_capabilities={"origin_protocol": "gemini_v1beta"},
    )
    r_gem_ns = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {gem['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "ns"}], "stream": False},
    )
    assert r_gem_ns.status_code == 200, r_gem_ns.text
    up_gem_ns = mock_upstream.last_request("gemini_v1beta")
    assert up_gem_ns.path.endswith(":generateContent")
    assert "stream" not in (up_gem_ns.json_body or {})

    with app_client.stream(
        "POST",
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {gem['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "ss"}], "stream": True},
    ) as r_gem_s:
        assert r_gem_s.status_code == 200
        _ = "".join(r_gem_s.iter_text())
    up_gem_s = mock_upstream.last_request("gemini_v1beta")
    assert up_gem_s.path.endswith(":streamGenerateContent")
    assert up_gem_s.query.get("alt") == ["sse"]
    assert "stream" not in (up_gem_s.json_body or {})


def test_fa6_rc07_tool_alias_map_unaliasing_non_stream_and_sse(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai_responses",
        model_id="gpt-5",
        client_name="Rc07AliasCli",
        template_name="Rc07AliasTpl",
        protocol_capabilities={"origin_protocol": "openai_responses"},
    )
    chat_body = {
        "model": "gpt-5",
        "messages": [{"role": "user", "content": "Search docs"}],
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "web_search",
                    "description": "Custom search function colliding with Responses built-in",
                    "parameters": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
                },
            }
        ],
    }

    # Non-stream unaliasing
    mock_upstream.enqueue(
        "openai_responses",
        {"text": "", "omit_text_on_tools": True, "tool_calls": [{"id": "call_ws_1", "name": "pb_alias_web_search", "args": {"q": "nh"}}]},
    )
    r_ns = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={**chat_body, "stream": False},
    )
    assert r_ns.status_code == 200, r_ns.text
    up_ns = mock_upstream.last_request("openai_responses")
    assert any(t.get("name") == "pb_alias_web_search" for t in up_ns.json_body.get("tools", []))
    assert r_ns.json()["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "web_search"

    # SSE stream unaliasing
    mock_upstream.enqueue(
        "openai_responses",
        {"text": "", "omit_text_on_tools": True, "tool_calls": [{"id": "call_ws_2", "name": "pb_alias_web_search", "args": {"q": "sse"}}]},
    )
    with app_client.stream(
        "POST",
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={**chat_body, "stream": True},
    ) as r_s:
        assert r_s.status_code == 200
        raw_sse = "".join(r_s.iter_text())
    assert '"web_search"' in raw_sse
    assert "pb_alias_web_search" not in raw_sse


def test_fa6_rc08_non_stream_client_to_stream_only_responses_upstream(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai_responses",
        model_id="gpt-5",
        client_name="Rc08Cli",
        template_name="Rc08Tpl",
        protocol_capabilities={"origin_protocol": "openai_responses", "require_stream_for_responses": True},
    )
    mock_upstream.enqueue(
        "openai_responses",
        {
            "text": "",
            "omit_text_on_tools": True,
            "tool_calls": [{"id": "call_rc08_1", "name": "lookup_item", "args": {"id": "42"}}],
            "usage": {"input_tokens": 30, "cached_tokens": 5, "output_tokens": 12, "reasoning_tokens": 4},
        },
    )

    resp = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {seeded['client_token']}"},
        json={
            "model": "gpt-5",
            "messages": [{"role": "user", "content": "Lookup 42"}],
            "tools": [{"type": "function", "function": {"name": "lookup_item", "parameters": {"type": "object", "properties": {"id": {"type": "string"}}}}}],
            "stream": False,
        },
    )
    assert resp.status_code == 200, resp.text
    assert "application/json" in resp.headers.get("content-type", "")
    data = resp.json()
    assert data["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "lookup_item"
    assert data["usage"]["prompt_tokens"] == 30
    assert data["usage"]["completion_tokens"] == 12
    assert data["usage"]["total_tokens"] == 42

    up = mock_upstream.last_request("openai_responses")
    assert up is not None and up.json_body.get("stream") is True


def test_fa6_rc09_mid_stream_terminal_error_no_failover_and_no_dirty_billing(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai_responses",
        leg1_proto_caps={"origin_protocol": "openai_responses"},
        leg2_proto="openai",
        client_name="Rc09Cli",
        template_name="Rc09Tpl",
    )
    mock_upstream.enqueue("openai_responses", {"mid_stream_error": True})
    mock_upstream.enqueue("openai", {"text": "LEG2_MUST_NOT_RUN"})

    with app_client.stream(
        "POST",
        "/v1/responses",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json={"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "boom"}]}]},
    ) as resp:
        raw = "".join(resp.iter_text())

    assert "LEG2_MUST_NOT_RUN" not in raw
    assert len(mock_upstream.requests) == 1, "Mid-stream terminal error must NOT silently failover to Leg 2"
    logs = app_client.get("/api/logs/requests?page=1&page_size=5").json()["items"]
    assert len(logs) >= 1
    assert logs[0]["outcome_category"] != "success"
    assert logs[0]["cost_vnd"] == 0.0 and logs[0]["total_tokens"] == 0


def test_fa6_rc11_400_recovery_anthropic_thinking_mismatch(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="anthropic",
        model_id="claude-sonnet-4",
        client_name="Rc11AnthCli",
        template_name="Rc11AnthTpl",
        protocol_capabilities={"origin_protocol": "anthropic", "thinking_api_style": "anthropic_adaptive"},
    )
    mock_upstream.script_responses(
        "anthropic",
        [
            {"rc11_error": "anthropic_thinking"},
            {"text": "recovered-anthropic-ok"},
        ],
    )

    resp = app_client.post(
        "/v1/messages",
        headers={"x-api-key": seeded["client_token"], "anthropic-version": "2023-06-01"},
        json={
            "model": "claude-sonnet-4",
            "max_tokens": 1024,
            "thinking": {"type": "adaptive"},
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": "Step 1"}]},
                {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": "old thought", "signature": "sig_foreign"},
                        {"type": "text", "text": "Initial reply"},
                    ],
                },
                {"role": "user", "content": [{"type": "text", "text": "Step 2"}]},
            ],
            "stream": False,
        },
    )
    assert resp.status_code == 200, resp.text
    assert "recovered-anthropic-ok" in json.dumps(resp.json())
    assert len(mock_upstream.requests) == 2


def test_fa6_rc11_400_recovery_openai_responses_org_mismatch(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="openai_responses",
        model_id="gpt-5",
        client_name="Rc11RespCli",
        template_name="Rc11RespTpl",
        protocol_capabilities={"origin_protocol": "openai_responses"},
    )
    hdr = {"Authorization": f"Bearer {seeded['client_token']}", "X-Session-Id": "sess-rc11-resp"}

    # Turn 1 produces reasoning + function_call stored in sidecar
    mock_upstream.enqueue(
        "openai_responses",
        {"thinking": "turn1-reason", "text": "", "omit_text_on_tools": True, "tool_calls": [{"id": "call_rc11_1", "name": "ping", "args": {}}]},
    )
    t1 = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={"model": "gpt-5", "store": False, "stream": False, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Ping"}]}]},
    )
    assert t1.status_code == 200, t1.text

    # Turn 2 gets organization_mismatch 400 -> single recovery retry strips reasoning/fc_* id and succeeds
    mock_upstream.script_responses(
        "openai_responses",
        [
            {"rc11_error": "responses_org"},
            {"text": "recovered-responses-ok"},
        ],
    )
    t2 = app_client.post(
        "/v1/responses",
        headers=hdr,
        json={
            "model": "gpt-5",
            "store": False,
            "stream": False,
            "input": [
                {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Ping"}]},
                {"type": "function_call", "call_id": "call_rc11_1", "name": "ping", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "call_rc11_1", "output": "pong"},
            ],
        },
    )
    assert t2.status_code == 200, t2.text
    assert "recovered-responses-ok" in json.dumps(t2.json()["output"])
    assert len(mock_upstream.requests) == 3
    retry_input = mock_upstream.requests[2].json_body.get("input", [])
    assert not any(item.get("type") == "reasoning" for item in retry_input)
    fc_items = [item for item in retry_input if item.get("type") == "function_call"]
    assert fc_items and fc_items[0].get("call_id") == "call_rc11_1" and not str(fc_items[0].get("id", "")).startswith("fc_")


def test_fa6_rc11_400_recovery_gemini_missing_thought_signature(app_client, mock_upstream) -> None:
    seeded = seed_proxy_route_http(
        app_client,
        mock_upstream,
        provider_protocol="gemini_v1beta",
        model_id="gemini-2.5-pro",
        client_name="Rc11GemCli",
        template_name="Rc11GemTpl",
        protocol_capabilities={"origin_protocol": "gemini_v1beta"},
    )
    mock_upstream.script_responses(
        "gemini_v1beta",
        [
            {"rc11_error": "gemini_thought_signature"},
            {"text": "recovered-gemini-ok"},
        ],
    )

    resp = app_client.post(
        "/v1beta/models/gemini-2.5-pro:generateContent",
        headers={"x-goog-api-key": seeded["client_token"]},
        json={
            "contents": [
                {"role": "user", "parts": [{"text": "Call fn"}]},
                {"role": "model", "parts": [{"functionCall": {"name": "do_work", "args": {"x": 1}}}]},
                {"role": "user", "parts": [{"functionResponse": {"name": "do_work", "response": {"ok": True}}}]},
            ]
        },
    )
    assert resp.status_code == 200, resp.text
    assert "recovered-gemini-ok" in json.dumps(resp.json())
    assert len(mock_upstream.requests) == 2
    retry_contents = mock_upstream.requests[1].json_body["contents"]
    fc_parts = [p for c in retry_contents for p in c.get("parts", []) if "functionCall" in p]
    assert fc_parts and fc_parts[0].get("thoughtSignature") == "skip_thought_signature_validator"


def test_fa6_rc12_inclusive_usage_cached_zero_and_saved_vnd_math(app_client, mock_upstream) -> None:
    pricing = {"currency": "USD", "input_per_1m": 10.0, "cached_per_1m": 1.0, "output_per_1m": 20.0, "flat_per_request_vnd": 0.0}

    # Case A: Anthropic additive input + cache read/write -> inclusive total_tokens = input + output
    p_anth = extract_id(seed_provider_http(app_client, name="Rc12Anth", prefix="A", base_url=mock_upstream.base_url, protocol="anthropic"), "provider")
    l_anth = extract_id(seed_leg_http(app_client, provider_id=p_anth, model_id="claude-sonnet-4", pricing=pricing), "leg")
    seed_key_http(app_client, leg_id=l_anth, secret="sk-rc12-anth")

    # Case B: OpenAI explicit cached_tokens=0 preserved
    p_oai = extract_id(seed_provider_http(app_client, name="Rc12Oai", prefix="O", base_url=mock_upstream.base_url, protocol="openai"), "provider")
    l_oai = extract_id(seed_leg_http(app_client, provider_id=p_oai, model_id="gpt-5", pricing=pricing), "leg")
    seed_key_http(app_client, leg_id=l_oai, secret="sk-rc12-oai")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    t_anth = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "Rc12AnthT"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t_anth, "leg_id": l_anth}})
    t_oai = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "Rc12OaiT"}}).json()["template_id"]
    op_end = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": t_oai, "leg_id": l_oai}}).json()
    assert app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": op_end["draft_revision"], "summary": "RC12 billing routes"},
    ).status_code == 200

    c_anth = seed_client_http(app_client, name="Rc12AnthCli", text_tool_template=t_anth)
    c_oai = seed_client_http(app_client, name="Rc12OaiCli", text_tool_template=t_oai)

    mock_upstream.enqueue(
        "anthropic",
        {"text": "rc12-a", "usage": {"input_tokens": 100, "cache_read_input_tokens": 40, "cache_creation_input_tokens": 10, "output_tokens": 20}},
    )
    r_a = app_client.post(
        "/v1/messages",
        headers={"x-api-key": c_anth["token"], "anthropic-version": "2023-06-01", "X-Session-Id": "sess-rc12-anth"},
        json={"model": "claude-sonnet-4", "max_tokens": 256, "messages": [{"role": "user", "content": [{"type": "text", "text": "a"}]}], "stream": False},
    )
    assert r_a.status_code == 200, r_a.text

    mock_upstream.enqueue(
        "openai",
        {"text": "rc12-o", "usage": {"prompt_tokens": 100, "cached_tokens": 0, "completion_tokens": 25}},
    )
    r_o = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_oai['token']}", "X-Session-Id": "sess-rc12-oai"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "o"}], "stream": False},
    )
    assert r_o.status_code == 200, r_o.text

    items = app_client.get("/api/logs/requests?page=1&page_size=10").json()["items"]
    log_a = next(it for it in items if "sess-rc12-anth" in (it.get("session_id") or ""))
    log_o = next(it for it in items if "sess-rc12-oai" in (it.get("session_id") or ""))

    # Case A: inclusive input = 150, total = 170 (never double-counted), official = (150*10 + 20*20)/1e6 * 25400 = 48.26
    assert log_a["input_tokens"] == 150
    assert log_a["cached_tokens"] == 40
    assert log_a["output_tokens"] == 20
    assert log_a["total_tokens"] == 170
    assert log_a["official_cost_vnd"] == pytest.approx(48.26, rel=1e-3)
    assert log_a["cost_vnd"] < log_a["official_cost_vnd"]
    assert log_a["saved_vnd"] == pytest.approx(max(0.0, log_a["official_cost_vnd"] - log_a["cost_vnd"]), rel=1e-3)

    # Case B: explicit cached_tokens=0 preserved
    assert log_o["input_tokens"] == 100
    assert log_o["cached_tokens"] == 0
    assert log_o["output_tokens"] == 25
    assert log_o["total_tokens"] == 125
    assert log_o["saved_vnd"] == 0.0


def test_fa6_quota_402_subscription_preserves_key_vs_topup_marks_key_dead(app_client, mock_upstream) -> None:
    # A. Subscription provider 402 -> jumps next_leg WITHOUT marking credential dead
    sub_chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_billing="subscription",
        client_name="SubQuotaCli",
        template_name="SubQuotaTpl",
    )
    mock_upstream.script_responses("openai", [{"quota_error": "402"}, {"text": "sub-leg2-ok"}])
    r_sub1 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {sub_chain['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "sub1"}], "stream": False},
    )
    assert r_sub1.status_code == 200 and r_sub1.json()["choices"][0]["message"]["content"] == "sub-leg2-ok"

    cat1 = app_client.get("/api/routing/catalog").json()
    leg1_entry = next(x for x in cat1["legs"] if x["id"] == sub_chain["leg1_id"])
    assert leg1_entry["credentials"][0]["status"] == "active", "Subscription 402 must NOT mark key dead"

    # Next request gate-skips exhausted subscription leg1 directly to leg2
    mock_upstream.enqueue("openai", {"text": "sub-leg2-gate-skip"})
    r_sub2 = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {sub_chain['client_token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "sub2"}], "stream": False},
    )
    assert r_sub2.status_code == 200
    assert mock_upstream.last_request("openai").org_key == "sk-chain-leg2-secret"

    # B. Topup provider 402 -> marks key dead and rotates to second key
    p_top = extract_id(
        seed_provider_http(app_client, name="TopupQuota", prefix="T", base_url=mock_upstream.base_url, billing_mode="topup"),
        "provider",
    )
    l_top = extract_id(seed_leg_http(app_client, provider_id=p_top, model_id="gpt-5"), "leg")
    k1_id = extract_id(seed_key_http(app_client, leg_id=l_top, secret="sk-topup-dead-1", label="K1"), "credential", "key")
    k2_id = extract_id(seed_key_http(app_client, leg_id=l_top, secret="sk-topup-live-2", label="K2"), "credential", "key")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "TopupTpl"}}).json()["template_id"]
    op_add = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": l_top}}).json()
    assert app_client.post(
        f"/api/routing/drafts/{did}/commit",
        json={"base_version": ver, "draft_revision": op_add["draft_revision"], "summary": "Topup quota"},
    ).status_code == 200
    c_top = seed_client_http(app_client, name="TopupCli", text_tool_template=tid)

    mock_upstream.script_responses("openai", [{"quota_error": "402"}, {"text": "topup-k2-ok"}])
    r_top = app_client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {c_top['token']}"},
        json={"model": "gpt-5", "messages": [{"role": "user", "content": "topup"}], "stream": False},
    )
    assert r_top.status_code == 200 and r_top.json()["choices"][0]["message"]["content"] == "topup-k2-ok"

    cat2 = app_client.get("/api/routing/catalog").json()
    top_creds = {c["id"]: c["status"] for c in next(x for x in cat2["legs"] if x["id"] == l_top)["credentials"]}
    assert top_creds[k1_id] == "dead"
    assert top_creds[k2_id] == "active"


def test_fa6_rc02_same_leg_multi_key_issuer_id_isolation_strips_foreign_sidecar(app_client, mock_upstream) -> None:
    p_resp = seed_provider_http(
        app_client,
        name="Rc02SameLegProv",
        prefix="R",
        base_url=mock_upstream.base_url,
        protocol="openai",
        protocol_capabilities={"origin_protocol": "openai_responses", "require_stream_for_responses": False},
    )
    pid = extract_id(p_resp, "provider")
    lid = extract_id(
        seed_leg_http(
            app_client,
            provider_id=pid,
            leg_id="RC02-SameLeg",
            model_id="gpt-5",
            protocol_capabilities={"origin_protocol": "openai_responses", "require_stream_for_responses": False},
        ),
        "leg",
    )
    seed_key_http(app_client, leg_id=lid, secret="sk-rc02-k1-1111", label="RC02-K1")
    seed_key_http(app_client, leg_id=lid, secret="sk-rc02-k2-2222", label="RC02-K2")

    ver = app_client.get("/api/routing/state").json()["version"]
    did = app_client.post("/api/routing/drafts", json={"base_version": ver}).json()["draft_id"]
    tid = app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "create_template", "args": {"name": "Rc02Tpl"}}).json()["template_id"]
    app_client.post(f"/api/routing/drafts/{did}/ops", json={"tool": "add_leg", "args": {"template_id": tid, "leg_id": lid}})
    op_es = app_client.post(
        f"/api/routing/drafts/{did}/ops",
        json={
            "tool": "set_error_script",
            "args": {
                "leg_id": lid,
                "preset": "custom",
                "rules": {
                    "429": [{"action": "cooldown_key", "seconds": 30}, {"action": "next_key"}, {"action": "next_leg"}],
                    "5xx": [{"action": "next_leg"}],
                    "timeout": [{"action": "next_leg"}],
                    "stream_error": [{"action": "stop"}],
                    "key_exhausted": [{"action": "mark_key_dead"}, {"action": "next_key"}, {"action": "next_leg"}],
                    "4xx": [{"action": "stop"}],
                },
            },
        },
    ).json()
    assert (
        app_client.post(
            f"/api/routing/drafts/{did}/commit",
            json={"base_version": ver, "draft_revision": op_es["draft_revision"], "summary": "RC02 same-leg multi-key"},
        ).status_code
        == 200
    )
    client = seed_client_http(app_client, name="Rc02SameLegCli", text_tool_template=tid)
    hdr = {"Authorization": f"Bearer {client['token']}", "X-Session-Id": "sess-rc02-same-leg"}
    tools = [{"type": "function", "function": {"name": "ping", "parameters": {"type": "object"}}}]

    # Turn 1 on Key 1 stores encrypted_content ("ENC_MOCK") and fc_* under issuer L:k1
    mock_upstream.enqueue(
        "openai_responses",
        {
            "thinking": "k1-reason",
            "text": "",
            "omit_text_on_tools": True,
            "tool_calls": [{"id": "call_rc02_1", "name": "ping", "args": {}}],
        },
        org_key="sk-rc02-k1-1111",
    )
    t1 = app_client.post(
        "/v1/chat/completions",
        headers=hdr,
        json={"model": "gpt-5", "tools": tools, "messages": [{"role": "user", "content": "Run ping"}], "stream": False},
    )
    assert t1.status_code == 200, t1.text
    assistant_msg = t1.json()["choices"][0]["message"]

    # Turn 2: Key 1 gets 429 -> rotates to Key 2 on SAME leg; Key 2 must NOT receive Key 1's ENC_MOCK or fc_*
    mock_upstream.enqueue("openai_responses", {"status_code": 429}, org_key="sk-rc02-k1-1111")
    mock_upstream.enqueue("openai_responses", {"text": "k2-isolated-ok"}, org_key="sk-rc02-k2-2222")
    t2 = app_client.post(
        "/v1/chat/completions",
        headers=hdr,
        json={
            "model": "gpt-5",
            "tools": tools,
            "messages": [
                {"role": "user", "content": "Run ping"},
                assistant_msg,
                {"role": "tool", "tool_call_id": "call_rc02_1", "content": "pong"},
            ],
            "stream": False,
        },
    )
    assert t2.status_code == 200, t2.text
    assert t2.json()["choices"][0]["message"]["content"] == "k2-isolated-ok"
    assert len(mock_upstream.requests) == 3

    k1_retry_req = mock_upstream.requests[1]
    k2_req = mock_upstream.requests[2]
    assert k1_retry_req.org_key == "sk-rc02-k1-1111"
    assert any(it.get("type") == "reasoning" and it.get("encrypted_content") == "ENC_MOCK" for it in k1_retry_req.json_body["input"])
    assert k2_req.org_key == "sk-rc02-k2-2222"
    k2_input = k2_req.json_body["input"]
    assert "ENC_MOCK" not in json.dumps(k2_input)
    assert not any(it.get("type") == "reasoning" for it in k2_input)
    k2_fc = [it for it in k2_input if it.get("type") == "function_call"]
    assert len(k2_fc) == 1 and k2_fc[0].get("call_id") == "call_rc02_1"
    assert not str(k2_fc[0].get("id", "")).startswith("fc_")


def test_fa6_rc04_capability_violation_native_tool_fails_over_to_leg2(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai",
        leg1_proto_caps={"origin_protocol": "openai", "native_tools_policy": "reject_400"},
        leg2_proto="openai_responses",
        leg2_proto_caps={"origin_protocol": "openai_responses", "native_tools_policy": "passthrough", "require_stream_for_responses": False},
        client_name="Rc04CapCli",
        template_name="Rc04CapTpl",
    )
    mock_upstream.enqueue("openai_responses", {"text": "leg2-mcp-supported"})

    resp = app_client.post(
        "/v1/responses",
        headers={"Authorization": f"Bearer {chain['client_token']}"},
        json={
            "model": "gpt-5",
            "store": False,
            "stream": False,
            "tools": [
                {"type": "mcp", "server_label": "docs", "server_url": "https://example.com/mcp"},
                {"type": "function", "name": "ping", "parameters": {"type": "object"}},
            ],
            "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Use mcp tool"}]}],
        },
    )
    assert resp.status_code == 200, resp.text
    assert "leg2-mcp-supported" in json.dumps(resp.json())
    assert len(mock_upstream.requests) == 1, "Leg 1 CapabilityViolation/UnsupportedFeature must fail over before hitting Leg 1 upstream"
    assert mock_upstream.requests[0].org_key == "sk-chain-leg2-secret"


def test_fa6_rc09_abrupt_eof_sse_stream_no_failover_and_no_dirty_billing(app_client, mock_upstream) -> None:
    chain = _seed_two_leg_chain_http(
        app_client,
        mock_upstream,
        leg1_proto="openai_responses",
        leg1_proto_caps={"origin_protocol": "openai_responses"},
        leg2_proto="openai",
        client_name="Rc09EofCli",
        template_name="Rc09EofTpl",
    )
    mock_upstream.enqueue("openai_responses", {"abrupt_eof": True})
    mock_upstream.enqueue("openai", {"text": "LEG2_MUST_NOT_RUN_EOF"})

    with app_client.stream(
        "POST",
        "/v1/responses",
        headers={"Authorization": f"Bearer {chain['client_token']}", "X-Session-Id": "sess-rc09-eof"},
        json={"model": "gpt-5", "store": False, "stream": True, "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "eof"}]}]},
    ) as resp:
        raw = "".join(resp.iter_text())

    assert "LEG2_MUST_NOT_RUN_EOF" not in raw
    assert "response.completed" not in raw
    assert len(mock_upstream.requests) == 1, "Truncated SSE stream after HTTP 200 must NOT silently failover to Leg 2"
    logs = app_client.get("/api/logs/requests?page=1&page_size=10").json()["items"]
    eof_log = next(it for it in logs if "sess-rc09-eof" in (it.get("session_id") or ""))
    assert eof_log["outcome_category"] != "success"
    assert eof_log["cost_vnd"] == 0.0 and eof_log["total_tokens"] == 0
