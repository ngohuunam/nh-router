from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_api_control_plane_csrf_sse_and_logs(tmp_path: Path) -> None:
    db_file = tmp_path / "api_test.sqlite3"
    cfg = Settings(db_path=str(db_file), daemon_control_token="test-daemon-secret")
    app = create_app(cfg)

    with TestClient(app) as client:
        # 1. Health & Version
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Cross-origin CSRF write must be rejected (403)
        r_csrf = client.post("/api/providers", json={"name": "X"}, headers={"Origin": "https://evil.example"})
        assert r_csrf.status_code == 403

        # 3. Same-origin create provider -> leg -> key -> client
        r_prov = client.post("/api/providers", json={
            "id": "p-api", "name": "API Prov", "prefix": "P",
            "base_url": "https://api.openai.com/v1", "protocol": "openai",
            "auth_mode": "api_key", "billing_mode": "topup",
        })
        assert r_prov.status_code == 200

        r_leg = client.post("/api/legs", json={"provider_id": "p-api", "model_id": "gpt-4o-mini", "protocol": "openai"})
        assert r_leg.status_code == 200
        leg_id = r_leg.json()["id"]

        r_key = client.post(f"/api/legs/{leg_id}/keys", json={"label": "Main", "secret": "sk-api-test-9999"})
        assert r_key.status_code == 200
        cred_id = r_key.json()["id"]

        # Reveal requires confirmed=True
        assert client.post(f"/api/keys/{cred_id}/reveal", json={"confirmed": False}).status_code == 400
        r_rev = client.post(f"/api/keys/{cred_id}/reveal", json={"confirmed": True})
        assert r_rev.status_code == 200
        assert r_rev.json()["secret"] == "sk-api-test-9999"

        # 4. Clients CRUD, PATCH update & rotate-token
        r_cli = client.post("/api/clients", json={"name": "Cursor Local"})
        assert r_cli.status_code == 200
        cid = r_cli.json()["id"]
        assert client.post(f"/api/clients/{cid}/rotate-token").status_code == 200
        r_patch = client.patch(f"/api/clients/{cid}", json={"name": "Cursor Renamed", "enabled": False})
        assert r_patch.status_code == 200
        assert r_patch.json()["name"] == "Cursor Renamed" and r_patch.json()["enabled"] is False
        assert client.patch("/api/clients/cli-assistant", json={"enabled": False}).status_code == 409

        # 5. Assistant ⌘K query & draft proposal (cannot auto-commit)
        r_ask = client.post("/api/assistant/ask", json={"prompt": "Trạng thái hiện tại"})
        assert r_ask.status_code == 200
        assert r_ask.json()["kind"] == "query_answer"
        assert "None" not in r_ask.json()["message"] and "Phiên bản v" in r_ask.json()["message"]

        r_ask_draft = client.post("/api/assistant/ask", json={"prompt": f"Thêm {leg_id} vào Chuẩn"})
        assert r_ask_draft.status_code == 200
        assert r_ask_draft.json()["kind"] == "draft_proposal"

        # 6. SSE single-use ticket + Dual-Mode reload-snapshot
        r_tkt = client.post("/api/sse/ticket")
        assert r_tkt.status_code == 200
        assert r_tkt.json()["ticket"].startswith("sse_")

        assert client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": "wrong"}).status_code == 403
        r_rel = client.post("/api/internal/reload-snapshot", headers={"X-Daemon-Token": "test-daemon-secret"})
        assert r_rel.status_code == 200 and r_rel.json()["ok"] is True

        # 7. Dashboard breakdowns & Logs endpoints (filters, turn children, tags, export)
        from app.db.db_atoms.repo_sessions_and_attempts import insert_request_with_attempts
        import time as _time
        with app.state.storage.transaction() as conn:
            for idx in range(12):
                insert_request_with_attempts(
                    conn,
                    {
                        "request_id": f"req-ui-{idx}", "timestamp": _time.time() - idx,
                        "session_id": "sess-ui", "turn_id": "turn-ui",
                        "client_id": cid, "client_label": "Cursor Renamed",
                        "request_type": "TEXT_TOOL", "provider_id": "p-api", "leg_id": leg_id,
                        "outcome_category": "final_error" if idx == 0 else "success",
                        "final_error_class": "5xx" if idx == 0 else "",
                        "status_code": 502 if idx == 0 else 200,
                        "input_tokens": 100, "cached_tokens": 60, "output_tokens": 20,
                    },
                    [{"attempt_no": 1, "leg_id": leg_id, "attempt_kind": "upstream_call", "status_code": 502 if idx == 0 else 200, "cost_vnd": 10.0}],
                )

        dash = client.get("/api/dashboard/metrics")
        assert dash.status_code == 200
        djson = dash.json()
        for key in ("by_client", "by_type", "by_provider", "top_legs", "chart_series", "recent_versions", "token_summary"):
            assert key in djson
        assert len(djson["chart_series"]) == 24

        r_reqs = client.get("/api/logs/requests?outcome=final_error")
        assert r_reqs.status_code == 200 and r_reqs.json()["total"] == 1
        assert client.post("/api/logs/requests/req-ui-0/tags", json={"tag": "vip"}).status_code == 200
        r_det = client.get("/api/logs/requests/req-ui-0")
        assert r_det.status_code == 200 and len(r_det.json()["tags"]) == 1
        assert client.delete("/api/logs/requests/req-ui-0/tags/vip").status_code == 200

        assert client.post("/api/logs/turns/sess-ui/turn-ui/tags", json={"tag": "turn-hot"}).status_code == 200
        assert client.get("/api/logs/tags").status_code == 200
        r_turns = client.get("/api/logs/turns?tag=turn-hot")
        assert r_turns.status_code == 200 and r_turns.json()["total"] == 1
        assert client.delete("/api/logs/turns/sess-ui/turn-ui/tags/turn-hot").status_code == 200

        r_children = client.get("/api/logs/turns/sess-ui/turn-ui/requests?offset=0&limit=10")
        assert r_children.status_code == 200 and len(r_children.json()["items"]) == 10 and r_children.json()["remaining_count"] == 2
        assert client.get("/api/logs/export?format=csv&outcome=final_error").status_code == 200
        assert client.get("/api/logs/export?format=json").status_code == 200
