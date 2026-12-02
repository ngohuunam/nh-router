# ATOM: L2_domain/antigravity_surface_sync

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: nhctl antigravity
Tool: none
Test File: tests/atoms/test_L2_antigravity_surface_sync.py
Verified At: 2026-12-02
Passed: 9/9

## Contract
- Syncs Antigravity Desktop (`env.sh`, `launch-antigravity.cmd`, optional `.zshrc`/`.bashrc`/`.bash_profile` marker block), IDE (`settings.json`), and CLI (`~/.gemini/antigravity-cli/settings.json`).
- File-locked cross-process via `.sync.lock`; reports accurate `settings_changed` / `restart_required` via byte diff.
- Idempotent `apply_antigravity_sync`, safe `remove_antigravity_sync`, and `get_antigravity_sync_status`.
- Desktop overrides require resolver context `ANTIGRAVITY_RESOLVING_ENVIRONMENT=1` and HTTP 200 health; inherited managed overrides are scrubbed in child terminals. Shell values and rc source paths are quoted; Windows launcher uses process-local scope.
- Invalid JSONC remains byte-identical; only marker blocks are changed in existing shell rc files; user bytes (including trailing whitespace/newlines) are preserved.
- Verified: 2026-12-02, 10/10 atom tests and 9 applicable architecture guards pass (19 passed; B10 UI guard deselected because unrelated UI changes pre-existed). Windows regression runs isolated `cmd.exe` through the generated launcher, stubs only health, and launches a real Python child with `Start-Process`; native `sys.argv` confirms `--new-window`, a spaced path ending in `\\`, `--flag`, an empty argument, and `quoted value` arrive as five distinct arguments. Start-Process argument joining applies Windows CRT quoting, doubling backslash runs before embedded quotes and trailing runs before the closing quote.
- Not verified: native Antigravity GUI launch, actual macOS/Linux/zsh desktop resolver lifecycle, or real shell profile modification. No live profile or desktop process was touched.
