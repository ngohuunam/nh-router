# INV-20261213-006 — DSH → XING-8 có 24 request liên tiếp dưới 45% trước khi Xingchi tạm ngừng phục vụ

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261213-006` · ZCode |
| Sự cố / điều tra | 13/12/2026, cutoff `23:02:40+07:00` (`16:02:40Z`), đối chiếu đến 14/12/2026 |
| Request chính | `req-aa2725aeb2c2413e99165e988451de7c` · RL 43101 · ATT 53863 · DE 121767–121770 |
| Chuỗi | RL 43040–43101 sau lọc. Đối chứng RL 43039, 43102, 43103 |
| Session / Turn mẫu | `session-0db4a57b-1697-4b95-898a-181822c68025` / `turn_7_ff788982` |
| Client / Template / Leg / Provider | `cli-dsh` / `tpl-dsh` / `XING-8` / `prov-xingchi-api` · `gpt-6.3-astra` |
| Mã sự kiện | HTTP 200 · INFO `NH_WIRE_TRACE` trong chuỗi. Sau cutoff có upstream 429 `openai_low_cache_paused` |
| Phiên bản | `config_version` 90 và 91. Chưa xác định bản daemon từ log, source khảo sát `0.8.4` |
| Phán quyết | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` xác nhận cho 429. Chưa xác định nguyên nhân làm giảm tỷ lệ cache |

## 1. Tóm tắt kết luận

Từ 22:53:39 đến 23:01:37 ngày 13/12 (+07), 24/24 request DSH kết thúc tại XING-8 có tỷ lệ cache dưới 45%. Tổng `679.013 / 6.646.111` token đạt **10,22%**. Cả ba session cùng dùng một fingerprint key, không retry hay đổi leg trong chuỗi. Xingchi trả lỗi nêu ngưỡng 45% sau mốc khảo sát. Không thể suy công thức hoặc khoảng thời gian xét ngưỡng của tài khoản từ các tỷ lệ cục bộ.

## 2. Lệnh tái hiện & truy vấn kiểm chứng

Chạy PowerShell từ máy có DB lịch sử. Chỉ đọc metadata. Để liệt kê cả 960 mẫu, thay `if r['id'] >= 43039` bằng `if low(r)`.

```powershell
Set-Location D:\Code\nh-router
@'
import sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
cut = 1797177760
rows = list(c.execute('''SELECT id, request_id, timestamp, time(timestamp,'unixepoch','+7 hours','subsec') local_time,
 substr(session_id,-8) sid, input_tokens i, cached_tokens k, provider_request_id, prefix_hash,
 key_masked, latency_ms, prior_session_turns FROM request_logs
 WHERE client_id='cli-dsh' AND leg_id='XING-8' AND timestamp<? ORDER BY timestamp,id''',(cut,)))
def low(r): return 100*r['k'] < 45*r['i']
u = [r for r in rows if r['i'] > 0]
run = u[1+max(n for n,r in enumerate(u) if not low(r)):]
print(len(rows), len(u), sum(map(low,u)))
for group in (run, [r for r in u if r['timestamp']>=cut-3600], u):
    print(len(group),sum(map(low,group)),sum(r['k'] for r in group),sum(r['i'] for r in group))
for r in u:
    if r['id'] >= 43039: print(dict(r),round(100*r['k']/r['i'],3))
for r in c.execute('''SELECT a.id, r.id, time(a.timestamp,'unixepoch','+7 hours','subsec'), a.status_code,
 r.status_code, instr(a.error_message,'openai_low_cache_paused')>0 paused, a.script_action
 FROM request_attempts a JOIN request_logs r ON r.id=a.request_log_id
 WHERE r.client_id='cli-dsh' AND a.leg_id='XING-8' AND a.attempt_kind='upstream_call'
 AND (r.id BETWEEN 43102 AND 43109 OR (a.timestamp<? AND instr(a.error_message,'openai_low_cache_paused')>0))
 ORDER BY a.id''',(cut,)): print(tuple(r))
'@ | C:\Python314\python.exe -
C:\Python314\python.exe -m app.cli --json logs trace req-aa2725aeb2c2413e99165e988451de7c
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id req-aa2725aeb2c2413e99165e988451de7c
```

## 3. Số liệu thực đo & diễn biến chuỗi lân cận

Mốc chính dùng `request_logs.timestamp < 1797177760` (giờ ghi log). Đếm dưới ngưỡng trước khi làm tròn. Tỷ lệ theo token bằng `SUM(cached_tokens)/SUM(input_tokens)`. Mọi giờ trong bảng thuộc 13/12/2026 (+07) trừ dòng lịch sử.

| Phạm vi đến trước 23:02:40 | Dưới 45% / có input | Cache theo token |
|---|---:|---:|
| Từ 22:53:39 | 24/24 | 10,22% |
| 15 phút | 36/42 | 13,15% |
| 60 phút | 90/121 | 25,64% |
| Từ 00:00 | 660/2.362 | 58,58% |
| Toàn lịch sử DSH → XING-8 từ 11/12 10:10:10 | 960/3.052 | 56,97% |

Trong 3.135 RL, 83 không có input nên tỷ lệ N/A. Có 332 dòng có input và cached bằng 0. 960 ca gồm 936 success và 24 recovered, đều HTTP 200, 6 có warning, 0 drift. Nhóm này chiếm 113.756.390/176.415.438 token input không được báo cache. Không suy chi phí thực từ token.

| Session (đuôi) | RL trong chuỗi | Cached / input (token) | Tỷ lệ | Lân cận cùng session và leg trước/sau chuỗi, đến RL 43767 |
|---|---|---:|---:|---:|
| `ec3c97d4` | 43040, 43042, 43049, 43053, 43065, 43069, 43073, 43075, 43080 | 176.712 / 1.844.348 | 9,58% | 9/0 |
| `04326957` | 43048, 43051, 43055, 43068, 43078, 43100 | 398.458 / 3.589.790 | 11,10% | 10/9 |
| `22c68025` | 43044, 43052, 43063, 43067, 43070, 43076, 43077, 43079, 43101 | 103.843 / 1.211.973 | 8,57% | 6/0 |

Đối chứng `22c68025`, cùng key `…2bbc`, prefix `a0008f06…`, 111 tools và `prior_session_turns=0`.

| RL | Giờ ghi | Cached / input | Cache | Latency (ms) | provider_request_id |
|---|---|---:|---:|---:|---|
| 43039 | 22:53:35 | 96.893 / 100.752 | 96,17% | 74.836 | `f146b863-d2f8-48ce-9257-71d52b11d201` |
| 43044 | 22:54:23 | 0 / 122.889 | 0% | 46.665 | `b56e7ebf-c236-4e53-921e-5284162c174a` |
| 43052 | 22:55:48 | 11.724 / 131.706 | 8,90% | 44.570 | `300be283-b8f3-4371-ae9a-59d22dbc0c8b` |
| 43101 | 23:01:37 | 13.580 / 139.699 | 9,72% | 50.563 | `42957fd1-2980-49d9-ae3a-41f96ede0903` |

**Ranh giới thời gian.** RL 43102 có ATT 53864 lúc 23:01:40,504 nhưng ghi lúc 23:02:40,821 (`40.563/411.859`, 9,85%). Nếu lọc theo `request_attempts.timestamp` thay vì giờ hoàn tất, toàn lịch sử có 961/3.053 upstream call có input dưới 45%, thêm đúng mẫu này. Có 256 upstream call XING-8 kết thúc request ở leg khác, đều không có input ghi nhận.

**Hậu kiểm riêng.** RL 43103 `req-fd0a72c378bf42d5876ea8a29316fa5c`, ATT 53865 lúc 23:02:42,272, upstream 429 `openai_low_cache_paused`, `script_action=next_key`, router ghi 502 lúc 23:02:45,614. Provider nêu tài khoản có cache GPT gần đây dưới 45%, tạm ngừng đến hết cửa sổ. RL 43104 thành công rồi 43105–43109 lại gặp mã này. Trước cutoff đã có 47 attempt trên 20 RL khác của DSH tại XING-8 gặp mã trên từ 17:07:45 đến 17:22:28, ở các key khác. Không gộp các 429 vào cache 0%.

## 4. Truy vết mã nguồn liên repo & kiểm chứng

- `app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py:190,228` đặt giờ ghi log. Không cộng latency để suy thời điểm kết thúc. `inbound_session_freeze/atom.py:130` và `D:/Code/protocol-bridge/src/protocol_bridge/sidecar.py:495` chỉ fingerprint một phần đầu, gồm tên tools. `openai_responses.py:90,487` có đường truyền `prompt_cache_key`.
- 24/24 `TEXT_TOOL` success với 24 provider request ID riêng, một upstream call mỗi RL, một key fingerprint, 3 prefix theo session. `client_req` và `upstream_req` khớp metadata từng cặp, có `prompt_cache_key`. ATT và RL khớp cả hai số token. 20/24 nằm trong 9–10%. Với `k=cached_tokens`, 16/20 thỏa `k == ((10*k+127)//128)*128//10` (9+7 mẫu của `ec3c97d4` và `22c68025`, 0/4 của `04326957`). Toàn lịch sử 132/146 mẫu 9–10% khớp. Đây là phép kiểm tra sau khi thấy dữ liệu, chưa cho biết cách tính của Xingchi.
- `protocol_bridge/__init__.py:402`, `turn_state.py:430`, `stream_responses.py:366`, `usage.py:216` đọc `input_tokens_details.cached_tokens` trước khi tap chuyển dòng hoặc replay qua emitter. `wire_trace.py:386` kiểm tra sequence. `app/atoms/L3_protocol_bridge/stream_precommit_shield/atom.py:15` giới hạn 16 frame / 4096 B. Live thực đo `tap_mode=false` 24/24, `non_holdable` 22, `byte_limit` 2. Không suy alias cụ thể từ mode.
- Cả hai phía đều `terminal_seen=true`, `has_usage=true` và không anomaly trên 24/24. Có 21 cặp timeline đầy đủ `response.created` → `response.completed`, 3 upstream timeline bị cắt ngắn (2 phía client cũng bị cắt). Không thấy `response.relay_ready` trong phần lưu. RL 43101 có 402 → 396 frame, không sequence drift. Wire dừng ở translator, không xác nhận socket receipt. Khác [INV-20261128-001](INV-20261128-001-xingchi-relay-ready-warning.md).
- Offline dùng `create_stream_translator('openai_responses','openai_responses',include_usage=True,verify_outbound=True,unalias_tools=...)` với `{}` và `{'pb_alias_test':'test'}`, kiểm `_tap_passthrough`. Phát `created/in_progress/completed` sequence 0–2 chứa lần lượt 24 cặp số ATT/RL. Qua `PreCommitSseShield.accept/flush`, 48/48 giữ đúng số trong `get_usage()` và terminal duy nhất, Wire OK. Không phải bản ghi SSE gốc.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

- Cùng hash và input tăng **không chứng minh** lịch sử chỉ nối dài. Có trường cache key không chứng minh cùng giá trị. UUID ghép và tương quan theo giờ không định danh pool.
- Tỷ lệ quanh 9,7% không phải một khối token cố định. Ví dụ RL 43068 có 68.783/696.011, RL 43101 có 13.580/139.699. Không nhân ngược số log để ghi nhận cache thực.
- Phải nhóm theo session trước khi so hai lượt. Trên 3.051 RL có usage và Wire, 110 dòng đầu từng phiên, không phải 1.931 lần session đổi trong log xen kẽ. 644/960 ca thấp có cùng key masked, cùng tool count và hash, input không giảm so với lần có Wire trước trong phiên. Đây là phân nhóm quan sát, không phải tỷ lệ quy lỗi.
- Số 0 trên RL có thể do thiếu trường chi tiết (`app/atoms/L3_protocol_bridge/log_event_codec/atom.py:224`). Không đồng nhất với xác nhận miss vật lý.

## 6. Phán quyết, giải pháp và hành động

**Khuyến nghị làm ngay.** Tôn trọng thời gian tạm dừng của Xingchi. Đề nghị provider đối soát các `provider_request_id` trong bảng với usage gốc, đơn vị token, cách làm tròn, phạm vi tài khoản và cửa sổ 45%. Chỉ gửi ID và giờ sau khi được phép. Ưu tiên đối chiếu RL 43039 với 43044, 43052 và 43101.

**Tùy chọn tối ưu.** Nếu lặp lại, bổ sung telemetry dùng chung tại `app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py` và `log_event_codec/atom.py` để phân biệt thiếu cached với 0, so fingerprint có khóa của cache key, tools và các đoạn đầu input trước/sau dịch. Không lưu nội dung, không biến đổi payload, kiểm cả tap và replay.

**Giữ nguyên theo thiết kế.** Không đổi key/leg chỉ vì 200 cache thấp, không retry request đã thành công, không thay shield, không bỏ warning. Đã đọc SQLite bằng `mode=ro`, tra `nhctl` và JSONL, chỉ cập nhật hồ sơ và chỉ mục. Không có bằng chứng xác nhận bug để sửa SPEC hoặc source.

## 7. Điều kiện dừng / dấu hiệu hỏng

Dừng nếu cần gọi live tốn quota, cần secret hoặc DB lỗi. Mở lại nhánh router/bridge nếu số trong SSE gốc khác số canonical, ATT hoặc RL, hoặc fingerprint đầu vào ổn định nhưng đầu ra thay đổi giữa các request tương đương. Nếu khớp, đối chiếu chính sách provider trước khi đổi routing.

## 8. Chưa làm / Chưa verify

Chưa có cache key thực, tool schema và lịch sử đầy đủ để đối chiếu, raw usage từ nhà cung cấp, receipt SDK hoặc số đo KV-cache. Không xác nhận cơ chế chia 10, chuyển pool, TTL hay chi phí tài khoản. Không có client khác cùng XING-8 trước cutoff làm đối chứng. Không gửi canary, không đổi cấu hình, không restart.

## 9. Kiểm chứng sau khi cập nhật chỉ mục

```powershell
Set-Location D:\Code\nh-router
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py
```

Đối chiếu `INDEX.md` cả bảng hồ sơ và bảng triệu chứng với mã `INV-20261213-006`. Design spec không thay thế kiểm chứng usage thực của provider.
