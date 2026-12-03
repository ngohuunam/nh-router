# INV-20261203-002 — CLI-1 lỗi JSON envelope nhưng nhánh SSE vẫn thành công

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261203-002` |
| **Ngày xảy ra / điều tra** | `2026-12-03T13:16:24.041Z–13:16:48.439Z` (`20:16:24–20:16:48 +07:00`); điều tra ngày 2026-12-03 |
| **Request chính** | `req-fae9f505023b4a06a28a9c9796839aee`; RL 9629; ATT 11689–11692; diagnostics 18855–18861 |
| **Chuỗi liên quan** | 16 requests cùng session có attempt CLI-1; xem sâu 10 request trước cùng leg, không có request sau cùng leg tại lúc truy vấn |
| **Session / Turn** | `d8489b6d-42c4-4bb8-a27f-4b0c21bb7729` / `turn_5_0deb6694` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-code-auditor`; `XING-2 → CLI-1 → CLI-1 → FAN-3`; `prov-cline` model `cline-pass/deepseek-v4.1-flash-1017` ở hai attempt lỗi |
| **Mã lỗi / Cảnh báo** | CLI-1: `502 / 5xx / missing_choices`; toàn request `200 recovered`; 5 WARNING, 4 response drift |
| **Phiên bản Router lúc xảy ra** | Routing snapshot 43; source đối chiếu 0.7.3. Chưa xác minh version tiến trình live lịch sử |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` (JSON envelope không khớp hợp đồng Chat Completions); `KEEP_WARNING`, failover đúng thiết kế. Không chứng minh lỗi chuyển đổi Chat→Responses |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request chính **thành công** sau 24.425s trên FAN-3. XING-2 bị gate vì provider đã hết lượt phiên, không phải cooldown của case 001. CLI-1 được gọi hai lần, cùng key fingerprint `942aa9550bebb359`, lần đầu retry và lần sau next_leg. Cả hai body có `data.choices` thay vì `choices` cấp ngoài nên parser báo `missing_choices`.

Phát hiện mới: cả 16 request có CLI-1 trong session chia thành **12 request client stream=true thành công tại CLI-1** và **4 request stream không được chỉ định có 8 attempt missing_choices, cuối cùng recovered tại FAN-3**. Bốn request lỗi là RL 9377, 9602, 9613, 9629. Các request stream có 12 tools, nhóm JSON có 60 tools; đây là tương quan trong mẫu, chưa phải chứng minh chỉ riêng stream gây khác biệt.

Không nên đổi endpoint/tắt CLI-1 toàn cục khi nhánh SSE đang hoạt động và cache gần 99%. Cần xác minh hợp đồng JSON riêng của gateway trước khi chọn adapter/config. Chưa sửa runtime trong phiên này.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-fae9f505023b4a06a28a9c9796839aee
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-fae9f505023b4a06a28a9c9796839aee
```

SQLite chỉ mở bằng `sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)`. Truy vấn request qua `JOIN request_attempts`, điều kiện `session_id='d8489b6d-42c4-4bb8-a27f-4b0c21bb7729' AND request_attempts.leg_id='CLI-1'`, thứ tự request ID; lấy 10 ID trước 9629 và tất cả ID sau có sẵn. Đọc `NH_WIRE_TRACE.stages.client_req.stream/tool_count`, timeline upstream, usage, prefix hash, key fingerprint và provider request IDs. Không chỉ lọc final leg vì sẽ mất các request recovered trên FAN-3.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### Request chính

| Attempt | Leg | Kết quả | Thời gian ms | Action |
|---|---|---|---:|---|
| 1 / ATT 11689 | XING-2 | gate: Provider hết lượt phiên (upstream chặn) | 0 | bỏ qua |
| 2 / ATT 11690 | CLI-1 | 502 missing_choices | 2243.263 | retry |
| 3 / ATT 11691 | CLI-1 | 502 missing_choices | 2634.435 | next_leg |
| 4 / ATT 11692 | FAN-3 | 200 | 19279.527 | thành công |

Hai attempt lỗi chiếm tổng **4877.698ms**; không phải toàn bộ overhead 5145.159ms so với attempt FAN-3 vì còn routing/setup. Provider IDs của CLI-1 lần lượt `xMwydsyUiDzuvdqbFvtZcZvhSmxGDMAZ` và `aEvHkyOjGScWCqYfHpMoFerGvqlWxKUI`.

Wire shape của hai response: top-level `data` mapping và `success` boolean; bên trong có `choices` (một phần tử mapping 4 keys), `id`, `model`, `object`, `generationId`, `usage`. **Shape chỉ giữ kiểu boolean, không giữ giá trị success; chưa chứng minh success=true hay nội dung message hoàn toàn hợp lệ.** Không có payload thô để chạy lại chính xác.

FAN-3: `input_tokens=215057`, `cached_tokens=206848` (**96.1829%**), output 108; provider ID `021796303790807f2db16a35fd4123502b4c452e33b37e4887ce2`; key fingerprint `a19affc57b4cddeb`, prefix `1cb8e136da817b284e9de0d85f85f764`. Client stream null, 60 tools, 425 items; upstream FAN-3 stream true, 423 items. Upstream timeline 74 events: created, in_progress, output_item.added, 68 function_call_arguments.delta, arguments.done, item.done, completed. Usage có, không anomaly; client nhận response JSON completed có function_call. Timeline này thuộc FAN-3, không phải CLI-1.

### 10 request trước có cùng session và attempt CLI-1

| RL | Final leg | Input / cached final | Cache final | Latency ms | Client stream |
|---|---|---|---:|---:|---|
| 9610 | CLI-1 | 189712 / 189056 | 99.65% | 5629.3 | true |
| 9611 | CLI-1 | 190449 / 189696 | 99.60% | 5361.7 | true |
| 9612 | CLI-1 | 190725 / 190336 | 99.80% | 14503.5 | true |
| 9613 | FAN-3 | 209172 / 200704 | 95.95% | 34911.2 | null |
| 9621 | CLI-1 | 191029 / 190720 | 99.84% | 5566.2 | true |
| 9623 | CLI-1 | 191947 / 190976 | 99.49% | 12683.8 | true |
| 9624 | CLI-1 | 193454 / 191872 | 99.18% | 7512.7 | true |
| 9625 | CLI-1 | 193804 / 193408 | 99.80% | 5366.4 | true |
| 9626 | CLI-1 | 194402 / 193792 | 99.69% | 10317.1 | true |
| 9627 | CLI-1 | 196141 / 194304 | 99.06% | 4637.6 | true |

Cùng snapshot 43, các attempt CLI-1 cùng fingerprint `942aa9550bebb359`. Nhóm final CLI-1 có prefix `252862226b75e23ed248cdc9d011f831`; FAN-3 có prefix khác như trên. Không có prefix đo riêng cho attempt CLI-1 thất bại để kết luận prompt giống hoàn toàn. Không có usage đã parse trên attempt lỗi nên không biết cache/chi phí của hai lần gọi đó.

SSE CLI-1 thành công lân cận có 304–1354 events trong mẫu, các nhóm role/thinking_delta/text_delta/tool_call_delta, finish:tool_calls hoặc finish:stop, rồi [DONE]; has_usage=true, không anomaly. Toàn 12 request SSE thành công gồm RL 9604,9607,9609,9610,9611,9612,9621,9623,9624,9625,9626,9627.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- `D:/Code/protocol-bridge/src/protocol_bridge/openai_chat.py:228`: `response_to_ir()` đọc response JSON; dòng 243 `choices = body.get("choices")`, dòng 244–247 từ chối thiếu/non-list/rỗng. Body có data.choices chưa đi qua bước này, nên lỗi xảy ra trước mapping CanonicalResponse sang Responses.
- `D:/Code/protocol-bridge/src/protocol_bridge/stream_openai.py:198`: SSE parser đọc choices trong từng chunk và delta; không dùng parser response JSON trên. Không suy ra wrapper SSE từ wrapper JSON.
- `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py:430`: tap vẫn parse/observe, rồi chuyển dòng gốc; replay phát canonical events. `tap_mode` chọn cách phát SSE, không bóc envelope JSON trước `response_to_ir()`. Bật/tắt tap không sửa missing_choices JSON.
- Cả tap false/true cần được giữ nguyên cho SSE chuẩn nếu có bản vá envelope JSON; không ép mọi client stream=true để né lỗi, vì đó là thay hợp đồng client. Các nguồn stream/shield/observer và probe hai mode đã đối chiếu ở INV-20261203-001; case mới không nhận stream CLI-1 ở hai attempt lỗi nên không có sequence/shield event để kiểm trực tiếp.
- Tài liệu chính chủ `D:/Code/protocol-bridge/docs/vendor-official/openai/migrate-to-responses.md:239` mô tả Chat completion với choices cấp ngoài; wrapper gateway không phải một bước chuyển đổi chuẩn. Parser đang từ chối đúng hợp đồng chuẩn; chưa đủ chứng cứ để gọi đó là bug bridge hay xác định endpoint harness nội bộ.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định cần sửa/tránh | Sự thật |
|---|---|
| Toàn request bị 502 | Chỉ CLI-1 attempts bị lỗi; final FAN-3 200 recovered |
| CLI-1 luôn trả wrapper / provider này hỏng hoàn toàn | 12 lượt SSE cùng session/key thành công; 4 lượt JSON có wrapper |
| Log chứng minh success=true | Log chỉ giữ kiểu bool, không giá trị |
| Đây chắc chắn endpoint riêng cho harness | Chưa có tài liệu gateway/response thô để chốt; còn là giả thuyết |
| Retry đổi key gây lỗi cache | Hai attempt cùng fingerprint; cache trên failed attempts không biết; final FAN-3 cache 96.18% |
| Chuyển Chat→Responses làm mất choices | Parser nhận body có choices lồng trong data trước bước chuyển đổi |
| Wire ok=true cho phép bỏ warning | Final trace là leg recovered; không phủ nhận 4 response-drift diagnostics ở hai attempt CLI-1 |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** kiểm hợp đồng non-stream JSON của `prov-cline`, endpoint/config đã dùng và hai provider IDs ở trên; bảo toàn nhánh SSE đang thành công. Nếu có endpoint chuẩn riêng, cấu hình provider/leg tương ứng sau khi kiểm cả JSON/SSE. Nếu wrapper bắt buộc, bổ sung adapter envelope có điều kiện ở ranh giới tích hợp provider trước parser chuẩn, do router truyền cấu hình hoặc bridge nhận capability theo thiết kế đã duyệt. Chưa chọn repo triển khai chỉ dựa trên shape; không bóc data toàn cục. Chỉ đọc response không thay prompt/prefix/key; đổi endpoint/provider cần đo lại cache; cả tap mode cần regression SSE.

**Tùy chọn tối ưu:** sau khi có hợp đồng xác nhận, hỗ trợ envelope với success/error validation, giữ usage/model/id/tool calls, lỗi thật vẫn lỗi. Chọn vị trí code dựa vào lớp I/O `app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py` và JSON parser bridge nêu trên; tránh đưa vendor envelope vào routing policy. Chưa sửa source trong phiên này. Không hứa chỉ bóc wrapper sẽ chữa được toàn bộ payload vì chưa xem các keys bên trong choices.

**Giữ nguyên theo thiết kế:** giữ `retry(1)` cùng key rồi next_leg cho 5xx hợp lệ, không cooldown sớm/tắt CLI-1 toàn cục và không tắt warnings; SSE standard giữ parser/emitter/shield/observer và tap mode như hiện tại. Cách này bảo toàn cache trên nhánh đang thành công, áp dụng cả tap/replay.

Đã thực hiện CLI trace/diagnostics và SQL mode=ro, đo chuỗi session, đối chiếu tiền lệ và code/tài liệu đã đọc trong cuộc điều tra; lưu hồ sơ và cập nhật INDEX/SPEC/CHANGELOG. Không gọi provider live, không giải mã credential, không sửa config/source/DB. Chỉ tài liệu nên không bump version. Kiểm tra P7 `python -m pytest -q tests/test_design_spec.py`: **15 passed in 1.29s**. `git diff --check` không có lỗi whitespace, chỉ cảnh báo chuẩn hóa LF→CRLF của INDEX. Kết quả kiểm tra tài liệu không chứng minh đã vá upstream.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

Mở bug khi response Chat chuẩn có choices cấp ngoài vẫn bị từ chối, hoặc normalization được xác nhận hỗ trợ nhưng làm mất usage/tool calls/errors. Nếu wrapper tái xuất hiện trên SSE, phải điều tra riêng từng frame ở hai tap mode. Dừng trước probe tốn phí, DB malformed/không mở được read-only hoặc secret chưa redaction. Không gặp điều kiện dừng trong phiên này.

### Cập nhật sau điều tra — bản vá source `0.7.4`

Theo yêu cầu tiếp theo của người dùng, đã bổ sung nhánh compatibility tách riêng trong `protocol-bridge` bằng capability mặc định tắt `chat_response_envelope="none"`; chỉ `data` mới xem xét unwrap JSON, chỉ khi `success is True`, không lỗi, choices/message hợp lệ. Parser chuẩn vẫn xử lý top-level choices; không đổi request/SSE/tap/shield. Router đọc usage trong envelope đã xác thực để giữ billing/cache. Có comment tại cả hai điểm rẽ nhánh và helper riêng không hardcode provider. [Hợp đồng, kiểm chứng và cách bật/tắt](../../backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

Kiểm chứng: bridge `204 passed`, Mock Lab `46/46`, Client Simulator `23/23`; router targeted `101 passed, 1 deselected` (B10), UI `213/213` và build Web/native `0.7.4`. Chưa bật capability trên DB live, chưa restart daemon và chưa gửi canary đến gateway. Shape lịch sử thiếu giá trị `success` nên chưa chứng minh envelope thật đáp ứng đầy đủ điều kiện compatibility.

## 8. Chưa làm / Chưa verify

Chưa có response thô, success value, các key/message thực tế trong choices; chưa xác minh contract/provider harness và endpoint thay thế. Không có request sau cùng leg tại snapshot query để đủ +5..10; đã lấy 10 request trước và toàn 16 request hiện có. Chưa biết usage/billing trên hai attempt lỗi; chưa chứng minh stream flag là biến duy nhất (tool count cũng khác). Tại thời điểm điều tra ban đầu chưa gọi live, đổi endpoint, bóc wrapper, ép stream hoặc vá source. Bản vá source tiếp theo được ghi riêng ở §6; chưa bật live hoặc xác minh gateway thật. Không có nhu cầu bật/tắt tap trên traffic thật vì lỗi JSON xảy ra trước SSE. Không coi final recovered/96.18% cache là chứng cứ CLI-1 đã sửa.
