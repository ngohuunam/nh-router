# ATOM: L2_domain/antigravity_surface_sync

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: nhctl antigravity
Tool: none
Test File: tests/atoms/test_L2_antigravity_surface_sync.py
Verified At: 2026-12-02
Passed: 2/2

## Contract
- Syncs Antigravity Desktop (`env.sh`, `launch-antigravity.cmd`, optional `.zshrc`/`.bashrc`/`.bash_profile` marker block), IDE (`settings.json`), and CLI (`~/.gemini/antigravity-cli/settings.json`).
- File-locked cross-process via `.sync.lock`; reports accurate `settings_changed` / `restart_required` via byte diff.
- Idempotent `apply_antigravity_sync`, safe `remove_antigravity_sync`, and `get_antigravity_sync_status`.
