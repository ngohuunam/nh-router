# INV-20261216-008 — Xingchi hiện 1/105 sau sáu request được CFLAI cứu

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-008` |
| **Ngày xảy ra / điều tra** | `2026-12-16`; request chính bắt đầu `11:40:40.229Z` (`18:40:40.229+07:00`), hoàn tất `11:41:02.267Z` (`18:41:02.267+07:00`) |
| **Request chính** | `req-6a1c1c6085314d82ac8c5a0037726cab`; RL `72984`, ATT `112419`, diagnostic lịch sử `446486` |
| **Session / Turn** | `session-4f2bb05b-c90d-4eeb-92d8-87a9fa9a1840` / `turn_6_08223551` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` r`168` / `XING-8` / `prov-xingchi-api`, model `gpt-6.1-sol` |
| **Giao thức** | Đầu vào `openai` → đích `openai_responses`, stream |
| **Hiện tượng** | HTTP `200`, `limit_usage.provider/session.used=1`, `allow=104`, `max=105`; lịch sử đích có `H=5` |
| **Runtime lúc xảy ra** | Startup gần nhất `2026-12-16T10:15:00.717Z` (`17:15:00.717+07:00`): `NH Router 0.8.36 started` |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` ở khả năng biểu diễn giới hạn theo lịch sử sau chuyển provider; phép đếm hiện tại đúng hợp đồng `session` cũ, chưa có bản vá trong phiên này |

## 1. Tóm tắt kết luận

Số `1/105` tái lập được từ CLI và hàm làm giàu log. Sáu request trước cùng session đều có đường đi `XING-8 403 → KEYRUO-1 403 → CFLAI-1 200`. Bộ đếm chỉ cộng request thành công vào provider hoàn tất, nên trước RL72984: `Chatflowai=6`, `Xingchi=0`, phần bù lịch sử `prior_session_turns=0`. Khi Xingchi thành công lần đầu ở RL72984, bộ đếm thành `1`. Không có thao tác reset nào cần thiết để tạo ra kết quả này.

Tuy nhiên, diagnostic446486 đo payload Responses thực gửi lên Xingchi đã có **5 lượt model trước đó**, `confidence=observed`, `reason=visible_history`. Theo quy tắc đếm hiện có, lần sinh đang yêu cầu là lượt thứ6 của lịch sử đó. `used=1` đo số request Xingchi đã hoàn tất qua router, không đại diện cho độ dài lịch sử hội thoại mà upstream nhận.

Đây là khoảng trống thiết kế đã được nêu trong [HISTORY-TURN-POOL.md](../../backend/HISTORY-TURN-POOL.md): `history` mới ở chế độ chỉ đo, chưa có scope cấu hình hay gate theo lịch sử. Không thể sửa đúng bằng cách cộng tất cả request của session, vì các nhánh phụ có thể dùng chung session nhưng mang lịch sử khác nhau. Trong chính mẫu này, hai request đầu đều có `H=0` dù cùng session.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng

Chạy từ gốc repo. Mọi truy vấn trực tiếp đều dùng SQLite `mode=ro`; chỉ xuất metadata, không đọc secret hay nội dung hội thoại.

```powershell
python.exe -m app.cli --json logs show req-6a1c1c6085314d82ac8c5a0037726cab
python.exe -m app.cli --json logs trace req-6a1c1c6085314d82ac8c5a0037726cab --compact
python.exe -m app.cli --json logs diagnostics --request-id req-6a1c1c6085314d82ac8c5a0037726cab --min-severity WARNING --limit 200
```

```powershell
$query = @'
import sqlite3, json
from pathlib import Path
from app.atoms.L1_persistence.repo_logs_limit_usage import enrich_request_limit_usage
c = sqlite3.connect(Path('data/nh_router.db').resolve().as_uri()+'?mode=ro', uri=True)
c.row_factory = sqlite3.Row
sid = 'session-4f2bb05b-c90d-4eeb-92d8-87a9fa9a1840'
rows = [dict(r) for r in c.execute(
    'SELECT * FROM request_logs WHERE session_id=? AND id<=73070 ORDER BY id', (sid,))]
enrich_request_limit_usage(c, rows)
for r in rows:
    print(json.dumps({k:r[k] for k in ('id','request_id','turn_id','leg_id','provider_id',
        'status_code','prior_session_turns','limit_usage','input_tokens','cached_tokens',
        'latency_ms','prefix_hash','provider_request_id')}, ensure_ascii=False))
    for d in c.execute("SELECT id,attempt_no,leg_id,context_json FROM diagnostic_events "
        "INDEXED BY idx_diag_log_fk WHERE request_log_id=? AND event_code='NH_HISTORY_TURNS' "
        "ORDER BY id", (r['id'],)):
        print('HISTORY', json.dumps(dict(d)))
    for a in c.execute('SELECT id,attempt_no,leg_id,provider_id,status_code,script_action,'
        "json_extract(error_wire_shape_json,'$.error_code') upstream_code "
        'FROM request_attempts WHERE request_log_id=? ORDER BY attempt_no', (r['id'],)):
        print('ATTEMPT', json.dumps(dict(a)))
print('PROVIDER', [dict(r) for r in c.execute('SELECT id,max_requests_per_turn,'
    "allow_requests_per_turn,turn_limit_scope FROM providers WHERE id='prov-xingchi-api'")])
'@
python.exe -c $query
```

Đối chiếu độc lập ±10 theo leg bằng `SELECT ... FROM request_logs WHERE leg_id='XING-8' AND id < 72984 ORDER BY id DESC LIMIT 10`, rồi tương tự `id > 72984 ORDER BY id ASC LIMIT 10`. Đối chiếu cùng session theo bảng đầy đủ ở mục3. Với giao của session và leg, trước target chưa có dòng hoàn tất trên XING-8, nhưng có đủ sáu attempt403; sau target có bốn request hoàn tất trên XING-8 tại cutoff73070.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

Mốc hoàn tất UTC; giờ Việt Nam bằng UTC+7. H đo trước gửi; `used` đo lũy kế sau khi request hoàn tất. Tất cả11 dòng dưới đây có status200 và `prior_session_turns=0`.

| RL | Hoàn tất UTC / +07:00 | Provider hoàn tất | H trước gửi | Xingchi `used` sau request | Cache cached/input | Latency ms |
|---|---|---|---:|---:|---|---:|
| 72907 | 11:37:41 / 18:37:41 | CFLAI-1 | 0 | 0 | 4224/4389 = 96,24% | 6115 |
| 72919 | 11:38:12 / 18:38:12 | CFLAI-1 | 0 | 0 | 30464/47440 = 64,22% | 36963 |
| 72932 | 11:38:32 / 18:38:32 | CFLAI-1 | 1 | 0 | 47360/55733 = 84,98% | 16235 |
| 72943 | 11:38:59 / 18:38:59 | CFLAI-1 | 2 | 0 | 30464/73428 = 41,49% | 19866 |
| 72958 | 11:39:46 / 18:39:46 | CFLAI-1 | 3 | 0 | 30464/111073 = 27,43% | 32416 |
| 72973 | 11:40:30 / 18:40:30 | CFLAI-1 | 4 | 0 | 55808/145182 = 38,44% | 36815 |
| **72984** | **11:41:02 / 18:41:02** | **XING-8** | **5** | **1** | **30464/159127 = 19,14%** | **22039** |
| 72993 | 11:41:36 / 18:41:36 | XING-8 | 6 | 2 | 157056/164403 = 95,53% | 24926 |
| 73015 | 11:43:01 / 18:43:01 | XING-8 | 7 | 3 | 164224/168381 = 97,53% | 28425 |
| 73043 | 11:45:01 / 18:45:01 | XING-8 | 8 | 4 | 173454/173457 ≈ 100% | 114624 |
| 73070 | 11:47:05 / 18:47:05 | XING-8 | 9 | 5 | 174721/174724 ≈ 100% | 49482 |

- Sáu request đầu có12 attempt403, cùng mã có cấu trúc `client_not_allowed`, `error_type=permission_error`, đều ghi `script_action=next_leg`. CFLAI cứu cả sáu. Đây không phải lỗi `session_turn_limit_exceeded`.
- RL72984 chỉ có ATT112419, `upstream_call`, status200, fingerprint `85a1c25842da1560`, provider request ID `e20a4f53-c1de-403f-8f12-690d2f85d429`; CLI trả `used=1`, `scope=session`, `allow=104`, `max=105`, `exceeded=false`.
- Diagnostic446486 tại `11:40:40.360Z` (`18:40:40.360+07:00`) có `stage=upstream_req`, `history_model_turns=5`, `rule_version=1`, `reused=false`. H sau đó tăng6,7,8,9 trong khi used tăng2,3,4,5. Hai lần retry của RL73043 cùng giữ H8; retry RL73070 giữ H9.
- Prefix RL72919–73070 cùng `987af035feb51748ec51b8d495d03e63`; RL72907 là `a1e05e219be85b7d2228b8edb6b71df6`. Hai request đầu đều H0; RL72907 có0 tool và2 message, RL72919 có95 tool và8 message. Không xác định mục đích nhánh phụ từ metadata này.
- Toàn cửa sổ có26 `NH_HISTORY_TURNS`, không có `NH_TURN_LIMIT_REACTIVE` hay `NH_TURN_LIMIT_BLOCKED`. RL72984 có0 warning/0 drift; 11 wire trace không có anomaly ở bốn stage. Không dùng việc không có warning để suy upstream chưa có giới hạn lịch sử.
- Mười dòng hoàn tất trước theo XING-8 thuộc ngày15/12: chín502 và một400, không usage để tính cache. Mười dòng sau: cả10 status200, cache83,93–xấp xỉ100%, latency6220–114624ms, có nhiều session. Không có dấu hiệu dùng cửa sổ này để giải thích việc reset bộ đếm.
- Cấu hình catalog lúc điều tra: `prov-xingchi-api` có105/104, scope session; XING-8 và cả hai credential không có max/allow riêng. Bộ đếm log được làm giàu theo catalog hiện tại, còn `config_version=168` lưu trên request. Không tuyên bố catalog hiện tại là snapshot lịch sử đầy đủ.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

1. [inbound_adapter/atom.py:190](../../../app/atoms/L3_protocol_bridge/inbound_adapter/atom.py#L190) tính lịch sử đầu vào bằng `count_history_model_turns`. [stream_and_response_bridge/atom.py:92](../../../app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py#L92) truyền số này vào `get_turn_usage`, rồi lưu `tu.session_prior_turns`.
2. [turn_session_tracker/atom.py:83](../../../app/atoms/L1_persistence/turn_session_tracker/atom.py#L83) cộng `tot` toàn session nhưng cộng `p/l/c` riêng theo provider/leg/credential. `_observe_prior` tại dòng92–94 dùng `gap=max(0, history_turns-tot)` và `po=max(po,gap)`. Các thành công CFLAI đã tăng `tot`; không có khoảng thiếu ngoài router để bù nên po0 là phù hợp dữ liệu.
3. [turn_usage_tracker/atom.py:87](../../../app/atoms/L1_persistence/turn_usage_tracker/atom.py#L87) tính `effective=base+session_prior_turns` ở scope session. `provider_used` chọn `session_provider_counts[provider_id]`. Nó không cộng các provider khác. Bởi vậy trước target base Xingchi0, sau200 base1; po vẫn0.
4. Khi restart, [turn_session_tracker/atom.py:180](../../../app/atoms/L1_persistence/turn_session_tracker/atom.py#L180) hydrate từ `request_logs` với2xx; mỗi dòng chỉ mang provider hoàn tất. Không lấy attempt403 làm thành công. Đây không phải lỗi mất RAM sau restart.
5. Phía Logs dùng cùng ngữ nghĩa: [repo_logs_limit_index/atom.py:123](../../../app/atoms/L1_persistence/repo_logs_limit_index/atom.py#L123) lập `idx['sp'][(sid,pid)]` từ2xx, và [dòng166](../../../app/atoms/L1_persistence/repo_logs_limit_index/atom.py#L166) trả `base + prior_at(...)` với cutoff của dòng đang xem. Do đó `1` do backend tạo, không phải UI tự reset.
6. [turn_limit_policy/atom.py:133](../../../app/atoms/L2_domain/turn_limit_policy/atom.py#L133) cũng lấy `provider_used(pid,scope=p_scope)` để gate. Khoảng lệch không chỉ giới hạn ở badge nếu dùng scope này nhằm bảo vệ một trần theo lịch sử.
7. [history_turn_diagnostics/atom.py:71](../../../app/atoms/L3_protocol_bridge/history_turn_diagnostics/atom.py#L71) đo payload đích nhưng cố ý không thay đổi bộ đếm legacy. [TURN-LIMIT-SPEC.md §2.1](../../backend/TURN-LIMIT-SPEC.md#21-đồng-bộ-lượt-tiền-sử-cho-phiên-tiếp-tục-giữa-chừng-v0510-session-resume-turn-sync-0510) quy định khi `tot==H`, providerB mới dùng0; [test_turn_limit_e2e.py:609](../../../tests/integration/test_turn_limit_e2e.py#L609) yêu cầu rõ điều đó. Cách đếm cần thay đổi qua một scope có ngữ nghĩa phù hợp, không sửa ngầm hợp đồng session của mọi provider.

H5 là số cụm model theo thuật toán router trên payload đích, không phải số đếm nội bộ do vendor trả. `turn_6_08223551` là định danh gom prompt với nguồn `payload:user_turn`; số6 trong tên không phải một phép đo độc lập của hạn mức model. Việc dòng sau quay về `turn_5_825239fa` không làm mất bộ đếm session.

Phép đếm legacy diễn ra trước vòng stream, dùng chung JSON/live/buffered. Trường hợp này không có nghi vấn mất frame hoặc sequence; không có lý do sửa `StreamEmitter`, `BaseStreamTranslator.feed_sse_line`, `PreCommitSseShield` hay `StreamWireObserver`. Kiểm chứng ngoại tuyến telemetry JSON/live/buffered nằm ở mục9; không tuyên bố đã gửi live cho cả hai tap mode.

## 5. Nhận định SAI → Sự thật ĐÚNG

- **SAI:** “Xingchi đã xử lý thành công các lượt trước rồi bộ đếm bị reset.” **ĐÚNG:** trước target có sáu attempt Xingchi403; sáu thành công thuộc CFLAI. Target là thành công Xingchi đầu tiên.
- **SAI:** “Scope session nghĩa là mọi provider dùng tổng số lượt chung.” **ĐÚNG:** session chỉ mở rộng khóa thời gian từ `(session,turn)` sang session; `provider_id` vẫn tách bộ đếm.
- **SAI:** “`prior_session_turns=0` nghĩa payload chưa có lịch sử.” **ĐÚNG:** đó là phần bù ngoài các request đã ghi nhận; H thực gửi là5.
- **SAI:** “Đổi provider nhận thêm một hội thoại trống.” **ĐÚNG:** payload vẫn mang lịch sử cũ; cả XING/KEYRUO/CFLAI thấy cùng H trong các lần thử trước đó.
- **SAI:** “Cộng toàn bộ request cùng session sẽ sửa đúng hạn mức lịch sử.” **ĐÚNG:** hai nhánh cùng session có thể có H khác nhau. Mẫu có hai H0; không thể thay H5 bằng tổng sáu request trước.

## 6. Phán quyết, Đề xuất hướng xử lý & Hành động đã thực hiện

**`ROUTER_OR_BRIDGE_BUG`**: khoảng trống thiết kế khi dùng bộ đếm thành công theo provider/session để biểu diễn hoặc bảo vệ giới hạn theo lịch sử stateless. Phép đếm hiện tại phù hợp đặc tả và test cũ; chưa xác minh thuật toán/trần thực tế của `prov-xingchi-api` tại mẫu này. Request chính thành công200, không có sự cố chạm trần tại đây.

**Làm ngay:** khi phân tích hạn mức, đặt `limit_usage` cạnh `NH_HISTORY_TURNS` và ghi rõ hai đơn vị. Hồ sơ này đã lưu metadata, cơ chế và tái hiện. Tác động chỉ tài liệu/chỉ mục; Cache-Safe, không đổi payload/key/leg. `tap_mode=False/True` không có khác biệt đối với hành động này.

**Tùy chọn tối ưu:** tiếp tục [thiết kế history](../../backend/HISTORY-TURN-POOL.md) bằng số đo trên payload thực gửi sau translation/replay, với độ tin cậy, quy tắc/trần đã xác minh và chính sách `turn_limit` từ Error Script. Không cộng H khi retry; nén/phân nhánh phải đo lại. Cần đồng bộ gate, Logs và simulator; không chỉ sửa badge. Phương án chỉ đo/hiển thị không làm gãy cache; bật gate có thể chuyển tuyến tại ngưỡng đã cấu hình nên cần kiểm chứng ranh giới. Áp dụng trước stream cho cả hai tap mode.

**Giữ nguyên theo thiết kế:** không cộng attempt403/502 vào số request hoàn tất; không phạt key vì số đếm thiếu lịch sử; không tự xoay leg/key hoặc reset session; không đổi tất cả scope session thành đếm chung. Giữ cặp cache và issuer đang hoạt động, Error Script và ranh giới commit. Cả hai tap mode dùng cùng quy tắc.

Phiên này chỉ thêm hồ sơ Markdown và cập nhật chỉ mục; không sửa source, catalog, DB live, cấu hình provider hay tiến trình phục vụ. Thay đổi0.8.37 của phiên khác trong workspace là độc lập với cuộc điều tra này.

## 7. Điều kiện dừng / Dấu hiệu hỏng

Đủ bằng chứng để giải thích `used=1`: sáu chuỗi403/403/200, thành công Xingchi đầu tiên, po0, H5, phép làm giàu log và probe ngoại tuyến thống nhất. Không cần gửi canary tốn hạn mức.

Mở lại nếu cùng provider có thành công2xx trước đó nhưng used không cộng với cùng session/cutoff; restart mất số đếm đã hydrate; số đo H bị thay bởi retry; hoặc upstream trả giới hạn lịch sử khi used còn thấp. Muốn bật gate history cần xác nhận thuật toán và ngưỡng thực của provider, cùng kiểm chứng nén/phân nhánh/replay. Không dùng riêng số105 trong catalog để khẳng định vendor có đúng trần105.

## 8. Chưa làm / Chưa verify

- Không có bộ đếm nội bộ hay hợp đồng trần hiện hành của `prov-xingchi-api`; chưa chứng minh vendor sẽ tính chính xác H+1 theo thuật toán router.
- Không kiểm tra nội dung/mục đích request phụ hoặc lịch sử DSH; không gọi model thật, không đổi payload hay cấu hình để tạo lỗi chạm trần.
- Chưa triển khai `turn_limit_scope=history`, nhóm chia sẻ, gate mới hay UI tách hai số đo. Các đề xuất mục6 chưa phải chức năng hiện hành.
- Không tái kiểm riêng mọi tổ hợp tap/replay của SSE vì nguyên nhân ở phép đếm trước stream; giữ rõ phạm vi suite đã chạy ở mục9.
- Source đang được phiên khác sửa0.8.37; runtime của sự kiện này là0.8.36 theo startup. Không đánh đồng phiên bản checkout khi kết thúc điều tra với runtime lúc request xảy ra.

## 9. Kiểm chứng ngoại tuyến

Probe không dùng DB: tạo `TurnUsageStore`, ghi sáu thành công providerA với H tăng, sau đó ghi một thành công providerB. Kết quả trướcB: `A=6,B=0,prior=0`; sauB: `A=6,B=1,prior=0`. Assertion đều đạt; không sửa file test.

```powershell
python.exe -m pytest -q tests/atoms/test_L1_turn_session_tracker.py tests/atoms/test_L1_repo_logs_limit_usage.py tests/integration/test_turn_limit_e2e.py -k 'router_originated_failover or session_prior or session_scope or limit_usage'
# 8 passed, 11 deselected in 5.88s
python.exe -m pytest -q tests/integration/test_history_turn_diagnostics.py
# 10 passed in 7.97s
python.exe -m pytest -q tests/test_design_spec.py
```

Mười ca telemetry phủ giữ H qua retry/chuyển provider ở JSON/live/buffered, giảm lịch sử100→20, nhánh song song99/3, Chat không tạo event Responses inbound, và replay đo lại2→1. Chúng xác nhận telemetry độc lập, không xác nhận cách vendor đếm.

Guard tài liệu đạt `15 passed in 2.42s`; kiểm tra whitespace bằng `git diff --check` đạt. Đổi mã hồ sơ sang008 vì một phiên điều tra đồng thời đã dùng007 cho lỗi `client_not_allowed`; giữ nguyên hồ sơ của phiên đó.
