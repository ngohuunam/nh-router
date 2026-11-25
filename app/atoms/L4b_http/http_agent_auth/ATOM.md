# ATOM: L4b_http/http_agent_auth

Status: APPROVED
Layer: L4b_http
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L4b_http_agent_auth.py
Verified At: 2026-11-25 09:26

## 1. Trách Nhiệm Nguyên Tử
Xác thực `external_agent` độc lập (`require_agent_ctx`: hỗ trợ `NH_AGENT_TOKEN`/`NH_ADMIN_TOKEN` hoặc loopback same-origin, từ chối header auth trùng lặp xung đột qua `_hdr`, chặn proxy headers & namespace `X-Agent-Id` đặc quyền, và ghi sự kiện chẩn đoán `NH_HTTP_CTRL_REJECTED` khi từ chối `401`/`403`), cùng helper `wrap_routing_repo_call`, `parse_opt_args`, `run_sim_ro`, `run_commit_rw`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `_AGENT_BLOCKED_HDRS`
- `wrap_routing_repo_call`, `parse_opt_args`, `require_agent_ctx`, `run_sim_ro`, `run_commit_rw`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `atom.py <= 120` dòng (`Rule B1`), `Tx: none` (`Rule B6`).
- Mọi từ chối `401`/`403` trong `require_agent_ctx` đều gọi `record_http_rejection(..., event_code="NH_HTTP_CTRL_REJECTED", source="http_agent_auth")`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L4b_http_agent_auth.py`
- Passed: `4/4` PASS (`atom.py`: `117` lines)
