# INV-20261216-007 — XING-8 trả 403 client_not_allowed; thay đổi nhận diện Provider đi kèm phục hồi

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-007` |
| **Ngày xảy ra / điều tra** | Bắt đầu `2026-12-16T11:36:17.340Z` (`18:36:17.340+07:00`); hoàn tất `11:36:33.541Z` (`18:36:33.541+07:00`). Điều tra ngày `2026-12-16` |
| **Request chính** | `req-da4a54e3b1a844eab25f726e8259fe55`, `request_logs.id=72882`, attempts `112290–112292`, diagnostics `444898–444918` |
| **Chuỗi liên quan** | Cùng session và attempt XING-8: 7 trước / 2 sau tại cutoff RL72993; theo leg độc lập đã đọc 10 trước / 10 sau. Cửa sổ RL72700–72973: 35 lỗi trên mỗi leg, 4 session |
| **Session / Turn** | `session-37daebb2-8428-49e1-afe7-245bd696b9a6` / `turn_11_85ea90cb` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` → `tpl-cn-relay-gpt`; `XING-8` / `prov-xingchi-api`, model `gpt-6.1-sol` |
| **Mã lỗi / Cảnh báo** | HTTP `403`, `client_not_allowed`, `permission_error`; request cuối `200 recovered`; `warning_count=0`, `drift_count=0` |
| **Phiên bản Router lúc xảy ra** | `0.8.36`, routing `168`; system event `2111` ghi startup lúc `2026-12-16T10:15:00.717Z` (`17:15:00.717+07:00`); `/health` lúc điều tra cũng `0.8.36` |
| **Phán quyết chính** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` — upstream từ chối client; đối chiếu chính sách nhận diện/quyền dùng của Provider. Phát hiện riêng `BUG_ROUTER`: ngoại lệ ép `next_leg` ngoài bảng Error Script đã sửa source `0.8.38`, chưa rollout |

## 1. Tóm tắt kết luận (Đọc 30 giây)

`XING-8` thực sự gửi upstream và nhận **HTTP 403** sau **2.516 giây**. JSON lỗi có `error.code=client_not_allowed`, `error.type=permission_error`, body 122 byte; đây là bằng chứng upstream không cho phép client. Không có bằng chứng hết tiền, hết lượt hoặc lỗi SSE. Message đầy đủ không còn trong bản ghi metadata nên chưa xác định được chính xác tiêu chí từ chối.

`KEYRUO-1` tiếp tục trả đúng mã/type/shape đó sau 2.433 giây. `CFLAI-1` hoàn tất 200 sau 10.794 giây; tổng request 16.225 giây. 403 trên hai attempt đầu không phải status cuối của request.

Trong lúc điều tra xuất hiện thay đổi Provider từ UI lúc **18:40:25.912+07:00** (`11:40:25.912Z`, system event `2138`). Cấu hình đọc sau thay đổi của `prov-xingchi-api` là `ua_mode=override`, `user_agent=codex_cli_rs/0.177.4`, `extra_headers.originator=codex_cli_rs`. Hai request tự nhiên bắt đầu sau đó, RL72984 và RL72993, thành công trực tiếp trên XING-8 với **cùng key fingerprint `85a1c25842da1560`**. Điều này phù hợp giả thuyết vấn đề nhận diện client đã được khắc phục. Audit chỉ lưu tên các trường gửi cập nhật, không lưu giá trị trước/sau; chưa thể quy nguyên nhân riêng cho UA, `originator` hay một thay đổi khác. Phiên điều tra này không sửa Provider.

**Cập nhật theo yêu cầu sửa:** source `0.8.38` bỏ ngoại lệ ép `next_leg` cho HTTP403 này; bảng `4xx` hoặc custom rule quyết định retry/đổi key/đổi leg/stop. `standard` dừng với403. Những mô tả “chưa sửa” trong bằng chứng điều tra ban đầu bên dưới ghi trạng thái trước bản vá; biên nhận triển khai và giới hạn nằm cuối §9.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các lệnh chỉ đọc, không gửi inference mới:

```powershell
python.exe -m app.cli --json logs show req-da4a54e3b1a844eab25f726e8259fe55
python.exe -m app.cli --json logs trace req-da4a54e3b1a844eab25f726e8259fe55 --compact
python.exe -m app.cli --json logs diagnostics --request-id req-da4a54e3b1a844eab25f726e8259fe55 --min-severity WARNING --limit 200
Invoke-RestMethod -Uri http://127.0.0.1:8000/health
```

Mở DB bằng URI read-only, không truy vấn ciphertext:

```python
import json, sqlite3
from pathlib import Path
from app.config import get_settings
conn = sqlite3.connect(Path(get_settings().db_path).resolve().as_uri() + '?mode=ro', uri=True)
conn.row_factory = sqlite3.Row
```

Các truy vấn trọng tâm, chạy qua `conn.execute(sql, parameters)`:

```sql
-- Target, giữ riêng status cuối và status từng attempt.
SELECT r.id, r.request_id, r.session_id, r.config_version,
       r.status_code AS final_status, a.id AS attempt_id, a.attempt_no,
       a.leg_id, a.status_code, a.script_action, a.latency_ms,
       a.key_fingerprint, a.provider_request_id, a.error_wire_shape_json
FROM request_logs r JOIN request_attempts a ON a.request_log_id=r.id
WHERE r.request_id='req-da4a54e3b1a844eab25f726e8259fe55'
ORDER BY a.attempt_no;

-- Lân cận giao session/leg. Đổi < / DESC sang > / ASC cho phía sau.
SELECT r.id, r.timestamp, r.input_tokens, r.cached_tokens, r.prefix_hash,
       r.latency_ms, r.provider_request_id, r.drift_count,
       a.status_code, a.latency_ms, a.provider_request_id
FROM request_logs r JOIN request_attempts a ON a.request_log_id=r.id
WHERE r.session_id='session-37daebb2-8428-49e1-afe7-245bd696b9a6'
  AND a.leg_id='XING-8' AND a.attempt_kind='upstream_call'
  AND r.id<72882 AND r.id<=72993
ORDER BY r.id DESC LIMIT 10;

-- Tần suất theo mã, tránh json_extract trên chuỗi rỗng của attempt thành công.
SELECT a.leg_id, r.client_id, a.status_code,
       CASE WHEN json_valid(a.error_wire_shape_json)
            THEN json_extract(a.error_wire_shape_json,'$.error_code') END AS code,
       COUNT(*) AS n, MIN(r.id), MAX(r.id)
FROM request_attempts a JOIN request_logs r ON r.id=a.request_log_id
WHERE r.id BETWEEN 72700 AND 72973
  AND a.leg_id IN ('XING-8','KEYRUO-1')
GROUP BY a.leg_id,r.client_id,a.status_code,code;

SELECT version,snapshot_json FROM routing_versions WHERE version=168;
SELECT id,ts_utc,message_redacted,details_json
FROM system_events WHERE id IN (2111,2123,2125,2138);
```

Truy vấn `json_extract` ban đầu gặp `sqlite3.OperationalError: malformed JSON` vì các hàng thành công có `error_wire_shape_json=''`; truy vấn sửa dùng `json_valid`. Đây không phải lỗi `database disk image is malformed` và không có bằng chứng DB hỏng. Lệnh `python.exe -m app.cli --json version` trong playbook cũ không còn là lệnh xem phiên bản; dùng `/health`, startup event và [version source](../../../app/__init__.py).

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| Attempt | Leg | HTTP / mã | Thời gian | Action | Provider request ID |
|---|---|---|---:|---|---|
| 112290 / a1 | XING-8 | 403 `client_not_allowed` | 2.516 s | `next_leg` | `f21e74d57ef60df1b62eb64836663a08` |
| 112291 / a2 | KEYRUO-1 | 403 `client_not_allowed` | 2.433 s | `next_leg` | `d8b72682e604b4b8f4fa66cc975c6a0d` |
| 112292 / a3 | CFLAI-1 | 200 | 10.794 s | success | `31807c5a-c330-4e95-9b6e-c79f9cc0a145, 7ccfe7dc-45a1-4b9f-91fd-c3285a034971` |

Hai lượt lỗi không có usage; cache của chúng là **N/A**, không phải 0%. Usage cuối thuộc CFLAI-1: `input_tokens=152663`, `cached_tokens=117504`, `output_tokens=51`, cache **76.97%**.

Cùng session và có attempt XING-8, tại cutoff RL72993 chỉ có 7 trước và 2 sau. Đã lấy toàn bộ số có sẵn, không tạo request để đủ mẫu. Tất cả 10 hàng gồm target trả 403 trên XING-8 và kết thúc 200 tại CFLAI-1; `drift_count=0`, cùng `prefix_hash=68bc34441ed17f45f3c6d44ff559720b`. `since_prev_request_s=-1` nên không dùng để suy luận cache nguội. Thời gian dưới đây là timestamp bản ghi hoàn tất; mọi mốc cùng ngày `2026-12-16`.

| RL | Giờ +07:00 (UTC) | Input / cached tại CFLAI-1 | Cache | Tổng s | XING-8 s | Provider request ID của XING-8 |
|---|---|---|---:|---:|---:|---|
| 72798 | 18:33:23 (11:33:23Z) | 125975 / 50432 | 40.03% | 42.131 | 2.439 | `b8e8900c1a90b4c3abcedd84bd315901` |
| 72808 | 18:33:46 (11:33:46Z) | 133566 / 30464 | 22.81% | 17.226 | 2.408 | `94bf938ca87c71d1eda69d5b1fa62e3a` |
| 72826 | 18:34:23 (11:34:23Z) | 148466 / 131328 | 88.46% | 35.304 | 3.455 | `42a29482157f4b1d906e2fd435c18178` |
| 72836 | 18:34:43 (11:34:43Z) | 149573 / 123776 | 82.75% | 17.903 | 2.469 | `b5928f97777d20f8c9f28f82bc7c5d5e` |
| 72843 | 18:35:03 (11:35:03Z) | 150087 / 110080 | 73.34% | 17.906 | 2.203 | `2601158509d825dc2316b7b8fb8a68e3` |
| 72872 | 18:36:02 (11:36:02Z) | 152174 / 147968 | 97.24% | 51.608 | 2.697 | `67bb7eccf172c99762175fc1223213d2` |
| 72876 | 18:36:15 (11:36:15Z) | 152511 / 150016 | 98.36% | 11.001 | 2.485 | `50c62882972dff77c1375cb88e1405e8` |
| **72882** | **18:36:33 (11:36:33Z)** | **152663 / 117504** | **76.97%** | **16.225** | **2.516** | `f21e74d57ef60df1b62eb64836663a08` |
| 72901 | 18:37:22 (11:37:22Z) | 152898 / 150400 | 98.37% | 41.255 | 2.772 | `1c67c4b3b6c9d6279e833b03f6f32510` |
| 72971 | 18:40:27 (11:40:27Z) | 153846 / 146304 | 95.10% | 23.083 | 2.220 | `5cf57683d5e64a64dcd52798e70f6e67` |

Theo leg trên mọi session, 10 trước và 10 sau target cũng đều có XING-8 403 cùng shape. Cửa sổ RL72700–72973 có **35 lần XING-8 403 và 35 lần KEYRUO-1 403 trên 4 session**, đều `cli-dsh`. Trong 24 giờ kết thúc tại target có 23 lần `client_not_allowed` ở mỗi leg, nên không phải sự cố riêng payload target. Không suy lỗi do cache từ tỷ lệ của provider dự phòng.

Sau cập nhật UI system event2138:

| RL | Bắt đầu UTC (+07:00) | Kết quả trực tiếp XING-8 | Cache XING-8 | Provider request ID |
|---|---|---|---:|---|
| 72973 | 11:39:53.926Z (18:39:53.926+07:00) | 403, hoàn tất sau cập nhật nhưng bắt đầu trước | N/A | `d0ec07e0a86a33586123baf5bd1e15e0` |
| 72984 | 11:40:40.271Z (18:40:40.271+07:00) | 200 success, 22.039 s | 30464 / 159127 = 19.14% | `e20a4f53-c1de-403f-8f12-690d2f85d429` |
| 72993 | 11:41:11.320Z (18:41:11.320+07:00) | 200 success, 24.926 s | 157056 / 164403 = 95.53% | `9307834a-0f39-406c-a4b1-4bf314dfee50` |

Hai success cùng fingerprint của target. Không có phép thử có kiểm soát chỉ thay UA hoặc chỉ thay `originator`.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- r168: `tpl-dsh` mở rộng `tpl-cn-relay-gpt` bắt đầu bằng XING-8 → KEYRUO-1 → CFLAI-1; hai template này không có Hook. Snapshot routing không lưu bản lịch sử Provider, vì vậy không chứng minh được UA/header thực gửi lúc target.
- [Chính sách UA](../../../app/atoms/L3_protocol_bridge/outbound_ua_policy/atom.py#L160) dùng cấu hình override hoặc passthrough; [header builder](../../../app/atoms/L3_protocol_bridge/outbound_ua_policy/atom.py#L196) gộp Provider, UA, Hook và auth theo thứ tự. Giá trị đọc sau event2138 là thông tin hiện tại, không được gán ngược cho target.
- Tại thời điểm điều tra, [classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L102) có ngoại lệ `if code == 403 and "client_not_allowed" in (body_text or "").lower():` trả `FailureClassification("4xx", "client_not_allowed", 403, is_client_4xx=False, force_next_leg=True, ...)`. Bản vá0.8.38 chuyển sang `is_client_4xx=True`, bỏ cờ ép chuyển leg, giữ `failure_kind` để phân biệt lỗi chính sách.
- [Guard](../../../app/atoms/L2_domain/error_script_engine/atom.py#L49) loại mã này khỏi nhánh auth stop; [engine](../../../app/atoms/L2_domain/error_script_engine/atom.py#L128) trả `next_leg` trước khi chạy các bước nhóm `4xx`. r168 thực lưu `retry(1, delay_ms=2000) → next_key → next_leg` trên cả XING-8 và KEYRUO-1. Vì vậy không được nói lần chuyển leg này là thực thi đúng bảng: đây là ngoại lệ ẩn còn tồn tại, trái quy tắc bảng quyết định của dự án. Nó không tạo ra 403 upstream; phát hiện này chưa được sửa.
- [Failure handler](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L201) bỏ tăng streak cho `client_not_allowed`, giữ credential không bị phạt bởi lỗi chính sách này. [Metadata flusher](../../../app/atoms/L3_protocol_bridge/stream_log_flusher/atom.py#L204) xóa `error_message` khi metadata-only, giải thích vì sao message rỗng dù wire shape còn code/type/độ dài44 ký tự. JSONL hiện có không tìm thấy ID target.
- Wire cuối thuộc lượt CFLAI-1: upstream51 events kết thúc `response.completed`; downstream44 events kết thúc `finish:tool_calls`, usage, `[DONE]`; schema/anomaly đều tốt. Source `openai` → destination `openai_responses` nên đây là nhánh dịch phát lại. Hai HTTP403 xảy ra trước stream của provider thành công, không có frame lỗi SSE để quy cho tap/replay hoặc `sequence_number`.
- Continuity event444918: `recovery_mode=buffered`, dispatch3, same-pair retry0, route-change2, còn583755ms, completed=true, last_failure=`client_not_allowed`. Không phải hết deadline hoặc trần byte.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Thấy path XING-8 403 nghĩa là request DSH thất bại 403 | Hai attempt bị từ chối, request được CFLAI-1 cứu và trả200 |
| 403 là key hết tiền/hết lượt, cần xoay key | Mã cụ thể là `client_not_allowed`/`permission_error`; cùng key thành công sau thay đổi Provider, không có bằng chứng quota |
| UA Codex hiện tại chắc chắn đã gửi ở target | Provider bị cập nhật sau target; không có capture/header lịch sử để chứng minh |
| Chắc chắn sửa một mình `originator` là hết | Chỉ có tương quan cập nhật Provider rồi hai success tự nhiên; không có giá trị cũ hoặc thử nghiệm tách biến |
| Router chuyển leg do bảng `4xx` đã lưu | Code ép `force_next_leg` trước bảng, probe ngoại tuyến tái hiện được |
| Attempt lỗi token0 chứng minh cache rơi0% | Không có usage ở HTTP403; cache lỗi là N/A |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Khuyến nghị làm ngay.** Giữ và theo dõi cấu hình Provider vừa có hai success; đối chiếu chính sách cho phép client của `api.xingchiapi.com` và `api.keyruo.com` nếu lỗi tái diễn. Khi trao đổi với provider dùng mã `client_not_allowed` và provider request ID trong §3. Không khẳng định KEYRUO đã hồi phục theo XING-8. Tác động: cấu hình `providers.extra.ua_mode/user_agent/extra_headers.originator`; header nhận diện không sửa tiền tố payload nhưng có thể đổi pool/cache phía vendor. Áp dụng trước HTTP response, như nhau với `tap_mode=False/True`. Phiên này không tự đổi cấu hình.

**Tùy chọn tối ưu.** Nếu triển khai sửa ngoại lệ Error Script, đưa hành vi cho `client_not_allowed` về bảng/rule đã lưu, kiểm cả direct/buffered và tap/replay, giữ không phạt credential vì policy. Vị trí: [classifier](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L102), [guard/engine](../../../app/atoms/L2_domain/error_script_engine/atom.py#L31). Cache-Safe khi retry cùng cặp; không đổi payload, không round-robin. Đây là hạng mục riêng, chưa sửa code trong yêu cầu chỉ điều tra.

**Giữ nguyên theo thiết kế.** Giữ phân biệt upstream403 với final200, metadata-only zero-content, usage lỗi=N/A, không đánh dấu key chết hoặc xoay key vô cớ. Không nới/tắt telemetry SSE hoặc shield; hai403 không phải lỗi translator. Các điểm này không thay prefix/cache và không có khác biệt hành động giữa tap/replay cho HTTP403 trước SSE.

Hành động đã thực hiện: đọc CLI/log/SQLite `?mode=ro`, đối chiếu r168, audit mutation và startup, quan sát request tự nhiên; tạo hồ sơ và cập nhật [chỉ mục](../INDEX.md). Không gửi canary, không giải mã secret, không ghi DB live, không sửa source, không restart.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở lại nếu XING-8 tái diễn `client_not_allowed` sau mốc cập nhật với cấu hình không đổi; cần header nhận diện hiệu lực đã khử bí mật và chính sách nhà cung cấp trước khi chốt tiêu chí chặn.
- Mở phiên sửa riêng nếu cần loại ngoại lệ `force_next_leg` ngoài bảng; nghiệm thu bằng bảng đã lưu quyết định cả retry/stop/next_key/next_leg, giữ guard và commit boundary hiện hữu.
- Dừng trước thử nghiệm inference tốn quota khi chưa được yêu cầu; không dùng live replay để chứng minh giả thuyết trong phiên này.

## 8. Chưa làm / Chưa verify

- Không có message44 ký tự đầy đủ, outbound UA/`originator` tại target, hoặc cấu hình Provider trước cập nhật. Không dựng lại nội dung từ độ dài/shape.
- Chưa biết vendor chặn bằng UA, `originator`, key allowlist, nhóm tài khoản hay tổ hợp dấu hiệu. Không kết luận IP bị chặn.
- Hai success XING-8 sau cập nhật thuộc session khác target; chưa chứng minh target session đã hồi phục trên XING-8. Giao session/leg chỉ có7trước/2sau tại cutoff, không đủ10 mỗi phía.
- Đã sửa ngoại lệ Error Script và thêm regression integration ngoại tuyến tại0.8.38 (xem §9). Chưa kiểm nhận byte thật tại client hoặc upstream sau vá. Không chạy thử live tách UA và originator; không đổi KEYRUO.
- Không có Graphify tool callable trong phiên; truy vết dựa trên các atom đã định vị và đọc trực tiếp.

## 9. Kiểm chứng ngoại tuyến

Probe synthetic dùng `classify_upstream_failure` → `guard_stream_failure` (khi unified) → `step_error_script`, body có `code=client_not_allowed/type=permission_error`, status403 và bảng r168. Cả `unified=False/True` đều trả `force_next_leg=True`, directive=`next_leg`, delay0, mutations0, thay vì bước retry2000ms đã lưu. Probe thuần, cursor/key giả, không mở transaction ghi hoặc inference. Đây là kiểm chứng nhánh phân loại, không phải tái phát raw message đã mất hoặc integration SSE hai tap mode.

Guard tài liệu sau khi đăng ký hồ sơ: `python.exe -m pytest -q tests/test_design_spec.py` → **15 passed in 6.62s**. `git diff --check` trên hồ sơ và chỉ mục PASS. Đây là kết quả kiểm tài liệu, không thay cho regression runtime của ngoại lệ Error Script chưa sửa.

### Bản vá0.8.38 — đưa HTTP403 client_not_allowed về bảng đã lưu

- Thay đổi đúng ba atom: classifier bỏ `force_next_leg`, dùng `is_client_4xx=True` để giữ403 khi script dừng; `guard_stream_failure` cho HTTP403 đã phân loại đi tới script trước guard403 chung; `StreamRecoveryBudget.failure_policy` giữ script trên nhánh buffered cũ. Hai guard chỉ cho qua lỗi HTTP trước SSE, sau kiểm `force_stop`/giới hạn; terminal SSE denial/unknown giữ dừng.
- Giữ `failure_kind=client_not_allowed`: caller không tự tăng streak, không tự cooldown/dead/quota provider. Bảng `4xx` hoặc custom rule được phép chọn mọi action hợp lệ, kể cả mutation được cấu hình tường minh. Retry cùng cặp giữ URL/header/payload/fingerprint; không sửa tiền tố, issuer hoặc `encrypted_content`, không thêm round-robin.
- RED trước nguồn: cụm unit/contract **9 failed,27 passed,113 deselected in11.61s**; tích hợp mới **21 failed,6 passed in10.77s**. Lỗi thực tế gồm ép next_leg, bỏ custom rule, legacy-buffered ép stop và legacy-direct trả502 thay403.
- GREEN cụm classifier/engine/custom-rules/rules/budget/outcome/unified-errors/404-405/guard/design: **200 passed,1 deselected in38.67s**. B10 bị loại vì đồng bộ version UI bắt buộc trên cây tích hợp có thay đổi; ba atom giữ `IMPLEMENTED` cho tới biên nhận B10 trên cây sạch. Lệnh: `python.exe -m pytest -q tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L2_error_script_custom_rules.py tests/atoms/test_L2_error_script_rules.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_upstream_stream_outcome.py tests/integration/test_unified_recovery_errors.py tests/integration/test_http_4xx_script.py tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched" --tb=short`.
- Tích hợp mới `tests/integration/test_client_not_allowed_script.py`: **35 passed in9.72s**, kiểm retry→next_key→retry→next_leg trên4profile×tap/replay; standard/explicitstop403; custom override cả hai chiều; trần dispatch và legacy buffer-retry; SSE terminal giữ authguard401 hiện hữu, chỉ1send. SQLite tạm xác nhận không tự cooldown/dead/quota/streak; URL/header/payload và fingerprint cùng cặp giữ nguyên. Lượt root kiểm lại file mới cùng B1–B9/design đạt **59 passed,1 deselected in33.98s**.
- Caller/stream/shield/buffered/bridge/telemetry/HTTP2/quota đạt **409 passed in41.69s**. Lệnh: `python.exe -m pytest -q tests/atoms/test_L2_error_script_evidence.py tests/atoms/test_L2_routing_selector.py tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_live_sse.py tests/atoms/test_L3_stream_precommit_shield.py tests/atoms/test_L3_stream_buffered_recovery.py tests/integration/test_stream_recovery_contract.py tests/integration/test_unified_recovery_bridge.py tests/integration/test_unified_recovery_telemetry.py tests/integration/test_http2_stream_script.py tests/integration/test_provider_quota_in_request.py --tb=short`.
- Probe thuần r168 sau vá xác nhận `retry2000ms → next_key → retry2000ms → next_leg`, mutations0; tổng lượt24 vẫn ép stop. Custom mutation tường minh vẫn khớp và bị bỏ qua khi `key_generation` stale. Không mở DB hoặc gọi mạng. Ba atom có238/250/250dòng; `git diff --check` đạt.
- Hồi quy tương thích cũ: **96 passed in182.13s**. Sáu file executor và E2E v048 tier1–5 được sửa để các ca cần failover khai `4xx → next_leg` tường minh; thêm ca standard-stop3request vẫn cùngkey, mỗi request1send, backup không gọi, key active. Lệnh: `python.exe -m pytest -q tests/atoms/test_L3_upstream_http_executor.py tests/e2e/test_v048_tier1_ua_keys_and_403.py tests/e2e/test_v048_tier2_ua_keys_and_403_boundaries.py tests/e2e/test_v048_tier3_pairwise.py tests/e2e/test_v048_tier4_workloads.py tests/e2e/test_v048_tier5_adversarial.py --tb=short`. Lượt worker trước mất biên nhận job sau khi nhường lượt, nên root chạy lại một lần khi không còn tiến trình cũ; chỉ ghi kết quả root đã thu. JUnit tạm: `C:\Users\ngohu\AppData\Local\Temp\nh-router-cna-0838-legacy-tests.xml`. Guard tài liệu sau cập nhật hồ sơ đạt15PASS2.30s; chưa chạy toàn bộ backend/E2E.
- Đồng bộ metadata backend/Web/native0.8.38. `npm run build` đạt222modules; `npx vitest run` đạt49files/261tests59.19s. GET trang đang phục vụ và bundle `/assets/main-DjAFZUkT.js` xác nhận200 và có0.8.38 lúc19:55+07; `/health` khi đó backend0.8.37. Chưa restart backend, chưa build executable native, chưa kiểm browser hiển thị hoặc inference upstream sau vá. Không ghi catalog/DB live.
