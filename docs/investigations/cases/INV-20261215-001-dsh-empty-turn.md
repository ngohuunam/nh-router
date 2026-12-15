# INV-20261215-001 — DSH dừng sau suy luận trên deepseek-flash-economy

## 1. Tóm tắt kết luận

Phiên `session-419e6662-adde-4973-8745-f4476d14074e` dùng DSH Desktop `0.3.0-rc.1`, billion-context `0.1.219` và pi-ai `1.9.0`. Lượt 9 và 10 đi qua Chat Completions trực tiếp với `xhigh`. Cả hai lần ACP thử lại một lần rồi báo `PI_AI_ERROR` do thiếu câu trả lời và lệnh công cụ. Profile giới hạn toàn bộ đầu ra ở 512 token. Đây là nguyên nhân có bằng chứng mạnh nhất cho chuỗi lỗi công cụ và là yếu tố rủi ro cho hai lượt rỗng. Lượt 11 mới chọn `nh-router`.

## 2. Lệnh kiểm chứng

Chạy tại gốc repo với dữ liệu gốc. Chỉ in metadata. Mốc UTC ngày 14/12/2026, giờ địa phương UTC+7.

```powershell
@'
from pathlib import Path
from compression import zstd
import json, sqlite3
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
sid, = c.execute('select session_id from request_logs where id=46305').fetchone()
p = Path.home()/'.dsh'/'sessions'/'--D-Code-nh-router--'/sid/'session.v4.jsonl.zstd'
with zstd.open(p,'rb') as f:
    for line in f:
        e = json.loads(line)
        if e.get('seq') not in (1439,1450,1453,1456,1469,1472,1477,1486,1489): continue
        d = e['data']
        s = d.get('stream',[])
        print(e['seq'], e['time'], d.get('model'), d.get('reasoningEffort'),
              [x.get('chunk',{}).get('usage') for x in s if x.get('chunk',{}).get('usage')],
              'degenerated again' in str(s))
for key, value in [('session_id',sid), ('leg_id','KEYRUO-1')]:
    for row in c.execute(f'''select id,status_code,cached_tokens,input_tokens,substr(prefix_hash,1,8),round(latency_ms),substr(provider_request_id,1,10),drift_count from request_logs where {key}=? and id<=46322 order by id desc limit 12''',(value,)): print(row)
'@ | C:\Python314\python.exe -
C:\Python314\python.exe -m app.cli --json logs trace req-8472ec6579d2407ca275aa4347ad6ec9 --full
```

Trong nhật ký cục bộ `~/.local/state/billion-context/bili.log`, lọc theo ID phiên và `degenerate terminal turn`, `headroom`, `acp-usage`. Nhật ký có thể đã xoay vòng.

## 3. Số liệu thực đo và chuỗi lân cận

| UTC | UTC+7 | Bằng chứng |
|---|---|---|
| 16:51:56–16:54:00 | 14/12 23:51:56–23:54:00 | DSH 1450, 1453, 1469 bị `INVALID_TOOL_ARGUMENTS` vì chuỗi JSON chưa kết thúc. Cả ba có 512 token đầu ra. 1456 cũng dùng 512, sau đó `read` thiếu `file_path`. 1472 gọi `acp_status` thành công với 370 token. |
| 16:54:34 và 17:30:44 | 14/12 23:54:34 và 15/12 00:30:44 | DSH 1477 và 1486. ACP ghi `sawThinking=true`, `answerChars=0`, `visibleTextChars=0`, `sawStrippedEcho=false`, `finishReason=stop`. Cache 697216/697308 và 697344/697467. |
| 17:31:34–17:31:54 | 15/12 00:31:34–00:31:54 | DSH 1489 đổi sang `nh-router/default`. RL 46304 và 46305, `turn_87_9b595207`, `cli-dsh` / `tpl-dsh` r107, đều 400 `replay_blocked`, 231 và 117 ms, 0 lần gửi. |

Tới RL 46322 chưa có mẫu sau cùng phiên hoặc cùng leg. Mười mẫu trước cùng phiên RL 45560–46272 có 6 HTTP 400, 1 HTTP 499, 2 HTTP 502 và 1 HTTP 503. Cùng prefix `9c8dea77`, không có usage. RL 46272 có mã provider `667627b0ba…` và báo trần 100 lượt. Mười mẫu trước cùng KEYRUO-1 gồm 4 HTTP 400 (RL 45744–45749, 98–121 ms, cùng prefix, 0/0 và thiếu ID upstream) và 6 HTTP 200 ở phiên khác (RL 45718–45734, prefix `1dbd0f3b`, 42.908–83.040 ms, sáu ID khác nhau, cache 29,97–96,77%). Hai mẫu 46304–46305 có 0/0, thiếu ID upstream và không có drift.

## 4. Cơ chế

`dsh-llm-pi-ai/src/adapter.ts` dùng trần model đã khai báo làm `defaultMaxTokens`. Suy luận cũng tiêu thụ ngân sách này. ACP ghi `reserved 512 for max output 512`, `max_completion_tokens=3B` và chuyển POST tới `/chat/completions`. Khi retry vẫn không có nội dung dùng được, `retryEmptyTurn` phát lỗi #870. `compress.degenerateRetry.maxAttempts` mặc định là 1.

Lượt 11 dùng Responses. ATT 57713–57716 chỉ kiểm tra điều kiện. Diagnostics 137188–137195 của RL 46305 ghi 107 lượt lịch sử, XING-8 đã bị chặn theo phiên, KEYRUO-1 vượt ngữ cảnh 547737 > 512000, td-2 và FAN-5 báo `invalid_history`. `dispatch_count=0`, `stream_started=false`. Không thể suy ra chính xác mục lịch sử hỏng chỉ từ số lượng 357 call và 357 output.

## 5. Nhận định SAI → Sự thật ĐÚNG

Gán lỗi ACP cho HTTP 400 gần nhất là sai. Hai lỗi trong ảnh có trước sự kiện đổi provider. `acp_status` đã hoàn tất. Số 75% trên thanh trạng thái không đủ để suy ra trần đầu ra hoặc mức sử dụng ngữ cảnh.

## 6. Phán quyết và hành động

`CLIENT_INBOUND_ISSUE` cho cấu hình DSH của hai lượt trong ảnh.

- **Làm ngay** — Đã nâng riêng `providers.apikey.models` mục `deepseek-flash-economy` từ `maxTokens: 512` lên `8192` trong profile Desktop cục bộ. Sau phép thử, một lần ghi khác lúc 17:42:47 UTC (00:42:47 UTC+7) đặt `512000`. Giữ nguyên thay đổi đồng thời đó. Đây là trần cấu hình, có thể vượt giới hạn nhà cung cấp hoặc phần còn lại của cửa sổ. Nếu gặp lỗi giới hạn, 8192 là mức đã kiểm tra ngoại tuyến. Việc cho phép câu trả lời dài hơn có thể tăng chi phí.
- **Tùy chọn tối ưu** — Nếu cần tiếp tục công việc với router, chuyển bản tóm tắt công việc sang phiên mới để tránh mang theo lịch sử bị chặn. Phiên mới có thể mất cache. Chưa tự chuyển hay gửi lại.
- **Giữ nguyên theo thiết kế** — Giữ báo lỗi ACP, chính sách retry, kiểm tra replay, key và leg. Chat trực tiếp không đi qua bridge. Hai lần 400 dừng trước SSE ở cả `tap_mode=False` và `True`, nên không có frame qua `StreamEmitter`, `tap_passthrough`, `PreCommitSseShield` hoặc `StreamWireObserver` để so `sequence_number`.

## 7. Điều kiện dừng

Nếu log vẫn báo trần 512, kiểm tra profile đã được DSH nạp. Nếu trần mới đã có hiệu lực mà vẫn `stop` với 0 ký tự, cần đo usage gốc từ nhà cung cấp và tách lỗi sinh văn bản khỏi giới hạn token. Điều tra `invalid_history` riêng khi có mẫu thứ tự item đã loại nội dung nhạy cảm.

## 8. Chưa làm / Chưa verify

Hai lần ACP báo lỗi khiến DSH ghi usage 0, không đủ chứng minh lần cuối chạm 512. Cũng có cảnh báo `mid-history-rewrite` từ ACP, chưa xác định quan hệ nhân quả. Chưa xác minh trần nhà cung cấp, việc nạp lại profile trong tiến trình hiện tại hoặc kết quả gửi thật. Không sửa phiên cũ, DB, router hay plugin. Mã nguồn router tại thời điểm kiểm tra là 0.8.15, chưa xác minh phiên bản phục vụ tại thời điểm lỗi.

## 9. Kiểm chứng ngoại tuyến

Tại lần sửa 8192, đảo đúng dòng thay đổi trong bộ nhớ cho SHA-256 trùng profile trước sửa. Schema DSH chấp nhận 8192. Với SDK pi-ai cài kèm, hai request Chat dùng `xhigh` và SSE giả đều nhận `OK`. So sánh body chỉ khác `max_completion_tokens` 512 → 8192. Khi nạp lại profile sau lần ghi tiếp theo, `PiAiAdapter.prepareCall` trả `defaultMaxTokens=512000`, `contextWindow=1000000`. Không phát sinh request tới provider thật từ phép thử.
