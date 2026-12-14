"""[ATOM] L4a_cli/cli_client_continuity — Read, validate and change session continuity for one client
Layer: L4a_cli
CLI: nhctl client continuity | Tool: none
Tx: owner | Inputs: Namespace, InvocationContext -> Outputs: CliResult
"""
from __future__ import annotations

import argparse
from typing import Any

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L2_domain.client_continuity import get_continuity, preview_continuity, rollback_body, save_continuity
from app.atoms.L2_domain.continuity_policy import load_continuity_object
from app.atoms.L4a_cli.cli_runtime import EXIT_CONFLICT, CliCommandError, CliResult, notify_daemon_reload
from app.config import get_settings

_HELP = {
    'get': 'Read saved settings and effective policy using the local environment',
    'validate': 'Preview a replacement policy without saving or reloading',
    'set': 'Replace the client policy',
    'enable': 'Enable continuity, preserving settings if already enabled',
    'disable': 'Disable continuity and clear client settings',
    'reset': 'Clear client settings and inherit continuity',
}


def _reload(saved: dict[str, Any]) -> dict[str, Any]:
    # The write has committed even when the daemon is offline or misconfigured.
    try:
        sync = notify_daemon_reload()
    except (ValueError, OSError):
        sync = {'daemon_synced': False, 'daemon_status': 'reload_failed'}
    # The daemon confirms a reload, but does not return the active client revision or its environment.
    result = {**saved, **sync, 'persisted': True, 'policy_view': 'local_projection'}
    if not sync['daemon_synced']:
        result.update(runtime_synced=False, policy_view='unknown')
        for key in ('effective_policy', 'effective_enabled', 'effective_revision', 'derived_deadlines',
                    'policy_source', 'effective_streams'):
            result[key] = None
    return result


def _input(ns: argparse.Namespace) -> dict:
    if ns.mode is not None:
        cfg = load_continuity_object(ns.policy_json if ns.policy_json is not None else '{}')
        return {'mode': ns.mode, 'configured_policy': cfg}
    if ns.policy_json is not None:
        raise ValueError('--policy-json chỉ dùng với --mode.')
    if ns.migrate_stream:
        return {}
    return rollback_body(ns.client_id, load_continuity_object(ns.restore_json), ns.revision)


def _command(ns: argparse.Namespace, ctx: InvocationContext) -> CliResult:
    action = ns.continuity_cmd
    read_only = action in ('get', 'validate')
    require_permission(ctx, Permission.CLIENTS_READ_MASKED if read_only else Permission.CLIENT_MUTATE)

    body: dict[str, Any] = {}
    options = {}
    if action in ('validate', 'set'):
        body = _input(ns)
        if ns.catalog_revision is not None and not ns.migrate_stream:
            raise ValueError('--catalog-revision chỉ dùng với --migrate-stream.')
        options.update(migrate=ns.migrate_stream, catalog_revision=ns.catalog_revision, restore=ns.restore_json is not None)
    elif action != 'get':
        body['mode'] = {'enable': 'enabled', 'disable': 'disabled', 'reset': 'inherit'}[action]
    if action != 'get' and ns.revision is not None:
        body['revision'] = ns.revision

    db_path = get_settings().db_path
    if not read_only:
        init_database(db_path)
    elif not db_path.is_file():
        raise FileNotFoundError('Chưa có cơ sở dữ liệu Client.')
    if read_only or action == 'enable':
        with read_transaction(db_path) as rx:
            columns = {r[1] for r in rx.execute('PRAGMA table_info(clients)')}
            if not {'continuity_revision', 'continuity_override_json'} <= columns:
                raise CliCommandError(EXIT_CONFLICT, 'MIGRATION_REQUIRED', 'Chạy nhctl client list --json để nâng cấp cơ sở dữ liệu.')
            if action == 'validate':
                preview = preview_continuity(rx, ns.client_id, body, compare=True, **options)
                return CliResult(data={**preview, 'policy_view': 'preview'})
            current = get_continuity(rx, ns.client_id, compare=action == 'get')
        if action == 'get':
            return CliResult(data={**current, 'policy_view': 'local_projection'})
        # Save still checks the caller's revision under the write lock.
        if current['mode'] == 'enabled':
            body['configured_policy'] = current['configured_policy']

    saved = save_continuity(db_path, ns.client_id, body, receipt=True, **options)
    if saved.get('changed') is False:
        return CliResult(data={**saved, 'policy_view': 'local_projection', 'persisted': False})
    return CliResult(data=_reload(saved))


def register_continuity(subparsers: Any, common: argparse.ArgumentParser) -> None:
    group = subparsers.add_parser('continuity', parents=[common], help='Manage per-client session continuity')
    commands = group.add_subparsers(dest='continuity_cmd', parser_class=type(common))
    for action, help_text in _HELP.items():
        parser = commands.add_parser(action, parents=[common], help=help_text, description=help_text)
        parser.add_argument('client_id')
        if action in ('set', 'validate'):
            choice = parser.add_mutually_exclusive_group(required=True)
            choice.add_argument('--mode', choices=('inherit', 'enabled', 'disabled'))
            choice.add_argument('--migrate-stream', action='store_true', help='Convert enabled legacy profile from provider flags')
            choice.add_argument('--restore-json', help='Rollback object from the last write for this client')
            parser.add_argument('--catalog-revision', type=int, help='Catalog revision from preview, required for set --migrate-stream')
            parser.add_argument('--policy-json', help='Client overrides including optional stream.mode and stream.provider_ids')
        if action != 'get':
            parser.add_argument('--revision', required=action != 'validate', help='Opaque revision from continuity get')
        parser.set_defaults(handler=_command, command_name=f'client continuity {action}')
