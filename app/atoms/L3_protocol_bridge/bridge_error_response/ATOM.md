# ATOM: L3_protocol_bridge/bridge_error_response

Status: APPROVED
Layer: L3_protocol_bridge
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L3_bridge_error_response.py
Verified At: 2026-12-14 Asia/Saigon
Passed: `4/4` (P08, ngoại tuyến)

Emit one pre-commit bridge failure with existing wire diagnostics and shielded request logging. Normalize infrastructure errors for each protocol without returning provider internals.

P08: chuyển cờ `metadata_only` của hồ sơ stream vào bản ghi lỗi. Nội dung trả client độc lập với bản ghi SQLite.

Khi hết tuyến do `openai_low_cache_paused`, trả 429 theo giao thức client và `Retry-After` đã xác thực, kể cả khi chưa gửi attempt vì thời gian tạm dừng vẫn còn. Không chuyển tiếp nội dung lỗi hay header riêng của upstream.

Với 429 thường, chỉ chuyển tiếp `Retry-After` hợp lệ. `NH_UPSTREAM_RATE_LIMIT` ghi trạng thái gốc và trạng thái chuẩn hóa, mã lỗi, nguồn thời gian chờ, phạm vi, hành động và cờ `post_commit`. Không ghi message upstream vào sự kiện này. Bộ lọc header loại giá trị chứa secret đã biết hoặc khớp mẫu redaction ở cả nhánh thành công và nhánh lỗi.
