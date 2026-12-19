# ATOM: L2_domain/error_script_classifier

Status: IMPLEMENTED
Layer: L2_domain
Tx: owner
CLI: none
Tool: none
Test File: tests/atoms/test_L2_error_script_classifier.py
Verified At: 2026-12-16 19:55 Asia/Saigon
Passed: cụm hồi quy `200/200` (ngoại tuyến, gồm test atom và B1–B9/design; B10 loại khi đồng bộ version UI bắt buộc, chưa rollout)

## 1. Trách Nhiệm Nguyên Tử
Phân loại lỗi upstream thành các lớp (`5xx`, `429`, `turn_limit`, `4xx`, `timeout`, `stream_error`, `key_exhausted`), nhận riêng `403 client_not_allowed` là lỗi chính sách thuộc `4xx` theo bảng Error Script, nhận diện hết số dư/subscription quota/turn limit (`turn_limit_reached`), khử bí mật trong thông điệp lỗi (`sanitize_error_message`), đọc `key_generation` hiện hành và lưu đột biến credential/provider xuống SQLite (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `is_insufficient_funds`, `next_reset_ts`, `classify_upstream_failure`, `sanitize_error_message`, `read_live_key_generation`, `persist_script_mutations`, `persist_credential_success`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- HTTP `404/405` thuộc lớp `4xx` thông thường, không đặt `force_next_leg`; retry, đổi key, đổi leg hoặc dừng đều do Error Script quyết định.
- `openai_low_cache_paused` được xác nhận qua HTTP 429, lớp bọc 502 hoặc terminal SSE có cấu trúc. Giữ `error_class=429`, đặt `failure_kind` bằng mã chính xác để Error Script xử lý riêng.
- `allow_rc11(status_code, body)` guards the ordinary RC11 call. Exact loop after denial guards yields `upstream_route_loop`, raw status, `force_next_leg`. Only a recognized relay failure may retry on HTTP 400. Retain existing live pool mismatch cases.
- `Tx: owner`: sử dụng `sqlite_tx.transaction(db_path)` và `read_transaction(db_path)`.
- Chỉ cập nhật credential khớp `expected_key_generation`; xóa `known_secrets` trước khi lưu `last_error`.
- `persist_credential_success(..., *, refresh: bool = True)` xóa `last_error = ''` khi key đang `active` hoặc tự giải phóng cooldown đã hết hạn (`cooldown_until <= ts`) kèm `refresh_snapshot_from_db(db_path, force=True)` khi mở khóa cooldown, không đụng vào key cooldown chưa hết hạn.
- Từ 0.7.9: status HTTP 400..499 đã quan sát được ưu tiên hơn timeout/read exception phát sinh khi đọc body. Timeout chưa có status hoặc 5xx vẫn phân loại `timeout`. Regression end-to-end: `python.exe -m pytest -q tests/integration/test_stream_recovery_contract.py -k denial_status_survives`; synthetic 400/401/403/429, một dispatch, không content/sidecar/turn success. Chưa verify: upstream live hoặc rollout.
- HTTP `403` chứa `client_not_allowed` (không phân biệt hoa thường) đi nhánh `4xx`/`client_not_allowed` với `is_client_4xx=True`, không ép hành động trước `401/403 -> key_exhausted`. Bảng `4xx` hoặc custom rule quyết định; preset `standard` dừng và giữ status403. Giữ failure kind riêng để không tự tăng streak/phạt credential; chỉ mutation được cấu hình tường minh mới áp dụng. `401` và `500` không bị phân loại nhầm.
- Lỗi relay/pool nhất thời (`is_upstream_relay_pool_error(body_text)`) sau nhánh auth/429/turn_limit được phân loại thành `FailureClassification("5xx", "upstream_relay_error", code or 502, is_client_4xx=False)` trước nhánh client `4xx` để kịch bản `standard` tự retry/next_leg.

## 4. Kết Quả Kiểm Chứng
- `0.8.38`: HTTP403 `client_not_allowed` giữ `4xx`/failure kind, bỏ hành động ép. Cụm unit/contract RED9lỗi trước sửa; GREEN classifier/engine/custom-rules/rules/budget/outcome/unified-errors/404-405/B1–B9/design `200 passed,1 deselected in38.67s`. Chi tiết và giới hạn tại [INV-20261216-007](../../../../docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md).
- `0.8.34`: RED `29 failed, 50 deselected` sau khi hoàn thiện fixture; GREEN cụm classifier/engine/outcome/budget/integration `120 passed in 7.13s`. Xóa nhánh ép hành động `404/405`, giữ phân loại `4xx` thường. B1–B9 đạt trong cụm caller; B10 loại vì đồng bộ version chạm package/lockfile/UI docs. Chờ cây tích hợp sạch trước khi ghi APPROVED.
- Command: `python.exe -m pytest -v tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Historical result before continuity work was `7/7`.
