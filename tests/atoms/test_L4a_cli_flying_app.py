"""Lifecycle, safe process launch and CLI wiring for the flying log window."""
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest

import app.atoms.L4a_cli.cli_flying_app.atom as flying
from app.atoms.L4a_cli.cli_runtime import build_parser, run_cli


class FakeChild:
    def __init__(self):
        self.running = True
        self.terminated = 0
        self.killed = 0
        self.waits = []

    def poll(self):
        return None if self.running else 0

    def terminate(self):
        self.terminated += 1
        self.running = False

    def wait(self, timeout):
        self.waits.append(timeout)
        return 0

    def kill(self):
        self.killed += 1
        self.running = False


def test_show_uses_current_endpoint_and_deduplicates_owned_child(monkeypatch):
    calls, children = [], []
    current = ["http://localhost:8000"]

    def spawn(url):
        calls.append(url)
        child = FakeChild()
        children.append(child)
        return child

    monkeypatch.setattr(flying, "launch_native", spawn, raising=False)
    proc = flying.FlyingLogProcess(lambda: current[0])
    assert proc.show() is True
    assert proc.show() is False
    assert calls == [current[0]]
    children[0].running = False
    current[0] = "http://localhost:9000"
    assert proc.show() is True
    assert calls[-1] == current[0]
    proc.close()
    proc.close()
    assert children[1].terminated == 1
    assert children[0].terminated == 0


def test_close_kills_only_owned_unresponsive_child(tmp_path, monkeypatch):
    child = FakeChild()

    def wait(timeout):
        if not child.killed:
            raise subprocess.TimeoutExpired("flying", timeout)
        return 0

    child.wait = wait
    monkeypatch.setattr(flying, "launch_native", lambda *a, **k: child, raising=False)
    proc = flying.FlyingLogProcess("http://localhost:8000")
    proc.show()
    proc.close()
    assert child.terminated == 1
    assert child.killed == 1


@pytest.mark.parametrize("acquired,expected", [(False, 1), (True, 0)])
def test_run_guard_and_readonly_fetcher_wiring(tmp_path, monkeypatch, acquired, expected):
    events = []
    db = tmp_path / "data.db"

    class Guard:
        def __init__(self, mutex_name, **kwargs):
            events.append(("name", mutex_name))

        def acquire(self):
            events.append("acquire")
            return acquired

        def release(self):
            events.append("release")

    def window(fetcher, *, version):
        assert version
        assert fetcher("prompt", 5) == [{"summary": "test"}]
        events.append("window")
        return 0

    monkeypatch.setattr(flying, "SingleInstanceGuard", Guard)
    monkeypatch.setattr(flying, "read_recent_logs", lambda path, tab, limit: events.append((path, tab, limit)) or [{"summary": "test"}])
    monkeypatch.setattr(flying, "run_flying_window", window)
    assert flying.run_legacy_flying_logs(db) == expected
    if acquired:
        assert (db.resolve(), "prompt", 5) in events
        assert events[-1] == "release"
    else:
        assert "window" not in events
        assert "release" not in events
    assert not db.exists()


def test_run_releases_guard_when_window_raises(tmp_path, monkeypatch):
    released = []
    monkeypatch.setattr(flying, "SingleInstanceGuard", lambda *a, **k: SimpleNamespace(acquire=lambda: True, release=lambda: released.append(True)))

    def fail(*args, **kwargs):
        raise RuntimeError("GUI failure")

    monkeypatch.setattr(flying, "run_flying_window", fail)
    with pytest.raises(RuntimeError, match="GUI failure"):
        flying.run_legacy_flying_logs(tmp_path / "db")
    assert released == [True]


def test_cli_registration_url_and_deprecated_db(tmp_path, monkeypatch):
    parser = build_parser()
    assert "flying-logs" in parser.format_help()
    captured = []
    monkeypatch.setattr(flying, "run_flying_logs", lambda url=None: captured.append(url) or 0)
    code, env = run_cli(["flying-logs", "--url", "http://localhost:9000", "--json"], emit=False)
    assert code == 0 and env["ok"]
    assert captured == ["http://localhost:9000"]
    code, env = run_cli(["flying-logs", "--db", str(tmp_path / "db"), "--json"], emit=False)
    assert code == 2 and env["error"]["code"] == "FLYING_LOGS_DB_DEPRECATED"
    assert len(captured) == 1
    monkeypatch.setattr(flying, "run_flying_logs", lambda url=None: 1)
    code, env = run_cli(["flying-logs", "--json"], emit=False)
    assert code == 4 and env["error"]["code"] == "FLYING_LOGS_ALREADY_OPEN"


def test_standalone_entrypoint_url_and_deprecated_db(tmp_path, monkeypatch, capsys):
    import app.cli.flying_logs as entry
    calls = []
    monkeypatch.setattr(entry, "run_flying_logs", lambda url=None: calls.append(url) or 0)
    assert entry.main(["--url", "http://localhost:9001"]) == 0
    assert calls == ["http://localhost:9001"]
    assert entry.main(["--db", str(tmp_path / "db")]) == 2
    assert "deprecated" in capsys.readouterr().err


def test_native_runner_waits_for_executable_and_propagates_exit(monkeypatch):
    events = []
    child = SimpleNamespace(wait=lambda: events.append("wait") or 1)
    monkeypatch.setattr(flying, "launch_native", lambda url: events.append(url) or child, raising=False)
    assert flying.run_flying_logs("http://localhost:8000") == 1
    assert events == ["http://localhost:8000", "wait"]


def test_cli_missing_executable_has_actionable_error(tmp_path, monkeypatch):
    monkeypatch.setenv("NH_FLYING_LOGS_EXE", str(tmp_path / "missing.exe"))
    code, env = run_cli(["flying-logs", "--json"], emit=False)
    assert code == 7
    assert env["error"]["code"] == "FLYING_LOGS_START_FAILED"
    assert "NH_FLYING_LOGS_EXE" in env["error"]["message"]


def test_pythonw_missing_executable_shows_native_messagebox(tmp_path, monkeypatch):
    import app.cli.flying_logs as entry
    messages = []
    def fail(url=None):
        raise entry.NativeLaunchError("Build desktop/flying-logs or set NH_FLYING_LOGS_EXE")
    monkeypatch.setattr(entry, "run_flying_logs", fail)
    monkeypatch.setattr(entry.sys, "stderr", None)
    monkeypatch.setattr(entry.ctypes, "windll", SimpleNamespace(user32=SimpleNamespace(
        MessageBoxW=lambda hwnd, message, title, flags: messages.append((message, title, flags)) or 1)), raising=False)
    assert entry.main([]) == 7
    assert messages == [("Build desktop/flying-logs or set NH_FLYING_LOGS_EXE", "NH Router flying logs", 0x10)]


def test_owned_child_close_tolerates_process_exit_race(monkeypatch):
    child = FakeChild()
    def gone():
        raise ProcessLookupError("already exited")
    child.terminate = gone
    monkeypatch.setattr(flying, "launch_native", lambda url: child)
    proc = flying.FlyingLogProcess("http://localhost:8000")
    proc.show()
    proc.close()
    proc.close()
    assert proc._proc is None


@pytest.mark.parametrize("failure", [False, True])
def test_live_endpoint_switch_cleans_owned_child_and_recovers(monkeypatch, failure):
    current = ["http://localhost:8000"]
    calls, children = [], []
    def spawn(url):
        calls.append(url)
        if failure and len(calls) == 2:
            raise flying.NativeLaunchError("safe launch failure")
        child = FakeChild()
        children.append(child)
        return child
    monkeypatch.setattr(flying, "launch_native", spawn)
    proc = flying.FlyingLogProcess(lambda: current[0])
    assert proc.show()
    current[0] = "http://localhost:9000"
    if failure:
        with pytest.raises(flying.NativeLaunchError, match="safe launch failure"):
            proc.show()
        assert proc._proc is None
    else:
        assert proc.show()
    assert children[0].terminated == 1
    assert children[0].waits == [2.0]
    if failure:
        assert proc.show()
    assert not proc.show()
    proc.close()
    assert children[-1].terminated == 1
