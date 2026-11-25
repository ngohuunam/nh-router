# ATOM: L3_protocol_bridge/outbound_probe_and_pin

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_outbound_probe_and_pin.py
Verified At: 2026-11-25 21:15

## 1. Trách Nhiệm Nguyên Tử
Dựng request probe `/models` & `balance_api_path`, trích xuất danh sách model và số dư hữu hạn (`math.isfinite`), cùng cơ chế ghim IP chống DNS-rebinding TOCTOU (`prepare_pinned_target`, `build_pinned_request_args`, gắn `Connection: close` khi ghim HTTPS với `sni_hostname` để chặn `httpcore` gộp socket keep-alive khác SNI).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `PinnedOutboundTarget`, `MAX_PROBE_BYTES`, `validate_probe_timeout`, `probe_target_sync`
- `build_probe_request`, `extract_probe_models`, `resolve_balance_probe_target`, `extract_balance_vnd`, `prepare_pinned_target`, `build_pinned_request_args`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `extract_balance_vnd` bỏ qua `bool`, `NaN`, và `Inf`.
- `resolve_balance_probe_target` chỉ chuyển tiếp auth headers khi cùng `(scheme, netloc)` với `base_url`.

- `build_probe_request` tách đúng hậu tố endpoint đầy đủ (`/chat/completions`, `/messages`, `/responses`, `/models/{m}:generateContent`) về `/models` khi dựng URL probe.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_outbound_probe_and_pin.py`
- Passed: `5/5` PASS (`2026-11-25 21:15`, `atom.py`: `234` lines)
