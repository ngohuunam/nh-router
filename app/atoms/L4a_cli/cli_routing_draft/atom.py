"""[ATOM] L4a_cli/cli_routing_draft — CLI parser registration and 22-tool parity map for state, draft, and version
Layer: L4a_cli
CLI: nhctl state|draft|version | Tool: get_route_state, create_draft, create_template, clone_template, rename_template, reorder_templates, delete_template, assign_template, stage_client_changes, add_leg, remove_leg, move_leg, set_attribute, set_error_script, discard_draft, validate, simulate, diff, commit, undo_version
Tx: none | Inputs: subparsers, common ArgumentParser -> Outputs: None
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any

from app.atoms.L4a_cli.cli_routing_draft_chains import register_chain_commands
from app.atoms.L4a_cli.cli_routing_draft_handlers import (
    _add,
    _cmd_draft_apply,
    _cmd_draft_commit,
    _cmd_draft_create,
    _cmd_draft_diff,
    _cmd_draft_op,
    _cmd_draft_simulate,
    _cmd_draft_validate,
    _cmd_state_show,
    _cmd_version_undo,
)

SKILL_TOOL_CLI_MAP: dict[str, str] = {
    "get_route_state": "nhctl state show --json",
    "list_catalog": "nhctl catalog list --json",
    "get_leg_stats": "nhctl leg stats <leg_id> --json",
    "create_draft": "nhctl draft create --base-version <v> --json",
    "create_template": "nhctl draft template create <draft_id> --id <tid> --name <n> --json",
    "clone_template": "nhctl draft template clone <draft_id> --source <src> --new-id <id> --name <n> --json",
    "rename_template": "nhctl draft template rename <draft_id> --id <tid> --name <n> --json",
    "reorder_templates": "nhctl draft template reorder <draft_id> --order <t1,t2,...> --json",
    "delete_template": "nhctl draft template delete <draft_id> --id <tid> --json",
    "assign_template": "nhctl draft assign <draft_id> --client <cid> --type <rt> --template <tid|null> --json",
    "stage_client_changes": "nhctl draft client-stage <draft_id> --client <cid> [--name <n>] [--delete] --json",
    "add_leg": "nhctl draft leg add <draft_id> --template <tid> --leg <lid> [--pos <idx>] --json",
    "remove_leg": "nhctl draft leg remove <draft_id> --template <tid> --leg <lid> --json",
    "move_leg": "nhctl draft leg move <draft_id> --template <tid> --leg <lid> --pos <idx> --json",
    "set_attribute": "nhctl draft leg attr <draft_id> [--template <tid>] --leg <lid> --attr <name> --value <val> --json",
    "set_error_script": (
        "nhctl draft leg error-script <draft_id> --leg <lid> --preset <p> [--rules-json '<json>'] --json"
    ),
    "discard_draft": "nhctl draft discard <draft_id> --json",
    "validate": "nhctl draft validate <draft_id> --json",
    "simulate": "nhctl draft simulate <draft_id> [--client <cid> | --template <tid>] --type <rt> --json",
    "diff": "nhctl draft diff <draft_id> --json",
    "commit": "nhctl draft commit <draft_id> --base-version <v> [--revision <r>] --summary \"...\" --json",
    "undo_version": "nhctl version undo [--target-version <v>] --json",
}


def _register_template_and_leg_cmds(dr: Any, common: argparse.ArgumentParser, pcls: type) -> None:
    tp = dr.add_parser("template", parents=[common], help="Template draft ops").add_subparsers(
        dest="tpl_cmd",
        parser_class=pcls,
    )
    _add(
        tp, common, "create", _cmd_draft_op, "draft template create",
        (("--id", "--template-id"), {"dest": "template_id", "default": None}),
        (("--name",), {"required": True}),
        tool="create_template",
    )
    _add(
        tp, common, "clone", _cmd_draft_op, "draft template clone",
        (("--source", "--from-template"), {"dest": "source", "required": True}),
        (("--new-id", "--id", "--template-id"), {"dest": "new_id", "default": None}),
        (("--name",), {"required": True}),
        tool="clone_template",
    )
    _add(
        tp, common, "rename", _cmd_draft_op, "draft template rename",
        (("--id", "--template-id", "--template"), {"dest": "template_id", "required": True}),
        (("--name",), {"required": True}),
        tool="rename_template",
    )
    _add(
        tp, common, "reorder", _cmd_draft_op, "draft template reorder",
        (("--order", "--template-ids"), {"dest": "order", "required": True}),
        tool="reorder_templates",
    )
    _add(
        tp, common, "delete", _cmd_draft_op, "draft template delete",
        (("--id", "--template-id", "--template"), {"dest": "template_id", "required": True}),
        tool="delete_template",
    )
    _add(
        tp, common, "attr", _cmd_draft_op, "draft template attr",
        (("--id", "--template-id", "--template"), {"dest": "template", "required": True}),
        (("--attr", "--attribute"), {"dest": "attr", "required": True}),
        (("--value",), {"dest": "value", "required": True}),
        tool="set_attribute",
    )

    lg = dr.add_parser("leg", parents=[common], help="Leg draft ops").add_subparsers(
        dest="dleg_cmd",
        parser_class=pcls,
    )
    _add(
        lg, common, "add", _cmd_draft_op, "draft leg add",
        (("--template", "--template-id"), {"dest": "template", "required": True}),
        (("--leg", "--leg-id"), {"dest": "leg", "required": True}),
        (("--pos", "--position"), {"dest": "pos", "type": int, "default": None}),
        tool="add_leg",
    )
    _add(
        lg, common, "remove", _cmd_draft_op, "draft leg remove",
        (("--template", "--template-id"), {"dest": "template", "required": True}),
        (("--leg", "--leg-id"), {"dest": "leg", "required": True}),
        tool="remove_leg",
    )
    _add(
        lg, common, "move", _cmd_draft_op, "draft leg move",
        (("--template", "--template-id"), {"dest": "template", "required": True}),
        (("--leg", "--leg-id"), {"dest": "leg", "required": True}),
        (("--pos", "--position", "--to-index"), {"dest": "pos", "type": int, "required": True}),
        tool="move_leg",
    )
    _add(
        lg, common, "attr", _cmd_draft_op, "draft leg attr",
        (("--template", "--template-id"), {"dest": "template", "default": None}),
        (("--leg", "--leg-id"), {"dest": "leg", "required": True}),
        (("--attr", "--attribute"), {"dest": "attr", "required": True}),
        (("--value", "--mode"), {"dest": "value", "required": True}),
        (("--expected-revision",), {"type": int, "default": None}),
        tool="set_attribute",
    )
    _add(
        lg, common, "error-script", _cmd_draft_op, "draft leg error-script",
        (("--leg", "--leg-id"), {"dest": "leg", "required": True}),
        (("--preset",), {"default": "standard"}),
        (("--rules-json", "--rules"), {"dest": "rules_json", "default": None}),
        (("--expected-revision",), {"type": int, "default": None}),
        tool="set_error_script",
    )


def _epoch_seconds(value: str) -> float:
    try:
        stamp = float(value)
        datetime.fromtimestamp(stamp, timezone.utc)
        return stamp
    except (OverflowError, OSError, TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("expected finite, representable UTC epoch seconds") from exc


def register_commands(subparsers: Any, common: argparse.ArgumentParser) -> None:
    pcls = type(common)
    st = subparsers.add_parser("state", parents=[common], help="Inspect live routing state").add_subparsers(
        dest="state_cmd",
        parser_class=pcls,
    )
    _add(
        st, common, "show", _cmd_state_show, "state show",
        (("--template", "--template-id"), {"dest": "template", "default": None}),
        has_id=False,
    )

    vr = subparsers.add_parser("version", parents=[common], help="Manage committed routing versions").add_subparsers(
        dest="version_cmd",
        parser_class=pcls,
    )
    _add(
        vr, common, "undo", _cmd_version_undo, "version undo",
        (("--target-version",), {"type": int, "default": None}),
        has_id=False,
    )

    dr = subparsers.add_parser("draft", parents=[common], help="Manage routing drafts").add_subparsers(
        dest="draft_cmd",
        parser_class=pcls,
    )
    _add(
        dr, common, "create", _cmd_draft_create, "draft create",
        (("--base-version",), {"type": int, "default": None}),
        has_id=False,
    )
    _register_template_and_leg_cmds(dr, common, pcls)
    register_chain_commands(dr, common, pcls)

    _add(
        dr, common, "assign", _cmd_draft_op, "draft assign",
        (("--client", "--client-id"), {"dest": "client", "required": True}),
        (("--type", "--request-type"), {"dest": "request_type", "required": True}),
        (("--template", "--template-id"), {"dest": "template", "required": True}),
        tool="assign_template",
    )
    _add(
        dr, common, "route-policy", _cmd_draft_op, "draft route-policy",
        (("--client", "--client-id"), {"dest": "client", "required": True}),
        (("--type", "--request-type"), {"dest": "request_type", "required": True}),
        (("--policies-json",), {"dest": "policies", "required": True, "help": "Policy list as JSON; [] clears it"}),
        tool="set_route_policy",
    )
    _add(
        dr, common, "client-stage", _cmd_draft_op, "draft client-stage",
        (("--client", "--client-id"), {"dest": "client", "required": True}),
        (("--name", "--new-name"), {"dest": "name", "default": None}),
        (("--delete",), {"action": "store_true", "default": False}),
        tool="stage_client_changes",
    )
    _add(dr, common, "discard", _cmd_draft_op, "draft discard", tool="discard_draft")
    _add(dr, common, "validate", _cmd_draft_validate, "draft validate")
    _add(
        dr, common, "simulate", _cmd_draft_simulate, "draft simulate",
        (("--client", "--client-id"), {"dest": "client", "default": None}),
        (("--template", "--template-id"), {"dest": "template", "default": None}),
        (("--model", "--requested-model"), {"dest": "model", "default": None}),
        (("--type", "--request-type"), {"dest": "request_type", "default": "TEXT_TOOL"}),
        (("--has-tool",), {"action": "store_true"}),
        (("--context-tokens",), {"type": int, "default": 0}),
        (("--max-output",), {"type": int, "default": None}),
        (("--turn-requests", "--turn-request-count"), {"dest": "turn_requests", "type": int, "default": 0}),
        (("--turn-limit-scope",), {"dest": "turn_limit_scope", "default": None}),
        (("--at-utc",), {"type": _epoch_seconds, "help": "Simulate at this UTC epoch time in seconds"}),
        (("--failures-json",), {"default": None}),
    )
    _add(dr, common, "diff", _cmd_draft_diff, "draft diff")
    _add(
        dr, common, "commit", _cmd_draft_commit, "draft commit",
        (("--base-version",), {"type": int, "required": True}),
        (("--revision", "--draft-revision"), {"dest": "revision", "type": int, "default": None}),
        (("--summary",), {"default": ""}),
    )
    _add(
        dr, common, "apply", _cmd_draft_apply, "draft apply",
        (("-f", "--file"), {"dest": "file", "required": True}),
        (("--commit",), {"action": "store_true"}),
        (("--summary",), {"default": None}),
        (("--base-version",), {"type": int, "default": None}),
        has_id=False,
    )
