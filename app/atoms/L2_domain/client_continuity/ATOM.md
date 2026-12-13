# ATOM: L2_domain/client_continuity

Status: APPROVED
Verified At: 2026-12-13
Passed: 21/21
Layer: L2_domain
Tx: owner
CLI: nhctl client continuity
Tool: none
Test File: tests/atoms/test_L2_client_continuity.py

## Contract

`get_continuity(conn, client_id, snapshot=None)` reports persisted revision, mode and sparse configured policy alongside the effective profile, source and derived time limits. `continuity_summaries(conn, snapshot=None)` reads all clients once. `preview_continuity(conn, client_id, body, snapshot=None)` evaluates a hypothetical replacement without writing. `save_continuity(db_path, client_id, body, store=None)` validates the same input and owns a serialized SQLite compare-and-set transaction, then refreshes the runtime snapshot when supplied.

`body` contains a mode (`inherit`, `enabled`, `disabled`), optional `configured_policy` object (only populated when enabled), and a revision string required for writes. Only the flat duration and dispatch fields are accepted. Environment provider/leg caps always apply. No credentials, client workspace data, routing revision writes, network calls or changes to a running budget.

## Errors and verification

Invalid fields fail before writing. Unknown client and stale revision map to 404 / 409. Failed publication reports the committed revision and previous runtime separately, permitting a re-save with the new revision. Offline views project the DB and mark runtime synchronization unknown.
