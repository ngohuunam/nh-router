"""Unit tests for L4a_cli/cli_routing_draft_handlers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx
import pytest

from app.atoms.L4a_cli.cli_routing_draft_handlers import (
    _DRAFT_OP_KEYS,
    _cmd_draft_apply,
    _cmd_draft_create,
    _cmd_draft_diff,
    _cmd_draft_op,
    _cmd_draft_validate,
    _cmd_state_show,
    _parse_json_arg,
)
from app.atoms.L4a_cli.cli_runtime_core import CLI_ADMIN_CONTEXT, CliCommandError


def test_routing_draft_handlers_parse_state_and_ops(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "draft_handlers.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-draft-handlers")

    assert "create_template" in _DRAFT_OP_KEYS
    assert _parse_json_arg('{"a": 1}', "--test") == {"a": 1}
    with pytest.raises(CliCommandError):
        _parse_json_arg("{invalid", "--test")

    st = _cmd_state_show(argparse.Namespace(template=None), CLI_ADMIN_CONTEXT)
    assert st.data["version"] >= 1

    dr = _cmd_draft_create(argparse.Namespace(base_version=st.data["version"]), CLI_ADMIN_CONTEXT)
    did = dr.data["draft_id"]

    op_res = _cmd_draft_op(
        argparse.Namespace(draft_id=did, tool_id="create_template", command_name="draft template create", template_id="tpl-h1", name="H1"),
        CLI_ADMIN_CONTEXT,
    )
    assert op_res.data["draft_revision"] >= 2

    val = _cmd_draft_validate(argparse.Namespace(draft_id=did), CLI_ADMIN_CONTEXT)
    assert "valid" in val.data

    diff = _cmd_draft_diff(argparse.Namespace(draft_id=did), CLI_ADMIN_CONTEXT)
    assert diff.data["draft_id"] == did


def test_routing_draft_handlers_apply_dry_run_and_missing_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("NH_ROUTER_DB", str(tmp_path / "draft_apply.db"))
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-secret-draft-apply")
    real_client = httpx.Client

    def _offline(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(
            lambda req: (_ for _ in ()).throw(httpx.ConnectError("off", request=req))
        )
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(httpx, "Client", _offline)

    with pytest.raises(CliCommandError):
        _cmd_draft_apply(
            argparse.Namespace(file=str(tmp_path / "missing.json"), commit=False, summary=None, base_version=None),
            CLI_ADMIN_CONTEXT,
        )

    plan_file = tmp_path / "plan.json"
    plan_file.write_text(
        json.dumps({"ops": [{"tool": "create_template", "args": {"template_id": "tpl-plan", "name": "Plan"}}]}),
        encoding="utf-8",
    )
    res = _cmd_draft_apply(
        argparse.Namespace(file=str(plan_file), commit=False, summary=None, base_version=None),
        CLI_ADMIN_CONTEXT,
    )
    assert res.data["committed"] is False
    assert res.data["ops_applied"] == 1
