# ATOM: L0_foundation/time_lock_policy

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_time_lock_policy.py
Verified At: 2026-12-07 17:43 +07:00
Passed: 41/41

## 1. Trách Nhiệm Nguyên Tử
Validate and evaluate a daily time-lock hook with standard-library functions only.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `normalize_time_lock(hook: Mapping[str, Any]) -> dict[str, Any]`: return only normalized `mode` and `time_windows`; invalid input raises `ValueError`.
- `time_lock_allows(hook: Mapping[str, Any], at_utc: datetime | float | int | None = None) -> bool`: defensive normalization and UTC time evaluation; invalid input fails closed.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Mode defaults to `allow`, explicitly supplied values must be exactly `allow` or `block`.
- At least one window, numeric finite values only (booleans and numeric strings rejected), default offset `7`.
- Start in `[0, 24)`, end in `[0, 24]`, unequal endpoints; overnight supported. UTC offsets in `[-12, 14]`.
- Windows form a union; start inclusive and end exclusive. Fractional hours supported. Naive datetime means UTC.
- `allow` permits only inside union; `block` permits only outside. No input mutation or I/O.

## 4. Kết Quả Kiểm Chứng
- RED: import failed before implementation (`normalize_time_lock` missing).
- GREEN: `python -m pytest -q tests/atoms/test_L0_time_lock_policy.py tests/atoms/test_L1_repo_template_chains.py tests/atoms/test_L2_draft_hook_config.py tests/atoms/test_L2_draft_ops_chains.py tests/atoms/test_L4a_cli_routing_draft_chains.py`: `59 passed` in `34.97s`, including `41/41` policy cases; `atom.py` 70 lines.
- Covers union boundaries, overnight/fractional hours, offsets, end 24, both modes and fail-closed invalid input. Final architecture integration is owned by the lead; no live verification.
