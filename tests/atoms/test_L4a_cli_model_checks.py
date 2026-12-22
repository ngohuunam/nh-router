from __future__ import annotations

from types import SimpleNamespace

from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore
import app.atoms.L4a_cli.cli_model_checks.atom as cli
from app.atoms.L4a_cli.cli_runtime import run_cli


def _plan(status="skipped"):
    target = SimpleNamespace(
        order=0, leg_id="L1", occurrence_path=("template:T1", "expanded:0"),
        provider_id="P1", model_id="m1", protocol="openai", credential_id=None,
        credential_label=None, status=status, skip_reason="no_eligible_credential" if status == "skipped" else None,
        leg_revision=3, key_generation=None,
    )
    return SimpleNamespace(scope="chain", target_id="T1", source="live", revision=9,
                           draft_id=None, blocked=False, errors=(), targets=(target,))


def _reset(monkeypatch):
    store = ModelCheckJobStore()
    monkeypatch.setattr(cli, "_STORE", store)
    monkeypatch.setattr(cli, "_plan", lambda _ns: (_plan(), {}))
    return store


def test_chain_preview_is_default_and_never_runs_generation(monkeypatch, capsys):
    _reset(monkeypatch)
    code, envelope = run_cli(["chain", "check", "T1", "--json"], emit=False)
    assert code == 0
    assert envelope["data"]["mode"] == "preview"
    assert envelope["data"]["request_count"] == 1
    assert envelope["data"]["items"][0]["status"] == "skipped"
    assert capsys.readouterr().out == ""


def test_confirm_creates_in_process_job_and_status_cancel_are_owned(monkeypatch):
    store = _reset(monkeypatch)
    code, started = run_cli(["chain", "check", "T1", "--confirm", "--json"], emit=False)
    assert code == 0
    assert started["data"]["status"] == "completed"
    job_id = started["data"]["id"]
    code, status = run_cli(["model-check", "status", job_id, "--json"], emit=False)
    assert code == 0 and status["data"]["status"] == "completed"
    code, cancelled = run_cli(["model-check", "cancel", job_id, "--json"], emit=False)
    assert code == 0 and cancelled["data"]["status"] == "completed"
    assert len(store.list_jobs(("ui_admin", "cli:local"))) == 1


def test_preview_id_can_be_started_only_once_and_owner_is_enforced(monkeypatch):
    store = _reset(monkeypatch)
    code, preview = run_cli(["chain", "check", "T1", "--preview", "--json"], emit=False)
    assert code == 0
    preview_id = preview["data"]["preview_id"]
    assert store.get_preview(("ui_admin", "cli:local"), preview_id)
    code, result = run_cli(["chain", "check", "T1", "--confirm", "--preview-id", preview_id, "--json"], emit=False)
    assert code == 0 and result["data"]["status"] == "completed"
    code, error = run_cli(["model-check", "status", "missing", "--json"], emit=False)
    assert code == 3 and error["ok"] is False


def test_confirm_rejects_preview_when_source_revision_changed(monkeypatch):
    _reset(monkeypatch)
    code, preview = run_cli(["chain", "check", "T1", "--preview", "--json"], emit=False)
    assert code == 0
    changed = _plan()
    changed.revision = 10
    monkeypatch.setattr(cli, "_plan", lambda _ns: (changed, {}))
    code, error = run_cli(
        ["chain", "check", "T1", "--confirm", "--preview-id", preview["data"]["preview_id"], "--json"],
        emit=False,
    )
    assert code == 4
    assert error["error"]["code"] == "STALE_PREVIEW"


def test_parser_has_semantic_default_and_confirmation_flags():
    code, help_env = run_cli(["chain", "check", "--help", "--json"], emit=False)
    assert code == 0 and "--confirm" in help_env["data"]["help"]
    code, bad = run_cli(["chain", "check", "T1", "--source", "draft", "--confirm", "--json"], emit=False)
    assert code == 2 and bad["error"]["code"] == "VALIDATION_ERROR"
