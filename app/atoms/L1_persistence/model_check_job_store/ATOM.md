# ATOM: L1_persistence/model_check_job_store

Status: APPROVED
Layer: L1_persistence
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L1_model_check_job_store.py
Verified At: 2026-12-22

## 1. Trách nhiệm
Store RAM có lock cho preview/job diagnostics: ownership `(principal, actor_id)`, TTL, revision đơn điệu, admission quota và start idempotent. Process restart làm mất dữ liệu; không dùng DB.

## 2. Hợp đồng
- `ModelCheckJobStore(clock=..., preview_ttl_s=60, terminal_ttl_s=1800, max_active_jobs=4, max_terminal_jobs=20)`.
- `create_preview(owner, payload, current_revision=None) -> PreviewRecord` lưu bản sao sâu bất biến; từ chối field bí mật.
- `get_preview`, `start_job`, `get_job`, `list_jobs`, `mark_running`, `cancel_job`, `finish_job` kiểm tra owner trước khi trả dữ liệu.
- Một preview chỉ tạo một job; retry cùng owner/preview/`client_run_id` trả cùng job. Một owner một job active; giới hạn active toàn process. Active không bị evict.
- `StoreNotFound`, `StoreGone`, `StoreConflict`, `StoreQuotaExceeded`, `StoreForbidden` phân biệt kết quả an toàn cho adapter.

## 3. Bất biến
- Preview TTL 60s; terminal job TTL 30 phút. TTL tính bằng đồng hồ inject được.
- Revision tăng ở mọi chuyển trạng thái; trả immutable snapshot, không lộ dict nội bộ.
- Giới hạn terminal là hard cap: nếu còn terminal chưa hết TTL thì từ chối start; không evict active hay terminal còn hạn.
- Không lưu secret, token, ciphertext, header xác thực hay raw request/response.
- Store không điều phối task, không gọi mạng/DB, không import L2 planner.

## 4. Kiểm chứng
- Passed: `11/11`
- Fake clock bao TTL/stale; thread race bao atomic start/idempotency; completion không ghi đè cancellation đã nhận.
- Ownership, cancellation transitions, active/terminal quota và secret guard được kiểm tra tại `tests/atoms/test_L1_model_check_job_store.py`.
