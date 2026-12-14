# INV-20261214-004 — DSH mất tuyến dự phòng khi XING-8 tạm dừng

| Trường | Giá trị |
|---|---|
| Mốc quan sát | 14/12/2026, 14:46–15:01 UTC+7, đến RL 45167, cấu hình 100 |
| Request chính | `req-4002828555a841d29a61dca6e8b9b6a5` (RL 45153, ATT 56474, DE 131129–131133) |
| Đối chứng | `req-ba298e48bda3438c9dd23155d744e42e` (RL 45144), `req-711966af3a034836bccdb1459653465d` (RL 45128) |
| Client / template | `cli-dsh` / `tpl-dsh`, OpenAI Responses, XING-8 → KEYRUO-1 → td-2 → FAN-5 |
| Môi trường | DSH Desktop 0.3.0-rc.1, source `2b8542d` 0.8.11 → 0.8.12. `/health` trả 0.8.4 lúc điều tra. Log lịch sử không xác định bản binary lúc xảy ra lỗi |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` cho retry, mất failover và sai status. `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` cho mã tạm dừng. Nguyên nhân nội bộ của lỗi giữa luồng chưa rõ |

## 1. Tóm tắt kết luận

Router nhận 38 request DSH và gửi 58 lần lên upstream. 17 request thành công, 16 kết thúc bằng HTTP 502 với lớp lỗi 429 và 5 kết thúc bằng `stream_error` sau khi đã phát nội dung. Không có 499. Tỷ lệ thất bại là 21/38 (55,3%). Đây là số liệu trước bản sửa.

XING-8 nhận 56 lần gửi, gồm 33 lỗi 429, 8 kết quả 502 và 15 thành công. **Tất cả 33 lần 429 đều thuộc credential A. Cả 15 lần thành công thuộc credential B.** Cả 33 JSON hợp lệ có `error.code=openai_low_cache_paused` và `type=permission_error`. Hai lần còn lại là KEYRUO-1 thành công với request tiêu đề RL 45146 và 45162 sau hai lần 429 mỗi request. Không có bằng chứng cho thấy upstream tính sai ngưỡng 55%.

## 2. Lệnh tái hiện và truy vấn chỉ đọc

Chạy từ thư mục repo. Thời gian lấy theo lúc ghi kết quả request, giới hạn thêm bằng ID để tái lập cửa sổ khi daemon tiếp tục chạy. Không in fingerprint, body hay thông tin xác thực.

```powershell
@'
import sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
w = "r.client_id='cli-dsh' and r.id<=45167 and r.timestamp>=unixepoch('2026-12-14 07:46:00')"
print(c.execute('select status_code, final_error_class, count(*) from request_logs r where '+w+' group by 1,2').fetchall())
print(c.execute('''select a.leg_id,a.status_code,
 case when a.key_fingerprint=(select key_fingerprint from request_attempts where id=56436) then 'A' else 'other' end,
 count(*),sum(a.input_tokens),sum(a.cached_tokens),avg(100.*a.cached_tokens/nullif(a.input_tokens,0)),
 sum(case when json_valid(a.error_message) then json_extract(a.error_message,'$.error.code')='openai_low_cache_paused' else 0 end)
 from request_logs r join request_attempts a on r.id=a.request_log_id
 where a.attempt_kind='upstream_call' and '''+w+' group by 1,2,3').fetchall())
print(c.execute('''select e.leg_id,count(distinct r.id) from request_logs r join diagnostic_events e on r.id=e.request_log_id
 where r.final_error_class='429' and json_extract(e.context_json,'$.skipped_candidate_reason')='issuer_mismatch'
 and '''+w+' group by 1').fetchall())
c.close()
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

| Phạm vi | Gửi | 429 | Có input > 0 | Trung bình tỷ lệ từng mẫu | Tổng cached / tổng input |
|---|---:|---:|---:|---:|---:|
| XING-8, 15 phút | 56 | 33 | 15 | 77,19% | 2.083.148 / 2.371.251 = 87,85% |
| XING-8, 60 phút | 114 | 38 | 51 | 77,53% | 82,88% |
| XING-8, 24 giờ | 2.948 | 475 | 2.334 | 66,32% | 67,29% |
| XING-8, A, 24 giờ | 2.207 | 171 | 1.940 | 70,56% | 72,05% |
| KEYRUO-1, 15 phút | 2 | 0 | 2 | 0% | 0 / 7.776 |

Trong cửa sổ 15 phút, tất cả 41 lần lỗi XING-8 có `input_tokens=0`. Không thể coi đây là 41 lần cache miss. Các tỷ lệ trên dùng mẫu có usage. Trên XING-8, 15 request có usage cũng chính là 15 attempt thành công. Hai provider dùng cùng model `gpt-6.3-astra`. Trong 24 giờ, bộ lọc theo fingerprint A chỉ thấy một client và một leg ở router. Không thể xác định các nguồn dùng chung tài khoản bên ngoài router. Cửa sổ, cách gộp tài khoản, token và cache của upstream chưa được công bố. Đối chiếu [cửa sổ 10,22% hôm trước](INV-20261213-006-xing8-dsh-low-cache-paused.md).

Đã kiểm tra 10 request trước và 10 sau mỗi mốc, cùng session và leg. Bảng rút gọn giữ 6 ký tự đầu của provider request ID để đối chiếu. Dấu gạch ngang là thiếu usage.

| RL | Prefix rút gọn | ms | Provider ID rút gọn | Cache | Kết quả |
|---|---|---:|---|---:|---|
| 45120 | b6e82a38 | 8390 | 2a2ffe | 97,2% | 200 |
| 45144 | b6e82a38 | 5564 | e7af49 | — | 429 × 2 |
| 45147 | b6e82a38 | 5737 | 58adae | — | 429 × 2 |
| 45148 | b6e82a38 | 5561 | 42350c | — | 429 × 2 |
| 45150 | b6e82a38 | 5288 | 60961d | — | 429 × 2 |
| 45151 | b6e82a38 | 2707 | 02239a | — | 429 |
| 45153 | b6e82a38 | 14709 | 3817f6 | — | lỗi sau commit |
| 45160 | b6e82a38 | 6327 | 119dd7 | — | 429 × 2 |
| 45161 | b6e82a38 | 5845 | 6f8b23 | — | 429 |
| 45166 | b6e82a38 | 21043 | 65b18d | 97,3% | 200 |
| 45128 | bc257739 | 6087 | 2dd717 | — | 429 × 2 |
| 45131 | bc257739 | 62366 | 1aea6a | 99,9% | 200 |
| 45138 | bc257739 | 18244 | 7b6a1d | — | lỗi sau commit |

Trong session `session-f41f5035-8caf-476b-8a60-15d3a4cce66b`, sáu request được DSH báo cùng step (45144, 45147, 45148, 45150, 45151, 45153) có một prefix, hai `turn_id` trong DB và **10 lần gửi với 10 provider request ID riêng**. RL 45153 có `turn_13_0bbbfda6`, byte đầu 10.651 ms, semantic 11.709 ms, một dispatch, không đổi tuyến. DE 131130 ghi `non_holdable`, `tap_mode=false`, một frame 504 byte đang giữ. DE 131131 ghi cooldown 180 giây. DE 131132 ghi `post_commit_failure`, sau đó là `NH_WIRE_ANOMALY`. Không đủ dữ liệu để kết luận loại nội dung riêng tư nào đã phát. Cả 5 ca `stream_error` đều sau commit.

Session `session-a83e6f9d-53d7-4ead-a0a6-3c6095a9e24e` có cùng prefix `bc257739` ở RL 45121–45129, 45131, 45134, 45138, 45139, 45141, 45142, 45145 và 45149. Các mốc 45122, 45123, 45125 và 45138 lỗi giữa luồng. Xem [RL 45128](INV-20261214-002-xing8-429-next-key.md) và [mốc gate 45209](INV-20261214-003-xing8-no-available-key.md).

RL 39990, 40024 và 44999, 45014, 45029, 45049 có 499. RL 45050 gặp `request_loop_detected` và RL 45098 chờ 584,58 giây. Đây là các đối chứng lịch sử về timeout và loop trong [INV-20261213-002](INV-20261213-002-xing-preheader-timeout-loop.md) và [INV-20261214-001](INV-20261214-001-dsh-xing8-heartbeat-499.md).

## 4. Truy vết mã nguồn và cơ chế

`http_proxy` → `stream_and_response_bridge` → `upstream_http_executor` → `RouteGuard` → `prepare_attempt_wire` → `send_upstream_attempt`. Lỗi đi qua `upstream_stream_outcome`, `error_script_classifier`, `error_script_engine` và `bridge_error_response`. Sau commit, generator live và `stream_post_byte_outcome` sở hữu việc đóng, ghi log và kết thúc. Checkout đã có ngân sách monotonic, heartbeat, giới hạn bộ đệm, theo dõi hủy và bảo vệ phiên P07/P08. Bản sửa dùng lại các đường này.

Trước sửa, `persistent` thử `cooldown_key(15s) → next_key → retry(1) → next_leg`. Khi key còn lại không khả dụng, retry có thể gửi lại key vừa bị từ chối. `IssuerFence` chặn ciphertext khác issuer. `has_backup` bỏ qua toàn bộ nhánh restricted. Với 16/16 request lỗi cuối 429, cả ba leg phía sau đều có `issuer_mismatch`. `NH_REQUEST_DEADLINE_PRESSURE` khi đó mô tả một quyết định loại tuyến, dù còn trên 590 giây. Router còn đổi HTTP 429 thành 502 ở đường cũ.

## 5. Nhận định SAI → Sự thật ĐÚNG

- Tỷ lệ 87,85% chứng minh ngưỡng 55% sai → Hai credential khác nhau và cửa sổ đo chưa biết.
- Prefix không đổi chứng minh toàn bộ wire y hệt → `compute_prefix_fingerprint` chỉ đại diện phần đầu. Log không chứa toàn bộ instructions, tools, schema, cache key và ciphertext để so byte. Fixture lịch sử dài đã so byte hai lần sticky cùng key, có instructions, schema, reasoning và `prompt_cache_key`.
- Tăng heartbeat có thể cứu RL 45153 → Heartbeat chỉ giữ kết nối. Sau khi phát nội dung, ghép trả lời khác có thể lặp tool hoặc đổi kết quả. Khi đổi provider, prefix mới có thể mất cache dù giữ cache key. Hai request tiêu đề không đủ để quy nguyên nhân cho việc đổi provider.

## 6. Phán quyết và hành động trong 0.8.12

**Tạm dừng.** Chỉ nhận mã chính xác trong trường có cấu trúc, bao gồm `permission_error`, `upstream_code` và một lớp JSON hoàn chỉnh tối đa 65.536 ký tự trong message gateway. Không khớp chuỗi trích dẫn. Giữ `stop`, giới hạn lượt, luật turn và ưu tiên lỗi xác thực/quota. Khi bị tạm dừng, bỏ retry và xoay key trong request đó, chọn provider độc lập nếu được phép. Request mới lọc từng credential. Không có credential hợp lệ trên leg bị pause thì bỏ các leg cùng provider trong request. Không đánh dấu dead. `Retry-After` dạng số hoặc HTTP-date, chặn trần 3.600 giây. `NH_LOW_CACHE_PAUSE_S` mặc định 60 khi thiếu/sai. RAM tối đa 4.096 mục theo `(provider_id, cred_id, key_generation)`. Kiểm tra lại sau DNS trước gửi, một probe bằng request thật trong cửa sổ 60 giây sau hạn. Không tạo lưu lượng thử nền. Không dùng cooldown DB thường cho mã này vì cần giữ nguyên nguyên nhân 429 khi không có dispatch và phân biệt probe với key chết.

**Replay.** Mặc định chỉ `cli-dsh`, điều khiển bởi `NH_RESPONSES_REPLAY_CLIENTS`. Ghim issuer trước lọc cooldown. Sidecar RAM lưu digest liên kết ciphertext đã nhận thành công với issuer theo client/session. Khi cùng issuer, dùng lịch sử gốc. Khi khác issuer, `compatible_payload` dựng bản độc lập chỉ cho Responses → Responses. Giữ các vai trò, function tools, `call_id`, thứ tự output song song, cache key và dữ liệu ảnh hợp lệ. Bỏ reasoning mã hóa và ID item. Với `protocol-bridge` 1.0.0, summary không có ciphertext bị bỏ và reasoning cần ID cũ. `compatible_without_summary` chỉ cho qua khi còn phản hồi assistant hoặc cặp tool đầy đủ. Không tạo nội dung thay thế. Từ chối `previous_response_id`, `conversation`, compaction, item/file reference, lịch sử không đủ, tool đang chờ, trùng hoặc sai cặp. Không giải mã reasoning.

`has_backup` xét gate, provider, cooldown và dịch thử cục bộ cho replay. Chỉ giữ lại profile ước lượng để tránh sao chép thêm lịch sử dài. Khi gửi, dịch từ bản sao không hydrate sidecar, kiểm tra lại issuer, context, max output, capabilities, hooks và wire. Chi phí chuẩn bị trừ vào cùng ngân sách. Tách ghi sidecar theo attempt và commit sau hoàn tất. Với client cũ, RC11 vẫn hủy trạng thái issuer bị upstream từ chối trước khi thử lại. Không ghi nội dung mới vào diagnostics.

**Giới hạn.** Hồ sơ `cli-dsh` lúc kiểm tra có hạn nội dung đầu 600 giây, trần tổng 3.600 giây, dự phòng 0, heartbeat 15 và tối đa 24 dispatch. Bản mới tính trần 600 giây và mặc định dành 60 giây khi có dự phòng hợp lệ. Không ghi DB. `nhctl --json client continuity get cli-dsh` trên source mới cho `primary_s=540`, `reserve_s=60`, `hard_s=600`. Hạn ngắn hơn giữ nguyên. Một lần `client.send` trừ một lượt kể cả RC11. Error Script có trần 6 bước mỗi leg và 24 lần gửi toàn request. Buffered cũ còn bị kẹp bởi `1 + max_retries`. Với giả định 1 request đầu và tối đa 5 retry từ DSH, trần lý thuyết là 6 × 24 = 144 lần gửi từ router cho các request đó. Không đo được lần retry nội bộ của relay bên ngoài. Router không dùng `turn_id` để gộp các lần gọi tool hợp lệ.

**SSE.** Trước headers, trả đúng status cuối và `Retry-After` khi có. Sau heartbeat, chỉ trả một terminal SSE nếu hết tuyến. Live giữ prelude đến 16 frame/4.096 byte. Khi vượt trần, xả và dừng khả năng phát lại. Không phát text giả. Tool, đối số, reasoning và text đã công bố không được replay. Live Responses dừng tại terminal hoàn chỉnh đầu tiên, giữ `response.incomplete` khi kết thúc do giới hạn. EOF thiếu terminal là lỗi. 499 cho client ngắt và 504 cho deadline. Không bật buffered mặc định vì TTFT có thể tăng đến toàn bộ thời gian sinh. Khi bật, dùng slot stream, bộ đếm 8 MiB mặc định tính cả byte nhận và đầu ra, đồng hồ và cleanup hiện có. Thất bại bị bỏ vẫn có thể phát sinh chi phí ngoài router.

**Quan sát.** `NH_UPSTREAM_RATE_LIMIT` ghi status gốc/chuẩn hóa, mã, action, phạm vi, delay, nguồn và trạng thái commit. `NH_ISSUER_REPLAY` ghi chế độ, `NH_REQUEST_DEADLINE_PRESSURE` ghi `skipped_candidate_reason` và `replay_blocked_reason`. Kiểm tra `NH_PROVIDER_FAILOVER_SELECTED` cùng `dispatch_count`, `route_change_count`, `deadline_remaining_ms`, `first_upstream_headers_ms`, `first_upstream_byte_ms`, `first_observed_semantic_ms`, `first_semantic_content_ms`, `downstream_commit_ms`, `semantic_committed`, `tool_committed`, `recovery_outcome` và `cancellation_source`. Mốc công bố tại bridge không chứng minh client đã đọc byte. Không thay đổi công thức usage, cache hoặc billing.

## 7. Điều kiện dừng và hoàn tác

Chỉ triển khai sau khi kết thúc hoặc chuyển các phiên đang chạy. Giữ bản backend và Web trước triển khai. Kiểm tra `/health`, version Web và hồ sơ hiệu lực. Theo dõi tách biệt tỷ lệ request lỗi, số lần gửi, thời gian đến semantic đầu, chi phí và tỷ lệ cache từng credential. Nếu thấy ciphertext sai issuer, tool lặp, thiếu history, 429 bị đổi thành 502 hoặc deadline vượt trần thì ngừng canary. Đặt `NH_RESPONSES_REPLAY_CLIENTS=off` trong môi trường router và nạp lại tiến trình có kiểm soát để tắt chuyển đổi và trần riêng. Cơ chế 429 vẫn hoạt động. Muốn hoàn tác toàn bộ, dùng lại backend và bundle trước đó. Không cần đảo migration. Không khởi động lại daemon trong phiên kiểm thử.

## 8. Chưa làm / Chưa verify

Chưa gọi provider tính phí, chưa phát lại hội thoại thật, chưa đo tải nhiều worker, socket thực, TTFT và tỷ lệ lỗi sau triển khai. Các request đã gửi trước khi quan sát pause vẫn có thể hoàn tất. Phạm vi tài khoản chung và nguồn ciphertext cũ ngoài TTL/LRU hoặc sau restart không suy được từ log. Khi không có digest, router vẫn dựa vào issuer đầu của cấu hình như trước. Không thể xác minh nguồn của mọi blob do client tự cung cấp. Cần giữ ổn định mapping issuer khi di chuyển phiên. Cấu hình sai `issuer_scope=provider` có thể làm nhiều credential dùng chung định danh. Không có cam kết khôi phục cho history thiếu hoặc provider đã gửi nội dung dở.

## 9. Kiểm thử ngoại tuyến

| Nhóm | Kiểm chứng |
|---|---|
| A01–A09 | `test_L2_cache_pause.py`, `test_pause_http.py`, `test_L3_replay_route.py` kiểm tra 429/502, permission, quota, auth, ngày HTTP, delay, probe và đồng thời |
| B01–B11 | `test_L3_issuer_fence.py`, `test_L3_responses_replay.py`, `test_L3_replay_route.py` kiểm tra hai issuer, nguyên bản, tool song song, gate context sau dịch và sidecar lượt kế |
| C01–C12 | `test_sse_boundaries.py`, `test_L3_stream_live_sse.py`, `test_unified_recovery_http.py`, `test_stream_recovery_contract.py` kiểm tra tap/replay, lỗi trước headers, heartbeat, truncation, giữa đối số, terminal, cleanup và trần byte |
| D01–D07 | `test_continuity_incident.py`, `test_continuity_relay.py`, `test_continuity_deadline.py`, `test_L3_replay_route.py` kiểm tra đồng hồ giả, reserve, loop, số lần gửi, wire dài và cooldown |
| E | Suite atom, tích hợp, E2E bốn giao thức, Client Simulator, vision, billing, custom scripts, turn limits, SDK cài đặt và Web |

```powershell
C:\Python314\python.exe -m pytest -q tests/atoms tests/integration tests/e2e -k 'not test_b10_ui_untouched' --tb=short -ra
C:\Python314\python.exe -m pytest -q tests/test_design_spec.py
C:\Python314\python.exe -m pytest -q tests/sdk
npm --prefix ui test -- --testTimeout=20000
npm --prefix ui run build
```

RED ban đầu gồm 12 ca định tuyến, 20 lỗi ở nhóm SSE và các ca nhận dạng policy. Lần chạy rộng đầu 2.560 đạt, 6 lỗi. Đã sửa tương thích đồng hồ giả, RC11 và hai ca lọc header/quota, chạy lại 83 ca đạt. B1–B10 đạt trước đổi phiên bản. B10 chạy lại sau đồng bộ báo đúng ba tệp `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json`. Không sửa guard hoặc `ui/src`. SDK cài đặt 1.9.0/DSH 0.3.0-rc.1 được bổ sung vào cặp phiên bản kiểm chứng, hash trước/sau bằng nhau. 37/37 SDK đạt, cả HTTP và SSE trả `RATE_LIMIT` với một lần gọi mock. Vitest 251/251 qua 48 tệp. `tsc` và Vite build đạt, 222 module, bundle nhúng 0.8.12.
