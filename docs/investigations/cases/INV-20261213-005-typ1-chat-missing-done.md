# INV-20261213-005 — TYP-1 có `finish_reason=stop` nhưng thiếu `[DONE]` ở đầu vào Chat SSE

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261213-005` |
| **Ngày xảy ra / điều tra** | `2026-12-13T15:45:01.192Z` đến `15:45:02.233Z` theo diagnostics, tức `22:45:01.192–22:45:02.233` giờ Việt Nam. Điều tra cùng ngày |
| **Request chính** | `req-19c20eadea584bfba366339df4e546ab` · `trc-19c20eadea584bfba366339df4e546ab` · RL 42949 · ATT 53680 · diagnostics 121147–121152 |
| **Chuỗi liên quan** | Cùng phiên RL 42939, 42941, 42949. Đối chứng khác phiên RL 42895, 42929, 42942, 43025–43028 và 43045–43047. Chốt ở RL 43050 |
| **Session / Turn** | `9dbc8049c3915782891edf203153317c` (từ `prefix_fingerprint`) / `turn_1_6fb1e83c` |
| **Client / Template / Leg / Provider** | `cli-hermes-isb` / `tpl-free-text` / `TYP-1` / `prov-opentyphoon-free` · `typhoon-v2.5-30b-a3b-instruct` · `TEXT_TOOL` · Chat → Chat |
| **Mã lỗi / Cảnh báo** | `502 stream_error` · `WARNING` · `wire_trace` / `NH_WIRE_ANOMALY` / `missing_done_sentinel` · `stream_drift` / `sse_unknown_delta_keys` · `NH_STREAM_BURST_COOLDOWN` |
| **Phiên bản Router lúc xảy ra** | `NH_SYS_STARTUP` gần nhất trước sự cố ghi `0.8.1` lúc `11:58:41.334Z`, cấu hình routing `90`. Chưa đối chiếu PID. Kiểm tra offline trên worktree `0.8.4` và `protocol-bridge` editable `4d97ddd` |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` tại đầu vào SSE quan sát được + `EXPECTED_ROUTING_BEHAVIOR` sau commit. `KEEP_WARNING` |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Router nhận 4 frame có text và 1 frame `finish:stop`. Khi luồng kết thúc, parser Chat vẫn chưa nhận diện `data: [DONE]`. Router đã mở luồng từ frame đầu, ghi `Upstream stream truncated before completion` và dừng sau 1 attempt. `502` là kết quả cuối router ghi lại. Không có bằng chứng về HTTP 502 ngay từ headers hoặc việc Hermes đã nhận đủ nội dung.

Tới RL 43050, cả 7 lượt SSE kết thúc ở TYP-1 đều thiếu `[DONE]` trên 5 phiên. Cả 496 lượt JSON kết thúc ở leg này đều trả 200. Nếu cần giữ model, ưu tiên `stream=false` cho Hermes. Nếu cần SSE và chấp nhận đổi model, có đối chứng thành công trên AGN-1. Chưa xác định đoạn nào giữa nhà cung cấp và parser làm thiếu marker.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy từ thư mục gốc `nh-router` để đọc log đã lưu. Điều kiện `id<=43050` cố định mốc thống kê.

```powershell
$rid = 'req-19c20eadea584bfba366339df4e546ab'
C:\Python314\python.exe -m app.cli --json logs trace $rid
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id $rid
@'
import sqlite3
from app.config import get_settings
c = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
w = """WITH w AS (
 SELECT r.*, json_extract(d.wire_shape_json,'$.mode') AS mode,
 json_extract(d.wire_shape_json,'$.stages.upstream_res.timeline') AS upstream,
 json_extract(d.wire_shape_json,'$.stages.client_res.timeline') AS downstream,
 json_extract(d.wire_shape_json,'$.stages.upstream_res.terminal_seen') AS terminal,
 d.wire_shape_json LIKE '%missing_done_sentinel%' AS missing
 FROM request_logs r JOIN diagnostic_events d ON d.request_log_id=r.id
 WHERE r.id<=43050 AND d.event_code IN ('NH_WIRE_TRACE','NH_WIRE_ANOMALY')
 AND r.leg_id='TYP-1' AND r.provider_id='prov-opentyphoon-free') """
for row in c.execute(w + '''SELECT client_id,mode,status_code,count(*),count(distinct session_id),sum(missing)
 FROM w GROUP BY 1,2,3'''):
    print(row)
for row in c.execute(w + '''SELECT id,session_id,turn_id,prior_session_turns,prefix_hash,key_masked,
 provider_request_id,round(latency_ms,1),round(100.0*cached_tokens/nullif(input_tokens,0),2),
 mode,status_code,terminal,upstream,downstream FROM w
 WHERE session_id=(SELECT session_id FROM w WHERE id=42949)
 OR id IN (SELECT id FROM w WHERE id<42949 ORDER BY id DESC LIMIT 10)
 OR id IN (SELECT id FROM w WHERE id>42949 ORDER BY id LIMIT 10)
 OR id IN (42895,43025,43045) ORDER BY id'''):
    print(row)
c.close()
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Timeline của RL 42949 theo giờ Việt Nam

| Mốc | Quan sát |
|---|---|
| 22:45:01.192 | `NH_REQUEST_DEADLINE_STARTED`, `deadline_remaining_ms=null`. Một message user, không khai báo tool, hai chặng request đều hợp lệ |
| 22:45:02.155 | `choices[0].delta` có `provider_specific_fields=null`, `content=str(len=2)`, `tool_calls=null`. Parser ghi warning trước khi shield mở 3 ms |
| 22:45:02.158 | `tap_mode=true`, `non_holdable`, 0 frame giữ lại, 1 chunk 491 B được xả. Byte upstream đầu ở 964 ms, nội dung đầu ở 967 ms theo đồng hồ continuity |
| 22:45:02.229 | `burst_count=5`, cooldown 180 s. `live`, `post_commit_failure`, elapsed 1.039 ms, `semantic_committed=true`, `tool_committed=false`, `completed=true`, `retry_count=0`, không ghi disconnect |
| 22:45:02.233 | Wire ghi `upstream_mid_stream`, `terminal_seen=false`, `has_usage=false`, `healed_frames=0`. Tap tóm tắt 5 frame, không có timeline client riêng |

ATT mất 1.013,7 ms, RL mất 1.023,7 ms. Mốc bắt đầu của các phép đo khác nhau. `warnings_count=1` ở ATT ứng với cảnh báo delta. RL có 3 WARNING gồm delta, cooldown và Wire, trong đó `drift_count=2`. Hai dòng cùng mã ở log JSONL do parser và router ghi lại, cùng attempt `a1`.

### 3.2. Cùng session và leg

Truy vấn ±10 cho đúng 2 trước và 0 sau. Cả ba cùng turn, `prior_session_turns=0`, `prefix_hash` trùng session, fingerprint `da906c1f940f47e1`, `provider_request_id` trống. Usage thiếu nên `cached_tokens / input_tokens` là N/A. Không suy ra cache giảm hoặc chi phí thực từ `0/0`.

| RL / ATT | Kết thúc (+07) | ms | `stream_options` trong request | Wire upstream → tap | Kết quả |
|---|---|---:|---|---|---|
| 42939 / 53671 | 22:41:39.650 | 651,6 | Có | 4 text + stop → 5 frame | 502 |
| 42941 / 53673 | 22:42:10.380 | 684,0 | Có | 4 text + stop → 5 frame | 502, cooldown 45 s |
| **42949 / 53680** | **22:45:02.233** | **1.023,7** | **Không** | **4 text + stop → 5 frame** | **502, cooldown 180 s** |

### 3.3. Đối chứng mở rộng, tách riêng các phiên khác

- Trong 10 RL trước và 10 RL sau kết thúc trên TYP-1, có 4 lỗi SSE trước và 16 JSON thành công (6 trước, 10 sau). Nhóm JSON có 16 prefix khác nhau, 16 `provider_request_id` khác nhau, 689,3–3.609,5 ms, cache ghi nhận 0/2.751 token. Toàn cửa sổ cùng fingerprint, `prior_session_turns=0`. Không dùng JSON khác phiên để ước lượng cache của request lỗi.
- Trên toàn bộ mẫu TYP-1 chốt ở RL 43050, 7/7 SSE lỗi đều từ Hermes, 6 `finish:stop` và 1 `finish:length` (RL 43025). Sáu tap, một replay. 496/496 JSON thành công gồm 495 của `cli-translate` và 1 của Hermes. RL 42895 của Hermes cùng template, cấu hình, model và fingerprint, khác phiên, 9.189,1 ms, 15 input / 6 output, `chatcmpl-ae39dfe185221bfd`. Mẫu khác nhau về client và nội dung, chưa đủ dự báo tỷ lệ thành công tương lai.
- Trong diagnostics còn lưu, `missing_done_sentinel` xuất hiện 7 lần trên TYP-1 và 1 lần trên CLI-1. `provider_specific_fields` xuất hiện ở 7 cảnh báo delta SSE và 496 cảnh báo `response_unknown_message_keys` JSON trên TYP-1, thêm 1 cảnh báo JSON trên SEA-1.
- Năm lỗi đầu cùng cặp leg/key trong khoảng 390,4 s gồm RL 42929, 42939, 42941, 42942, 42949. Ba lần cuối kích hoạt 45 → 90 → 180 s trong cửa sổ 900 s. RL 42942 bắt đầu khi còn khoảng 13,7 s của hạn 45 s, nằm trong ngưỡng ngắn 15 s của [gate](../../../app/atoms/L2_domain/capability_and_gate/atom.py#L84-L86). Sau RL 42949, 8 request dịch bị gate `Không có key/OAuth khả dụng` rồi AGN-1 trả 200. RL 42968 gọi lại TYP-1 sau mốc 22:48:02.216 và thành công bằng JSON.
- Hai lỗi mới RL 43025 và 43045 vẫn thiếu marker, lần lượt 17 và 11 frame. Trong hai nhóm phiên đó, các request riêng RL 43026, 43028 và 43046 đi `TYP-1 (gate) -> AGN-1` (`agnes-3.0-flash`) có usage, `[DONE]` và 200. Đây là bằng chứng cho phương án SSE khác model. Không quy kết Hermes tự retry hoặc payload giống hệt.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. [Parser Chat](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_openai.py#L82-L102) đặt `is_complete=True` khi thấy `[DONE]`. [Xử lý delta](file:///D:/Code/protocol-bridge/src/protocol_bridge/stream_openai.py#L243-L292) ghi warning cho khóa lạ, lưu `finish_reason` riêng. [Wire](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L451-L484) gắn `tool_call_delta` theo sự hiện diện của khóa, kể cả giá trị `null`. [Kiểm tra cuối Chat](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L551-L557) phân biệt thiếu finish với thiếu sentinel.
2. [Translator](file:///D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py#L430-L487) luôn quan sát và parse trước. Tap chuyển dòng gốc. Replay dùng `StreamEmitter`, chỉ finalize thành công khi parser hoàn tất và không có lỗi. Không tự chữa đầu vào hoặc commit sidecar của luồng thiếu marker. RL 42942 là replay thật từ Chat sang Responses, shield xả 1.137 B, Wire client có 4 event mở và 4 text delta, không `response.completed`, `completed=false`. [Kiểm tra sequence](file:///D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py#L380-L388) chỉ áp dụng cho Responses, không thấy lùi sequence ở replay.
3. [Live SSE](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L118-L152) phát terminal lỗi khi EOF thiếu completion sau commit. [Finalizer](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L45-L98) ghi 502 và báo [burst](../../../app/atoms/L2_domain/stream_health_guard/atom.py#L80-L89). [Buffered](../../../app/atoms/L3_protocol_bridge/stream_buffered_recovery/atom.py#L74-L80) cũng kiểm `is_complete` và trả failure cho attempt thiếu marker.
4. [LiveProgress](../../../app/atoms/L3_protocol_bridge/stream_progress/atom.py#L88-L100) coi `finish_reason` có chữ là tín hiệu `completion`. [RequestBudget](../../../app/atoms/L2_domain/session_continuity/atom.py#L163-L169) lưu cờ này độc lập với điều kiện thành công của parser. Vì vậy tap ghi `completed=true` ngay cả khi `recovery_outcome=post_commit_failure`.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `completed=true` đủ chứng minh stream thành công | Đây là tín hiệu tiến độ. Cần xem `terminal_seen`, `recovery_outcome` và trạng thái cuối |
| Bỏ `provider_specific_fields` sẽ hết 502 | Thử nghiệm §9 vẫn lỗi khi bỏ trường này và vẫn thành công khi giữ nó kèm `[DONE]` |
| Có `tool_call_delta` nên lỗi do tool | Wire đếm tên trường, mẫu đầu có `tool_calls=null`. Request không khai báo tool và `tool_committed=false` |
| Cooldown làm RL 42949 thất bại | Attempt đã nhận nội dung trước khi router ghi cooldown lần thứ năm. Cooldown ảnh hưởng lựa chọn ở những request sau |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

- **Khuyến nghị làm ngay** — Nếu Hermes cần giữ Typhoon, chọn `stream=false` ở request Chat cho model này. Nếu bắt buộc stream và chấp nhận `agnes-3.0-flash`, mô phỏng cấu hình `TEXT_TOOL` riêng cho `cli-hermes-isb` với AGN-1 trước bằng `nhctl draft simulate` rồi mới cân nhắc áp dụng. Đổi model có thể đổi chất lượng, chi phí và cache. Tránh thay template dùng chung. JSON không có delta thời gian thực, giữ được model và có thể giữ cặp leg/key khi còn khả dụng, chưa có bảo đảm cache hit.
- **Tùy chọn tối ưu** — Đối soát quy ước kết thúc SSE với OpenTyphoon, đo số marker trước parser mà không lưu nội dung. Nếu xác nhận hợp đồng EOF riêng, đánh giá opt-in theo provider trong `protocol_capabilities` và parser `stream_openai.py`. Cần phân biệt EOF hợp lệ với cắt mạng, lỗi terminal, `length`, tool chưa đủ và usage đến sau. Kiểm cả tap/replay và sidecar trước khi đổi. Có thể tách cờ thấy finish và cờ hoàn tất giao thức trong telemetry `stream_progress` / `session_continuity`.
- **Giữ nguyên theo thiết kế** — Giữ cảnh báo, kiểm tra `[DONE]`, cooldown và dừng sau commit ở cả hai mode để tránh phát trùng. Không tăng shield 16 chunk / 4.096 B vì xả do nội dung. Bật buffered đơn thuần vẫn gặp kiểm tra completion. Không xoay key hoặc sửa tiền tố prompt.
- **Đã thực hiện** — Tra CLI, JSONL, SQLite `mode=ro`, kiểm tra source và mô phỏng offline, lưu hồ sơ và chỉ mục. Chưa xác lập lỗi triển khai router cần sửa trong ma trận bug.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

Mở lại nếu có bằng chứng `data: [DONE]` hợp lệ vào router nhưng parser không nhận, nếu luồng bị cắt vẫn commit sidecar hoặc nếu router khởi tạo attempt mới sau khi đã phát nội dung. Dừng trước khi cần gọi upstream thật, khi DB không thể mở chỉ đọc hoặc khi phát hiện dữ liệu nhạy cảm chưa che.

## 8. Chưa làm / Chưa verify

Không có capture byte thô upstream, biên nhận SDK của Hermes hay log nội bộ nhà cung cấp. Chưa xác minh marker bị bỏ, sai định dạng hay mất trên đường truyền. Chưa biết nội dung có đủ hay không. Không gọi lại provider, không thay mã nguồn, catalog, DB, tiến trình đang phục vụ hoặc cấu hình client.

## 9. Kiểm chứng ngoại tuyến

Dùng [fixture HTTPX trong bộ test shield](../../../tests/atoms/test_L3_stream_precommit_shield.py#L505-L523), đưa 4 delta chữ giả lập rồi một frame `finish_reason=stop` qua `iter_live_sse_stream`, không DB hoặc mạng. Quan sát `_tap_passthrough` thật, `unalias_tools={}` và bytes router phát. Dùng Chat → Chat cho tap và Chat → Responses cho replay như RL 42942. Tất cả 8 tổ hợp đạt assertion.

| `provider_specific_fields=null` | `[DONE]` | Tap | Replay |
|---|---|---|---|
| Có | Thiếu | Giữ trường, 1 `server_error` | Bỏ trường, 1 `event: error` |
| Không | Thiếu | 1 `server_error` | 1 `event: error` |
| Có | Có | Giữ trường, 1 `[DONE]` | Bỏ trường, 1 `response.completed` |
| Không | Có | 1 `[DONE]` | 1 `response.completed` |

Cả 8 đều mở shield `non_holdable`. Bốn ca có trường lạ phát `sse_unknown_delta_keys`. Bốn ca thiếu marker có `missing_done_sentinel`, không phát terminal thành công. Kết quả xác nhận cơ chế trên dữ liệu tổng hợp, chưa tái tạo byte gốc của RL 42949.
