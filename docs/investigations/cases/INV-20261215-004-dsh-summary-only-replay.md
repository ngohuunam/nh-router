# INV-20261215-004 — DSH lặp HTTP 400 `replay_blocked`/`invalid_history` sau khi tuyến gốc gặp 502 và 429

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261215-004` |
| Ngày xảy ra / điều tra | 2026-12-15 07:00–07:33 UTC (14:00–14:33 `+07:00`); điều tra 07:28–08:10 UTC |
| Request chính | `req-a3c5d43d1ae64ae1bc03705cb5bfc663` (RL 47639, diagnostics 148126–148152) |
| Chuỗi liên quan | RL 47608–47619 (lượt 15–17), RL 47638–47639 (lượt 20), RL 47649–47650 (lượt 28), đối chứng RL 47579, 47601, 47615 |
| Session / Turn | `session-0429a754-3948-4c3a-9bf7-5035d7fdbafc` và phiên con `9d89c92e-3150-4f10-a8c1-8378aa462f1f` / `turn_15_319f56aa`, `turn_16_ea634977`, `turn_17_8f9643cc`, `turn_20_58381b79`, `turn_28_a1c97970` |
| Client / Template / Leg / Provider | `cli-dsh` / `tpl-dsh` (cấu hình r128) / `XING-8` → `KEYRUO-1` → `td-2` → `FAN-5` / `prov-xingchi-api` (`gpt-6.3-astra`, Responses) |
| Mã lỗi / Cảnh báo | HTTP 400 `client_4xx` · `replay_blocked` (`invalid_history`, `issuer_mismatch`) · `NH_REQUEST_DEADLINE_PRESSURE` · `NH_REQUEST_RECOVERY_EXHAUSTED` (`no_candidate`) |
| Phiên bản Router lúc xảy ra | `/health` trả `0.8.16`; mã nguồn trên đĩa `0.8.18` (`32b6d49`, có thay đổi chưa commit). Log yêu cầu không lưu `version` |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` cho việc chặn phát lại và chọn key (`deploy 0.8.18` + nới đúng một trường hợp) kèm `UPSTREAM_PROXY_RELAY_DRIFT` cho các 502 khởi nguồn |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Từ 14:00:16, `XING-8` bắt đầu trả chuỗi 502 giữa luồng (`response.failed`, `non_monotonic_sequence_number`), rồi tới lượt 15 là 429. Từ lúc đó, mọi lượt của hai phiên DSH đều nhận HTTP 400 `replay_blocked` **trước khi gửi** (`dispatch_count=0`, không heartbeat, 68–1.642 ms). Nguyên nhân trực tiếp: lịch sử Responses của DSH chứa **hai mục `reasoning` có `summary` nhưng không có `encrypted_content`**, sinh ra khi lượt 4 và lượt 7 hoàn tất trên `td-2` (RL 47579 ngày 13:54:51, RL 47601 ngày 13:58:21). Các mục này không thể dựng lại cho issuer khác, nên `compatible_payload()` trả `invalid_history` và router từ chối mọi tuyến thay thế.

Khi còn dùng được issuer gốc, router vẫn trả 200 vì đường cùng-issuer bỏ hai mục đó khi dịch (`15 → 14` và `5 → 3` mục `reasoning` trên wire). Lỗi chỉ lộ ra khi request buộc phải đi qua kiểm tra chéo issuer. Hai điều kiện đã tái hiện được: (a) tuyến gốc bị cooldown/không chọn được, và (b) key còn giữ ciphertext bị xếp **sau** key khác đang `active` dù cooldown đã hết hạn. Điều kiện (b) là `BUG-02` và đã được sửa trong `0.8.18` nhưng **chưa triển khai** (server vẫn `0.8.16`), nên lỗi lặp lại đến lượt 28.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
Set-Location D:\Code\nh-router
$PY = "C:\Python314\python.exe"
$PY -m app.cli --json logs show req-a3c5d43d1ae64ae1bc03705cb5bfc663
$PY -m app.cli --json logs trace req-a3c5d43d1ae64ae1bc03705cb5bfc663 --compact
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 4 | Select-Object version,status
```

```powerShell
@'
import sqlite3, json
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
w = "r.client_id='cli-dsh' and r.id between 47608 and 47619 or r.id in (47638,47639,47649,47650)"
print(c.execute('''select r.id,time(r.timestamp,'unixepoch','+7 hours'),r.leg_id,r.status_code,
  r.warning_count, case when r.provider_request_id='' then '-' else 'sent' end
  from request_logs r where '''+w+' order by r.id').fetchall())
print(c.execute('''select r.id,count(*),max(json_extract(e.context_json,'$.dispatch_count')),
  group_concat(distinct json_extract(e.context_json,'$.replay_blocked_reason'))
  from request_logs r join diagnostic_events e on e.request_log_id=r.id where '''+w+'''
  and e.event_code='NH_REQUEST_DEADLINE_PRESSURE' group by r.id''').fetchall())
print(c.execute('''select request_log_id,
  json_extract(wire_shape_json,'$.stages.client_req.item_types.reasoning'),
  json_extract(wire_shape_json,'$.stages.upstream_req.item_types.reasoning')
  from diagnostic_events where event_code='NH_WIRE_TRACE'
  and request_log_id in (47579,47601,47608,47609,47615,47639) order by 1''').fetchall())
'@ | C:\Python314\python.exe -
```

Tái hiện ngoại tuyến (đã chạy, `32/32` kịch bản khớp kỳ vọng): dựng `OfflineExchange` với lịch sử `reasoning` có `summary` nhưng thiếu `encrypted_content`, rồi chạy hai nhánh `live` và `buffered`. Xem mã ở §9.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| RL | Giờ `+07:00` | Leg | HTTP | Bằng chứng |
|---|---|---|---|---|
| 47579 | 13:54:51 | `td-2` | 200 | 8 lần gửi: `XING-8` A×3 (502), B×3 (502), `KEYRUO-1` 404, `td-2` 200. DSH ghi 2 `reasoning` **không** có ciphertext (seq 161) |
| 47581–47599 | 13:55–13:58 | `XING-8` | 200 | Cùng prefix `d39bd236`, cache 27,4–99,9%; mỗi lượt bỏ 1 mục `reasoning` khi dịch |
| 47601 | 13:58:21 | `td-2` | 200 | Lặp cấu trúc 8 lần gửi; phiên con ghi 2 `reasoning` thiếu ciphertext (seq 120) |
| 47608 | 14:00:16 | `XING-8` | **502** | 3× 502 `upstream_error`, 1.227 frame, kết thúc `response.failed`; 19 leg bị cổng chặn ở bước kế |
| 47609 | 14:01:04 | `XING-8` | **502** | 3× 502; `NH_ISSUER_REPLAY same_issuer` 3 lần; 4 tuyến bị `invalid_history`; `recovery_mode=buffered` |
| 47611 | 14:03:07 | `XING-8` | **502** | 3× 502; cùng hình dạng |
| 47612 | 14:04:51 | `XING-8` | **429** | 2× 502 rồi 429 `rate_limit_exceeded`, `next_key`; lượt gửi cuối dừng vì `invalid_history` |
| 47613/14 | 14:04:54 | `THB-1` | **400** | 0 lần gửi; 17/19 leg `issuer_mismatch`, `td-2`+`FAN-5` `invalid_history` |
| 47615 | 14:05:00 | `XING-8` | 200 | Phiên con: 502, 502, rồi 200 — vẫn qua được vì cùng issuer |
| 47616/17 | 14:05:01 | `THB-1` | **400** | Phiên con, 0 lần gửi, cùng lý do |
| 47638/39 | 14:28:26–27 | `NOV-2` | **400** | 27 sự kiện; `XING-8`, `KEYRUO-1`, `td-2`, `FAN-5` = `invalid_history`; 18 leg còn lại `issuer_mismatch`; 761–1.642 ms |
| 47649/50 | 14:32:42–43 | `NOV-2` | **400** | Y hệt 47638/39, 714–808 ms |

Tổng hợp toàn ngày (đến RL 47650): `cli-dsh` có **12** HTTP 400 mang `invalid_history`, trải **4** phiên, tất cả `dispatch_count=0`. Sau 47607, phiên chính không còn một lần 200 nào. Cùng prefix `d39bd236` xuyên suốt, nên nội dung không đổi — chỉ có điều kiện tuyến thay đổi.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

**Nguồn phát sinh (DSH).** `@earendil-works/pi-ai` `1.9.0` (`dist/api/openai-responses-shared.js` L253–257) đẩy nguyên văn `reasoning` lấy từ `block.thinkingSignature`. `dsh-llm-pi-ai` `src/replay.ts` ghi chữ ký đó từ `thinkingSignature` của block `thinking`. Vì vậy một response có `reasoning` `status=completed` với `summary` nhưng thiếu `encrypted_content` sẽ được DSH lưu và phát lại **mãi mãi**, không có cơ chế làm sạch.

**Đường cùng issuer (200).** `protocol_bridge.openai_responses._append_reasoning_and_fc` (L431–442) chỉ phát `reasoning` khi `rd.get("data")` có giá trị. Mục thiếu ciphertext bị **bỏ im lặng**, nên `client_req 15` thành `upstream_req 14` và `5 → 3`. Prompt cache không đổi vì phần đầu không bị chạm.

**Đường chéo issuer (400).** `L3/responses_replay._history` (L112–116) bắt buộc `_present(item.get("encrypted_content"))`, nếu không trả `invalid_history`. `L3/replay_route.context` (L192–212) chỉ trả nguyên bản khi `same` (issuer đã xác minh và `fence.allow()` khớp), ngược lại phải qua `compatible_payload` → trượt. `L3/upstream_http_executor._run_route` (L213–215) bắt `ReplayBlocked` rồi `break` **toàn bộ vòng leg**, nên một lần trượt là mất mọi phương án. Cuối cùng `continuity_route.exhausted` (L194–196) trả 400 `replay_blocked` với `message = invalid_history`.

**Vì sao đúng lúc 14:28 lại là `XING-8` cũng trượt.** Hai điều kiện độc lập đều dẫn tới cùng kết quả, và cả hai đều đã tái hiện:
1. Một ciphertext trong lịch sử không có chủ trong sidecar → `bind()` đặt `unverified=True` → `same=False`.
2. Key sở hữu ciphertext (`A`) đang ở hàng `cooldown` đã hết hạn nhưng bị `iter_usable_credentials` (L227–240) xếp **sau** key `active` (`B`). `context()` nhận issuer của `B`, `owners != {digest(B)}` → trượt.

Điều kiện 2 chính là `BUG-02`: `0.8.18` thêm `ReplayRoute.available_credentials` (L152–159) ưu tiên issuer đã xác minh. Trong mô phỏng, bản cũ trả `400 / 0 lần gửi`; bản mới trả `200`, gửi đúng key sở hữu một lần. Server đang chạy `0.8.16` nên vẫn dính.

**Vì sao lặp "hoài".** Lịch sử không tự lành: hai mục `reasoning` thiếu ciphertext vẫn nằm trong phiên DSH, mỗi lượt mới lại gửi kèm. Khi tuyến gốc chọn được key sở hữu, router lặng lẽ bỏ chúng và trả 200; khi không, cả request chết trước byte đầu. Vì `ReplayBlocked` dừng cả vòng leg, không có lần thử nào khác.

## 5. Nhận định SAI → Sự thật ĐÚNG (Anti-Regression Lesson)

- "Nhà cung cấp trả 400 nên đổi model/tuyến" → **SAI**. Không có lần gửi nào: `dispatch_count=0`, `provider_request_id` rỗng, độ trễ 68–1.642 ms. 400 do router sinh.
- "Lỗi ở THB-1/NOV-2" → **SAI**. Đó chỉ là leg đầu tiên còn mở trong danh sách; 18 leg khác bị `issuer_mismatch`, và chính `XING-8` cũng bị `invalid_history` ở 14:28.
- "Cooldown 15 giây đã hết nên chắc chắn chọn lại đúng key" → **SAI**. Hết hạn không đồng nghĩa được xếp trước; `active` luôn đứng trước `cooldown` đã hết hạn.
- "Đổi tuyến sẽ hết lỗi" → **SAI**. Chỉ cần lịch sử còn mục không dựng lại được, mọi tuyến đều bị từ chối trước khi gửi.
- "429 là nguyên nhân chính" → **SAI một phần**. 429 chỉ là mốc khởi động; 502 chuỗi 14:00–14:03 và hai mục reasoning từ `td-2` mới là điều kiện duy trì.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

Phán quyết: `ROUTER_OR_BRIDGE_BUG` (chặn phát lại + chọn key) kèm `UPSTREAM_PROXY_RELAY_DRIFT` cho các 502 khởi nguồn. Chưa sửa mã nguồn, chưa gửi lại request thật, chưa khởi động lại router.

**Làm ngay**

1. Triển khai `0.8.18` (khởi động lại tiến trình phục vụ) để `ReplayRoute.available_credentials` chọn lại key sở hữu ciphertext. Cache-Safe: cùng `(leg_id, cred_id)`, cùng prefix `d39bd236`, cùng `prompt_cache_key`; chỉ đổi thứ tự key trong một request. `tap_mode=True/False` không bị ảnh hưởng vì lỗi xảy ra trước SSE. Mô phỏng: 200 thay cho 400.
2. Trong `L3_protocol_bridge/responses_replay/_history`, coi `reasoning` **không có `encrypted_content`** như trường hợp bỏ được khi `summary` hợp lệ và phần lịch sử còn lại đầy đủ, trả `compatible_without_summary` thay vì `invalid_history`. An toàn issuer vì mục bị bỏ không mang trạng thái nào; vẫn từ chối khi có ciphertext mà không rõ chủ. Cần thêm regression và bump version.
3. Vận hành: sau khi triển khai, mở một lượt mới trong phiên bị kẹt để xác nhận 200. Không cần xóa phiên; nếu vẫn 400 thì chuyển công việc sang phiên mới (mất cache) là đường thoát tạm.

**Tùy chọn tối ưu**

4. `routing_overlay_view.iter_usable_credentials`: đặt key đã hết cooldown lên trước key `active` khi cùng leg, hoặc sắp theo `cooldown_until` tăng dần. Chỉ nên làm cùng lúc với (1) để không đổi hành vi mặc định ngoài phạm vi.
5. `continuity_route.exhausted`: khi `replay_blocked_reason` là `invalid_history` và chưa gửi lần nào, trả thêm một mã phụ (`invalid_history`) trong body để client phân biệt với payload hỏng thật.

**Giữ nguyên theo thiết kế**

6. Giữ `IssuerFence`, yêu cầu `encrypted_content`, `call_id`, thứ tự output và `prompt_cache_key`. Nới các mục này sẽ đánh đổi đúng thứ đang bảo vệ.
7. Giữ việc dừng khi `ReplayBlocked` cho các mã khác (`issuer_mismatch`, `opaque_history`); chỉ cần sửa trường hợp thiếu ciphertext.
8. Không cooldown hay hạ ưu tiên key vì các 502 này: đúng `Cache-Safe Priority #1`, 502 là lỗi tạm thời của relay.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Sau khi chạy `0.8.18`, cùng phiên vẫn trả `400 invalid_history` dù key sở hữu đang `active` và không cooldown → mở lại ở nhánh `bind()`/`owners` (điều kiện 1), cần log thêm digest chủ theo từng item.
- Xuất hiện `dispatch_count>0` mà vẫn 400 `invalid_history` → lỗi đã chuyển sang phía upstream, điều tra riêng.
- Có lần gửi nhưng nội dung hiển thị mất mục `reasoning`/tool mà trước đó client đã thấy → dừng canary.
- Nếu `XING-8` tiếp tục 502 `non_monotonic_sequence_number` quá 3 lần/900 giây sau khi đã ổn định → mở hồ sơ relay riêng (`INV-20261207-002` là tiền lệ).

## 8. Chưa làm / Chưa verify

Chưa xác định **chính xác** mục ciphertext nào không có chủ ở lượt 20 (sidecar chỉ nằm trong RAM, không lưu vào DB). Chưa gửi lại hội thoại thật, chưa khởi động lại router, chưa triển khai `0.8.18`, chưa chạy `BUG-01`/`BUG-03`/`BUG-07` dù chúng cùng chuỗi. Chưa xác minh thứ tự item đầy đủ của lượt 20 ngoài số đếm; chưa kiểm token/cache sau khi bỏ mục `reasoning` ở phía DSH. Chưa xác nhận 12 lần 400 còn lại (RL 46304–46305, 46710–46711) có cùng cơ chế hay không. Không sửa `ui/`, không đổi catalog, không ghi DB live.

## 9. Kiểm chứng ngoại tuyến

- `python -m pytest -q tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_issuer_fence.py tests/integration/test_stream_recovery_contract.py` → **190 passed** (18,90 s).
- 20 kịch bản `OfflineExchange` (live + buffered × alias tool + 2 thứ tự `reasoning`/`function_call` ghi nhận từ log): cùng issuer luôn 200 và chỉ bỏ mục thiếu ciphertext; tắt `XING-8` thì **400 `invalid_history`, 0 lần gửi**; thêm tin "tiếp tục" vẫn 400; lịch sử đã có ciphertext đầy đủ thì đổi tuyến 200 (`compatible_without_summary`); thứ tự `call_id` `c1,c2,c2,c1` được giữ.
- 12 kịch bản thứ tự key: key sở hữu ở trạng thái `cooldown` đã hết hạn bị xếp sau key `active` → bản cũ 400, bản `0.8.18` 200 và gửi đúng key; cooldown còn dài hơn cửa sổ chờ 15 giây → 400 ở cả hai bản.
