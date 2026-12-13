# INV-20261213-003 — XING-8 trả 401 USER_INACTIVE, buffered dừng trước next_leg

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261213-003` |
| Ngày xảy ra / điều tra | `2026-12-13 10:34:08.301Z` (17:34:08.301 UTC+7) / 2026-12-13 |
| Request chính | `req-1ec62703dff7491f9fec50ddaca0c589` · RL 41399 · attempt 52146 · diagnostics 115621–115623 |
| Chuỗi liên quan | RL 41391–41403, gồm 41397 và 41402 thuộc phiên khác |
| Session / Turn | `session-840fc280-13d4-45af-9e69-400432cc1ca8` / `turn_6_c2dfdc39` |
| Client / Template / Leg / Provider | `cli-dsh` / `tpl-dsh` / `XING-8` / `prov-xingchi-api` · `gpt-6.3-astra` · TEXT_TOOL · OpenAI Responses |
| Mã lỗi / Cảnh báo | HTTP 401 `USER_INACTIVE` · INFO `recovery` · `NH_REQUEST_RECOVERY_EXHAUSTED` · `credential_failure` |
| Phiên bản Router lúc xảy ra | `0.8.0` theo `NH_SYS_STARTUP` lúc 10:23:44.833Z · routing v74 · mã đối chiếu `150daa4` |
| Phán quyết | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` (tài khoản upstream) · `stop` theo chính sách buffered |

## 1. Tóm tắt kết luận

Upstream trả `{"code":"USER_INACTIVE","message":"User account is not active"}` ngay ở lần gọi đầu. Buffered recovery xếp HTTP 401 vào nhóm phải dừng và đặt `force_stop=True`. Engine trả `stop` trước khi đọc các bước `mark_key_dead → next_key → next_leg` của `key_exhausted`. Router chưa thử `XING-1`.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng

Chạy từ gốc repo. Chỉ đọc log và snapshot, không phát lại payload.

```powershell
$rid = 'req-1ec62703dff7491f9fec50ddaca0c589'
C:\Python314\python.exe -m app.cli --json logs trace $rid
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id $rid
@'
import sqlite3, json
from app.config import get_settings
c = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
for row in c.execute('''SELECT r.id, r.config_version, a.id, a.leg_id, a.status_code, a.error_class,
 a.script_action, a.key_fingerprint, a.provider_request_id, r.prefix_hash, r.input_tokens,
 r.cached_tokens, round(100.0*r.cached_tokens/nullif(r.input_tokens,0),2), round(r.latency_ms)
 FROM request_logs r JOIN request_attempts a ON r.id=a.request_log_id
 WHERE r.id<=41422 AND r.leg_id='XING-8' AND r.session_id=(SELECT session_id FROM request_logs WHERE id=41399)
 ORDER BY r.id, a.attempt_no'''): print(row)
s = json.loads(c.execute('SELECT snapshot_json FROM routing_versions WHERE version=74').fetchone()[0])
for t in s['templates']:
    if t['id'] in ('tpl-dsh','tpl-default-backup'):
        print(t['id'], [i.get('leg_id') or i.get('template_id') for i in t['items']])
print(s['leg_states']['XING-8']['error_script']['key_exhausted'])
'@ | C:\Python314\python.exe -X utf8 -
```

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

- `115621` bắt đầu ngân sách. `115622` ghi `recovery_mode=buffered`, `provider_attempt_count=1`, `retry_count=0`, `request_elapsed_ms=3543`, `deadline_remaining_ms=596457`, `last_failure=credential_failure`, `semantic_committed=false`, `tool_committed=false`, không có disconnect. `115623` ghi `upstream_http_4xx`, `stream_started=false`. Byte upstream ở 3520 ms phù hợp với phản hồi lỗi. Không có nội dung model.
- Attempt 52146 mất 3435,6 ms. RL 41399 mất 3529,8 ms. `warnings_count=0`, `warning_count=0`, `drift_count=0`, `unbilled`. Không tìm thấy dòng tương ứng trong hai JSONL đang hoạt động.
- Đến RL 41422 có 3 attempt HTTP 401 toàn DB, đều là `USER_INACTIVE` trên cùng fingerprint `c28b6e73e056e64d` qua 2 phiên (RL 41397–41399). Cả 3 đều `buffered`, `stop`, 0 retry và khớp cả 3 sự kiện `NH_REQUEST_RECOVERY_EXHAUSTED` toàn DB.
- Cùng session và leg có 7 request trước và toàn bộ 3 request sau. Bảng rút gọn hash và ID còn 8 ký tự. Hai cột timeline đếm nhóm sự kiện tại translator. Dấu `–` là thiếu timeline hoặc không có mẫu số. Mọi timeline có dữ liệu đều đi từ `response.created` tới `response.completed`. Mọi dòng có `prior_session_turns=0`, `warning_count=drift_count=0`.

| RL | HTTP | cached/input | % | ms | prefix | ID upstream | upstream/client |
|---|---|---|---|---|---|---|---|
| 41391 | 200 | 0/3624 | 0 | 4418 | 45251456 | 4f10c72e | 10/– |
| 41392 | 200 | 30321/53005 | 57,20 | 10037 | fcdc21f3 | 9e82f836 | 22/21 |
| 41393 | 200 | 41288/56179 | 73,49 | 25055 | fcdc21f3 | 856325f9 | 16/15 |
| 41394 | 200 | 44084/61084 | 72,17 | 18680 | fcdc21f3 | 5f34a9b2 | 20/19 |
| 41395 | 200 | 48062/71698 | 67,03 | 19973 | fcdc21f3 | bbe8bd02 | 22/21 |
| 41396 | 200 | 57201/95404 | 59,96 | 22146 | fcdc21f3 | b42ad95b | 12/11 |
| 41398 | 401 | 0/0 | – | 1309 | 7cb8b5ac | 84b7a8f1 | –/– |
| **41399** | **401** | 0/0 | – | 3530 | fcdc21f3 | ec89dd88 | –/– |
| 41400 | 200 | 0/3772 | 0 | 7784 | b2ce7e5a | d6405589 | 16/– |
| 41401 | 200 | 0/74315 | 0 | 10380 | e3b3d442 | f17fddf8 | 12/– |
| 41403 | 200 | 0/98281 | 0 | 85050 | 50f400dd | 5debf522 | 12/11 |

Từ RL 41400 đến 41422, 23/23 request thuộc 4 phiên trả 200 trên XING-8, v81, fingerprint `85a1c25842da1560`. Ba request sau cùng phiên có prefix khác và cache báo 0%. Chưa tách được tác động của đổi credential, prefix và thời gian. Đây là các request mới.

## 4. Truy vết mã nguồn liên repo & Phân tích cơ chế

1. Snapshot v74 gán `cli-dsh.TEXT_TOOL` cho `tpl-dsh`. Mở rộng `items` qua `tpl-default-backup` cho `XING-8 → XING-1 → XING-2 → td-2 → FAN-5`. Cả năm bật và cho TEXT/TOOL. Chỉ đọc `leg_ids` sẽ bỏ sót dây con. v81 đã bỏ tham chiếu này.
2. [Bridge](../../../app/atoms/L3_protocol_bridge/stream_and_response_bridge/atom.py#L111-L115) chọn buffered. [Classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L109-L128) trả `key_exhausted/credential_failure`. [Xử lý attempt](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L196-L213) áp policy trước `step_error_script`.
3. [StreamRecoveryBudget.failure_policy](../../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L68-L88) đặt `denied=True` cho 401, `transient=False`, `force_stop=True`. [Engine](../../../app/atoms/L2_domain/error_script_engine/atom.py#L72-L90) thoát trước cả custom rule và xử lý key. [Executor](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L193-L209) trả lỗi ngay. [RequestBudget.finish](../../../app/atoms/L2_domain/session_continuity/atom.py#L154-L167) ghi `RECOVERY_EXHAUSTED` khi kết thúc lỗi, có mã riêng cho deadline.
4. [Nhánh thành công HTTP](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L154-L164) yêu cầu 2xx. 401 chưa vào `PreCommitSseShield`, `BaseStreamTranslator.feed_sse_line` (tap hoặc `StreamEmitter`) hay `StreamWireObserver` kiểm `sequence_number`. Không suy ra receipt SDK từ `client_res`.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `key_exhausted` chứng minh hết key hoặc hết tiền | Đây là lớp lỗi dùng chung. Nguyên nhân cụ thể là `credential_failure`, upstream báo tài khoản không hoạt động. |
| `RECOVERY_EXHAUSTED` nghĩa là đã thử hết dây hoặc hết giờ | Chỉ có 1 lần gọi. Chính sách buffered dừng trước `next_leg` khi còn 596,457 giây. |
| Sửa riêng script của leg sẽ ép fallback | `force_stop` được kiểm tra trước script. Kịch bản `standard` v74 đã có `next_leg`. |

## 6. Phán quyết, đề xuất hướng xử lý & hành động đã thực hiện

- **Khuyến nghị làm ngay** — Giữ cấu hình đang có kết quả tốt, đối soát tài khoản cũ với provider theo `provider_request_id=ec89dd88ed99ecd3202f1cb19f1bc57a`. Giữ buffered và cảnh báo. Hành vi dừng khớp [hợp đồng recovery](../../backend/STREAM-RECOVERY.md#L253).
- **Tùy chọn tối ưu** — Ghi thêm lý do `force_stop` và nguồn chọn policy vào telemetry. Nếu cần thay đổi hành vi, tách xử lý credential upstream đã xác nhận mất hiệu lực khỏi retry lỗi stream tại `StreamRecoveryBudget.failure_policy`. Giới hạn trong phương án dự phòng được phép trước commit, tôn trọng [IssuerFence](../../../app/atoms/L3_protocol_bridge/issuer_fence/atom.py#L15-L30), gate và budget. Cần test 401 chung, policy, quota và cả hai chế độ dịch. Không mở retry hàng loạt cho 4xx.
- **Giữ nguyên theo thiết kế** — Bảo toàn `(leg_id, cred_id)` và prefix khi còn hợp lệ. Chuyển key/leg có thể mất cache. Không chuyển `encrypted_content` sang issuer khác, không đổi tap/replay hoặc lọc SSE. Chỉ điều tra, ghi hồ sơ và cập nhật chỉ mục.

## 7. Điều kiện dừng / Dấu hiệu hỏng

Đủ bằng chứng giải thích `stop`. Mở lại nếu `next_leg` đã được phát mà leg sau đủ điều kiện vẫn bị bỏ qua, hoặc nếu cùng 401 báo `stop` khi đã xác nhận live, script standard và không có điều kiện dừng khác. Dừng trước khi cần gọi provider thật hay ghi cấu hình live.

## 8. Chưa làm / Chưa verify

Chưa xác định lý do provider vô hiệu hóa tài khoản, nguồn bật buffered tại thời điểm v74 (policy quản trị hay cờ provider), receipt SDK, nội dung mã hóa thực tế hoặc khả năng phục vụ của XING-1. Cờ provider hiện bật nhưng bản ghi có cập nhật sau sự cố. Không sửa mã, DB, catalog, routing hay restart.

## 9. Kiểm chứng ngoại tuyến

Chạy [OfflineExchange](../../../tests/integration/test_stream_recovery_contract.py#L46-L105) trong thư mục tạm với `httpx.MockTransport`, hai leg standard, mỗi leg một credential giả, không mang ciphertext từ client. Trả 401 với đúng code/message, dự phòng giả lập trả SSE 200. Bốn phép thử đạt. Hai ca `policies=(policy(),)` chỉ gọi một lần, `stop`, không tạo translator, không có SSE. Hai ca `policies=()` gọi hai lần, `next_leg → 200`. Đối chứng thành công ghi `_tap_passthrough=True` với alias rỗng và `False` với `pb_alias_web_search → web_search`. Kết quả chỉ chứng minh khác biệt chính sách trong fixture.
