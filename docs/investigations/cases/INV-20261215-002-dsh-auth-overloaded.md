# INV-20261215-002 — XING-8 báo quá tải 503, router trả 401 và DSH kết thúc lượt

| Trường | Giá trị |
|---|---|
| Ngày | 15/12/2026, 02:24:19.826 UTC / 09:24:19.826 UTC+7 |
| Request | `req-f805f4d58a394fdeaca0b1a3dfbbaf97` · RL 46623 · ATT 58102 · diagnostics 139282–139288 |
| Session / turn | `session-4dde51b1-6c1e-4603-abf5-bbaebce02c34` / `turn_29_0668e141` |
| Tuyến | `cli-dsh` · TEXT_TOOL · `tpl-dsh` r113 · `XING-8` / `prov-xingchi-api` · `gpt-6.3-astra` · Responses buffered |
| Provider request ID | `54a902c9a5a9fec081755571d9d7b29c` |
| Mã nguồn đối chiếu | 0.8.15, `7668ac0` · chưa xác minh bản tiến trình tại thời điểm lỗi |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` · sửa phân loại lỗi trước commit |

## 1. Tóm tắt kết luận

XING-8 trả HTTP 503 với mã `API_KEY_AUTH_OVERLOADED`. Router coi chữ `AUTH` trong mã là bằng chứng xác thực thất bại. `force_stop=True` chặn mọi bước của Error Script. DSH nhận 401 và kết thúc lượt. Sự cố xảy ra trước khi có nội dung SSE.

## 2. Lệnh tái hiện và truy vấn kiểm chứng

Chạy tại gốc repo. Chỉ đọc metadata và so khớp mã lỗi trong sự kiện DSH.

```powershell
@'
import json, sqlite3
from pathlib import Path
from compression import zstd
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
sid, rid = c.execute('select session_id,request_id from request_logs where id=46623').fetchone()
for row in c.execute('''select r.id,r.config_version,a.id,a.status_code,a.error_class,a.script_action,
 r.status_code,substr(a.provider_request_id,1,10),r.session_id=? from request_attempts a
 join request_logs r on r.id=a.request_log_id where r.id<=46679 and
 json_extract(nullif(a.error_wire_shape_json,''),'$.error_code')='API_KEY_AUTH_OVERLOADED' order by a.id''',(sid,)):
    print(row)
print(c.execute('select context_json from diagnostic_events where id=139287').fetchone())
for key,val in [('session_id',sid),('leg_id','XING-8')]:
    for row in c.execute(f'''select r.id,r.leg_id,r.status_code,r.cached_tokens,r.input_tokens,
     substr(r.prefix_hash,1,8),round(r.latency_ms),substr(r.provider_request_id,1,10),
     json_extract(d.wire_shape_json,'$.stages.upstream_res.frame_count'),r.drift_count
     from request_logs r join diagnostic_events d using(request_id) where r.{key}=?
     and r.id between 46613 and 46679 and d.event_code='NH_WIRE_TRACE' order by r.id''',(val,)):
        print(row)
for v,s in c.execute('select version,snapshot_json from routing_versions where version between 113 and 115'):
    d = json.loads(s)
    t = next(t for t in d['templates'] if t['id']=='tpl-dsh')
    sc = d['leg_states']['XING-8']['error_script']
    print(v,[(i.get('leg_id'),i.get('enabled',True)) for i in t['items']],sc['4xx'],sc['5xx'])
p = Path.home()/'.dsh'/'sessions'/'--D-Code-nh-router--'/sid/'session.v4.jsonl.zstd'
with zstd.open(p,'rb') as f:
    for line in f:
        e = json.loads(line)
        if e.get('seq') in (713,715,721,723):
            print(e['seq'],e['time'],e['type'],[k in str(e['data']) for k in (rid,'401','API_KEY_AUTH_OVERLOADED')])
'@ | C:\Python314\python.exe -B -
```

## 3. Số liệu thực đo và diễn biến

ATT 58102 ghi `upstream_call`, HTTP 503, JSON 96 byte gồm `code` và `message`. Mã nằm trong `error_wire_shape_json.error_code`. Cột `error_code` trực tiếp trống. Lần gửi mất 2.378 ms, toàn request theo RL mất 2.903 ms. Diagnostic 139287 ghi `NH_REQUEST_RECOVERY_EXHAUSTED`, `last_failure=upstream_denial`, `recovery_outcome=script_stop`, `dispatch_count=1`, `same_pair_retry_count=0`, `route_change_count=0`. Còn 596.821 ms, dự phòng 60.000 ms, 0 heartbeat, chưa commit nội dung hay tool, không ghi nhận disconnect. Bảy diagnostic đều ở mức INFO.

DSH ghi cùng ID request, mã 401 và `API_KEY_AUTH_OVERLOADED` tại `assistant/attempt` 713 và `turn/end` 715 lúc 02:24:19.878–19.882 UTC / 09:24:19.878–19.882 UTC+7. Lượt sau có cùng lỗi tại 721 và 723 lúc 02:25:03.559–03.562 UTC / 09:25:03.559–03.562 UTC+7.

Đến RL 46679, 10 request trước cùng phiên và XING-8 đều 200, cùng fingerprint, cache 15,73–98,57%, 23.863–79.908 ms, 10–1.246 frame. Chỉ có một mẫu sau trên XING-8. Bảng trích chuỗi cùng phiên, ID và prefix viết tắt. Các dòng đều có `drift_count=0`.

| RL | Leg | HTTP | Cache / input | % | Prefix | ms | ID upstream | Frame |
|---|---|---|---|---|---|---|---|---|
| 46620 | XING-8 | 200 | 32640/207454 | 15,73 | e841eeef | 61882 | 03f74217-c | 74 |
| 46621 | XING-8 | 200 | 202112/208942 | 96,73 | e841eeef | 42342 | bdf149dc-a | 30 |
| 46622 | XING-8 | 200 | 204160/209137 | 97,62 | e841eeef | 61924 | 6e7738e7-3 | 753 |
| 46623 | XING-8 | 401 | 0/0 | — | e841eeef | 2903 | 54a902c9a5 | — |
| 46624 | XING-8 | 401 | 0/0 | — | e841eeef | 2953 | 8593ea9a97 | — |
| 46625 | KEYRUO-1 | 200 | 0/210486 | 0 | e841eeef | 75969 | 1d82a633-d | 74 |
| 46650 | KEYRUO-1 | 200 | 206848/225221 | 91,84 | e841eeef | 64973 | 2a5fc894-6 | 72 |
| 46670 | KEYRUO-1 | 200 | 221568/225383 | 98,31 | e841eeef | 81311 | 32e8d6fd-5 | 89 |
| 46673 | KEYRUO-1 | 200 | 221696/240008 | 92,37 | e841eeef | 93765 | e99c05cf-3 | 98 |
| 46674 | KEYRUO-1 | 200 | 221905/247946 | 89,50 | e841eeef | 88568 | 415b240e-a | 122 |

Trong phiên, RL 46494–46497 và 46623–46624 đều dừng khi gặp mã này. RL 46494 từng retry một 504 trước đó. Toàn DB tới mốc trên có 14 attempt khớp, 14 ID upstream khác nhau, 12 request, 5 phiên. Tám attempt dừng với 401 (7 XING-8 và 1 XING-9). Sáu attempt cũ trên XING-5 đi nhánh 5xx và các request đó kết thúc 200, gồm RL 24380–24381 qua FAN-5. Chưa quy khác biệt lịch sử cho bản phát hành cụ thể.

## 4. Cơ chế trong mã nguồn

1. [Bộ phân loại bằng chứng](../../../app/atoms/L2_domain/error_script_evidence/atom.py#L125-L135) bỏ nội dung `message` khi HTTP ≥500 nhưng vẫn xét `code`. [Biểu thức `_AUTH`](../../../app/atoms/L2_domain/error_script_evidence/atom.py#L16) tìm chuỗi con `auth` không phân biệt hoa thường và trả 401.
2. [Classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L147-L148) biến kết quả thành `4xx/upstream_denial`, `is_client_4xx=True`, `force_stop=True`. [Guard](../../../app/atoms/L2_domain/error_script_engine/atom.py#L36-L37) giữ cờ này. [Engine](../../../app/atoms/L2_domain/error_script_engine/atom.py#L109-L120) trả `stop` trước khi đọc script và custom rule.
3. [Xử lý attempt](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L233-L246) lưu status gốc 503 và trả status phân loại 401. [Executor](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L197-L212) kết thúc với `client_4xx`. Wire 139288 hiển thị 401 và `client_inbound` theo kết quả này.
4. [Nhánh stream](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L146-L155) chỉ mở với 2xx. HTTP 503 dừng trước `PreCommitSseShield`, `BaseStreamTranslator.feed_sse_line`, `tap_passthrough` và `StreamEmitter` ở cả `tap_mode=True/False`. `StreamWireObserver` không có frame hay `sequence_number` để xét trong hai request lỗi.

## 5. Nhận định SAI → Sự thật ĐÚNG

- **Hết tuyến hoặc hết giờ.** r113 có `XING-8 → KEYRUO-1 → td-2 → FAN-5`, cả bốn leg bật. Router đã giữ thời gian dự phòng nhưng chưa xét leg thứ hai sau lỗi.
- **Thêm `next_leg` sẽ xử lý được.** r113 đã có `4xx → cooldown_key(15s) → next_leg`. r114 đổi thành `4xx → next_leg` và RL 46624 vẫn dừng. Cả hai có `5xx → retry(2) → next_key → next_leg`.
- **401 chứng minh sai key.** Mã 401 do router suy ra. [Ca USER_INACTIVE](INV-20261213-003-xing8-buffered-user-inactive.md) có HTTP 401 từ upstream. Ở đây upstream báo 503.
- **RL 46625 là failover trong request cũ.** r115 đã tắt item XING-8 trong `tpl-dsh`. RL 46625 là request mới chỉ gửi KEYRUO-1.

## 6. Phán quyết và đề xuất

`ROUTER_OR_BRIDGE_BUG` cho quyết định dừng. Đã lưu bằng chứng và cập nhật chỉ mục.

- **Làm ngay** — Khi vá `error_script_evidence`, phân loại HTTP 503 có `code` đúng `API_KEY_AUTH_OVERLOADED` và không có bằng chứng từ chối mâu thuẫn vào nhóm quá tải tạm thời. Cho Error Script xử lý trước commit, ưu tiên retry cùng cặp, giữ prefix và payload cho cả hai chế độ tap.
- **Tùy chọn tối ưu** — Tách status gốc và status gửi client trong `wire_trace_recorder`. Thay đổi hiển thị này không tác động cache hoặc tap/replay.
- **Giữ nguyên theo thiết kế** — Giữ guard xác thực thật, issuer, gate, budget và chặn retry sau commit cho cả hai chế độ. Không xoay key chỉ vì chữ `AUTH`. Đổi provider có thể mất cache như mẫu đầu trên KEYRUO-1.

## 7. Điều kiện dừng

Đã ghép được ID ở hai đầu và tái hiện `force_stop`. Khi vá cần kiểm tra 503 chính xác, mã chỉ nằm trong văn bản, 401/403 thật, bằng chứng mâu thuẫn và failover trước commit. Không suy ra leg sau sẽ thành công chỉ từ thứ tự trong snapshot.

## 8. Chưa làm / Chưa verify

Chưa triển khai lên tiến trình phục vụ, đổi profile, catalog hay DB live. Không gửi lại request thật. Chưa xác minh nguyên nhân nội bộ của quá tải tại provider. Ở bước điều tra ban đầu, sandbox chặn SQLite tạm. Khi vá đã chạy được `OfflineExchange` với DB tạm và upstream giả.

## 9. Kiểm chứng ngoại tuyến

**Trước bản vá**, với message giả 49 ký tự và script gốc r113/r114, cả hai mã `API_KEY_AUTH_OVERLOADED` và `invalid_api_key` đều trả 401 `stop`. Đối chứng `OVERLOADED` giữ 503 và cho `retry → retry → next_leg` khi không có key khác.

**Sau bản vá 0.8.16**, [bộ phân loại](../../../app/atoms/L2_domain/error_script_evidence/atom.py) nhận mã quá tải chính xác trong `code` ở gốc, `error` hoặc `response.error` trên HTTP 503 khi các trường có cấu trúc nhất quán. Giữ nguyên xử lý HTTP 401/403 thật, terminal SSE và sau commit. [Wire](../../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py) hiển thị 503 ở upstream khi router kết thúc với 502 và có bằng chứng HTTP khớp lần gọi cuối.

Đạt 277 kiểm thử Python gồm guard B1–B10 trước khi nâng phiên bản Web. Bốn [ca tích hợp](../../../tests/integration/test_unified_recovery_bridge.py) dùng `MockTransport` cho ba lần 503 liên tiếp rồi phản hồi hoàn tất từ leg dự phòng. Cả `direct` và `buffered` với `tap_mode` bật và tắt đều giữ nguyên URL, header và body của ba lần gửi đầu, chỉ dịch SSE của lần thành công. Có thể chạy lại bằng `C:\Python314\python.exe -m pytest -q tests/integration/test_unified_recovery_bridge.py -k auth_overload`.

```powershell
@'
import json, sqlite3
from app.atoms.L2_domain.error_script_classifier import classify_upstream_failure
from app.atoms.L2_domain.error_script_engine import ErrorScriptCursor, guard_stream_failure, step_error_script
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
for v,s in c.execute('select version,snapshot_json from routing_versions where version in (113,114)'):
    sc = json.loads(s)['leg_states']['XING-8']['error_script']
    for code in ('API_KEY_AUTH_OVERLOADED','OVERLOADED','invalid_api_key'):
        b = json.dumps(dict(code=code,message='x'*49),separators=(',',':'))
        f = guard_stream_failure(classify_upstream_failure(status_code=503,body_text=b),status=503,body=b,exc=None)
        cur = ErrorScriptCursor('main','synthetic',1,('synthetic',),0,0,0)
        for _ in range(4):
            dec = step_error_script(cur,f,sc,body_text=b,unified=True)
            print(v,code,f.status_code,f.failure_kind,f.force_stop,dec.directive)
            if dec.directive != 'retry': break
            cur = dec.cursor
'@ | C:\Python314\python.exe -B -
```
