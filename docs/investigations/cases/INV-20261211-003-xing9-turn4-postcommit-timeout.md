# INV-20261211-003 — XING-9 tiếp tục timeout 330 giây sau delta đầu trong turn 4

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261211-003` |
| **Ngày xảy ra / điều tra** | `2026-12-11`; attempt `06:28:17.550–06:34:01.058Z` (`13:28:17.550–13:34:01.058 +07:00`) |
| **Request chính** | `req-7e2d47ce1fea42aeab517d592bdfc9fe`, trace `trc-7e2d47ce1fea42aeab517d592bdfc9fe`; `RL33790`, `ATT40932`, diagnostics `92538–92540` |
| **Chuỗi liên quan** | Snapshot đầu33841:10trước/0sau,95requests; bổ sung cutoff cuối33873:10trước/4sau cùng session/leg,99requests. Số liệu cuối và cache reported0 tại §3.4; receipt recovery3/10, sau đó cancellation5/10 tại §9.2 |
| **Session / Turn** | `35d1fe2b-912b-4f6c-ade5-e7a9485ad587` / `turn_4_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` / `XING-9` / `prov-xingchi-api` / `gpt-6.1-sol`; VISION, Responses → Responses |
| **Identity** | Fingerprint `bb5609e4d5d2c60b`, masked `sk-••••••••d18e`; prefix `eb6e8b99ea1725ff4d5a6ad00984f360`; config version `56` |
| **Provider request IDs** | `ef1be12ee08402056b6efc0de70424eb, 884d422a-bd37-4b19-9f05-a78ac76235a9` |
| **Lỗi / Cảnh báo** | Final log `502 stream_error`, `upstream_error`, `Upstream response stream timed out`; `NH_WIRE_ANOMALY`, sequence `0 <= 4` |
| **Phiên bản** | Worktree nguồn `0.7.13` tại thời điểm sự cố; HEAD `7cf85bb2c2b8c042541e8fa0ea275b31f14ea204`; dirty changes có trước phiên. Phiên bổ sung telemetry VISION đã nâng worktree lên `0.7.14` (§9.4). Chưa có build receipt xác nhận revision process lịch sử |
| **Phán quyết** | `UPSTREAM_PROXY_RELAY_DRIFT` + `EXPECTED_ROUTING_BEHAVIOR` sau commit; `KEEP_WARNING`; tái diễn cùng cơ chế đã ghi tại INV-20261211-002 |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Nguyên nhân trực tiếp quan sát được: upstream XING-9 phát một `response.output_text.delta`, rồi kết thúc bằng `response.failed` với `code=upstream_error`, message `Upstream response stream timed out`. Shield đã commit ở `06:28:30.988Z`, `tap_mode=true`, lý do `non_holdable`. Lỗi đến khoảng **330.070 giây sau commit**, tổng request **343.512 giây**; một network attempt, `stream_error → stop`.

Đây là lần tái diễn trong turn 4 của [INV-20261211-002](INV-20261211-002-xing9-330s-timeout-recovery-exhausted.md), không có bằng chứng mới xác lập lỗi parser/router. Cùng turn có 4 request, đều 502 với cùng pattern. Tới cutoff33841, toàn session có **77 request200, 15 request502, 3 request499**. Cả15 failure502 có terminal sau commit khoảng330 giây, trên hai key. Vị trí hop/deadline phía provider vẫn chưa xác định.

Cache target là **N/A**, vì không có usage; số0 trong log không chứng minh cache miss. Hai success trong cửa sổ lân cận có cache79.7525% và79.7497%. Cần phân biệt terminal upstream với native read timeout của router và phân biệt HTTP headers đã mở với status cuối502 ghi log.

**Cập nhật chốt phiên:** số liệu33841 ở trên là snapshot đầu. Cutoff cuối33873 có10request trước+4sau: session99requests (79success/16timeout/4disconnect). Target ở outer recovery3/10; T4 tiếp tục tới recovery5/10 rồi cancellation, không cạn budget10/10. Hai successT5 sau đó báo cache0% có usage, chưa xác định nguyên nhân hoặc độ đầy đủ field cache phía upstream; không dùng cache79.75% lịch sử làm kết luận hiện trạng. Chi tiết §3.4 và §9.2.

**Bổ sung hướng VISION theo yêu cầu người dùng:** tại cutoff33936,16timeout XING-9 đều nằm trongVISION của session này; trước ảnh có38TEXT success, sau chuyểnVISION có56success xen16timeout. Lịch sử trước target có12toolRead trả ảnh (9JPEG/3PNG); classifier quét cảhistory nên turn4 attachmentCount0 vẫnVISION. Probe ordinary tool-output image_url được giữ; raw body target đã hết cửa sổ rollout nên chưa chốt đủ12ảnh thực gửi hoặc nguyên nhân ảnh. Ưu tiên đối soát relay xử lý lịch sử nhiều ảnh/context dài, không kết luận toànleg thiếuVision. Chi tiết§9.3.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
Set-Location D:/Code/nh-router
C:/Python314/python.exe -m app.cli --json logs trace req-7e2d47ce1fea42aeab517d592bdfc9fe
C:/Python314/python.exe -m app.cli --json logs diagnostics --request-id req-7e2d47ce1fea42aeab517d592bdfc9fe
@'
import sqlite3
from pathlib import Path
conn = sqlite3.connect(Path('D:/Code/nh-router/data/nh_router.db').as_uri()+'?mode=ro', uri=True)
conn.row_factory = sqlite3.Row
conn.execute('BEGIN')
sid, target, cutoff = '35d1fe2b-912b-4f6c-ade5-e7a9485ad587', 33790, 33841
cols = '''id,request_id,turn_id,leg_id,status_code,input_tokens,cached_tokens,
ROUND(100.0*cached_tokens/NULLIF(input_tokens,0),4) cache_pct,
latency_ms,key_fingerprint,prefix_hash,provider_request_id'''
for condition, order in [('id < ?', 'DESC'), ('id > ?', 'ASC')]:
    sql = f'SELECT {cols} FROM request_logs WHERE session_id=? AND leg_id=? AND {condition} AND id<=? ORDER BY id {order} LIMIT 10'
    for row in conn.execute(sql, (sid,'XING-9',target,cutoff)):
        print(dict(row))
print([tuple(r) for r in conn.execute('SELECT status_code,COUNT(*) FROM request_logs WHERE session_id=? AND id<=? GROUP BY status_code',(sid,cutoff))])
conn.rollback()
conn.close()
'@ | C:/Python314/python.exe -
```

Tra ngược exact request trong kho investigations và SPEC đầu phiên không có kết quả. Tiền lệ chính là [INV-20261211-002](INV-20261211-002-xing9-330s-timeout-recovery-exhausted.md). Script truy vấn phiên này: `C:/Users/ngohu/AppData/Local/Temp/inv33790_readonly.py`; phép chiếu metadata gồm cutoff, neighbor IDs/cache/provider IDs, timelines, tần suất và cooldown lưu tại `C:/Users/ngohu/AppData/Local/Temp/inv33790_readonly.json`. Artifact Temp có thể bị dọn; bảng và kết luận trong hồ sơ giữ số liệu cần thiết để tra ngược.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Target và timeline

| UTC ngày2026-12-11 | Diễn biến |
|---|---|
| `06:28:15.176` | Request trước RL33728 kích cooldown keyA sau3 lỗi/900s,45s |
| `06:28:17.541` | Diagnostic92538: CLI-1 paused; đây là diagnostic gate, không phải network attempt trước XING-9 |
| `06:28:17.550` | ATT40932 bắt đầu XING-9, keyB |
| `06:28:30.988` | Diagnostic92539: shield commit non_holdable tại text delta, tap=true |
| `06:34:01.058` | Diagnostic92540 và final log: response.failed/upstream_error, sequence0<=4, không usage |

Shield giữ4 chunks/979B, xả5 chunks/1179B: `response.created → response.in_progress → response.output_item.added → response.content_part.added → response.output_text.delta`. Sau đó upstream có đúng một terminal `response.failed`, tổng6 events, `truncated_events=0`, `terminal_seen=true`, `has_usage=false`. Không có bằng chứng mất completion do translator tự cắt bỏ.

Final request latency343512.306ms, attempt343365.052ms, actionstop. Warning_count1/drift_count1 thuộc wire anomaly; target không có sidecar mismatch. Client request shape có471 items, upstream469 items; shape metadata riêng lẻ chưa giải thích hai message khác biệt hoặc chứng minh chúng gây timeout. Không suy payload byte-identical từ prefix hash.

### 3.2. Mười request trước và target, cùng session/XING-9

Tất cả cùng prefix `eb6e8b99ea1725ff4d5a6ad00984f360`. **A** = fingerprint `19c6748f22393f80`; **B** = `bb5609e4d5d2c60b`. T3=`turn_3_6205194c`, T4=`turn_4_0f9a1bf3`. Bảng lấy request log đã hoàn tất; không có request sau target trong cùng session tại cutoff33841.

| RL | Turn | Status | Key | Input / Cached | Cache% | Latency giây | Provider request IDs |
|---:|---|---:|---|---|---:|---:|---|
|33505|T3|200|A|180417 /143887|79.7525|119.991|`b934310a210a5269a80ea9b21b7c0366, 2b4c6262-c26c-4a0d-b4bf-b9c6a3fee58b`|
|33506|T3|502|A|0 /0|N/A|343.972|`57de518bb09bed347c29a203f7729158, 214ea60b-3d29-4cb6-ad2a-7e9dff8bedd2`|
|33507|T3|502|A|0 /0|N/A|344.542|`b935b204606a692783c2b73a07767864, 2da6a9a3-7a55-4f51-8ac4-00252af4411a`|
|33508|T3|502|A|0 /0|N/A|345.410|`4cff8d363b2061f44284df69d99d9a67, da501d92-6ac5-40cc-8b41-cfabd7a43bdf`|
|33509|T3|200|B|185252 /147738|79.7497|168.374|`50c279f43580ca1b5244c8a3cd2b3089, 5a0301ed-eaad-463c-91ec-528de2a588b5`|
|33510|T3|502|A|0 /0|N/A|343.617|`d90da6629288aa415f64c28e0fe4b850, 8e45a707-1afc-448e-acce-b29f01a558fd`|
|33511|T3|502|B|0 /0|N/A|344.722|`af1ce0bc7f071e8b28210ad45c7fc648, 61dd04b4-f23e-4ef6-bafb-07dd7cd59876`|
|33577|T4|502|A|0 /0|N/A|343.314|`2b0dde6b52042a6b06aab4f9a5a4e15b, 3d93e7ca-032b-477b-b050-b0813a652d63`|
|33663|T4|502|A|0 /0|N/A|343.351|`fff6992bd6c86af47917f69fc0b1487c, 6994b332-c89d-4e6a-baa2-4e1f95ce4b2d`|
|33728|T4|502|A|0 /0|N/A|344.032|`16e5d8ea43c1d5c41e630bf2aa5cd78a, 30a9efa1-6cc4-470e-a7c1-d745eaa66c54`|
|**33790**|**T4**|**502**|**B**|**0 /0**|**N/A**|**343.512**|`ef1be12ee08402056b6efc0de70424eb, 884d422a-bd37-4b19-9f05-a78ac76235a9`|

Hai success có weighted cache `291625/365669 =79.7511%`. Phép truy vấn dùng `NULLIF(input_tokens,0)` để failure có cacheNULL/N/A, tránh tính0%. Các provider request IDs khác nhau cho biết những upstream calls khác nhau, không xác lập pool đằng sau.

Cả15 failure502 trong session cùng timeline6 events và sequence anomaly. Khoảng terminal tới sau commit (dùng timestamp final log, có sai số vài ms so với terminal): **330.003–330.343s**. Riêng4 request T4 lần lượt330.021/330.052/330.041/330.070s. Không có success T4 tại cutoff. Toàn retained DB tới cutoff có35 attempts mang exact message timeout: XING-9/upstream_error15, XING-5/upstream_error8, XING-5/code rỗng8, FAN-5/stream_timeout1, XING-2/stream_timeout1, XING-4/code rỗng1, XING-8/code rỗng1. Không gộp tất cả thành cùng nguyên nhân chỉ từ message.

### 3.3. Cache identity và cooldown

Diagnostic cooldown của keyA tại RL33728 ghi `cred_id=cred-dee24f217d56`, `burst_count=3`, `cooldown_seconds=45`, `cooldown_until=1796970540.162`. Ba request T4 trước đều dùngA, rồi target dùngB khoảng2.4s sau lỗi thứ3. Đây là chuyển key sau ngưỡng lỗi hệ thống lặp, phù hợp Cache-Safe Priority#1. Không có cooldown mới ở target và không đề xuất xoay key sớm hơn.

Tìm exact request trong `data/logs/nh-router.jsonl` và `data/logs/nh-router.log` không thấy; vì vậy chứng cứ runtime chính của target là diagnostic_events SQLite đã lưu, không dựng thêm JSONL receipt. Log còn giữ và DB không nhất thiết có cùng độ bao phủ.

### 3.4. Bổ sung request phát sinh trong lúc điều tra — cutoff cuối33873

Sau snapshot đầu33841, receipt client cho thấy đã có lượt tiếp theo, nên truy vấn read-only bổ sung cố định `RL<=33873`. Kết quả cuối **10 trước+4 sau** target; toàn session99requests: **79x200,16x502,4x499**. T4 kết thúc với5timeout và1disconnect; hai success sau đó thuộc **turn5**, không phải recovery thành công trong query T4. Không tiếp tục đuổi theo dữ liệu live sau cutoff cuối.

| RL / request | Turn | Final UTC | Status | Key | Input / Cached | Cache% | Latency giây | Provider request IDs |
|---|---|---|---:|---|---|---:|---:|---|
|33850 / `req-e47c7c70f1c74c9d9c69a4f81a0ed0c7`|T4|06:39:50.473|502|A|0 /0|N/A|344.414|`3f3104413cbab636a648f7bf333c6fbf, b266e725-3200-4c0b-992e-1593e965e993`|
|33856 / `req-1c32237b4d564871a091efa93dd282e4`|T4|06:40:25.318|499|A|0 /0|N/A|32.772|`f361d0826e4b2941155c51758ae23fe9, 142079cb-279e-4f70-adb8-cf88447b2515`|
|33865 / `req-a700963c507248aca32bc3d20801eabe`|T5|06:41:40.953|200|A|185906 /0|0% reported|68.612|`4504c77388bb796bc868dd8e87e9471d, 8ce5d9dc-35e4-4a01-839c-1543c89980c3`|
|33867 / `req-33b58b2b8cc746acbb2eeb61b2a5245b`|T5|06:41:56.542|200|A|189091 /0|0% reported|12.474|`09975900a38b899d9fc862dc235ef6b9, 43c53261-3dd4-477d-9c5f-d62dd0a0bb3c`|

Tất cả cùng session/leg/prefix và config56. RL33850 có6events giống target, timeout tới330.032s sau commit. RL33856 chỉ5events, terminal_seenfalse/has_usagefalse, không sequence anomaly: cancellation sau commit khoảng18.682s, không phải một timeout330s khác.

Hai success T5 có has_usagetrue; vì input_tokens>0 nên `cached_tokens=0` ở đây là **tỷ lệ cache được ghi nhận0%**, khác failureN/A. RL33865 có800events nhưng timeline chỉ giữ47events, truncated_events753; terminal_seen/has_usage/ok đều true, không suy terminal vắng mặt từ timeline bị rút gọn. RL33867 có49events đầy đủ, response.completed; shield commit byte_limit tại response.created21781B nhưng vẫn success. Các success có attempt usage và final usage khớp; chưa có raw upstream usage để phân biệt giá trị0 thật với field cache vắng/không được báo. Không tuyên bố cache đã phục hồi79.75%, và cũng chưa gán việc giảm reported cache cho đổi pool, payload mutation hoặc timeout. Prefix hash/cùng key không chứng minh toàn body hoặc pool giống nhau; cần raw zero-content usage-presence và provider receipt nếu mở nhánh điều tra cache tiếp.

Artifact bổ sung: `C:/Users/ngohu/AppData/Local/Temp/inv33790_followup.py` và `C:/Users/ngohu/AppData/Local/Temp/inv33790_followup.json`, chỉ metadata; CLI trace riêng2success đã đối chiếu. Kết luận cuối: lỗi upstream timeout lặp được xác nhận, còn cache reported0 trên turn5 là phát hiện riêng chưa chốt nguyên nhân.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Graphify được gọi trước source exploration, commit graph khớp HEAD. Kết quả query rộng có một số signature bị cắt, nên source post-byte và fixture đã được đọc trực tiếp; không lấy signature-only làm full implementation proof.

- [stream_precommit_shield/atom.py](../../../app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py): text delta là non-holdable. Target chưa chạm cap16chunks/4096B; tăng cap không thay đổi commit do nội dung.
- [stream_live_sse/atom.py](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py): parse/observe trước khi giữ hoặc thay terminal; stream đã phát nội dung không dispatch/nối response khác.
- [stream_post_byte_outcome/atom.py:46](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L46): extractor chọn final log status; [dòng60–79](../../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py#L60) xử lý stream_error/error-script và burst history.
- [stream_terminal_error/atom.py](../../../app/atoms/L3_protocol_bridge/stream_terminal_error/atom.py): classifier/formatter có thể chuẩn hóa timeout thành server_error với message504, trong khi extractor post-byte ghi final log502. Đây là khác tầng, không phải HTTP headers504.
- `D:/Code/protocol-bridge/src/protocol_bridge/turn_state.py`, `stream_responses.py`, `wire_trace.py`: tap success frames giữ raw, replay qua emitter; observer giữ upstream sequence regression. Phép probe §9 xác nhận `_tap_passthrough` và alias map thật ở cả2 mode, không suy mode từ tên test.

Log `client_res` là output translator, không phải receipt socket/SDK. Chỉ metadata router chứng minh được shield release và kết quả terminal; kết luận client recovery phải dựa receipt riêng §9. Không coi `client_res.schema_ok=true` là success hoặc lý do bỏ warning upstream.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI cần tránh | Sự thật ĐÚNG |
|---|---|
|Timeout là router chạm read timeout300s|Có terminal SSE response.failed/upstream_error từ upstream, khoảng330s sau commit; hop tạo deadline chưa xác định|
|Log502 nghĩa client nhận HTTP headers502|Headers có thể đã200; status log phản ánh kết quả cuối stream, cần receipt client|
|Tăng shield cap sẽ giữ được stream này|Cap chưa chạm; delta text khiến non_holdable commit|
|Chuyển toàn bộ stream_error sang next_leg sẽ cứu stream đã phát|Nối response sau nội dung đã phát phá hợp đồng; cần recovery trước khi phát hoặc request mới ở client|
|Cache0% gây lỗi|Không usage nên N/A; hai success quanh lỗi vẫn79.75%|
|Key bị xoay sau một lỗi đơn lẻ|RL33728 đạt3 lỗi và cooldown45s rồi target dùngB|
|Sequence lùi là nguyên nhân timeout đã được chứng minh|Nó cùng xuất hiện ở frame lỗi upstream; quan hệ nhân quả chưa được xác lập|
|Receipt recovery10/10 của INV-002 áp dụng cho request này|Đó là turn3; request hiện tại turn4, cần receipt mới|
|VISION nghĩa lượt hiện tại vừa đính kèm ảnh hoặc leg không hỗ trợ ảnh|Classifier quét cảhistory/tool outputs; nhiềuVISIONsuccess và16timeout cùngsession, cần kiểmmultimodal workload; attachmentCount0 không loại ảnh cũ|
|471→469items chứng minh bị cắt2ảnh|Chỉ giảm2message cấpngoài; probe instruction merge tái hiện-2 và giữURLảnh. Exactbody target đã hếtrollout nên chưa chốt|

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay:** đối soát phía `prov-xingchi-api` bằng provider request IDs target và cửa sổ06:28:17–06:34:01Z, kèm4 request T4. Cần tìm deadline/queue/processing ở relay tạo pattern330s sau delta đầu. Đây là bằng chứng đủ cho lỗi terminal upstream tái diễn, chưa xác định code nội bộ provider. Không đổi payload/key/cache prefix và không ảnh hưởng tap/replay. Phiên này không gửi thông tin ra provider.

**Theo dõi cache riêng:** hai successT5 ghi0cached trên input>0; cần kiểm metadata presence của `usage.input_tokens_details.cached_tokens` và receipt provider trước khi kết luận pool cache mất hoặc sửa translation. Giữ nguyên payload/key trong phép đo đối chứng; phiên này chưa sửa parser hoặc thu raw usage.

**Tùy chọn tối ưu:** nếu cần che lỗi bằng buffering/recovery, cấu hình hẹp `NH_STREAM_RECOVERY_POLICIES` cho `cli-zcode`/`XING-9` theo [STREAM-RECOVERY](../../backend/STREAM-RECOVERY.md), hoặc tiếp tục gateway đã mô tả trong [INV-20261210-001](INV-20261210-001-xing2-harness-interrupted-stream.md). Acceptance cần xác minh endpoint thực, deadline client, cancel/cleanup và budget tổng trước khi triển khai. Default budget120s không đủ đợi failure330s rồi retry. Giữ same-pair retry, request bytes/headers/history/encrypted_content; không chồng nhiều tầng retry thiếu budget tổng. Atom liên quan: `stream_recovery_budget`, `stream_buffered_recovery`, `stream_terminal_error`; gateway ngoài repo tại `D:/Code/customization/stream-recovery-gateway`. Probe offline pass không chứng minh runtime đã bật policy hoặc request hiện tại qua gateway.

**Giữ nguyên theo thiết kế:** shield cap16/4096B, live `stream_error=stop` sau commit, warning sequence, ngưỡng cooldown3/900s và cache identity. Không sửa parser để ignore failure hoặc cắt history/tools để chữa timeout chưa rõ nguyên nhân. Phương án khuyến nghị là đối soát nguyên nhân330s trước, sau đó chọn một tầng buffered recovery có budget và receipt end-to-end rõ ràng nếu cần.

**Đã thực hiện:** trace/diagnostics, tra tiền lệ, SQLite snapshot chỉ đọc, 10 request trước/0 sau, cache/provider IDs/timeline/cooldown, probe4 tình huống tap/replay live/buffered, hồ sơ và INDEX. Không sửa source/router/bridge/client, catalog hoặc DB live; không restart/reload, không gửi paid upstream, không commit/push. Các source/version/UI thay đổi sẵn thuộc công việc trước phiên.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Capture chứng minh router tự dispatch/nối attempt sau nội dung, phát completion giả hoặc để tool của failed attempt thực thi: mở bug router/bridge.
- Buffered/gateway làm lộ partial content, thay payload/cache identity, retry denial sai hợp đồng, vượt budget hoặc rò socket khi cancel: dừng nghiệm thu remediation.
- Cần xác định hop tạo deadline330s: thu provider receipt/raw timing; tăng read timeout riêng lẻ chưa phải bằng chứng sửa đúng.
- SQLite corrupt hoặc secret chưa redaction: dừng theo guide; truy vấn phiên này không gặp các dấu hiệu đó.

## 8. Chưa làm / Chưa verify

- Chưa có raw upstream SSE, nội dung delta, heartbeat hoặc trace relay; metadata không xác định vì sao timeout330s hoặc hop sở hữu deadline.
- Snapshot đầu33841 chưa có request sau; khi receipt mới xuất hiện đã bổ sung4request tại cutoff cuối33873 (§3.4), không chờ đủ10request sau. Chưa có raw usage-presence/provider receipt giải thích cache reported0% của2successT5.
- Chưa chứng minh payload byte-identical giữa các request live hoặc giải thích chênh471→469 input items.
- Chưa thay endpoint/policy, khôi phục gateway, gọi canary trả phí hoặc kiểm chứng success end-to-end sau triển khai.
- Không chạy full backend/UI build vì chỉ sửa tài liệu; không kế thừa số tests phiên trước làm kết quả mới. *(Ghi chú: câu này mô tả phiên điều tra chỉ-đọc; phiên bổ sung telemetry `0.7.14` tại §9.4 **đã** sửa source và đã chạy build/UI/native, xem §9.4.)*

## 9. Bằng chứng kiểm chứng và receipt client

### 9.1. Probe offline hai mode

Chạy lại script đã đọc `C:/Users/ngohu/AppData/Local/Temp/wire_probe_task1.py` trên source hiện tại. Script chỉ dùng `OfflineExchange`/MockTransport và DB Temp, không có upstream thật; schema/order/sequence/exact error khớp target, delta thay bằng marker synthetic. Kết quả mới tại `C:/Users/ngohu/AppData/Local/Temp/wire-probe-task1/result.json`.

| Scenario | Mode được assert | Dispatch | Kết quả |
|---|---|---:|---|
|live replay|`_tap_passthrough=false`, alias map không rỗng|1|Một event:error/server_error/upstream_code=upstream_error; không completed/[DONE]; DB502/stream_error/stop; failed sidecar writes0|
|live tap|`_tap_passthrough=true`, alias map rỗng|1|Cùng hợp đồng lỗi; commit do text delta; giữ sequence anomaly0<=4|
|buffered replay|false trên cả2 attempt|2|Attempt504/retry → cùng leg200; request URL/headers/body bằng nhau; không phát failed marker; success completion/usage|
|buffered tap|true trên cả2 attempt|2|Cùng hợp đồng buffered; chỉ output success được phát|

**4/4 probe PASS**, exit0. `classify_terminal_stream_error(ERROR)=(504,'server_error')`, extractor502; downstream live message là `504 upstream stream failed: Upstream response stream timed out`, DB final502. Success buffered có sidecar writes4 từ success, không diễn giải thành failed sidecar commit; usage100input/20output/80cached chỉ thuộc success. Đây là fixture tức thời, không mô phỏng chờ330s thật hoặc deadline runtime client.

### 9.2. Receipt ZCode

Nguồn `C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-11.jsonl:9986–10155`, được đối chiếu bằng script whitelist `C:/Users/ngohu/AppData/Local/Temp/client_receipt_rl33790.py`. Root đã đọc script và artifact `C:/Users/ngohu/AppData/Local/Temp/client_receipt_rl33790_metadata.jsonl` gồm43 dòng metadata, không có prompt/output/raw headers/secret. Correlation qua session UUID, thời gian dispatch/headers/commit/end, không join trực tiếp bằng router request ID hoặc router turn: các định danh đó không có trong log client.

- Dòng10080: internal request `041c4dad-e9ae-46c5-a423-7e19ea1aeefe` started06:28:16.823Z; fetch10082 lúc06:28:17.226Z. Query `01a263b9-dcaf-7793-91b6-d3ac5aaa4817`, iteration0, client turn `turn_f6f3a284-0fd6-4fed-8ea3-d806d5dc9847`.
- Dòng10083: headers200 lúc06:28:30.991Z, khớp shield commit+.003s; first content10084 lúc06:28:31.001Z, commit+.013s.
- Dòng10098: SDK failed06:34:03.386Z, duration346342ms, `baseURL=http://127.0.0.1:8000/v1`, adapter attempt1/maxAttempts11/maxRetries10, retryablefalse, textDeltaChars1/reasoningDeltaChars0/toolCallCount0; `ProviderBusinessError/PROVIDER_BUSINESS_ERROR`, timeout flag có trong message.
- Dòng10100: outer runtime `streamRecoveryRetryNumber=3`, max10, from `02301afe-e9a2-4e9e-b942-af0c30f1b691`. Dòng10101 canRetryfalse là adapter, không phủ định outer recovery.
- Dòng10107–10136: internal request kế `39548f06-d850-417f-bbbe-0daeb6660bb5`, started06:34:04.807Z, headers20006:34:20.459Z; SDK timeout06:39:51.562Z, duration346782ms; outer recovery4/10 from target. Correlation RL33850 khớp shield06:34:20.441Z và final06:39:50.473Z.
- Dòng10142–10155: internal request `b0ce98ee-cdd4-45d2-af8c-757a1b371451`, started06:39:51.968Z, headers20006:40:06.637Z. SDK cancelled06:40:25.420Z, duration33465ms; outer recovery5/10; turn.failed06:40:25.479Z với `TURN_CANCELLED/model_request_cancelled`. Correlation RL33856 có commit06:40:06.636Z và disconnect06:40:25.318Z. Receipt chứng minh cancellation ở tầng client/runtime, chưa xác định ai hoặc UI nào phát lệnh hủy.

Toàn query có6 requests: initial+5 outer recoveries,5failed+1cancelled,0success. Target là recovery3/10, **chưa cạn budget**; turn kết thúc do cancellation ở recovery5/10. Đây khác turn3 của INV-002 đã tới10/10. Cả đường target và các recoveries quan sát được đi trực tiếp8000, không qua gateway8001; phiên này không suy tình trạng liveness hiện tại của gateway từ receipt endpoint.

### 9.3. Bổ sung điều tra theo hướng VISION — 2026-12-11

**Yêu cầu bổ sung:** kiểm riêng giả thuyết ảnh gây lỗi thay vì chỉ dừng ở nhãn timeout. Snapshot mới cố định `RL<=33936`, không thay số liệu lịch sử33841/33873 trong các mục trước. Phán quyết cập nhật: **VISION/history-multimodal là hướng đối soát ưu tiên có tương quan thực đo; chưa chốt quan hệ nhân quả hoặc kết luận XING-9 không hỗ trợ ảnh.**

#### A. Thống kê phân lớp và mốc chuyển sang ảnh

| Phạm vi tại cutoff33936 | TEXT_TOOL | VISION |
|---|---|---|
|Session target|38success,3disconnect,0timeout502|56success,16timeout502,1disconnect|
|Toàn lịch sử XING-9 còn giữ|430success,3disconnect,1lỗi502 sau13.820s|181success,16timeout502,1disconnect|

Toàn bộ16timeout `upstream_error/Upstream response stream timed out` của XING-9 thuộc **một session này, đều VISION**; không có cùng exact timeout trên TEXT_TOOL của XING-9 tại cutoff. Không dùng16/198Vision so với1/434Text như tỷ lệ nhân quả toàn hệ thống:16lỗi bị gom cùng session/payload family, không phải16thí nghiệm độc lập.

Mốc đầu VISION là `RL33293 / req-c90413696d6243c189cd618baabcd5c1`, hoàn tất03:43:03.749Z, input130066, duration87.418s. Trước đó `RL33291` TEXT_TOOL/input125885 hoàn tất18.937s. Có **5successVISION trước timeout đầuRL33338**, rồi nhiều success xen lỗi: RL33328 success208.987s; RL33338/33339 timeout; RL33340 success254.542s với cùng top-level shape289→287items như hai lỗi. T3 có39Vision success+11timeout; T4 có5timeout+1disconnect; T5 có17Vision success. Cùng leg còn125Vision success ở3session khác. Bằng chứng này bác giả thuyết mọi request có ảnh đều lỗi; phù hợp hơn với vấn đề workload/history/ảnh cụ thể hoặc giới hạn xử lý relay, chưa phân biệt được từng khả năng.

Artifact truy vấn chỉ đọc: `C:/Users/ngohu/AppData/Local/Temp/inv33790_vision_db.py`/`.json`, `inv33790_vision_neighbors.py`/`.json`. Các bản chiếu giữ số lượng, request IDs, public caps, cache, timeline; không credential hoặc nội dung prompt/ảnh.

#### B. Ảnh tới từ lịch sử tool, không cần attachment mới ở turn4

`C:/Users/ngohu/.zcode/cli/log/zcode-2026-12-11.jsonl:9972` ghi attachmentCount0 cho turn4; giá trị này chỉ mô tả attachment lúc nhận input mới. [request_classifier/atom.py:66](../../../app/atoms/L2_domain/request_classifier/atom.py#L66) quét toàn bộ lịch sử dict/list trong input/messages, bao gồm outputlist của function_call_output, không giới hạn last user. Vì vậy ảnh cũ của tool đủ giữ nhãnVISION.

Đọc SQLite client `C:/Users/ngohu/.zcode/cli/db/db.sqlite` bằng URI `mode=ro`, giới hạn đúng session UUID, join message/part để chiếu metadata: có **12 tool Read hoàn tất trước target dispatch**, output đánh dấu9image/jpeg+3image/png và modelContentLayout tham chiếu attachmentIndex0. Nhóm đầu3ảnh tại message sequence53 kết thúc03:41:34.497–03:41:35.703Z, ngay trước RL33293 chuyểnVISION. Sau đó2ảnh ở sequence77 (04:33:38–39Z),6JPEG ở sequence89 (04:49:44–51Z),1PNG ở sequence94 (05:03:27.274Z). Đây là lịch sử ảnh tích lũy thực, không chỉ suy từ badge. Artifact `C:/Users/ngohu/AppData/Local/Temp/inv33790_tool_media.py`/`.json` giữ part/call IDs, thời gian, tool, MIME marker/counts; không đường dẫn ảnh, text hay bytes ảnh.

Đối chiếu rollout đúng session `C:/Users/ngohu/.zcode/cli/rollout/model-io-sess_35d1fe2b-912b-4f6c-ade5-e7a9485ad587.jsonl:1`: request muộn hơn bắt đầu07:01:53.289Z vẫn có **12 input_image trong function_call_output khớp đúng12 call IDs** kể trên (ngoài6ảnh phát sinh sau target). Rollout đã reset vì file vượt64MiB, nên chỉ còn7records từ07:01:53Z; exact target06:28Z không còn. Do đó xác nhận các tool ảnh đã tồn tại trước target và còn trong lịch sử muộn hơn, **chưa có exact body receipt để khẳng định target gửi đủ12ảnh hoặc ảnh nào gây lỗi**. Các image_url trong rollout là bản lưu đã rút gọn/ẩn dữ liệu; không suy kích thước, URL thật, decode success từ độ dài59ký tự. Artifact metadata `inv33790_rollout_vision.py`/`.json` không ghi raw URI/data.

#### C. Gate cho phép và giới hạn trace

Catalog hiện đọc và snapshot routing56 đều ghi `XING-9 VISION={supported:true,mode:allow}`, TOOLallow; XING-8 tương tự. `cli-zcode` hiện gán cảTEXT_TOOL vàVISION vào `tpl-zcode`. [capability_and_gate/atom.py:122](../../../app/atoms/L2_domain/capability_and_gate/atom.py#L122) kiểm capability khai báo của leg; allow không phải phép đo vendor decode/nhận diện ảnh. Target đã qua gate và gọi upstream, không phải VISION Block.

`D:/Code/protocol-bridge/src/protocol_bridge/wire_trace.py:128–140` với Responses chỉ đếm input items cấp ngoài; không có nested image count/source kind/detail/role. Bởi vậy schema_ok=true và471→469items không chứng minh ảnh còn đủ, cũng không chứng minh bị mất2ảnh. Chênh -2message còn có trên nhiều TEXT success trước khi ảnh xuất hiện.

#### D. Probe offline đường ảnh và giới hạn riêng của bridge

Child và root chạy lại `C:/Users/ngohu/AppData/Local/Temp/inv33790_vision_offline.py`, artifact `.json`, báo cáo `inv33790_vision_findings.md`; **15case assertions PASS**, socket/SQLite bị audit hook chặn, ảnhPNG synthetic1x1, không HTTP thật. So cả `protocol_bridge.translate_request` trực tiếp lẫn router `translate_for_attempt`; caller payload giữ nguyên.

- User image, ảnh user trong history, ảnh trong function_call_output list: classifierVISION và SHA256 của image_url giữ nguyên qua translationResponses→Responses. JSON ảnh nhúng text vẫnTEXT_TOOL, string giữ nguyên.
- Tái hiện471→469 bằng3leading system/developer messages gom thành1developer, ảnh vẫn giữ nguyên. Empty assistant hoặc reasoning rỗng cũng có thể giảm item; target giảmmessage chứ reasoning/tool không đổi, nhưng chưa có body gốc xác định role nên không chốt instruction-merge là cơ chế thực tế.
- Phát hiện **giới hạn riêng, chưa gán cho target**: message input_image có detail=high bị rơi detail; file_id-only mấtfile_id rồi xuất image_url rỗng. Source `D:/Code/protocol-bridge/src/protocol_bridge/openai_responses.py:589–590,610–611`. FixturePASS ở đây nghĩa xác nhận hành vi hiện tại, không phải bảo toàn đúng mọi field. Target chưa có evidence dùngfile_id/detail. Top-level/leading-system image edge shapes cũng có thể bị bỏ, chưa xác minh tính hợp lệ vendor; không quy cho request này.
- Tap/replay chỉ điều khiển response stream; request translation diễn ra trước đó. Các bằng chứng hai response mode §9.1 vẫn giữ nguyên, không biến probe ảnh thành live canary.

#### E. Hướng xử lý ưu tiên sau kiểm Vision

**Khuyến nghị làm ngay:** đối soát provider theo **Responses multimodal tool-output history**: ảnh từRead được gửi trong function_call_output, số lượng tích lũy, MIME9JPEG/3PNG trong lịch sử trước target, long context khoảng130k–185k+ ở các success lân cận, và deadline330s sau textdelta đầu. Cần provider trace xác nhận decode/download/queue/vision processing/time limit; không khẳng định do image limit vì chưa có contract hoặc exact body. Giữ nguyên payload/key khi đo; không tự cắt ảnh/lịch sử để che lỗi.

**Tùy chọn vận hành:** tách ôVISION của cli-zcode sang template chuyênVision hoặc bỏXING-9 **chỉ trên dâyVision** sau khi nghiệm thu một leg/model với cùng dạng tool-output images; không block toànXING-9 hoặc đổiTEXT_TOOL chỉ từ một session. XING-8 cùngprovider/model nên chưa là đối chứng độc lập. Thao tác dự kiến qua nhctl draft assign/validate/simulate/diff/commit; phiên này không tạo draft/commit hoặc thay route. Đổi leg có thể mất prompt cache/issuer binding, cần cân nhắc trước so với cùngpair; buffered recovery riêng lẻ cũng không sửa incompatibility ảnh nếu có.

**Tùy chọn observability/bug riêng:** bổ sung zero-content nested image counts/source kinds/file_id/detail presence trước/sau translation để phân biệt ảnh mất/không tải được; xem wire_trace.py128–140. Việc sửa bridge bảo toàndetail/file_id cần regression riêng và review cảtap/replay, không đưa field vào ignore list hoặc đổi cache prefix. Không triển khai trong phiên chỉ điều tra.

**Giữ nguyên theo thiết kế:** gateVISIONallow, warning, cooldown3/900s, postcommitstop; chưa có căn cứ source router làm mất ordinary tool-output image_url. Chưa kiểm bytes/dimensions ảnh thật, receipt upstream hoặc chất lượng thị giác. Kết luận đúng mức là **lỗi tập trung sau khi lịch sử có ảnh, cần ưu tiên đối soát multimodal workload; chưa chứng minh ảnh là nguyên nhân đủ hoặc XING-9 thiếuVision hoàn toàn**.

**Kiểm chứng bổ sung:** `tests/atoms/test_L2_request_classifier.py`, `tests/atoms/test_L2_capability_and_gate.py`, `tests/atoms/test_L3_outbound_translator.py`: **50 passed in2.96s**, exit0; sau cập nhật hồ sơVision, `tests/test_design_spec.py` **15 passed in1.04s**, exit0. Không dùng15case để cộng vào50test hoặc gọi tất cả case là thành công bảo toàn ảnh. Không sửa source/config/DB live và không gửi canary trả phí.

### 9.4. Bản vá source `0.7.14` — telemetry VISION zero-content (2026-12-11)

Kết luận §9.3 chỉ ra rằng metadata hiện có **không đủ** để đo giả thuyết ảnh lớn/context overflow: `NH_WIRE_TRACE` không đếm ảnh lồng trong lịch sử, `request_classifier` chỉ dùng heuristic `chars/4 + 256/ảnh`, log client chỉ có `attachmentCount`. Vì vậy phiên này bổ sung telemetry đo được, **vẫn read-only với dữ liệu** (không lưu nội dung ảnh/prompt/URL/file ID).

**Atom mới (tổng `164`):**

- `L0_foundation/vision_image_probe` (#162): `inspect_image_source()` đọc MIME từ magic bytes và kích thước từ header PNG IHDR / JPEG SOF / GIF logical screen / WebP VP8|VP8L|VP8X; chỉ slice tối đa `65,536` ký tự base64 + tối đa `4` ký tự tail; **không IO, không fetch URL/file_id**, không decode toàn ảnh.
- `L0_foundation/vision_payload_metrics` (#163): `summarize_vision_payload()` duyệt có giới hạn (`MAX_NODES=20000`, `MAX_DEPTH=64`, `MAX_PROBED_IMAGES=128`) qua `messages`/`input`/`contents`/`system*`/`instructions`, gồm ảnh lồng trong `function_call_output`/Gemini `functionResponse.response`; bỏ tool arguments/definitions để không đếm ảnh giả.
- `L3_protocol_bridge/vision_request_diagnostics` (#164): `record_vision_request()` phát `NH_VISION_REQUEST_METADATA` (INFO, category `vision_request`, `context_json <= 4096` bytes) kèm ngân sách catalog (`max_context`, `allow_context_up_to`, `allow_output_up_to`, requested output, routing estimate) và `input_tokens=null` để tách khỏi usage thật.

**Điểm gắn:** `stage=inbound` trong `L3/inbound_adapter.adapt_inbound_request` (vẫn ghi khi `gate_blocked`/`unassigned`), `client_req` trước và `upstream_req` sau `translate_for_attempt` trong `L3/upstream_attempt_io.prepare_attempt_wire`. So sánh `client_req` với `upstream_req` cho phép thấy ảnh mất qua translation **mà không đọc payload**. `L3/log_event_codec` được allowlist 5 key đếm số mới để redaction không thay bằng `[REDACTED]`.

**Bất biến giữ nguyên:** payload/header/cache identity không đổi (`prepare_attempt_wire` trả cùng `tx`), không đổi gate/retry/key/cooldown, không collector thì no-op trước mọi scan, mọi lỗi đo chỉ phát `NH_VISION_METADATA_UNAVAILABLE` với thông điệp cố định.

**Lưu ý trung thực về số liệu:** `image_tokens_reference_low = 85*count` và `image_tokens_reference_high` theo công thức `85 + 170*tiles` (fit `2048x2048`, chỉ downscale cạnh ngắn về `768`) là **hai scenario legacy OpenAI để tham chiếu**, không phải token thật của `gpt-6.1-sol`, không phải bound và không được dùng trong gate. Ảnh `url`/`file_id` chỉ biết **có mặt**: byte/dimensions `unknown`, tăng `unknown_byte_images`, **không** được hiểu là ảnh nhỏ.

**Kiểm chứng:** focused + caller `121 passed` (`4.98s`); integration `tests/integration/test_vision_metadata_contract.py` `109 passed` (`4.58s`) phủ tap/replay × live/buffered, retry giữ identity, `503` vẫn log `inbound`, SQLite roundtrip, không lộ `image_url`/`call_id`; caller + `test_arch_guard.py -k "not test_b10_ui_untouched"` `127 passed, 1 deselected` (`66.87s`); design/version `15 passed`. `B10` loại vì `ui/` dirty sẵn + buộc đồng bộ version/rebuild. Build Web `0.7.14` PASS (Vite `7.3.8`, 216 modules); UI `217/217` PASS; native `cargo build --release --locked --offline` PASS.

**Chưa verify:** upstream/tokenization vendor thật, ảnh URL/`file_id` (không fetch), payload sau `RC11`, DB/runtime live. **Không đổi phán quyết §9.3**: telemetry mới chỉ làm giả thuyết **đo được**, chưa chứng minh ảnh là nguyên nhân đủ. Hợp đồng và cách tra log: [VISION-REQUEST-TELEMETRY](../../backend/VISION-REQUEST-TELEMETRY.md).

### 9.5. Kiểm chứng tài liệu và hợp đồng

- Chạy lại5 file focused: `tests/atoms/test_L3_stream_terminal_error.py`, `tests/atoms/test_L3_stream_precommit_shield.py`, `tests/atoms/test_L3_stream_live_sse.py`, `tests/atoms/test_L3_stream_post_byte_outcome.py`, `tests/integration/test_stream_recovery_contract.py` bằng `C:/Python314/python.exe -B -m pytest -q -p no:cacheprovider`: **168 passed in31.50s**, exit0. Đây là kết quả mới của phiên, không kế thừa số liệu INV-002.
- `C:/Python314/python.exe -B -m pytest -v -p no:cacheprovider tests/test_design_spec.py`: **15 passed in4.11s**, lần kiểm lại cuối sau cập nhật receipt/INDEX **15 passed in3.18s**, exit0; bao gồm version và investigation guard. Ở phiên điều tra chỉ sửa Markdown nên giữ version `0.7.13`, không build UI; phiên telemetry `0.7.14` (§9.4) đã build lại và đồng bộ version.
- Assertions trên snapshot33841: cả15 failure có đúng6-event timeline, sequence0<=4, has_usagefalse: PASS. Probe4 tình huống ở §9.1 PASS; không cộng4 probe vào168 tests.
- Review diff INDEX giữ nguyên các entry có trước phiên. `git -c core.whitespace=cr-at-eol diff --check -- docs/investigations/INDEX.md` exit2 vì hai Markdown hard-break trailing spaces đã tồn tại ở dòng3–4; không coi check thô làPASS, không churn định dạng các dòng không liên quan. Hồ sơ mới được kiểm riêng đủ9 mục, liên kết và không có marker pending trước khi hoàn tất.
