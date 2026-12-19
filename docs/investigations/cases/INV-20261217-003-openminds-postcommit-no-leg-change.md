# INV-20261217-003 — OPENMINHDS-3 lỗi giữa stream sau commit nên không đổi leg

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ / ngày điều tra** | `INV-20261217-003` / `2026-12-17`, múi giờ `Asia/Saigon` |
| **Request chính** | `req-a304c0a3d82c4e848ed29e561dba61cb`, `request_logs.id=87648`, `request_attempts.id=136453` |
| **Thời điểm** | `2026-12-17 22:07:00.776248+07:00`; latency log `16557.7835 ms` |
| **Session / turn** | `9ae7e1bf34a86b4b469a9c0b1e42262b` / `turn_1_f87a95d0` |
| **Client / tuyến** | `cli-hermes-isb-3` / `tpl-hermes`; `OPENMINHDS-3` (`prov-openminds`, `gpt-6.1-sol`), `openai → openai_responses` |
| **Mã lỗi / Cảnh báo** | `502` · `stream_error` / `ReadError` · `NH_STREAM_PRECOMMIT_COMMITTED` · `NH_STREAM_BURST_COOLDOWN` · `NH_REQUEST_RECOVERY_EXHAUSTED` |
| **Cấu hình** | Routing snapshot `config_version=222`; Error Script `5xx` và `stream_error`: `retry(1) → next_key → next_leg` |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` + `EXPECTED_ROUTING_BEHAVIOR` (`post_commit_failure`; không chứng minh router bug) |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Request không đổi leg vì lỗi xảy ra **sau khi stream đã commit nội dung có nghĩa cho client**. `NH_STREAM_PRECOMMIT_COMMITTED` ghi `commit_reason=non_holdable`, `tap_mode=false`, đã giữ `1` frame/`227` byte rồi giải phóng `2` frame/`469` byte. Diagnostics của continuity ghi `semantic_committed=true`, `tool_committed=true`, `completed=false`, `dispatch_count=1`, `provider_attempt_count=1`, `retry_count=0`, `route_change_count=0`, `recovery_outcome=post_commit_failure`.

Error Script có bước `retry`, nhưng ở ranh giới post-commit router không được phát lại Responses content đã gửi một phần. Attempt duy nhất vì vậy ghi `script_action='retry'`, kết thúc `502 stream_error/ReadError`, và không tạo attempt thứ hai trên `next_key` hay `next_leg`. `NH_WIRE_TRACE` vẫn `ok=true` vì wire giữ đúng cấu trúc; điều đó không biến stream lỗi thành completion.

Sau khi chốt lỗi, `NH_STREAM_BURST_COOLDOWN` đếm `5` lỗi trong cửa sổ `900 s` và đặt cooldown `180 s` cho credential `cred-ad266229d6e7`. Đây là cooldown theo cặp `(leg_id, cred_id)`, không phải khóa toàn bộ `OPENMINHDS-3`. Các request kế tiếp vẫn ở cùng leg nhưng dùng credential fingerprint khác và trả `200`; vì vậy việc không đổi leg ở request này không phải do leg bị loại khỏi dây.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Điều tra chỉ đọc DB, không gửi inference và không giải mã secret:

```powershell
python.exe -m app.cli --json logs show req-a304c0a3d82c4e848ed29e561dba61cb
python.exe -m app.cli --json logs trace req-a304c0a3d82c4e848ed29e561dba61cb --compact
python.exe -m app.cli --json logs diagnostics --request-id req-a304c0a3d82c4e848ed29e561dba61cb --min-severity INFO --limit 200
```

SQLite được mở bằng URI `file:D:/Code/nh-router/data/nh_router.db?mode=ro`, `uri=True`. Các truy vấn quyết định:

```sql
SELECT * FROM request_logs WHERE id = 87648;
SELECT * FROM request_attempts WHERE id = 136453;
SELECT id, event_code, severity, source, context_json
FROM diagnostic_events
WHERE request_id = 'req-a304c0a3d82c4e848ed29e561dba61cb'
ORDER BY id;
SELECT id, request_id, status_code, outcome_category, input_tokens,
       cached_tokens, latency_ms, key_masked, key_fingerprint,
       prefix_hash, provider_request_id
FROM request_logs
WHERE session_id = '9ae7e1bf34a86b4b469a9c0b1e42262b'
  AND leg_id = 'OPENMINHDS-3'
ORDER BY id;
```

Không dùng `request_attempts.request_id`; quan hệ đúng là `request_attempts.request_log_id = request_logs.id`. Chỉ ghi `key_masked`/`key_fingerprint`, không đọc `secret_ciphertext`.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1 Target và attempt

| Mục | Giá trị |
|---|---|
| Request log | `id=87648`, HTTP `502`, `outcome_category=final_error`, `final_error_class=stream_error`, `final_error_message=ReadError` |
| Attempt | `id=136453`, `attempt_no=1`, `attempt_kind=upstream_call`, cùng `OPENMINHDS-3` / provider / model / credential |
| Hành động script | `script_action=retry`, `recovered=0`; không có attempt 2 |
| Wire shape | `body_kind=text`, `body_len=9`, `dst_proto=openai_responses`, `http_status=502` |
| Commit | `commit_reason=non_holdable`, `tap_mode=false`, `buffered_frames=1`, `buffered_bytes=227`, `released_frames=2`, `released_bytes=469` |
| Continuity | `dispatch_count=1`, `provider_attempt_count=1`, `retry_count=0`, `route_change_count=0`, `same_pair_retry_count=0`, `recovery_mode=live`, `recovery_outcome=post_commit_failure` |
| Mốc stream | `first_upstream_byte_ms=11348`, `first_semantic_content_ms=14597`, `downstream_commit_ms=12943`, `request_elapsed_ms=17842`, `completed=false` |

`NH_WIRE_TRACE` ghi `error_stage.code=upstream_mid_stream`, `source=upstream_stream`, `src_proto=openai`, `dst_proto=openai_responses`, upstream timeline có `16` frame và client response có `7` frame. `terminal_seen=false`, không có usage; vì vậy `cached_tokens` của target là N/A, không phải cache hit `0%`.

### 3.2 Chuỗi cùng session và cùng leg

Đã đối chiếu tối thiểu `±5..10` request liền kề theo `session_id` và `OPENMINHDS-3`. Mẫu quyết định:

| Vị trí | Kết quả | Cache / credential | Nhận xét |
|---|---|---|---|
| Trước target, RL87633 | `200` | `99.33%`, fingerprint `30cbd1808fef1dc4` (`...b29d`) | Cùng session/leg/prefix, có usage |
| Trước target, RL87636 | `200` | `cached_tokens=0` | Cache biến thiên trước lỗi, không phải bằng chứng do đổi leg |
| **Target RL87648** | **`502 stream_error`** | **N/A**, fingerprint `30cbd1808fef1dc4` | Mid-stream `ReadError` sau commit |
| Sau target, RL87651/RL87655/RL87659/RL87665 | `200` | fingerprint khác `809acb2b9bfc83fe` (`...0f5e`) | Vẫn `OPENMINHDS-3`; credential lỗi được tránh |

Các request cùng leg sau target không có attempt `next_leg`; chúng thành công trong một upstream call. Điều này phù hợp với cooldown cục bộ theo credential và bác giả thuyết “toàn bộ leg đã bị cooldown”.

### 3.3 Diagnostics liên quan

- `diagnostic_events.id=679411`: `NH_STREAM_PRECOMMIT_COMMITTED`, `commit_reason=non_holdable`, `tap_mode=false`.
- `diagnostic_events.id=679412`: `NH_STREAM_BURST_COOLDOWN`, `burst_count=5`, `cooldown_seconds=180.0`, `cooldown_until=1797520200.718`, `cred_id=cred-ad266229d6e7`.
- `diagnostic_events.id=679413`: `NH_REQUEST_RECOVERY_EXHAUSTED`, `recovery_outcome=post_commit_failure`, `semantic_committed=true`, `tool_committed=true`, `completed=false`.
- `diagnostic_events.id=679415`: `NH_WIRE_TRACE`, `ok=true`, không anomaly/healed frame; đây là hợp lệ cấu trúc wire, không phải thành công ứng dụng.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

### 4.1 Ranh giới commit chặn retry/failover

Trong [`app/atoms/L3_protocol_bridge/stream_live_sse/atom.py`](../../../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py), `PreCommitSseShield` chỉ trả dữ liệu cho client sau khi commit ở nhánh khoảng dòng `104–107`; terminal error khoảng dòng `118–128` nếu `progress.committed` thì định dạng lỗi cuối stream và kết thúc attempt. Nhánh này không quay lại executor để chạy `retry`, `next_key` hoặc `next_leg`. `finally` khoảng dòng `190–208` chỉ gọi `finalize_post_byte_stream_outcome()` và chốt continuity.

Vì target có `semantic_committed=true` và `tool_committed=true`, `script_action='retry'` trong `request_attempts` là bằng chứng về kết quả classifier/telemetry, không phải bằng chứng đã có lần gửi lại. Phát lại sau khi client đã nhận một phần Responses có thể tạo nội dung trùng hoặc làm sai `encrypted_content`/issuer; đây là lý do Cache-Safe Priority #1 giữ ranh giới này.

### 4.2 Cooldown chỉ gắn `(leg_id, cred_id)`

[`app/atoms/L2_domain/stream_health_guard/atom.py`](../../../app/atoms/L2_domain/stream_health_guard/atom.py) lưu burst state theo khóa chuẩn hóa `(leg_id, cred_id)` trong `record_mid_stream_failure()` (khoảng dòng `54–89`), với cửa sổ mặc định `900 s`, ngưỡng `3` lỗi, cooldown lũy tiến `45 → 90 → 180 s` và trần `180 s`. `get_mid_stream_cooldown_until()` (khoảng dòng `124–148`) cũng đọc cùng cặp khóa và tự xóa khi hết hạn.

Kiểm thử selector `test_iter_usable_credentials_priority_and_cooldown()` cho thấy credential active/expired/short cooldown được xếp trước; credential dead/reauth và cooldown dài bị bỏ qua. E2E `test_e2e_credential_key_rotation_within_leg_then_backup_leg()` cho thấy cùng leg dùng key đầu, rồi key kế, sau đó mới tới backup leg. Vì vậy cooldown target cô lập credential lỗi, không ép đổi leg ngay trong cùng request post-commit.

### 4.3 Hai chế độ wire

Target live có `tap_mode=false`; dữ liệu đã đi qua translator/replay path trước khi shield commit. Điều tra offline trong `tests/integration/test_unified_recovery_telemetry.py` và `tests/integration/test_continuity_incident.py` đã kiểm tra direct/buffered × `tap_mode=False/True`: direct lỗi sau commit kết thúc một dispatch; buffered chỉ retry được khi chưa commit. Không có bằng chứng tap mode sẽ làm retry post-commit an toàn hơn.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Error Script có `next_leg`, nên mọi `502` phải đổi leg. | Target đã commit semantic/tool content; post-commit executor dừng an toàn, không replay phần đã phát. |
| `script_action=retry` nghĩa là router đã retry. | Chỉ có `attempt_no=1`; `retry` là action được ghi nhận, `retry_count=0`. |
| `NH_WIRE_TRACE ok=true` nghĩa request hoàn tất. | `ok=true` chỉ nói wire không có anomaly/healed frame; target `completed=false`, `terminal_seen=false`, HTTP cuối `502`. |
| `NH_STREAM_BURST_COOLDOWN` khóa `OPENMINHDS-3`. | Cooldown ghi rõ `cred_id=cred-ad266229d6e7`; request sau vẫn dùng cùng leg với fingerprint khác. |
| Target cache bằng `0%`. | Target không có usage vì stream lỗi; cache là N/A. Các request lân cận có cả hit cao và 0. |
| Đổi leg ngay sau lỗi sẽ an toàn hơn. | Đổi sau commit có thể lặp nội dung/issuer, phá prompt cache và tạo hai câu trả lời cho cùng một lượt. |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết:** lỗi vật lý nhiều khả năng là upstream relay/pool `ReadError` giữa stream (`UPSTREAM_CAPACITY_OR_POLICY_LIMIT`). Không có bằng chứng cho thấy router bỏ qua `next_leg` sai; việc không failover sau commit là `EXPECTED_ROUTING_BEHAVIOR`. Cooldown credential sau lỗi cũng đúng cơ chế.

### Khuyến nghị làm ngay

- Giữ nguyên source và live routing; theo dõi cặp `NH_STREAM_PRECOMMIT_COMMITTED` → `NH_REQUEST_RECOVERY_EXHAUSTED(post_commit_failure)` → `NH_STREAM_BURST_COOLDOWN` bằng `request_id`, `leg_id`, `cred_id` đã masked.
- Khi client cần kết quả hoàn chỉnh, tạo request mới có kiểm soát sau khi xác nhận client chưa nhận/áp dụng trọn nội dung trước lỗi; không tự phát lại trong executor post-commit.
- Nếu tái diễn, lấy provider request ID và raw receipt phía OpenMinds để phân biệt relay/pool với model timeout. Không dùng `wire.ok=true` làm điều kiện bỏ warning.

### Tùy chọn tối ưu

- Nếu sản phẩm chấp nhận độ trễ và chi phí buffer, đánh giá `stream_buffered_recovery`/`stream_live_sse` cho canary theo provider/client. Chỉ retry cùng key/leg trước commit, giữ ngân sách và giới hạn byte; không biến thành failover sau commit.
- Nếu cần cải thiện observability, bổ sung correlation giữa `script_action` và số attempt thực tế trong `stream_post_byte_outcome`/`session_continuity`, không sửa semantics routing chỉ để làm log trông như đã retry.

### Giữ nguyên theo thiết kế

- Giữ commit boundary của `stream_precommit_shield` và không ép `next_leg` sau khi semantic/tool đã commit. Điều này bảo toàn identity, `encrypted_content` và Prompt Cache cho cả `tap_mode=False` lẫn `tap_mode=True`.
- Giữ cooldown theo `(leg_id, cred_id)` và thứ tự active → credential kế → backup leg. Không phạt/đổi key hoặc leg chỉ sau một lỗi đơn lẻ; target đã vượt ngưỡng burst nên chỉ credential lỗi bị cooldown.

Phương án khuyến nghị để duyệt triển khai là **giữ nguyên hành vi live hiện tại**, chỉ cân nhắc buffered canary trước commit sau khi client chứng minh xử lý được output bị trì hoãn và retry không tạo duplicate. Phiên này chỉ tạo hồ sơ Markdown, không sửa source, Error Script, catalog/DB live hay process phục vụ.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở bug router nếu có `semantic_committed=false` và `tool_committed=false`, còn budget/lượt gửi, nhưng `retry/next_key/next_leg` trong Error Script không được thực thi hoặc bị chặn không có guard tương ứng.
- Mở bug telemetry nếu `script_action` báo retry nhưng xuất hiện attempt thứ hai không được ghi, hoặc `NH_STREAM_BURST_COOLDOWN` gắn nhầm toàn bộ leg thay vì `cred_id`.
- Mở điều tra upstream nếu cùng credential tiếp tục có mid-stream `ReadError` sau cooldown, hoặc provider request ID cho thấy relay đóng stream; cần đối chiếu raw receipt, không suy đoán từ `502` đơn lẻ.
- Không tiếp tục truy vấn live nếu DB không mở được `?mode=ro`, cần gửi request thật tốn chi phí/hạn mức, hoặc phát hiện log chưa redaction secret.

## 8. Chưa làm / Chưa verify

- Chưa có raw SSE/HTTP receipt đầy đủ từ OpenMinds nên chưa xác định nguyên nhân cụ thể của `ReadError` (relay pool, upstream process hay network).
- Chưa chạy một request canary mới; không xác minh trực tiếp client đã nhận bao nhiêu byte ngoài các timeline/diagnostic đã lưu.
- Chưa chứng minh mọi leg phía sau `OPENMINHDS-3` còn hợp lệ ở đúng thời điểm target; kết luận chỉ nói post-commit không được failover, không nói leg sau chắc chắn sẽ thành công.
- Chưa sửa `app/**`, `protocol-bridge`, Error Script, catalog, DB live hoặc cấu hình runtime; không restart/reload process phục vụ.
- `query_graph` dùng index cũ hơn checkout hiện tại; các kết luận source quan trọng đã được đối chiếu bằng file hiện hành và test offline.

## 9. Kiểm chứng ngoại tuyến

- `python.exe -m pytest -q tests/integration/test_unified_recovery_telemetry.py -k "stream_error_keeps_client_protocol_and_omits_message_in_db"` → `2 passed, 10 deselected in 3.87s`.
- `python.exe -m pytest -q tests/integration/test_continuity_incident.py -k interrupted_tools` → `4 passed, 51 deselected in 5.03s`.
- Hai nhóm test trên bao phủ direct/buffered và `tap_mode=False/True`, xác nhận direct post-commit dừng một dispatch còn buffered chỉ recovery trước commit.
- Truy vấn target và chuỗi lân cận dùng SQLite `mode=ro`; không có thao tác ghi DB và không giải mã secret. Sau khi cập nhật hồ sơ/INDEX sẽ chạy `python.exe -m pytest -q tests/test_design_spec.py` và `git diff --check`.
