# INV-20261220-002 — HTTP 400 đã qua Error Script; dừng ở trần 24 lần gửi

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261220-002` |
| **Ngày xảy ra / điều tra** | Kết thúc `2026-12-20 07:16:23Z` (`14:16:23+07:00`); điều tra `2026-12-20` |
| **Request chính** | `req-7ad75e9e01244639aee4af32866da384`, RL115593, attempts173031–173054 |
| **Session / Turn** | `session-6633ff2d-b48d-423a-9506-1ab7485902f3` / `turn_6_26293802` |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh`; cuối `JARVIS-1` / `prov-jarvis-charity-station`, `gpt-6.3-astra` |
| **Mã lỗi / Cảnh báo** | HTTP400, `4xx`, `recovery_unmatched_400`, `NH_EVENT_CAP_REACHED` |
| **Phiên bản Router lúc xảy ra** | Chưa chốt binary lịch sử; config_version248. Source đối chiếu HEAD `6c487925433e402f729060042fa1504c47cc77fd`, local source0.9.5 có thay đổi chưa commit |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT`; hành động đã qua Error Script, dừng do `max_total_attempts`. Bản vá `0.9.6` đã bỏ trần ngầm này; xem mục 10 |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Không phải HTTP400 bị dừng ngoài Error Script. Request đã gửi **24 lần / 6 leg / 187.859 giây**. Bốn lần400 đầu tại OPENMINHDS-1 thực hiện `retry → next_key → retry → next_leg`. Sáu lần400 cuối tại JARVIS-1 thực hiện `retry → next_key → retry → next_key → retry → next_leg`.

Ở lần24, `script_action=next_leg`, `cap_reached=1`. Engine giữ hành động đã chọn nhưng đổi **directive thực thi thành stop vì `MAX_TOTAL_ATTEMPTS=24`**. Executor trả lỗi upstream cuối (400 model paused). Không được diễn giải `script_action` là directive thực tế, hoặc kết luận hết candidate: cap đã đủ để chặn lần25 dù còn leg.

Yêu cầu mọi lỗi phải đi qua Error Script không đồng nghĩa đã được bảo đảm trên toàn hệ thống: ca này đã đi qua, nhưng engine còn `force_stop` và executor còn các nhánh budget/preparation riêng. Chưa audit hoặc sửa toàn bộ các ngoại lệ đó trong hồ sơ này.

**Cập nhật sau bản vá `0.9.6`:** Error Script không còn tự đổi `retry`/`next_key`/`next_leg` thành dừng theo số lần đã gửi. Với cấu hình của ca này, các bước tiếp tục chạy tới khi kịch bản chọn `stop` hoặc không còn leg/key khả dụng đi qua các cổng hiện có. `max_dispatches` tường minh, hạn thời gian, client ngắt kết nối và các chốt an toàn sau commit không bị bỏ. Chi tiết quyết định triển khai, mã nguồn và bằng chứng kiểm thử ở mục 10.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

```powershell
python.exe -m app.cli --json logs show req-7ad75e9e01244639aee4af32866da384
python.exe -m app.cli --json logs trace req-7ad75e9e01244639aee4af32866da384 --full
python.exe -m app.cli --json logs diagnostics --request-id req-7ad75e9e01244639aee4af32866da384 --min-severity WARNING --limit 200
python.exe .\.dsh\skills\nh-router-investigate\scripts\inv_query.py chain --session session-6633ff2d-b48d-423a-9506-1ab7485902f3 --limit 12 --json
python.exe .\.dsh\skills\nh-router-investigate\scripts\inv_query.py freq --session session-6633ff2d-b48d-423a-9506-1ab7485902f3 --limit 20 --json
python.exe -m app.cli --json logs requests --leg-id JARVIS-1 --since 24h --limit 20 --no-summary
python.exe -m app.cli --json client continuity get cli-dsh
```

Đối chiếu đúng mốc lỗi bằng SQLite mở `file:D:/Code/nh-router/data/nh_router.db?mode=ro`, `uri=True`:

```sql
SELECT request_id,timestamp,leg_id,status_code,input_tokens,cached_tokens,prefix_hash,latency_ms,provider_request_id
FROM request_logs WHERE session_id=? AND timestamp < ? ORDER BY timestamp DESC LIMIT 6;
-- Đảo < thành > và DESC thành ASC cho sáu request sau; timestamp=1797750983.848134.
```

Lệnh skill `python.exe -m app.cli --json version` không hợp lệ ở CLI hiện tại (Missing subcommand). Đã xác nhận source bằng `from app import __version__`; không dùng kết quả đó làm version runtime lịch sử.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

| Attempts | Leg | HTTP | Hành động đã lưu |
|---|---|---|---|
| 1–4 | OPENMINHDS-1 | 400 | retry, next_key, retry, next_leg |
| 5–6 | TKROUTER-1 | 503 | retry, next_leg |
| 7–10 | OMNI-1 | 503 | retry, next_key, retry, next_leg |
| 11–16 | CFLAI-1 | 503 | retry, next_key, retry, next_key, retry, next_key; cap tại16 |
| 17–18 | DUDU-1 | 502 | retry, next_leg |
| 19–24 | JARVIS-1 | 400 | retry, next_key, retry, next_key, retry, next_leg; cap tại24 |

OPENMINHDS-1 báo `今日暂不支持发送图片，请用文字描述后重试。` (tạm không nhận ảnh). JARVIS-1 báo `gpt-6.3-astra is paused until further notice; please switch to gpt-6-astra.` Cả hai `invalid_request_error`; không có usage thành công. Request có2ảnh PNG, requested max output52000; metadata trước/sau dịch vẫn2ảnh. `recovery_unmatched_400` chỉ nói RC11 không có phép phục hồi tương thích; không có nghĩa Error Script bỏ qua lỗi.

Sáu request trước theo timestamp hoàn tất: một499 (299618.886ms), một DUDU200 (64152input/cached0,98355.417ms), bốn OPENMINHDS200 (cache95.96%,96.76%,0%,91.83%; prefix khác request chính). Sáu request sau đều OPENMINHDS200: input/cached lần lượt80896/0,82187/80896,82911/82187,83720/82911,86097/83720,86215/86097; latency21026.268,4106.182,3755.927,9577.192,4056.681,5004.528ms. Cùng prefix `144a4d474a2b3b25ad02b3ec527bcda8`, provider_request_id khác nhau; cache0%,98.43%,99.13%,99.03%,97.24%,99.86%. Không suy mọi request trước cùng prefix; kết quả chain mới nhất ban đầu chỉ có các request sau.

JARVIS-1 chỉ có1request trong cửa sổ24h, không đủ ±5..10 cùng leg; ghi rõ thiếu mẫu thay vì suy diễn. Trong session, OpenMinds có12 `recovery_unmatched_400`; cảnh báo issuer mismatch chỉ quan sát, không thay guard/khôi phục secret. Diagnostic cap64 làm rơi117event, nên thiếu `NH_ES_CAP_REACHED` cuối không chứng minh không có cap. Attempts vẫn lưu `cap_reached=1`.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- `app/atoms/L2_domain/error_script_rules/atom.py:20-21`: `MAX_ATTEMPTS_PER_LEG = 6`, `MAX_TOTAL_ATTEMPTS = 24`.
- `app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py:177-186`: gọi `handle_attempt_failure` và ghi attempt; `:90` chặn gửi thêm khi dispatch24.
- `app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py:207-210`: gọi `step_error_script`; `:226-241` ghi cap event nhưng AttemptTrace chỉ lưu `dec.script_action` và boolean cap, không lưu directive/cap reason chi tiết.
- `app/atoms/L2_domain/error_script_engine/atom.py:222-236`: chọn next_leg nhưng trả `"stop" if (act == "stop" or cap == "max_total_attempts") else "next_leg"`. Vì vậy attempt24 ghi next_leg nhưng thực thi stop.
- `app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py:210-213`: chỉ break khi directive next_leg; directive stop trả lỗi cuối. Không cần giả thuyết không còn candidate.
- `recovery_unmatched_400` thuộc lớp protocol_bridge recovery; payload400 vẫn về caller và được phân loại4xx, đủ bằng chứng thực thi script ở attempts1–4.

Không có lỗi frame/SSE ở ca HTTP400 trước nội dung; không chỉnh translator, shield, observer hoặc sequence_number. Các nhánh tap/replay không làm đổi cap engine thuần; chưa chạy thử upstream thật hai tap mode.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- SAI: 400 tự dừng ngoài script. ĐÚNG: cả10attempt400 đều có script action; lần24 chạm cap tổng.
- SAI: next_leg trong Logs nghĩa router chắc chắn chuyển leg tiếp. ĐÚNG: đây là script_action, directive có thể stop do cap.
- SAI: warning recovery_unmatched_400 làm stop. ĐÚNG: RC11 không khớp vẫn trả về Error Script.
- SAI: chắc chắn hết candidate. ĐÚNG: chưa chứng minh; cap24 tự đủ để dừng.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

### Khuyến nghị làm ngay

Đã lưu hồ sơ/INDEX, không sửa DB hoặc cấu hình live. Giải thích nguyên nhân dừng là cap, không phải chính sách riêng cho400. Nếu thay hành vi, phải thể hiện ngân sách/quyết định kết thúc rõ trong hợp đồng Error Script, không thêm retry/chuyển tuyến ẩn. Cache-Safe: không biến đổi payload hay xoay key ngoài script; giống nhau ở tap=False/True.

### Tùy chọn tối ưu

Mở thay đổi riêng lưu `directive`, `cap_reason`, `stop_reason` độc lập `script_action`, đảm bảo quyết định cuối không bị diagnostic cap che mất. Cân nhắc ngân sách gửi cấu hình được theo hợp đồng thay vì chỉ tăng hardcode24; chưa triển khai. Không tác động prefix, cả hai tap mode chung kết quả.

### Giữ nguyên theo thiết kế

Không tự đổi model theo câu thông báo của vendor, không bỏ ảnh, không xoay key sớm ngoài bảng, không tăng/bỏ cap âm thầm. Việc mọi loại lỗi phải vào quy trình script cần audit riêng cả force_stop/preparation/budget/commit; chưa thể tuyên bố toàn bộ đạt từ request này.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

Mở lại nếu HTTP400 trước commit có budget và script retry/next_leg nhưng không có quyết định script; hoặc directive stop mà không lý giải được bằng cấu hình/giới hạn. Dừng điều tra khi cần gọi live tốn phí, DB hỏng hoặc lộ secret chưa redaction. Phiên này không gặp ba điều kiện đó.

## 8. Chưa làm / Chưa verify — thời điểm điều tra ban đầu (lịch sử)

Chưa sửa source/live, chưa restart, chưa gửi canary tốn phí; chưa xác minh version binary lịch sử; chưa audit mọi force_stop/preparation/budget; chưa chứng minh còn/hết candidate sau JARVIS; JARVIS thiếu mẫu lân cận. Current continuity chỉ là local projection (disabled,max_dispatches24), không thay thế snapshot cấu hình lịch sử.

## 9. Kiểm chứng ngoại tuyến — trước bản vá (lịch sử)

Probe thuần với FailureClassification4xx/400, cursor leg_attempts5,total_attempts23,key_retry_count1 và bảng retry1/next_key/next_leg cho `script_action=next_leg`, `directive=stop`, `cap_reached=max_total_attempts`, total24. Không HTTP/DB/secret.

`python.exe -m pytest -q tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L3_upstream_http_executor.py`: **73 passed in6.61s**. `python.exe -m pytest -q tests/test_design_spec.py`: **15 passed in3.61s**.

## 10. Quyết định người dùng, bản vá `0.9.6` và kiểm chứng sau sửa

### Nguyên tắc thi hành

- Người dùng bác bỏ việc dừng ở trần ngầm; kịch bản quyết định retry, đổi key, đổi leg hay dừng. Không thêm classifier ép `next_leg` cho `400` và không thêm retry/chuyển tuyến ẩn ngoài kịch bản.
- Đã bỏ `MAX_ATTEMPTS_PER_LEG = 6`, `MAX_TOTAL_ATTEMPTS = 24` và mọi nhánh tự dừng/tự chuyển leg khi chạm hai trần này trong `step_error_script`. `retry` không còn bị đổi thành `next_leg` ở lần6 hay `stop` ở lần24; `next_key`/`next_leg` không bị đổi thành `stop` vì số dispatch. Mô phỏng và executor không còn vòng tự dừng độc lập với Error Script.
- `max_dispatches` không đặt mặc định (`None`, tức vô hạn theo số dispatch). Giá trị dương tường minh do người vận hành đặt vẫn được tôn trọng, kể cả lớn hơn24; schema lưu/đọc override bỏ cận trên24 và chỉ nhận số nguyên dương. Các giới hạn thực sự của kết nối vẫn áp dụng: deadline/idle/header, client ngắt kết nối, hạn chi phí/tiến trình cung cấp, vị trí tuyến và guard sau commit.
- Khi kịch bản chọn `next_leg`, executor thực sự bỏ leg hiện tại và xét tuyến kế tiếp; hết leg/key khả dụng đi qua cổng thì route kết thúc theo lý do hiện có. Kịch bản chọn `stop` thì trả lỗi cuối, không gửi thêm. Đây là hành vi thực thi của bộ định tuyến; không bảo đảm leg kế tiếp sẽ trả200, vì còn phụ thuộc lỗi upstream, cổng năng lực, dữ liệu đăng ký và trạng thái key ở thời điểm chạy.
- Giữ các ranh giới không phải lựa chọn retry của kịch bản: lỗi chuẩn bị payload trước khi gửi, chốt chặn an toàn mạng/chính sách/quyền sau commit và lỗi hạ tầng không có phản hồi upstream vẫn đi theo nhánh chuyên trách của chúng. Các nhánh này chưa được chuyển hết thành bước kịch bản tùy ý; vì vậy không tuyên bố “mọi lỗi trên toàn hệ thống đều chỉ do Error Script quyết định”.

### Mã nguồn và hợp đồng đã cập nhật

- `app/atoms/L2_domain/error_script_rules/atom.py`: bỏ hai hằng số trần và export chúng khỏi atom.
- `app/atoms/L2_domain/error_script_engine/atom.py`: bỏ kiểm tra `new_tot`/`new_leg` chen trước các bước `retry`, `next_key`, `next_leg`, `stop`; giữ nguyên thứ tự so khớp rule và các mutation kịch bản.
- `app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py`: bỏ điều kiện `while guard.budget.dispatches < MAX_TOTAL_ATTEMPTS`; quyền tiếp tục nằm ở quyết định kịch bản và ngân sách tường minh.
- `app/atoms/L2_domain/routing_selector/atom.py`: bỏ nhánh mô phỏng tự trả `502` khi dispatch đạt24; simulation phản ánh cùng quyết định với runtime.
- `app/atoms/L2_domain/session_continuity/atom.py`: sự kiện kết thúc `script_stop` chỉ còn ứng với hành động `stop` thật của kịch bản, không gán nhãn cap cho stop.
- `app/atoms/L2_domain/continuity_policy/atom.py`, `app/atoms/L1_persistence/repo_client_continuity/atom.py`: bỏ mặc định24/cận trên24 của `max_dispatches`; giá trị đặt tường minh vẫn có hiệu lực.
- Cập nhật các `ATOM.md` liên quan, `docs/backend/SESSION-CONTINUITY.md`, `SPEC.md`, `README.md`, `CHANGELOG.md`, `AGENTS.md` và `app/AGENTS.md`; đồng bộ version `0.9.6`.

### Kiểm chứng

- Năm ca hồi quy trọng tâm sau khi sửa kỳ vọng theo đúng hành vi kịch bản: **5 passed in10.57s** — cursor chạy nhiều hơn số lần retry trước đây; simulation vượt trần; MockTransport thực gửi63 lượt (21 mỗi leg ×3), không cắt6 hay24; chuỗi RC11-retry rồi kịch bản stop ghi đủ12 attempt và giữ `script_action=stop`; e2e vượt24 lượt và đi tới yêu cầu OAuth lại.
- Cụm engine/selector/executor/continuity/e2e cùng `test_arch_guard.py` và `test_design_spec.py`, loại riêng `test_b10_ui_untouched` vì cây UI có thay đổi sentence khác: **273 passed, 1 deselected in121.58s**.
- Lần chạy rộng hơn gồm toàn bộ atom Error Script/upstream, continuity/CLI/HTTP và integration liên quan: **586 passed, 1 failed in195.46s**. Ca lỗi duy nhất `test_L4a_cli_client_continuity.py::test_legacy_schema_read_is_non_mutating_and_write_migrates` dừng ngay tại fixture `ALTER TABLE clients DROP COLUMN continuity_revision`: SQLite báo trigger `clients_seed_continuity_revision` vẫn tham chiếu `NEW.continuity_revision`. Chạy riêng vẫn lỗi trước khi gọi Error Script. `git diff` của file test, `schema_ddl`, `schema_statements` so với HEAD đều rỗng; lỗi này không nằm trong thay đổi bản vá và chưa được sửa trong phiên này.
- Kiểm tra lại constants/các nhánh dừng ngầm trong `app/`: không còn `MAX_ATTEMPTS_PER_LEG`, `MAX_TOTAL_ATTEMPTS`, `max_total_attempts`, `max_attempts_per_leg` hay event `NH_ES_CAP_REACHED` được phát từ engine. Tên cột `cap_reached` trong schema/logs được giữ để tương thích dữ liệu cũ; các ca giới hạn tường minh khác vẫn có thể dùng cờ này.
- Sau khi cập nhật hồ sơ: `git diff --check` cho file này thành công; `python.exe -m pytest -q tests/test_design_spec.py` **15 passed in1.63s**.

### Chưa làm / Chưa verify sau bản vá

- Chưa gửi lại chính `req-7ad75e9e01244639aee4af32866da384` hoặc canary tới nhà cung cấp; kết quả thật của leg kế tiếp và chi phí/thời gian chờ chưa được đo. Không sửa SQLite live, không đổi Error Script của leg, không giải mã credential.
- Chưa khởi động lại tiến trình đang phục vụ: `/health` lúc kiểm tra báo `0.9.5`, nên bản vá chưa có hiệu lực trên live cho tới khi vận hành chọn thời điểm khởi động lại. Không có bằng chứng phiên bản binary tại thời điểm request lịch sử.
- Chưa audit toàn bộ các nhánh `force_stop`, lỗi chuẩn bị payload, hạn chi phí provider và guard sau commit; chưa tuyên bố tuyệt đối hóa mọi lỗi vòng đời thành bước kịch bản. Chưa kiểm chứng live cả hai chế độ tap vì đây là HTTP400 trước nội dung SSE và bản vá là logic thuần trước khi gửi.
