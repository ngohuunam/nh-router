# JSON gateway `chat_response_envelope` compatibility (`v0.7.4`)

**Ngày:** 2026-12-03

**Phạm vi:** router `nh-router` và gói editable `D:\Code\protocol-bridge`

**Trạng thái:** đã triển khai trong source; chưa bật trên catalog live và chưa restart daemon đang chạy.

## 1. Vấn đề và mục tiêu

Một số phản hồi non-stream của gateway có dạng ngoài hợp đồng Chat Completions chuẩn:

```json
{"success": true, "data": {"choices": [...], "usage": {...}}}
```

Parser chuẩn của `protocol-bridge` yêu cầu `choices` ở cấp ngoài. Vì vậy adapter chỉ được phép bật theo capability của đúng leg/provider đã xác minh; không unwrap toàn cục, không đổi request, không đổi routing policy và không dùng nhánh này cho SSE.

Mục tiêu của bản vá là giữ parser chuẩn mặc định, cho phép gateway đã xác minh đi qua cùng pipeline chuyển đổi, và lấy usage/cache từ object `data` sau khi SDK đã xác thực envelope để accounting không bị ghi thành 0.

## 2. Hợp đồng capability

- Key: `protocol_capabilities.chat_response_envelope`.
- Giá trị duy nhất: `"none"` (mặc định) hoặc `"data"`.
- Capability được resolve theo lớp provider → leg → model; leg cụ thể có thể override provider. Các leg khác không bị ảnh hưởng.
- Chỉ unwrap khi tất cả điều kiện sau đúng:
  1. upstream protocol là `openai`;
  2. capability hiệu lực là `data`;
  3. response không có top-level `choices`;
  4. SDK helper xác nhận `success is True`, không có lỗi outer/inner, `data` là object, `data.choices` là list không rỗng và từng choice có `message` là object.
- Body gốc không bị mutate. Nếu bất kỳ điều kiện nào sai, parser chuẩn tiếp tục từ body gốc và trả lỗi `missing_choices`/lỗi schema phù hợp.
- `stream_openai` và toàn bộ SSE path không dùng capability này. `tap_mode`, replay, pre-commit shield và sequence observer giữ nguyên.

## 3. Accounting và bất biến cache

`translate_non_stream_response()` vẫn nhận response đã dịch như trước, nhưng khi capability `data` đã được SDK xác thực, `extract_canonical_usage()` đọc `raw_body["data"]`. Do đó `input_tokens`, `cached_tokens`, `output_tokens` và `total_tokens` được giữ đúng theo usage trong envelope. Response chuẩn đọc usage ở top-level như cũ.

Bản vá không đổi payload request, prefix fingerprint, `(leg_id, cred_id)`, retry/error script, endpoint, SSE frames hoặc wire warning. Wire trace vẫn mô tả body upstream thô; envelope được chấp nhận qua compatibility vẫn có thể mang `missing_choices_container` trong kiểm tra schema chuẩn. Đây là drift ngoài chuẩn được giữ lại, không phải chứng cứ dịch thất bại. Không được dùng adapter này để che `WARNING`, `response_drift`, lỗi upstream hay thay đổi cache identity.

## 4. Cấu hình an toàn

Đọc cấu hình hiện tại trước khi sửa; CLI update thay thế JSON capability của leg nên phải truyền lại toàn bộ object đã muốn giữ.

Ví dụ bật riêng cho một leg sau khi đã xác minh gateway:

```powershell
C:\Python314\python.exe -m app.cli --json leg update CLI-1 `
  --protocol-caps-json '{"chat_response_envelope":"data"}'
```

Kiểm tra:

```powershell
C:\Python314\python.exe -m app.cli --json leg list
```

Rollback về mặc định:

```powershell
C:\Python314\python.exe -m app.cli --json leg update CLI-1 --protocol-caps-json '{}'
```

Các lệnh trên ghi catalog qua transaction và yêu cầu daemon reload/restart theo cơ chế hiện có. Phiên này **không** chạy update trên DB live và **không** restart daemon; tiến trình đang chạy vẫn dùng snapshot/code đã nạp trước đó. Tiến trình cũ cần được khởi động lại để nạp SDK/code mới trước khi bật capability trong catalog. Snapshot reload đơn thuần không thay các module Python đã import. Phiên này hoàn tất source và kiểm thử cô lập; nghiệm thu traffic gateway thật vẫn để ngỏ.

## 5. Kiểm chứng

### Router

- Regression mới `tests/atoms/test_L3_chat_response_envelope.py`: 11 test function/cases, gồm cả 4 protocol client, usage/cache, immutability, default-off, isolation giữa leg, invalid `success`, và persistence CLI trên DB tạm.
- Targeted router suite cùng stream/bridge/attempt/architecture/design checks: **101 passed, 1 deselected** (`test_b10_ui_untouched`), exit `0`.
- UI source không thay đổi; `npm run build` thành công và Vitest **213/213 PASS**; artifact `ui/dist/` chứa version `0.7.4`.
- Native flying-logs `cargo build --release` thành công với version `0.7.4`.

### Protocol bridge

Bản vá ở `D:\Code\protocol-bridge` giữ nhánh helper JSON riêng, capability validation chặt và diagnostic DEBUG `chat_response_envelope_unwrapped` không ghi raw wire body. Kết quả trên source cuối:

- Full pytest: **204 passed** trong 100.03s, không skip/fail.
- Envelope contracts + AST: **31 passed** (21 contract mới + 10 guard).
- Mock Lab: **46/46**, **295/295 assertions**, **22/22 negative cases**.
- Client Simulator: **23/23**, **252/252 assertions**, **151 hops**.
- Mypy Python 3.10: **0 issues**, 18 source files.
- Official docs: **43/43**; integrity self-tests: **12/12**.
- `git diff --check` của cả hai repo: không có lỗi whitespace, chỉ cảnh báo chuẩn hóa line ending.

## 6. Rollback và điều kiện dừng

- Rollback capability về `{}` trước; không cần đổi code để tắt adapter.
- Dừng và giữ warning nếu gateway trả `success` khác `True`, có lỗi, thiếu `message`, hoặc SSE bắt đầu dùng wrapper này.
- Dừng nếu full mock lab/client simulator hoặc integrity check thất bại; không gọi upstream trả phí để “thử lại”.
- Nếu response chuẩn có top-level `choices` bị ảnh hưởng, coi đó là regression nghiêm trọng: capability không được phép unwrap body chuẩn.
- Sau khi bật live cần restart/reload daemon đúng quy trình, chạy một request canary không chứa secret trong log, kiểm tra usage/cache và giữ nguyên tap false/true regression trước khi mở rộng sang leg khác.

## 7. Liên kết bằng chứng

- Điều tra nguồn: [`INV-20261203-002`](../investigations/cases/INV-20261203-002-cli1-json-envelope-missing-choices.md).
- Regression router: [`tests/atoms/test_L3_chat_response_envelope.py`](../../tests/atoms/test_L3_chat_response_envelope.py).
- Atom accounting: [`stream_sse_consumer/ATOM.md`](../../app/atoms/L3_protocol_bridge/stream_sse_consumer/ATOM.md).
- Tài liệu chính chủ đã đối chiếu trong `protocol-bridge/docs/vendor-official/openai/`; hợp đồng Chat chuẩn vẫn là top-level `choices`.
