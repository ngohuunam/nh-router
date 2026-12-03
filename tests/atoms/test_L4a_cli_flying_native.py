"""Private native launch protocol and endpoint discovery, without real credentials."""
import io
import json
import subprocess
from types import SimpleNamespace

import pytest

import app.atoms.L4a_cli.cli_flying_native.atom as native


class Pipe(io.BytesIO):
    def close(self):
        self.value = self.getvalue()
        super().close()


class Child:
    def __init__(self):
        self.stdin = Pipe()
        self.terminated = False

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return 0


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("NH_ROUTER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NH_ROUTER_DAEMON_FILE", str(tmp_path / "daemon.json"))
    monkeypatch.delenv("NH_ROUTER_HOST", raising=False)
    monkeypatch.delenv("NH_ROUTER_PORT", raising=False)
    monkeypatch.delenv("NH_ADMIN_TOKEN", raising=False)
    return tmp_path


def test_native_config_only_in_stdin_and_token_removed_from_environment(isolated, monkeypatch):
    exe = isolated / "space Việt & desktop.exe"
    exe.touch()
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(exe))
    monkeypatch.setenv("NH_ADMIN_TOKEN", "test-private-token")
    child, calls = Child(), []
    monkeypatch.setattr(native.subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw)) or child)
    assert native.launch_native("http://localhost:8899/") is child
    cmd, opts = calls[0]
    assert cmd == [str(exe.resolve()), "--config-stdin"]
    assert opts["stdin"] == subprocess.PIPE
    assert opts["stdout"] == opts["stderr"] == subprocess.DEVNULL
    assert opts["cwd"] == str(native.ROOT_DIR)
    assert not opts.get("shell", False)
    assert "NH_ADMIN_TOKEN" not in opts["env"]
    assert "test-private-token" not in repr(calls)
    assert child.stdin.closed
    assert json.loads(child.stdin.value) == {"url": "http://localhost:8899", "admin_token": "test-private-token"}


def test_default_executable_location(isolated, monkeypatch):
    monkeypatch.delenv("NH_FLYING_LOGS_EXE", raising=False)
    monkeypatch.setattr(native, "ROOT_DIR", isolated)
    exe = isolated / "desktop/flying-logs/target/release/nh-flying-logs.exe"
    exe.parent.mkdir(parents=True)
    exe.touch()
    calls = []
    monkeypatch.setattr(native.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd) or Child())
    native.launch_native("http://127.0.0.1:8000")
    assert calls == [[str(exe), "--config-stdin"]]


def test_daemon_discovery_env_precedence_and_explicit_url(isolated, monkeypatch):
    (isolated / "daemon.json").write_text(json.dumps({"host": "::", "port": 9123}), encoding="utf-8")
    assert native.resolve_router_url() == "http://127.0.0.1:9123"
    monkeypatch.setenv("NH_ROUTER_HOST", "::1")
    monkeypatch.setenv("NH_ROUTER_PORT", "9124")
    assert native.resolve_router_url() == "http://[::1]:9124"
    assert native.resolve_router_url("https://router.example:9443/") == "https://router.example:9443"
    (isolated / "daemon.json").write_text("invalid", encoding="utf-8")
    assert native.resolve_router_url() == "http://[::1]:9124"


@pytest.mark.parametrize("url", ["file:///db", "http://user:private@host", "http://host/?token=private", "http://host/#private", "http://host:invalid", "http://host/prefix"])
def test_endpoint_rejects_non_http_or_embedded_secrets_without_echo(url):
    with pytest.raises(native.NativeLaunchError) as err:
        native.resolve_router_url(url)
    assert "private" not in str(err.value)


def test_missing_executable_has_useful_safe_error(isolated, monkeypatch):
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(isolated / "missing.exe"))
    with pytest.raises(native.NativeLaunchError, match="NH_FLYING_LOGS_EXE"):
        native.launch_native("http://localhost:8000")


def test_launch_oserror_is_sanitized(isolated, monkeypatch):
    exe = isolated / "desktop.exe"
    exe.touch()
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(exe))
    def fail(*a, **kw):
        raise OSError("private exception data")
    monkeypatch.setattr(native.subprocess, "Popen", fail)
    with pytest.raises(native.NativeLaunchError) as err:
        native.launch_native("http://localhost:8000")
    assert "private" not in str(err.value)


def test_pipe_failure_closes_and_terminates_owned_child(isolated, monkeypatch):
    exe = isolated / "desktop.exe"
    exe.touch()
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(exe))
    class BrokenPipe(Pipe):
        def write(self, data):
            raise BrokenPipeError("private token")
    child = Child()
    child.stdin = BrokenPipe()
    monkeypatch.setattr(native.subprocess, "Popen", lambda *a, **kw: child)
    with pytest.raises(native.NativeLaunchError) as err:
        native.launch_native("http://localhost:8000")
    assert "private token" not in str(err.value)
    assert child.stdin.closed and child.terminated
