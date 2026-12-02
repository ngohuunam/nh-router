"""Unit tests for L2_domain/antigravity_surface_sync."""
from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.repo_antigravity_settings import update_antigravity_settings
from app.atoms.L1_persistence.repo_catalog_clients import create_leg, create_provider
from app.atoms.L1_persistence.snapshot_ram_cache import rebuild_snapshot_from_db
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L2_domain.antigravity_surface_sync import (
    apply_antigravity_sync,
    default_cli_settings_path,
    default_ide_settings_path,
    get_antigravity_sync_status,
    remove_antigravity_sync,
)


def test_default_paths_by_platform(tmp_path: Path) -> None:
    home = tmp_path / "home"
    win_p = default_ide_settings_path("win32", {"APPDATA": str(tmp_path / "AppData")}, home)
    assert win_p == tmp_path / "AppData" / "Antigravity" / "User" / "settings.json"
    mac_p = default_ide_settings_path("darwin", {}, home)
    assert mac_p == home / "Library" / "Application Support" / "Antigravity" / "User" / "settings.json"
    lin_p = default_ide_settings_path("linux", {"XDG_CONFIG_HOME": str(tmp_path / "cfg")}, home)
    assert lin_p == tmp_path / "cfg" / "Antigravity" / "User" / "settings.json"
    assert default_cli_settings_path(home) == home / ".gemini" / "antigravity-cli" / "settings.json"


def test_apply_idempotent_and_remove_across_surfaces_and_multiple_rc_files(tmp_path: Path) -> None:
    db = tmp_path / "sync.db"
    init_database(db)
    home = tmp_path / "home"
    home.mkdir()
    (home / ".zshrc").write_text("# zshrc existing\n", encoding="utf-8")
    (home / ".bashrc").write_text("# bashrc existing\n", encoding="utf-8")
    ide_p = home / "AppData" / "Roaming" / "Antigravity" / "User" / "settings.json"
    cli_p = home / ".gemini" / "antigravity-cli" / "settings.json"
    ide_p.parent.mkdir(parents=True)
    cli_p.parent.mkdir(parents=True)
    ide_p.write_text('{\n  // user comment\n  "codeiumDev.languageServerEnv": {"GEMINI_API_KEY": "AIzaUserReal"}\n}\n', encoding="utf-8")
    cli_p.write_text(json.dumps({"customModelsConfig": {"customModels": [{"displayName": "User Model", "modelName": "openai://corp/m"}]}}), encoding="utf-8")

    with transaction(db) as tx:
        create_provider(tx, {"id": "p1", "name": "P1", "prefix": "P", "base_url": "https://api.example.com", "protocol": "openai", "auth_mode": "api_key", "billing_mode": "topup", "extra": {"auth_optional": True}})
        create_leg(tx, {"id": "L1", "provider_id": "p1", "name": "Qwen 4", "model_id": "qwen4", "antigravity_config": {"enabled": True, "alias": "qwen4"}})
        update_antigravity_settings(tx, {"model_prefix": "[BYOM]"})
        snap = rebuild_snapshot_from_db(tx)

    data_dir = tmp_path / "data"
    first = apply_antigravity_sync(
        snap, client_token="sk-client-tok", router_port=8000, data_dir=data_dir, home=home, platform_name="win32",
        env={"APPDATA": str(home / "AppData" / "Roaming")},
    )
    assert first["settings_changed"] is True
    assert first["restart_required"] is True
    assert len(first["warnings"]) == 1  # user GEMINI_API_KEY preserved
    assert "# >>> nh-router (Antigravity) >>>" in (home / ".zshrc").read_text(encoding="utf-8")
    assert "# >>> nh-router (Antigravity) >>>" in (home / ".bashrc").read_text(encoding="utf-8")

    ide_doc = json.loads(ide_p.read_text(encoding="utf-8"))
    assert ide_doc["jetski.cloudCodeUrl"] == "http://127.0.0.1:8000"
    assert ide_doc["codeiumDev.disableOneLS"] is True
    assert ide_doc["codeiumDev.languageServerEnv"]["GEMINI_API_KEY"] == "AIzaUserReal"

    cli_doc = json.loads(cli_p.read_text(encoding="utf-8"))
    names = [m["displayName"] for m in cli_doc["customModelsConfig"]["customModels"]]
    assert names == ["User Model", "[BYOM] Qwen 4"]

    st = get_antigravity_sync_status(
        snap, router_port=8000, data_dir=data_dir, home=home, platform_name="win32",
        env={"APPDATA": str(home / "AppData" / "Roaming")},
    )
    assert st["exported_count"] == 1
    assert st["surfaces"]["ide"]["synced"] is True
    assert st["surfaces"]["cli"]["synced"] is True
    assert st["surfaces"]["desktop"]["synced"] is True

    # Second identical sync must be a byte-identical no-op
    second = apply_antigravity_sync(
        snap, client_token="sk-client-tok", router_port=8000, data_dir=data_dir, home=home, platform_name="win32",
        env={"APPDATA": str(home / "AppData" / "Roaming")},
    )
    assert second["settings_changed"] is False
    assert second["restart_required"] is False

    removed = remove_antigravity_sync(
        snap, router_port=8000, data_dir=data_dir, home=home, platform_name="win32",
        env={"APPDATA": str(home / "AppData" / "Roaming")},
    )
    assert removed["settings_changed"] is True
    assert "jetski.cloudCodeUrl" not in json.loads(ide_p.read_text(encoding="utf-8"))
    assert [m["displayName"] for m in json.loads(cli_p.read_text(encoding="utf-8"))["customModelsConfig"]["customModels"]] == ["User Model"]
    assert "# >>> nh-router (Antigravity) >>>" not in (home / ".bashrc").read_text(encoding="utf-8")
