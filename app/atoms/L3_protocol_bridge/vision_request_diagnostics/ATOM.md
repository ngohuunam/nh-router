# ATOM: L3_protocol_bridge/vision_request_diagnostics

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_vision_request_diagnostics.py
Verified At: 2026-12-11 14:47 +07:00

## 1. Trách Nhiệm Nguyên Tử

Ghi telemetry VISION zero-content theo stage vào collector hiện tại; liên kết request/attempt và ngân sách context đã cấu hình để debug ảnh lớn, ảnh trong lịch sử và mất metadata qua translation.

## 2. Hợp Đồng Đầu Vào / Đầu Ra

- `record_vision_request(payload: Mapping[str, Any], *, stage: str, protocol: str, leg: Any = None, profile: Any = None) -> bool`.
- `NH_VISION_REQUEST_METADATA`, INFO, category `vision_request`, `context_json` JSON tối đa 4096 bytes; lỗi đo metadata phát `NH_VISION_METADATA_UNAVAILABLE` với thông điệp cố định, không làm hỏng request.
- Stage `client_req` trước translation và `upstream_req` sau translation tại `prepare_attempt_wire`; đây là snapshot chuẩn bị request, không xác nhận network dispatch/receipt. RC11 recovery có thể thay payload sau snapshot.
- Cả hai stage vẫn ghi khi profile VISION nhưng upstream đã mất toàn bộ ảnh. Không collector thì no-op trước mọi scan.
- Ghi allow_context_up_to/max_context/allow_output_up_to, requested output và routing estimate hiện có. Chỉ catalog metadata, không xác thực giới hạn vendor.
- Hai scenario `image_tokens_reference_low/high` dùng công thức tham chiếu legacy OpenAI 85/170, resize down-only; không phải token thực, khoảng tin cậy hay công thức gpt-6.1-sol. `input_tokens=null`; usage thực đọc từ request/attempt khi upstream có trả usage.

## 3. Bất Biến & Các Trường Hợp Lỗi

- Không log ảnh, base64, URL, file_id, text, tool args, arbitrary MIME/detail/role/protocol labels hay exception text.
- Không tải URL, mở file, giải mã toàn ảnh, sửa payload/headers, retry, gate, key hoặc sidecar/cache identity.
- Bounded scan và 3 mẫu ảnh; `scan_truncated`, unknown counters không được hiểu thành số 0 thực tế.
- Đếm thiếu do giới hạn được ghi INFO kèm cờ; warning đo metadata chỉ dùng thông điệp cố định. Không nâng cảnh báo context chỉ từ heuristic.

## 4. Kết Quả Kiểm Chứng

- RED trước implementation: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L3_vision_request_diagnostics.py` => collection error `ImportError: cannot import name 'record_vision_request'`, sau đó FAIL các case tích hợp khi `prepare_attempt_wire`/`adapt_inbound_request` chưa gọi telemetry.
- GREEN focused: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L3_vision_request_diagnostics.py tests/atoms/test_L0_vision_image_probe.py tests/atoms/test_L0_vision_payload_metrics.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L3_inbound_adapter.py tests/atoms/test_L3_log_event_codec.py` -> lần đầu **121 passed in 4.98s**, đo lại cuối phiên **132 passed in 2.67s**, exit 0 (số test tăng do các atom L0 nhận thêm case sau lần đo đầu; đây là số hiện hành).
- GREEN integration: `tests/integration/test_vision_metadata_contract.py` (+3 file atom VISION) -> lần đầu **109 passed in 4.58s**, đo lại cuối phiên **109 passed in 3.18s**, exit 0. Phủ tap/replay × live/buffered, 2 attempt giữ identity, `[1+2*attempts]` sự kiện, stage `inbound`/`client_req`/`upstream_req`, gate `503` vẫn ghi `inbound`, SQLite roundtrip, không lộ `image_url`/`call_id`, mỗi context <= 4096 bytes.
- GREEN caller + architecture: `127 passed, 1 deselected in 66.87s`; B10 loại vì `ui/` dirty có sẵn, không làm yếu guard.
- Passed: 12/12
- `atom.py` 73 dòng, <= 140 cột, header 4 dòng, import sibling L0 hợp lệ theo DAG.
- Chưa verify: runtime live, vendor tokenization, ảnh URL/file_id (không fetch), RC11 payload sau recovery, DB live.
