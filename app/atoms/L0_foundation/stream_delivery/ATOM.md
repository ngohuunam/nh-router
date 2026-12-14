# ATOM: L0_foundation/stream_delivery

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_stream_delivery.py
Verified At: 2026-12-14 07:47 Asia/Saigon
Passed: 8/8 (P09, ngoại tuyến)

`StreamDelivery.parse(mapping)` kiểm tra cùng một schema cho SQLite và cấu hình runtime. `as_dict()` tạo JSON độc lập, giữ phạm vi toàn cục khi vắng danh sách. `buffers(provider_id)` so khớp chính xác. Chỉ `buffered` nhận danh sách không rỗng, không trùng hay wildcard. Lỗi `ValueError` không in dữ liệu thô.
