"""Unit tests for L2_domain/antigravity_surface_sync."""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys

import pytest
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
    assert (home / ".bashrc").read_text(encoding="utf-8") == "# bashrc existing\n"
    assert (home / ".bashrc.nh-router.bak").read_text(encoding="utf-8") == "# bashrc existing\n"
    assert remove_antigravity_sync(
        snap, router_port=8000, data_dir=data_dir, home=home, platform_name="win32",
        env={"APPDATA": str(home / "AppData" / "Roaming")},
    )["settings_changed"] is False


@pytest.mark.parametrize("resolver,health,child,active", [
    ("", "200", False, False), ("1", "200", False, True),
    ("1", "503", False, False), ("1", "000", False, False), ("1", "200", True, False),
    ("1", "200", "health-failed", False),
])
def test_desktop_shell_environment_is_resolver_health_scoped_and_scrubbed(
    tmp_path: Path, resolver: str, health: str, child: bool | str, active: bool,
) -> None:
    from app.atoms.L2_domain.antigravity_surface_sync.atom import _render_desktop, _update_rc_file

    shell = Path("C:/Program Files/Git/bin/bash.exe") if os.name == "nt" else Path(shutil.which("bash") or "/bin/sh")
    assert shell.is_file(), "A POSIX shell is required for the desktop environment contract"
    token = "synthetic-'\"$`\\-token"
    sh, cmd = _render_desktop("http://127.0.0.1:8123", token)
    path = tmp_path / "env quoted ' file.sh"
    path.write_bytes(sh)
    rc = tmp_path / "temporary.bashrc"
    rc.write_bytes(b"export USER_SETTING=preserved\n\n\n")
    assert _update_rc_file(rc, path, remove=False)
    assert not _update_rc_file(rc, path, remove=False)
    env = dict(os.environ)
    names = ("CLOUD_CODE_URL", "GOOGLE_CLOUD_CODE_URL", "GOOGLE_GEMINI_BASE_URL", "AICODE_ENDPOINT_URL", "GEMINI_API_KEY")
    for name in (*names, "NH_ROUTER_ANTIGRAVITY_ENV"):
        env.pop(name, None)
    env.update(ANTIGRAVITY_RESOLVING_ENVIRONMENT=resolver, FAKE_HEALTH=health)
    script = 'curl() { printf "%s" "$FAKE_HEALTH"; }; . "$1"\n'
    if child == "health-failed":
        script += 'export FAKE_HEALTH=503\n. "$1"\n'
    elif child:
        script += 'export ANTIGRAVITY_RESOLVING_ENVIRONMENT=0\n. "$1"\n'
    script += "env"
    result = subprocess.run(
        [str(shell), "--noprofile", "--norc", "-c", script, "test-env", rc.as_posix()],
        env=env, text=True, capture_output=True, timeout=10, check=False,
    )
    assert result.returncode == 0, result.stderr
    actual = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    assert actual["USER_SETTING"] == "preserved"
    for name in names:
        if active:
            assert actual.get(name) == (token if name == "GEMINI_API_KEY" else "http://127.0.0.1:8123")
        else:
            assert name not in actual
    assert b"setlocal" in cmd.lower()
    assert _update_rc_file(rc, path, remove=True)
    assert rc.read_bytes() == b"export USER_SETTING=preserved\n\n\n"


def test_windows_launcher_preserves_arguments_through_cmd_and_start_process(tmp_path: Path) -> None:
    if os.name != "nt":
        assert os.name != "nt"
        return
    from app.atoms.L2_domain.antigravity_surface_sync.atom import _render_desktop

    powershell = shutil.which("powershell.exe")
    cmd_exe = shutil.which("cmd.exe")
    assert powershell and cmd_exe
    _, launcher = _render_desktop("http://127.0.0.1:1", "synthetic-token")
    # Stub health and route Start-Process to Python while preserving its real argument join.
    encoded = launcher.split(b"FromBase64String('", 1)[1].split(b"')", 1)[0]
    script = base64.b64decode(encoded).decode("utf-16-le")
    script = script.replace("$launch = @{FilePath='Antigravity'}", "$launch = @{FilePath=$env:PYTHON}")
    script = script.replace(
        "Start-Process @launch",
        "$launch.ArgumentList = @('-c', \"__import__('json').dump(__import__('sys').argv[1:],open(__import__('os').environ['ARGV_LOG'],'w'))\") + "
        "@($launch.ArgumentList); Start-Process @launch -Wait -NoNewWindow",
    )
    script = "function Invoke-WebRequest { [pscustomobject]@{StatusCode=200} };\n" + script
    encoded_mock = base64.b64encode(script.encode("utf-16-le"))
    launcher = launcher.replace(encoded, encoded_mock, 1)
    launcher_path = tmp_path / "launcher folder" / "launch-antigravity.cmd"
    launcher_path.parent.mkdir()
    launcher_path.write_bytes(launcher)
    log_path = tmp_path / "arguments.json"
    command = 'call launch-antigravity.cmd --new-window "C:\\folder with spaces\\workspace\\" --flag "" "quoted value"'
    result = subprocess.run(
        [cmd_exe, "/d", "/c", command], cwd=launcher_path.parent,
        env={**os.environ, "ARGV_LOG": str(log_path), "PYTHON": sys.executable},
        text=True, capture_output=True, timeout=20, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert log_path.exists(), result.stdout + result.stderr
    assert json.loads(log_path.read_text(encoding="utf-8")) == [
        "--new-window", "C:\\folder with spaces\\workspace\\", "--flag", "", "quoted value",
    ]


def test_invalid_jsonc_is_unchanged_and_has_no_backup(tmp_path: Path) -> None:
    db = tmp_path / "invalid.db"
    init_database(db)
    with transaction(db) as tx:
        snap = rebuild_snapshot_from_db(tx)
    home = tmp_path / "home"
    ide = default_ide_settings_path("linux", {}, home)
    ide.parent.mkdir(parents=True)
    original = b'{ // user data\n "broken": '
    ide.write_bytes(original)
    with pytest.raises(ValueError):
        apply_antigravity_sync(snap, client_token="synthetic", data_dir=tmp_path / "data", home=home, platform_name="linux", env={})
    assert ide.read_bytes() == original
    assert not ide.with_name(ide.name + ".nh-router.bak").exists()
