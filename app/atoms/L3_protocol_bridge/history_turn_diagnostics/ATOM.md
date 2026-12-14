# ATOM: L3_protocol_bridge/history_turn_diagnostics

Status: IMPLEMENTED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_history_turn_diagnostics.py
Verified At: 2026-12-14 21:05 Asia/Saigon
Passed: `14/14` kiểm thử atom và `10/10` tích hợp ngoại tuyến. B1–B9 đạt. Chờ B10 trên cây UI sạch trước khi chuyển sang `APPROVED`.

## Trách nhiệm

Đo lịch sử `openai_responses` trong phạm vi một request. Ghi `NH_HISTORY_TURNS` ở `inbound` và `upstream_req` qua collector hiện có. Không thay đổi payload, giới hạn, thứ tự gửi hay ngân sách.

## Hợp đồng

`record_history_turns(payload, *, stage, baseline=None, known_turns=None)` trả về `HistoryMeasurement` bất biến hoặc `None` khi không có collector. Tái sử dụng số lượt inbound khi cấu trúc phân cụm trùng nhau. Chỉ giữ mã phân loại trong RAM, không lưu chuỗi đầu vào, định danh item hoặc hash của nội dung. Khi lịch sử đổi, đếm lại bằng `count_history_model_turns`.

`context` gồm phiên bản quy tắc, giai đoạn, `history_model_turns`, độ tin cậy và lý do thuộc tập hữu hạn. `observed` chỉ mô tả cấu trúc nhìn thấy. `estimated` áp dụng khi có nén, ranh giới mơ hồ hoặc item lạ. `unknown` với số lượt `null` khi thiếu lịch sử hoặc có tham chiếu ngoài. Lỗi đo không ảnh hưởng request và không ghi thông điệp exception.

## Kiểm chứng

`python -m pytest -q tests/atoms/test_L3_history_turn_diagnostics.py tests/integration/test_history_turn_diagnostics.py` kiểm tra cả ba chế độ gửi. [Bằng chứng và giới hạn](../../../../docs/backend/HISTORY-TURN-POOL.md#5-bàn-giao-bước-chỉ-đo--2026-12-14).
