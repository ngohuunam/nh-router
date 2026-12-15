"""Integration test running D:\\Code\\protocol-bridge mock_lab --external-only (39/39) against live nh-router."""
from __future__ import annotations

import base64
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.atoms.L0_foundation.principal_auth import build_ui_admin_context
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
    rotate_client_token,
)
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_transaction, transaction
from app.atoms.L2_domain.draft_ops_engine import add_leg, assign_template, create_draft, create_template
from app.atoms.L2_domain.draft_verify_commit import commit_draft
from app.atoms.L3_protocol_bridge.bridge_client_pool import make_catalog_caps_validator

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
PB_ROOT = Path(os.environ.get("NH_PROTOCOL_BRIDGE_DIR") or (Path(__file__).resolve().parents[2].parent / "protocol-bridge"))
MOCK_LAB_PROFILES = PB_ROOT / "mock_lab" / "profiles.json"
MOCK_LAB_ROUTER_CFG = PB_ROOT / "mock_lab" / "router_config.example.json"
_DETERMINISTIC_KEY = base64.urlsafe_b64encode(b"nh-router-mock-lab-test-key-32by").decode("ascii")


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5.0)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2.0)


def _seed_mock_lab_db(db_path: Path, mock_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", _DETERMINISTIC_KEY)
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "1")
    monkeypatch.setenv("NH_PASSTHROUGH_MOCK_HEADERS", "1")

    profiles = json.loads(MOCK_LAB_PROFILES.read_text(encoding="utf-8"))["profiles"]
    router_cfg = json.loads(MOCK_LAB_ROUTER_CFG.read_text(encoding="utf-8"))
    unique_models = list(dict.fromkeys(router_cfg["model_map"].values()))
    profile_models = [m for m in unique_models if m in profiles]
    assert len(profile_models) == 15

    init_database(db_path)
    ctx = build_ui_admin_context({"origin": "http://127.0.0.1", "host": "127.0.0.1"}, method="POST", client_host="127.0.0.1")

    with transaction(db_path) as conn:
        for proto, pfx in (
            ("openai", "MO"),
            ("openai_responses", "MR"),
            ("anthropic", "MA"),
            ("gemini_v1beta", "MG"),
        ):
            create_provider(
                conn,
                {
                    "id": f"prov-{proto}",
                    "name": f"Mock-{proto}",
                    "prefix": pfx,
                    "base_url": mock_url,
                    "protocol": proto,
                    "auth_mode": "api_key",
                    "billing_mode": "topup",
                    "extra": {"issuer_scope": "provider"},
                },
            )

        leg_caps = {
            "TEXT": {"supported": True, "mode": "allow"},
            "TOOL": {"supported": True, "mode": "allow"},
            "VISION": {"supported": True, "mode": "allow"},
            "IMAGE": {"supported": False, "mode": "block"},
            "VIDEO": {"supported": False, "mode": "block"},
        }
        leg_ids: list[str] = []
        chaos_priority = ("mock-resp-nonstream", "mock-claude-adaptive", "mock-gemini-v4")
        ordered_models = [*chaos_priority, *(m for m in profile_models if m not in chaos_priority)]
        for model_id in ordered_models:
            prof = profiles[model_id]
            proto = prof["protocol"]
            lid = f"leg-{model_id}"
            create_leg(
                conn,
                {
                    "id": lid,
                    "provider_id": f"prov-{proto}",
                    "name": model_id,
                    "model_id": model_id,
                    "capabilities": leg_caps,
                    "protocol_capabilities": prof["capabilities_layer"],
                    "max_context": 1_000_000,
                    "allow_context_up_to": 1_000_000,
                    "max_output": 100_000,
                    "allow_output_up_to": 100_000,
                },
                caps_validator=make_catalog_caps_validator(model_id),
            )
            add_leg_credential(
                conn,
                lid,
                {"cred_type": "api_key", "label": "mock-k1", "secret": "sk-mock-lab-upstream"},
            )
            leg_ids.append(lid)

        d1 = create_draft(conn, ctx)
        create_template(conn, ctx, d1["draft_id"], id="tpl-mock-lab", name="Mock Lab All 15")
        for lid in leg_ids:
            add_leg(conn, ctx, d1["draft_id"], template_id="tpl-mock-lab", leg_id=lid)
        commit_draft(conn, ctx, d1["draft_id"], base_version=d1["base_version"], summary="Seed 15 mock legs")

        create_client(conn, {"id": "cli-mock-lab", "name": "Mock Lab Client", "text_tool_template": "tpl-mock-lab"})
        rotate_client_token(conn, "cli-mock-lab", new_token="external-router-test-key")

        d2 = create_draft(conn, ctx)
        assign_template(conn, ctx, d2["draft_id"], client_id="cli-mock-lab", request_type="VISION", template_id="tpl-mock-lab")
        commit_draft(conn, ctx, d2["draft_id"], base_version=d2["base_version"], summary="Assign VISION slot")


def _read_log(path: Path, fp: Any) -> str:
    if fp is not None and not fp.closed:
        fp.flush()
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def test_mock_lab_external_39_of_39_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert MOCK_LAB_PROFILES.is_file() and MOCK_LAB_ROUTER_CFG.is_file()
    mock_env = {**os.environ, "PYTHONPATH": str(PB_ROOT)}
    ready_file = tmp_path / "mock_ready.json"
    mock_log_path = tmp_path / "mock_serve.log"
    router_log_path = tmp_path / "uvicorn.log"
    mock_proc: subprocess.Popen[str] | None = None
    router_proc: subprocess.Popen[str] | None = None
    mock_log_fp: Any = None
    router_log_fp: Any = None

    try:
        mock_log_fp = mock_log_path.open("w", encoding="utf-8")
        mock_proc = subprocess.Popen(
            [
                sys.executable, "-m", "mock_lab", "serve",
                "--host", "127.0.0.1", "--port", "0",
                "--ready-file", str(ready_file), "--json",
            ],
            cwd=str(PB_ROOT),
            env=mock_env,
            stdout=mock_log_fp,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and not ready_file.is_file():
            if mock_proc.poll() is not None:
                mock_proc.wait(timeout=2)
                log_txt = _read_log(mock_log_path, mock_log_fp)
                raise AssertionError(f"mock_lab serve exited early ({mock_proc.returncode}): {log_txt}")
            time.sleep(0.05)
        if not ready_file.is_file():
            mock_proc.terminate()
            try:
                mock_proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                mock_proc.kill()
                mock_proc.wait(timeout=2.0)
            log_txt = _read_log(mock_log_path, mock_log_fp)
            raise AssertionError(f"mock_lab serve ready_file timed out: log={log_txt}")
        mock_url = json.loads(ready_file.read_text(encoding="utf-8"))["url"].rstrip("/")
        health_mock = httpx.get(f"{mock_url}/mock/health", trust_env=False, timeout=3.0)
        assert health_mock.status_code == 200 and health_mock.json().get("status") == "ok"

        db_path = tmp_path / "mock_lab_router.db"
        _seed_mock_lab_db(db_path, mock_url, monkeypatch)

        router_port = _find_free_port()
        router_url = f"http://127.0.0.1:{router_port}"
        router_env = {
            **os.environ,
            "NH_ROUTER_DB": str(db_path),
            "NH_ROUTER_DB_PATH": str(db_path),
            "NH_ROUTER_DATA_DIR": str(tmp_path),
            "NH_ROUTER_DAEMON_FILE": str(tmp_path / "daemon.json"),
            "NH_ROUTER_SECRET_KEY": _DETERMINISTIC_KEY,
            "NH_ALLOW_LOOPBACK_UPSTREAM": "1",
            "NH_PASSTHROUGH_MOCK_HEADERS": "1",
        }
        router_log_fp = router_log_path.open("w", encoding="utf-8")
        router_proc = subprocess.Popen(
            [
                sys.executable, "-m", "uvicorn", "app.main:app",
                "--host", "127.0.0.1", "--port", str(router_port), "--log-level", "warning",
            ],
            cwd=str(ROOT_DIR),
            env=router_env,
            stdout=router_log_fp,
            stderr=subprocess.STDOUT,
            text=True,
        )
        r_deadline = time.monotonic() + 45.0
        healthy = False
        with httpx.Client(trust_env=False, timeout=2.0) as hc:
            while time.monotonic() < r_deadline:
                if router_proc.poll() is not None:
                    router_proc.wait(timeout=2)
                    log_txt = _read_log(router_log_path, router_log_fp)
                    raise AssertionError(f"uvicorn exited early ({router_proc.returncode}): {log_txt}")
                try:
                    hr = hc.get(f"{router_url}/health")
                    if hr.status_code == 200 and hr.json().get("routing_version", 0) >= 3:
                        healthy = True
                        break
                except Exception:
                    pass
                time.sleep(0.1)
        if not healthy:
            router_proc.terminate()
            try:
                router_proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                router_proc.kill()
                router_proc.wait(timeout=2.0)
            log_txt = _read_log(router_log_path, router_log_fp)
            raise AssertionError(
                f"nh-router failed health check at {router_url} within 45.0s\n"
                f"log={log_txt}"
            )

        cfg = json.loads(MOCK_LAB_ROUTER_CFG.read_text(encoding="utf-8"))
        cfg["mock_admin_url"] = mock_url
        cfg_path = tmp_path / "router_config.json"
        cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
        report_dir = tmp_path / "mock_out"

        ver_proc = subprocess.run(
            [
                sys.executable, "-m", "mock_lab", "verify",
                "--external-only",
                "--mock-url", mock_url,
                "--router-url", router_url,
                "--router-config", str(cfg_path),
                "--out", str(report_dir),
                "--json",
            ],
            cwd=str(PB_ROOT),
            env=mock_env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        report_md = (report_dir / "REPORT.md").read_text(encoding="utf-8") if (report_dir / "REPORT.md").is_file() else ""
        assert ver_proc.returncode == 0, (
            f"mock_lab verify failed (rc={ver_proc.returncode})\n"
            f"stdout={ver_proc.stdout[:2000]}\nstderr={ver_proc.stderr[:2000]}\nREPORT.md:\n{report_md[:3000]}"
        )
        summary: dict[str, Any] = json.loads(ver_proc.stdout)
        assert summary["verdict"] == "PASS", summary
        assert summary["mode"] == "external_router"
        assert summary["summary"]["total_scenarios"] == 41
        assert summary["summary"]["passed_scenarios"] == 41
        assert summary["summary"]["failed_scenarios"] == 0
        assert summary["summary"]["failed_assertions"] == 0
        assert summary["coverage_summary"]["s_rules_passed"] == 20
        assert summary["coverage_summary"]["rc_rules_passed"] == 12
        assert summary["coverage_summary"]["matrix_4x4_passed"] == 16
        assert summary["coverage_summary"]["responses_59_covered"] == 59

        report_json = json.loads((report_dir / "report.json").read_text(encoding="utf-8"))
        assert len(report_json["scenarios"]) == 41
        assert all(s["status"] == "PASS" for s in report_json["scenarios"])

        with read_transaction(db_path) as conn:
            omni_rows = conn.execute(
                "SELECT protocol, outcome_category, status_code "
                "FROM request_logs WHERE session_id = ?",
                ("t3_08_omni_chain",),
            ).fetchall()
            assert len(omni_rows) == 12
            assert all(int(r["status_code"]) == 200 and str(r["outcome_category"]) == "success" for r in omni_rows)
            expected_protos = {"openai", "anthropic", "openai_responses", "gemini_v1beta"}
            assert {str(r["protocol"]) for r in omni_rows} == expected_protos

            chaos_log = conn.execute(
                "SELECT id, outcome_category, status_code, protocol "
                "FROM request_logs WHERE session_id = ?",
                ("chaos_1",),
            ).fetchone()
            assert chaos_log is not None
            assert str(chaos_log["outcome_category"]) == "recovered"
            assert int(chaos_log["status_code"]) == 200
            assert str(chaos_log["protocol"]) == "gemini_v1beta"
            chaos_attempts = conn.execute(
                "SELECT attempt_no, status_code, script_action "
                "FROM request_attempts WHERE request_log_id = ? ORDER BY attempt_no ASC",
                (chaos_log["id"],),
            ).fetchall()
            assert [(int(a["status_code"]), str(a["script_action"])) for a in chaos_attempts] == [
                (429, "next_leg"),
                (502, "retry"),
                (502, "next_leg"),
                (200, ""),
            ]
    finally:
        _stop_proc(router_proc)
        _stop_proc(mock_proc)
        if router_log_fp is not None:
            router_log_fp.close()
        if mock_log_fp is not None:
            mock_log_fp.close()
