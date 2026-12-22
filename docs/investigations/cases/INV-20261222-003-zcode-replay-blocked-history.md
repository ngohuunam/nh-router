# INV-20261222-003 — Responses replay bị chặn trước upstream, kết thúc `400 replay_blocked`

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261222-003` |
| **Ngày xảy ra / điều tra** | `2026-12-22 08:34:24Z` (`15:34:24 +07:00`) |
| **Request chính** | `req-c4b2699f761541ef8d0d2653f083882b` (`request_logs.id=132593`, `request_attempts.id=207325..207331`, diagnostics `1477241..1477275`) |
| **Chuỗi liên quan** | Cùng session: RL `132363`, `132384`, `132394`, `132403`, `132404`, `132439`, `132445`, `132447`, `132451`, `132452`, `132593` |
| **Session / Turn** | `5b99c56d-00cc-454a-bc5d-8cb55039d83f` / `turn_9_0f9a1bf3` |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` / `NOV-2` (`prov-novai-free`, `glm-4.6v-flash`) là leg ghi ở request cuối; các lần gửi upstream thực tế: **0** |
| **Mã lỗi / Cảnh báo** | HTTP `400` · `client_4xx` · `replay_blocked` · `NH_REQUEST_DEADLINE_PRESSURE` · `NH_REQUEST_RECOVERY_EXHAUSTED` · `NH_WIRE_TRACE` |
| **Phiên bản Router lúc xảy ra** | Không được ghi trong request log; chưa xác minh version của daemon phục vụ |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG` — replay validator từ chối whitespace-only assistant output của harness, làm hỏng failover trước upstream |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request **không bị upstream ngắt giữa stream**. Router trả `400 replay_blocked` sau `1349.7 ms`, trước khi gửi tới bất kỳ provider nào: `dispatch_count=0`, không có `provider_request_id`, `semantic_committed=false`, `first_upstream_headers_ms=null` và `cancellation_source` rỗng. `NH_REQUEST_RECOVERY_EXHAUSTED` chốt `recovery_outcome=no_candidate`.

Nguyên nhân trực tiếp đã tái hiện được trên body lưu ở harness: input của request bị từ chối có 260 item; item index `250` (item thứ 251) là `message` role `assistant`, chứa một `output_text` duy nhất với text dài 1 ký tự nhưng toàn whitespace. `responses_replay._content_error()` yêu cầu text phải có ký tự không-whitespace, nên trả `invalid_history`. Các reasoning đều `completed` và có ciphertext; 74 cặp function_call/function_call_output cân bằng, không có tool validation error. Harness vẫn giữ tool call/output và tiếp tục tạo các request sau; router từ chối replay chéo issuer trước upstream do whitespace-only assistant message. Bảy request liên tiếp cùng prefix gặp cùng chốt này.

Cùng session có **7 request liên tiếp** ghi `NOV-2` với `400 replay_blocked`, từ thời điểm kết thúc 08:00:12Z đến 08:34:24Z; cả 7 giữ cùng `prefix_hash=78b72749f9b6501299a25294c2df6180`, usage/cached tokens bằng 0. `request_logs.timestamp` là thời điểm ghi log cuối request, không phải thời điểm bắt đầu. RL132403 (200) kết thúc 08:00:10Z sau 274.8 giây; RL132404 (400) kết thúc 08:00:12Z sau 0.55 giây. Lượt 200 gần nhất vì thế hoàn tất khoảng 2.7 giây trước lượt 400, không chồng lấn. Cùng prefix và session không chứng minh body identic; nhưng bằng chứng này cho thấy cùng phiên đã có một lượt replay thành công ngay trước khi một lượt sau bị admission chặn. Bốn request trước đó trong session cũng hoàn tất (`3×td-1`, `1×OPENMINHDS-2`).

## 2. Lệnh truy vấn kiểm chứng (Copy-Paste)

Chạy từ repo root. CLI trace/diagnostics và truy vấn SQL đều đọc; SQLite phải mở ở chế độ `mode=ro`.

```powershell
python.exe -m app.cli --json logs trace req-c4b2699f761541ef8d0d2653f083882b
python.exe -m app.cli --json logs diagnostics --request-id req-c4b2699f761541ef8d0d2653f083882b

@'
import json, sqlite3
from app.config import get_settings
conn = sqlite3.connect(f'file:{get_settings().db_path}?mode=ro', uri=True)
conn.row_factory = sqlite3.Row
sid = '5b99c56d-00cc-454a-bc5d-8cb55039d83f'
rows = conn.execute('''SELECT id, request_id, turn_id, leg_id, model_id, status_code,
  outcome_category, final_error_message, input_tokens, cached_tokens, prefix_hash,
  provider_request_id, ROUND(latency_ms, 1) AS latency_ms
  FROM request_logs WHERE session_id=? ORDER BY id''', (sid,)).fetchall()
print(json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2))
'@ | python.exe -
```

Không đọc raw request body hoặc giải mã credential; không có canary/live request nào được gửi trong phiên điều tra.

## 3. Số liệu thực đo & diễn biến chuỗi lân cận

### Request đích

- `request_logs.id=132593`; thời gian `2026-12-22T08:34:24.974Z`; `latency_ms=1349.654`.
- `client_id=cli-zcode`, `request_type=TEXT_TOOL`, `src_proto=openai_responses`, `turn_id=turn_9_0f9a1bf3`.
- Request log kết thúc HTTP `400`, `outcome_category=client_4xx`, `final_error_message=replay_blocked`.
- `NH_HISTORY_TURNS` inbound quan sát `history_model_turns=70`, confidence `observed`; wire summary có 260 input items: 64 `message`, 48 `reasoning`, 74 `function_call`, 74 `function_call_output`; có 11 tools. Body harness đã lưu xác nhận item index `250` là assistant `output_text`, một ký tự whitespace-only; 7 request lỗi kế tiếp đều giữ item đó. Không ghi nội dung prompt/tool output vào hồ sơ.
- Bảy attempt `207325..207331` đều `attempt_kind=gate_blocked`, status `0`, `provider_request_id` rỗng. INFA-1 bị gate `Max output 32000 > 8192`; các attempt còn lại ghi `Không có key/OAuth khả dụng`. Đây là gate/trace candidate, không phải response từ upstream.
- Các sự kiện deadline-pressure cho candidate ghi `invalid_history` ở `XING-9`, `KEYRUO-2`, `A6API-1`, `OPENMINHDS-2`, `td-1`; nhiều candidate khác ghi `issuer_mismatch`. Cuối chuỗi `NH_REQUEST_RECOVERY_EXHAUSTED` ghi `no_candidate`, `dispatch_count=0`, `deadline_remaining_ms=598640`, `semantic_committed=false`, `completed=false`, `disconnect_detected_at_ms=null`, `cancellation_source=''`.
- `NH_WIRE_TRACE` ghi `client_req.schema_ok=true`, `upstream_req.skipped=true`, upstream response status 400 nhưng `stream_started=false`; `error_stage.source=client_inbound`. Nhãn này phản ánh lỗi kết thúc trước upstream, không chứng minh body có schema sai.
- `input_tokens=0`, `cached_tokens=0`, `provider_request_id=''`: cache hit không áp dụng (N/A), không phải cache 0% đã đo từ upstream.

`request_logs.timestamp` là thời điểm ghi log cuối request. `latency_ms` là thời lượng request; do đó thời điểm bắt đầu xấp xỉ `timestamp - latency_ms`. RL132403 kết thúc khoảng 08:00:10Z và RL132404 khoảng 08:00:12Z; không chồng lấn, lượt 200 kết thúc trước lượt 400 khoảng 2.7 giây.

| Thời gian kết thúc UTC | RL | Leg ghi cuối | HTTP / kết quả | Input tokens | Ghi chú |
| 07:45:07 | 132363 | `td-1` | 200 `recovered` | 168,942 | Prefix `78b72749…` |
| 07:50:52 | 132384 | `td-1` | 200 `recovered` | 169,573 | Cùng prefix |
| 07:55:30 | 132394 | `td-1` | 200 `recovered` | 170,603 | Cùng prefix |
| 08:00:10 | 132403 | `OPENMINHDS-2` | 200 `recovered` | 112,738 | Cùng prefix; `provider_request_id` có giá trị |
| 08:00:12 | 132404 | `NOV-2` | 400 `replay_blocked` | 0 | `dispatch_count=0` |
| 08:15:43 | 132439 | `NOV-2` | 400 `replay_blocked` | 0 | Cùng prefix |
| 08:18:34 | 132445 | `NOV-2` | 400 `replay_blocked` | 0 | Cùng prefix |
| 08:19:43 | 132447 | `NOV-2` | 400 `replay_blocked` | 0 | Cùng prefix |
| 08:22:09 | 132451 | `NOV-2` | 400 `replay_blocked` | 0 | Cùng prefix |
| 08:22:25 | 132452 | `NOV-2` | 400 `replay_blocked` | 0 | Cùng prefix |
| 08:34:24 | 132593 | `NOV-2` | 400 `replay_blocked` | 0 | Request đích |

Các request thành công trước đó cũng có `cached_tokens=0`; không có raw usage/provider IDs để kết luận về cache upstream. Không có request sau target trong kết quả DB truy vấn ở phiên này.

## 4. Truy vết mã nguồn & phân tích cơ chế

- [`responses_replay._content_error()`](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L36) yêu cầu string hoặc text part có ký tự non-whitespace (`:38–50`). Trên history harness đã lưu, `input[250]` là assistant `message` có một `output_text` dài 1 ký tự, nhưng ký tự đó là whitespace; `_content_error()` trả `invalid_history`. Tool call kế tiếp và output tương ứng cân bằng; 48 reasoning đều completed và có ciphertext.
- [`ReplayRoute.context()`](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L155) trả inbound nguyên bản khi issuer được xác minh là cùng issuer; nếu cần replay khác issuer thì gọi `compatible_payload()`. Validator từ chối body này nên `self.plan` không được tạo và `ReplayBlocked('invalid_history')` làm candidate bị loại. Cold-resume không cứu được vì nó chỉ nới điều kiện thiếu reasoning ciphertext; không nới content message rỗng (`:165–179`).
- [`can_backup()`](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L123) bắt `ReplayBlocked` và loại candidate trong bước dò tuyến (`:123–146`). Khi mọi candidate replayable đã bị loại và không dispatch, [`ContinuityRoute.exhausted()`](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L219) tự tạo HTTP 400 `replay_blocked` (`:220–224`). Đây là policy fail-closed của router, không phải upstream HTTP response.
- Harness log local ghi các request được tiếp tục tạo ra với cùng whitespace-only message; router log ghi mỗi request là một lần admission mới, chặn trước upstream. Do đó harness tiếp tục chạy không có nghĩa router đã chấp nhận replay payload; hai phía áp hợp đồng khác nhau.
- Không có SSE nên `tap_mode`/stream recovery không liên quan. Prompt-cache identity không bị đổi trong đường chặn; usage/cache là N/A.
## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG

- “NOV-2 trả lỗi/đứt stream” → **Sai**: upstream request bị skip, provider ID rỗng và dispatch bằng 0.
- “Client đã disconnect hoặc Router hết timeout” → **Sai theo log hiện có**: còn khoảng 598.6 giây deadline; không có disconnect timestamp/source; lỗi là `replay_blocked`.
- “Có 7 attempt tức đã gọi 7 provider” → **Sai**: cả 7 là `gate_blocked`, status 0.
- “`invalid_history` là reasoning thiếu `encrypted_content`” → **Sai** cho request đã đối chiếu: cả 48 reasoning đều `completed` và có ciphertext. Trigger xác nhận là `input[250]`: assistant `output_text` dài 1 ký tự chỉ gồm whitespace, bị `_content_error()` từ chối.
- “Harness tiếp tục được thì router cũng phải tự hiểu tiếp” → Hai phía có hợp đồng khác nhau: harness tiếp tục đưa tool result/message mới cùng whitespace assistant item; router admission yêu cầu text phải có non-whitespace và trả 400 trước upstream.
- “`config_version=275` có lượt 200 và lượt 400 cùng prefix trong session, nên router vừa chấp nhận vừa từ chối cùng một body” → **Chưa chứng minh**: prefix hash không phải hash toàn body. RL132403 kết thúc trước RL132404 khoảng 2.7 giây; log DB không lưu payload để so sánh trực tiếp.
- “Timestamp request_logs là giờ bắt đầu, nên hai lượt chồng lấn” → **Sai trong phân tích bổ sung phiên này**. `_build_log_bundle()` lấy `time.time()` rồi ghi vào `timestamp` (`stream_log_flusher/atom.py:180–192,229–232`), sau quá trình xử lý. Đã sửa hồ sơ theo code thực.

## 6. Phán quyết, hướng xử lý & hành động

Phán quyết: **`ROUTER_OR_BRIDGE_BUG`**. `responses_replay._content_error()` từ chối một assistant `output_text` whitespace-only ở đầu vào index 250, dù item không mang text hiển thị và tool-call history còn cân bằng. Router đóng toàn bộ đường failover chéo issuer bằng 400 trước khi upstream dự phòng được thử. Đây là false-positive của admission validator, không phải upstream/provider error.

- **Khuyến nghị làm ngay (bản vá source, chưa thực hiện):** trong `app/atoms/L3_protocol_bridge/responses_replay/atom.py`, cho phép assistant message chỉ chứa `output_text` rỗng/whitespace đi qua replay validation **mà giữ nguyên item/text**, thay vì trả `invalid_history`; chỉ nới đúng `role=assistant` + text part hợp lệ, giữ nguyên chặt chẽ với user/tool/system và mọi structured/opaque fields. Thêm regression bằng body đã lưu: bình thường và `drop_ciphertext=True` đều dựng payload được, item whitespace còn nguyên ở đúng vị trí, function_call/function_call_output vẫn giữ thứ tự/call ID; giữ nguyên issuer fence. Với cùng issuer, inbound gốc không đổi. Cache-safe: bảo toàn nguyên text/prefix, không sửa `prompt_cache_key`, reasoning ciphertext hoặc tool payload. Lỗi xảy ra trước SSE, nên quy tắc admission dùng chung cho `tap_mode=True/False`; không thay đổi stream recovery.
- **Tùy chọn tối ưu:** ghi telemetry zero-secret cho validator (`invalid_history`, item index/type, subreason như `blank_assistant_text`) để các lần tới có thể chẩn đoán mà không phải truy raw prompt. Không ghi text/ciphertext/tool output.
- **Giữ nguyên theo thiết kế:** tiếp tục từ chối item `reasoning` incomplete/mất ciphertext trong replay cross-issuer, tool pairing sai, reference/stateful hoặc opaque fields; không nới issuer fence và không biến 400 này thành retry upstream chung.
- **Workaround nếu phải tiếp tục trước bản vá:** tạo session mới có thể tránh history hỏng nhưng mất continuity/cache; không khuyến nghị vì root cause đã xác định ở một message trung gian mà router có thể xử lý an toàn hơn.
- **Đã thực hiện trong phiên điều tra:** trace/diagnostics router, đọc cấu trúc body cục bộ đã lưu từ harness và chạy cùng `compatible_payload()`; không gọi upstream, không đổi source/config/DB live, không restart hay commit.

## 7. Điều kiện dừng / dấu hiệu cần mở lại

- Một request tương tự có `dispatch_count>0` hoặc provider request ID nhưng cuối cùng bị ghi `replay_blocked`: điều tra riêng ranh giới dispatch/response.
- Telemetry validator cho thấy history hợp lệ nhưng bị đánh dấu `invalid_history`, hoặc candidate cùng issuer bị từ chối dù issuer đã xác minh: mở bug tại `responses_replay`/`replay_route`.
- Cold-resume được ghi là đã chuẩn bị nhưng `NH_REPLAY_DEGRADED`/replay mode mâu thuẫn, hoặc payload bỏ tool call/output, đổi thứ tự call ID hay làm rơi cache key: dừng rollout.
- Phát hiện log/diagnostics có dữ liệu chưa redaction: dừng truy vấn và xử lý như sự cố secret theo IR-04.

## 8. Chưa làm / Chưa verify

- Đã đối chiếu item index cụ thể từ body harness đã lưu: `input[250]` là assistant output_text whitespace-only. Chưa xác minh runtime Router version, env replay/fallback và trạng thái credential/issuer tại thời điểm xảy ra; đây không làm thay đổi validator failure đã tái hiện bằng source hiện có.
- Harness artifact và router log không chia sẻ cùng request ID; correlation dựa trên cùng session cục bộ, thời điểm, item-count progression và matching body shape. Chưa có receipt/socket capture của SDK để chứng minh chính xác bytes HTTP ngoài payload đã lưu trong harness.
- Chưa sửa source, viết regression, đổi cấu hình/live, restart hoặc commit. Khuyến nghị patch trong §6 chưa được kiểm chứng bằng test.

## 9. Kiểm chứng phiên điều tra

- Lấy body đã lưu cục bộ trong harness JSONL `C:\Users\ngohu\.zcode\cli\rollout\model-io-sess_5b99c56d-00cc-454a-bc5d-8cb55039d83f.jsonl`; chỉ inspect schema/count/whitespace flags, không in prompt/tool output ra console. Target request `abbacecd-d3a2-4a78-b52d-8680a7cf9007`, line 79, started `08:34:23.479Z`, completed `08:34:25.100Z`, 260 input items. Các request lỗi line 73–79 đều giữ assistant item index 250 với một `output_text` có độ dài 1, toàn whitespace. Line 72 (request hoàn tất ngay trước đó) dừng ở 250 items, không có item rỗng này.
- Chạy `compatible_payload()` trên body lưu cục bộ bằng đúng implementation của router: line 72 trả `(payload, compatible_without_summary)`; lines 73–79 đều trả `(None, invalid_history)` ở cả `drop_ciphertext=False` và `True`. Kiểm tra item-level cho biết lỗi duy nhất là message index 250; status completed, role assistant, content text blank/whitespace. Tất cả 48 reasoning completed/có ciphertext; tool call/output pairing cân bằng, không lỗi.
- `python -m pytest -q tests/test_design_spec.py` → **15 passed** trong **1.13s**, exit **0**. Lần chạy trước khi sửa tiêu đề mục bắt buộc bị fail `1 failed, 14 passed`; đã sửa tiêu đề theo guard rồi chạy lại đạt.
- `git diff --check` trên hồ sơ và chỉ mục → exit **0**.
- Không gửi upstream request nào trong điều tra; đã đọc metadata/body harness đã lưu cục bộ ở phạm vi item-shape cần thiết. Không sửa source, không bump version, không đổi cấu hình/live và không commit.
