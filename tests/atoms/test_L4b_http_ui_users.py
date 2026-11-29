"""Tests for L4b_http/http_ui_users."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.atoms.L1_persistence.sqlite_tx import transaction
from app.main import create_app

HDR = {"Origin": "http://127.0.0.1:8000"}


def _make_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "unit-test-secret-key-0123456789abcd")
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("NH_ROUTER_UI_USERS_FILE", raising=False)
    app = create_app(db_path=tmp_path / "ui_users_http.db")
    return TestClient(app)


def test_ui_users_auth_and_csrf_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _make_client(tmp_path, monkeypatch) as client:
        assert client.get("/api/ui/users", headers={**HDR, "Authorization": "Bearer sk-cli-abc"}).status_code == 403
        assert client.get("/api/ui/users", headers={**HDR, "X-Agent-Id": "agent:ext"}).status_code == 403
        assert client.post("/api/ui/users", json={"name": "Huy"}).status_code == 403
        assert client.patch("/api/ui/client-owners/c1", json={"user_id": "huy"}).status_code == 403


def test_ui_users_crud_and_client_owner_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _make_client(tmp_path, monkeypatch) as client:
        r0 = client.get("/api/ui/users", headers=HDR)
        assert r0.status_code == 200
        assert r0.json() == {"version": 1, "users": [], "client_owners": {}}

        c1 = client.post("/api/ui/users", headers=HDR, json={"name": "Ngô Huy"})
        assert c1.status_code == 200
        assert c1.json()["user"] == {"id": "ngo-huy", "name": "Ngô Huy"}

        c2 = client.post("/api/ui/users", headers=HDR, json={"name": "Team QA", "id": "qa"})
        assert c2.status_code == 200 and c2.json()["user"]["id"] == "qa"

        own = client.patch("/api/ui/client-owners/cli-1", headers=HDR, json={"user_id": "ngo-huy"})
        assert own.status_code == 200
        assert own.json()["client_owners"] == {"cli-1": "ngo-huy"}

        ren = client.patch("/api/ui/users/ngo-huy", headers=HDR, json={"name": "Huy Admin"})
        assert ren.status_code == 200
        assert ren.json()["user"]["name"] == "Huy Admin"
        assert ren.json()["client_owners"] == {"cli-1": "ngo-huy"}

        # Clear owner with empty string
        clr = client.patch("/api/ui/client-owners/cli-1", headers=HDR, json={"user_id": ""})
        assert clr.status_code == 200 and clr.json()["client_owners"] == {}

        # Reassign then delete user -> unassigns automatically
        client.patch("/api/ui/client-owners/cli-1", headers=HDR, json={"user_id": "ngo-huy"})
        d_res = client.delete("/api/ui/users/ngo-huy", headers=HDR)
        assert d_res.status_code == 200
        assert [u["id"] for u in d_res.json()["users"]] == ["qa"]
        assert d_res.json()["client_owners"] == {}
        assert (tmp_path / "ui_users.json").is_file()


def test_ui_users_error_codes_400_and_404(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _make_client(tmp_path, monkeypatch) as client:
        assert client.post("/api/ui/users", headers=HDR, json={"name": ""}).status_code == 400
        assert client.post("/api/ui/users", headers=HDR, json={"name": "All", "id": "all"}).status_code == 400
        assert client.patch("/api/ui/users/missing", headers=HDR, json={"name": "X"}).status_code == 404
        assert client.delete("/api/ui/users/missing", headers=HDR).status_code == 404
        assert client.patch("/api/ui/client-owners/cli-1", headers=HDR, json={}).status_code == 400
        assert client.patch("/api/ui/client-owners/cli-1", headers=HDR, json={"user_id": "missing"}).status_code == 404


def test_delete_client_prunes_ui_users_owner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _make_client(tmp_path, monkeypatch) as client:
        db_path = tmp_path / "ui_users_http.db"
        with transaction(db_path) as tx:
            tx.execute("INSERT INTO templates (id, name, sort_order, created_at, updated_at) VALUES ('tpl-1', 'T1', 1, 1.0, 1.0)")
        cli = client.post("/api/clients", headers=HDR, json={"name": "TempCli", "text_tool_template": "tpl-1"}).json()
        cid = cli["id"]
        client.post("/api/ui/users", headers=HDR, json={"name": "Huy", "id": "huy"})
        assert client.patch(f"/api/ui/client-owners/{cid}", headers=HDR, json={"user_id": "huy"}).json()["client_owners"] == {cid: "huy"}

        assert client.patch(f"/api/clients/{cid}", headers=HDR, json={"enabled": False}).status_code == 200
        assert client.delete(f"/api/clients/{cid}", headers=HDR).status_code == 200

        st = client.get("/api/ui/users", headers=HDR).json()
        assert cid not in st["client_owners"]
