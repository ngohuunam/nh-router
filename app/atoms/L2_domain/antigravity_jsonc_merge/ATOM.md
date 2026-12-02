# ATOM: L2_domain/antigravity_jsonc_merge

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_antigravity_jsonc_merge.py
Verified At: 2026-12-02
Passed: 5/5

## Contract
- Parses VS Code / Antigravity JSONC (`//`, `/* */`, trailing commas) without stripping inside string literals.
- Non-destructively merges/unmerges Antigravity IDE (`jetski.cloudCodeUrl`, `codeiumDev.languageServerEnv`, `codeiumDev.disableOneLS`) and CLI (`customModelsConfig.customModels`), preserving user `GEMINI_API_KEY` and non-loopback `GOOGLE_GEMINI_BASE_URL`.
- CLI ownership requires the exact configured router endpoint prefix; loopback host alone is never ownership. Unmerge without an endpoint preserves all CLI entries.
- Atomic write with `.nh-router.bak` first-time backup and byte-diff change detection (`settings_changed`).
