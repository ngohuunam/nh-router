# INV-20261214-010 — XING-8 nhận 16 lần gửi có số đo H, ba lần dựng lại giữ nguyên H

| Trường | Giá trị |
|---|---|
| Mốc chốt | 2026-12-14 15:45:54Z / 22:45:54 +07:00, RL 46079, diagnostic 135669 |
| Request mẫu | `req-cd294c9c9c1b4aa9a8f2ededa1821a24`, RL 46072, ATT 57502, diagnostic 135621, 135623, 135624, 135627 |
| Phiên và lượt | `session-901b3751-1c0d-47a2-a3d4-41d691a1546a`, `turn_8_00cf1023` |
| Tuyến | `cli-dsh` / `tpl-dsh` → XING-8 / `prov-xingchi-api` / `gpt-6.3-astra` |
| Sự kiện | `NH_HISTORY_TURNS`, `NH_ISSUER_REPLAY`, HTTP 200, router 0.8.14 |
| Phán quyết | Chưa phân định quy tắc đếm của upstream sau nén. Giữ chế độ chỉ đo. |

## 1. Tóm tắt kết luận

Sau [lần kiểm tra trước](INV-20261214-009-history-turn-evidence.md), `NH_SYS_STARTUP` ghi 0.8.13 lúc 14:19:53Z / 21:19:53 +07:00 và 0.8.14 lúc 15:33:24Z / 22:33:24 +07:00. Trong RL 45827–46079, cả 16 lần gọi đích Responses đều có H của đúng lần gửi. XING-8 trả 200 cho cả 16, H từ 0 đến 16. Chưa xác nhận được mốc nén phía client giữa hai lần gửi có H trên cùng nhánh.

## 2. Truy vấn kiểm chứng

Chạy từ gốc repo. Dùng `request_log_id` và `request_id` để xác định request, thêm `attempt_no` để ghép lần gửi. Đối chiếu thêm `request_attempt_id`. Wire dưới đây ở cấp request, dùng được cho các mẫu chỉ có một attempt. Nếu có retry, giữ từng dòng attempt và không gán Wire cuối cho các lần trước.

```powershell
@'
import json, re, sqlite3
from collections import Counter
c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.execute('BEGIN')
lo, hi = 45827, 46079
for ts, msg in c.execute("SELECT ts_utc,message_redacted FROM system_events WHERE event_code='NH_SYS_STARTUP' AND id IN (1243,1249)"):
    print(ts, re.findall(r'\b\d+\.\d+\.\d+\b', msg))
events = {}
for rl, rid, did, code, ctx, wire, no, aid in c.execute('''
    SELECT r.id,r.request_id,d.id,d.event_code,d.context_json,d.wire_shape_json,d.attempt_no,d.request_attempt_id
    FROM request_logs r JOIN diagnostic_events d ON d.request_log_id=r.id AND d.request_id=r.request_id
    WHERE r.id BETWEEN ? AND ? ORDER BY d.id''', (lo, hi)):
    ctx = json.loads(ctx or '{}')
    row = events.setdefault(rl, {})
    if code == 'NH_HISTORY_TURNS' and ctx.get('rule_version') == 1:
        key = (ctx['stage'], no)
        assert key not in row, (rl, key)
        row[key] = (did, aid, ctx['history_model_turns'], ctx['confidence'], ctx['reason'], ctx['reused'])
    elif code == 'NH_WIRE_TRACE':
        w = json.loads(wire)
        s = w['stages']
        row['items'] = [(s[k].get('input_item_count'), s[k].get('item_types')) for k in ('client_req','upstream_req')]
        row['stream'] = s['upstream_req'].get('stream')
        row['terminal'] = [(s[k].get('terminal_seen'), (s[k].get('timeline') or [{}])[-1].get('ev'))
                           for k in ('upstream_res','client_res') if k in s]
    elif code in ('NH_ISSUER_REPLAY','NH_STREAM_PRECOMMIT_COMMITTED','NH_REQUEST_DEADLINE_PRESSURE'):
        row.setdefault(code, []).append((no, ctx.get('replay_mode'), ctx.get('tap_mode'),
                                         ctx.get('skipped_candidate_reason'), ctx.get('dispatch_count')))
    elif code.startswith('NH_TURN_LIMIT_'):
        print(rl, no, code)
coverage, matched = Counter(), set()
for rl, src, status, aid, no, dst, leg, http, error in c.execute('''
    SELECT r.id,r.src_proto,r.status_code,a.id,a.attempt_no,a.dst_proto,a.leg_id,a.status_code,a.error_code
    FROM request_logs r LEFT JOIN request_attempts a ON a.request_log_id=r.id AND a.attempt_kind='upstream_call'
    WHERE r.id BETWEEN ? AND ? ORDER BY r.id,a.attempt_no''', (lo, hi)):
    row = events.get(rl, {})
    before = row.get(('inbound', None))
    sent = row.get(('upstream_req', no))
    coverage[src, dst, status, bool(before), bool(sent)] += 1
    if sent:
        assert aid is not None and sent[1] == aid and sent[0] not in matched
        matched.add(sent[0])
    if dst == 'openai_responses' or aid is None:
        print(rl, aid, no, leg, http, error, row)
print(coverage, len(matched))
for target in (45829,46011,46072):
    sid, leg = c.execute('SELECT session_id,leg_id FROM request_logs WHERE id=?',(target,)).fetchone()
    rows = []
    for op, order, n in [('<','DESC',10),('>=','ASC',11)]:
        rows.extend(c.execute(f'''SELECT id,status_code,round(latency_ms),cached_tokens,input_tokens,
            substr(prefix_hash,1,8),nullif(provider_request_id,''),drift_count FROM request_logs
            WHERE session_id=? AND leg_id=? AND id {op} ? AND id<=? ORDER BY id {order} LIMIT {n}''', (sid,leg,target,hi)))
    print(target, sorted(r[0] for r in rows), Counter(r[1] for r in rows), min(r[2] for r in rows),
          max(r[2] for r in rows), sum(r[3] or 0 for r in rows), sum(r[4] or 0 for r in rows),
          {r[5] for r in rows}, len({r[6] for r in rows if r[6]}), sum(r[7] for r in rows))
c.close()
'@ | C:\Python314\python.exe -
```

## 3. Số liệu thực đo và chuỗi lân cận

Có 180 sự kiện `NH_HISTORY_TURNS` phiên bản quy tắc 1, gồm 164 `inbound` và 16 `upstream_req`. Mỗi request trong mẫu có tối đa một lần gọi. Trong 164 đầu vào Responses, 144 được dịch sang Chat và 16 đi tới Responses. Bốn request còn lại ở RL 45830–45833 đo H=16, router trả 400 với `opaque_history`, `dispatch_count=0` và không có attempt. Không có `NH_TURN_LIMIT_BLOCKED` hay `NH_TURN_LIMIT_REACTIVE` trong khoảng này.

Tất cả 16 kết quả ghép đều có `attempt_no=1`, `observed`, `visible_history`, H trùng đầu vào. Có 13 lần `reused=true` và 3 lần đếm lại. Bốn mẫu cùng phiên minh họa thay đổi của payload khi gửi.

| RL / ATT | UTC / +07:00 | `replay_mode` | Số mục vào → gửi | `reasoning` vào → gửi | H vào → gửi |
|---|---|---|---:|---:|---:|
| 46018 / 57448 | 15:42:39 / 22:42:39 | `same_issuer` | 154 → 154 | 8 → 8 | 13 → 13 |
| 46072 / 57502 | 15:44:43 / 22:44:43 | `compatible_without_summary` | 157 → 148 | 9 → 0 | 14 → 14 |
| 46073 / 57503 | 15:45:10 / 22:45:10 | `compatible_without_summary` | 166 → 157 | 9 → 0 | 15 → 15 |
| 46079 / 57509 | 15:45:54 / 22:45:54 | `compatible_without_summary` | 172 → 163 | 9 → 0 | 16 → 16 |

Cửa sổ tối đa ±10 cùng phiên và leg tính cả mốc, đến RL 46079. Các cửa sổ gồm cả request cũ chưa có H. Trong từng cửa sổ, mọi request có `provider_request_id` riêng và drift bằng 0.

| RL | Trước / sau | HTTP 200 / tổng | Cache / input | Latency (ms) | Prefix rút gọn |
|---|---:|---:|---:|---:|---|
| 45829 | 10 / 0 | 11/11 | 1642240/1785857 (91,96%) | 7058–40211 | `d2c31763` |
| 46011 | 2 / 6 | 9/9 | 551296/716117 (76,98%) | 7942–32367 | `00014d2e`, `7cbc5f34` |
| 46072 | 10 / 2 | 9/13 | 351741/1148341 (30,63%) | 12218–250538 | `5981b83c` |

## 4. Cơ chế

[Replay](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L102-L116) bỏ mục `reasoning` khi dựng lịch sử tương thích. [Phép đo](../../../app/atoms/L3_protocol_bridge/history_turn_diagnostics/atom.py#L82-L101) đếm lại khi chuỗi phân loại thay đổi. [Điểm đo trước gửi](../../../app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L188-L195) chỉ áp dụng cho đích Responses. Điều này giải thích vì sao các request dịch sang Chat chỉ có H đầu vào.

Cả 16 lần gửi Responses đều có `stream=true` và `terminal_seen=true` phía upstream. 15 mẫu `tap_mode=False` có timeline phía client kết thúc bằng `response.completed`. RL 46077 chỉ hiện đến `response.function_call_arguments.delta` ở cuối mẫu timeline upstream. RL 46004 có `tap_mode=True`, hai mục, không có tool và H=0, timeline upstream kết thúc bằng `response.completed`. Các chỉ số này chỉ mô tả quan sát tại bridge.

## 5. Nhận định SAI → Sự thật ĐÚNG

Suy luận client nén vì số mục upstream giảm 154 → 148 sẽ bỏ sót thay đổi do replay. Từ RL 46018 đến 46072, số mục **đầu vào** tăng 154 → 157 và H tăng 13 → 14. Riêng tại RL 46072, router bỏ 9 mục khi dựng lại. `reused=false` cho biết router đã đo lại, kết quả có thể vẫn bằng H đầu vào.

## 6. Phán quyết và khuyến nghị

Chưa phân định quy tắc upstream. Các bước sau chỉ dùng metadata, giữ prefix và áp dụng như nhau cho `tap_mode=False/True`.

- **Làm ngay** — Giữ [mục 6 của kế hoạch](../../backend/HISTORY-TURN-POOL.md) ở chế độ chỉ đo. Đối chiếu H với attempt và chế độ replay khi có mốc nén độc lập.
- **Tùy chọn tối ưu** — Tách mẫu `compaction`, `multiple_messages` và mã `session_turn_limit_exceeded` theo provider và chế độ gửi khi có dữ liệu.
- **Giữ nguyên theo thiết kế** — Duy trì giới hạn `turn` và `session`, issuer và cặp leg/key. HTTP 200 ở H thấp chưa xác nhận ngưỡng chặn.

## 7. Điều kiện dừng

Tiếp tục khi có cặp cùng nhánh, client xác nhận nén giữa hai request, mỗi phía có H trước gửi và kết quả `upstream_call`. Hai mốc ở [INV-20261214-009](INV-20261214-009-history-turn-evidence.md) xảy ra trước khi router ghi H.

## 8. Chưa làm / Chưa verify

Tra cứu sự kiện client cho hai phiên hết thời gian chờ. Phiên chứa RL 46072 nằm ngoài workspace được phép tra cứu. Không suy ra client có hay không có nén từ các giới hạn này. Trong 16 lần gửi chưa có `compaction`, `multiple_messages`, lỗi giới hạn hoặc mẫu sát 100. Chưa kiểm chứng sau nén cho JSON, live SSE hay buffered. Không gửi thử, khởi động lại router hoặc sửa dữ liệu live.

## 9. Kiểm chứng ngoại tuyến

`C:\Python314\python.exe -m pytest -q tests/test_design_spec.py` đạt 15/15 ca. Chạy lại truy vấn §2 trên SQLite chỉ đọc tái hiện đủ 16 kết quả ghép, 3 lần dựng lại và 4 request dừng trước khi gửi.
