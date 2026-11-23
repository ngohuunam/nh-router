# ATOM: L4b_http/http_agent_auth

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_agent_auth.py
Verified At: 2026-11-23 09:15

## 1. Trách Nhiệm Nguyên Tử
Xác thực `external_agent` độc lập (`require_agent_ctx`: hỗ trợ `NH_AGENT_TOKEN`/`NH_ADMIN_TOKEN` hoặc loopback same-origin, chặn proxy headers & namespace `X-Agent-Id` đặc quyền), cùng helper `wrap_routing_repo_call`, `parse_opt_args`, `run_sim_ro`, `run_commit_rw`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_AGENT_BLOCKED_HDRS`, `_RESERVED_AGENT_PFX`
- `wrap_routing_repo_call`, `parse_opt_args`, `require_agent_ctx`, `run_sim_ro`, `run_commit_rw`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 110` dòng (`Rule B1`), `Tx: none` (`Rule B6`).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_agent_auth.py`
- Passed: `3/3` PASS (`atom.py`: `112` lines)
