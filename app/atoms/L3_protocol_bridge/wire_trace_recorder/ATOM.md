# ATOM: L3_protocol_bridge/wire_trace_recorder

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_wire_trace_recorder.py
Verified At: 2026-12-15 10:15 Asia/Saigon
Passed: `7/7` (0.8.16, ngoại tuyến, chưa triển khai)

## 1. Trách Nhiệm Nguyên Tử
Xây dựng bản tóm tắt cấu trúc wire 4 chặng Zero-Content (`Client Req` -> `Upstream Req` -> `Upstream Res/SSE` -> `Client Res/SSE`) thông qua `protocol_bridge.summarize_protocol_wire()` và `StreamWireObserver.to_summary()` (đính kèm `stage3["error_wire_shape"]` khi `up_stream` đi kèm `error_wire_shape` hậu-byte mà không làm sai lệch `ok`, và ghi `stage4["kind"] = "stream_tap_passthrough"` khi `tap_mode=True` `cl_stream is None` nhưng `stream_started=True`), phân loại chính xác nguồn/chặng lỗi (`classify_error_stage`, tách riêng `upstream_turn_limit` & `routing_turn_limit`), ẩn danh bí mật đa tầng, và ghi `NH_WIRE_TRACE` (`INFO`, TTL 7 ngày) hoặc `NH_WIRE_ANOMALY` (`WARNING`, giữ 60 ngày) vào `RequestEventCollector` để `ShieldedLogFlusher` lưu xuống `diagnostic_events`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `classify_error_stage(*, outcome_category, status_code, error_class="", attempts=(), stream_started=False) -> dict[str, str]`
  - `build_wire_trace_payload(...) -> dict[str, Any]`
  - `record_wire_trace_event(...) -> dict[str, Any]`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Khi router trả 502 cho lỗi 5xx trước commit, `upstream_res.status_code` và nhãn HTTP phản ánh mã lỗi từ lần gọi upstream cuối có bằng chứng HTTP. `client_res.status_code` giữ mã trả client. Không dùng mã của gate hoặc lần gọi trước đó.
- `504` với `error_code=buffer_time_limit` ở attempt gọi cuối ghi `error_stage.code=buffer_time_limit`, `source=router_buffer` trước nhánh timeout chung, kể cả khi đã quan sát frame. Giữ phân loại timeout upstream thật, disconnect và kết quả phục hồi.
- Tuyệt đối Zero-Content: không lưu prompt, completion, reasoning, tool arguments, chữ ký, raw headers hoặc secret; mọi dữ liệu trước khi đưa vào event đều đi qua `redact_nested_secrets()`.
- JSON lỗi (`status_code >= 400`) không bị ép chạy response container check tránh báo nhầm `NH_WIRE_ANOMALY` ở trường hợp lỗi HTTP bình thường như `504 ReadTimeout`; `NH_WIRE_ANOMALY` chỉ kích hoạt khi có bất thường schema hoặc lỗi vòng đời/Self-Heal SSE (`anomalies` hoặc `healed_frames > 0`).
- Nếu không có active `RequestEventCollector` trong `contextvars`, `record_wire_trace_event()` vẫn trả về payload đã ẩn danh an toàn mà không ném ngoại lệ.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_wire_trace_recorder.py tests/atoms/test_arch_guard.py -k "not b10 and not b5"`
- Passed: `5/5` (`test_L3_wire_trace_recorder.py`) PASS (`2026-11-27`, `atom.py` `246` dòng `<= 250`)
