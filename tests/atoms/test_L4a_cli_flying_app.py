"""CLI shortcut for the separately installed NH Logs application."""
from pathlib import Path

import pytest

import app.atoms.L4a_cli.cli_flying_app.atom as flying
from app.atoms.L4a_cli.cli_runtime import build_parser, run_cli
from app.atoms.L4a_cli.cli_runtime_core import CliCommandError


def test_cli_opens_installed_nh_logs(tmp_path, monkeypatch):
    roaming = tmp_path / "AppData Roaming"
    executable = roaming / "nh-logs" / "nh-logs.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    opened = []
    monkeypatch.setenv("APPDATA", str(roaming))
    monkeypatch.setattr(flying, "open_path_in_os", lambda path: opened.append(path) or True)

    code, envelope = run_cli(["flying-logs", "--json"], emit=False)

    assert code == 0 and envelope["ok"]
    assert envelope["data"] == {"opened": True, "path": str(executable)}
    assert opened == [executable]


def test_cli_missing_nh_logs_returns_safe_error(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    code, envelope = run_cli(["flying-logs", "--json"], emit=False)
    assert code == 7
    assert envelope["error"]["code"] == "FLYING_LOGS_START_FAILED"
    assert "nh-logs.exe" in envelope["error"]["message"]


def test_cli_reports_operating_system_open_failure(tmp_path, monkeypatch):
    executable = tmp_path / "nh-logs" / "nh-logs.exe"
    executable.parent.mkdir()
    executable.touch()
    monkeypatch.setenv("APPDATA", str(tmp_path))

    def fail(_path: Path) -> bool:
        raise OSError("private OS details")

    monkeypatch.setattr(flying, "open_path_in_os", fail)
    code, envelope = run_cli(["flying-logs", "--json"], emit=False)
    assert code == 7
    assert envelope["error"]["message"] == r"Không mở được %APPDATA%\nh-logs\nh-logs.exe"
    assert "private OS details" not in str(envelope)


def test_cli_parser_describes_nh_logs_shortcut():
    parser = build_parser()
    assert "Open the installed NH Logs application" in parser.format_help()
    with pytest.raises(CliCommandError, match="unrecognized arguments"):
        parser.parse_args(["flying-logs", "--url", "http://localhost:8000"])
