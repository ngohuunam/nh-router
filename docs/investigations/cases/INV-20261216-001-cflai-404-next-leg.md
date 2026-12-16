# INV-20261216-001 — `CFLAI-1` trả `404 model_not_found`: classifier ép `next_leg` trước Error Script `4xx`

> **Cập nhật sửa lỗi `0.8.34` ngày 2026-12-16:** người dùng xác nhận bảng Error Script phải quyết định hành động; cách đánh giá ban đầu là `EXPECTED_ROUTING_BEHAVIOR` chỉ mô tả code cũ, không phải hợp đồng sản phẩm được chấp thuận. Phán quyết router được sửa thành `ROUTER_OR_BRIDGE_BUG`. Đã xóa nhánh ép `404/405 → next_leg` và nới đúng đường HTTP trước SSE để cả direct/buffered mới/cũ chạy script đã lưu. Các bằng chứng DB và truy vết ở §2–§5 là trạng thái trước bản vá; §6 và §9 ghi hành động sửa. Chưa triển khai vào tiến trình live.

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261216-001` |
| **Ngày xảy ra / điều tra** | Request bắt đầu khoảng `2026-12-16T03:37:53.485Z`, kết thúc `03:38:36.924Z` (`10:37:53–10:38:36 +07:00`); điều tra `2026-12-16` |
| **Request chính** | `req-c133101bfad841098ac5b4891bedc10d`, `RL 65001`, `ATT 84695–84696`, `diagnostic_events.id = 329114–329129` |
| **Trace / Session / Turn** | `trc-c133101bfad841098ac5b4891bedc10d` / `session-9d067859-da66-48b7-86a9-a06fe79670f6` / `turn_4_4e5c993e` |
| **Client / Template** | `cli-dsh` / `tpl-dsh`, `TEXT_TOOL`, `config_version = 152` |
| **Leg / Provider / Model** | `CFLAI-1` / `prov-chatflowai` / `gpt-6.3-astra` → `OPENMINHDS-1` / `prov-openminds` / `gpt-6.1-sol` |
| **Mã lỗi / Cảnh báo** | Attempt đầu HTTP `404`, `error_type=model_not_found`, `script_action=next_leg`; request cuối `200 recovered`; một `sidecar_issuer_mismatch`, `drift_count=0` |
| **Phiên bản Router lúc xảy ra** | Chưa xác minh; routing snapshot là `152`, không phải phiên bản phần mềm. Source đối chiếu tại HEAD `44447afe15ed194fa4bf96614c1a6aca87211af0`; workspace có thay đổi khác đang thực hiện |
| **Phán quyết** | `ROUTER_OR_BRIDGE_BUG`: hành động `next_leg` bị code ép ngoài Error Script đã lưu; sửa trong source `0.8.34`. Nguyên nhân upstream `model_not_found` chưa phân định |

## 1. Tóm tắt kết luận (Đọc 30 giây)

**Trước bản vá có override trong code:** `404/405` được phân loại với `force_next_leg=True`. Error Script engine kiểm tra cờ này trước khi lấy danh sách bước của nhóm `4xx`, nên `retry` và `next_key` trong nhóm đó không chạy ở ca này. Từ source `0.8.34`, nhánh này đã bị xóa.

Snapshot `152` thật sự lưu `CFLAI-1.4xx = retry(times=1, delay_ms=2000) → next_key → next_leg`. Custom rule duy nhất của leg chỉ áp dụng HTTP `502` chứa `Upstream request failed`, không khớp `404`. Vì vậy sự khác biệt người dùng thấy là giữa chuỗi cấu hình và một ngoại lệ có độ ưu tiên cao hơn trong code; log không ghi nhầm hành động và không có lần thử key thứ hai trong request này.

Upstream trả HTTP `404` với `error.type=model_not_found`, body JSON dài `129` byte. Đây là bằng chứng model không khả dụng ở lần gọi đó; chưa chứng minh tên model sai, API route không hỗ trợ, hay quyền model khác nhau giữa các key. Không đủ dữ liệu kết luận đổi key chắc chắn cứu được hoặc chắc chắn vô ích.

Cả `12` request gần nhất cùng session, có attempt trên `CFLAI-1`, đều trả `404 model_not_found` trên cùng fingerprint rồi thành công qua `OPENMINHDS-1`. Request chính hoàn tất sau `43.434 s`, cache của phản hồi thành công là `51,891 / 64,197 = 80.83%`.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Chạy tại repo root. Các truy vấn dưới đây chỉ đọc DB, không giải mã credential và không gọi upstream:

```powershell
python.exe -m app.cli --json logs trace req-c133101bfad841098ac5b4891bedc10d
python.exe -m app.cli --json logs diagnostics --request-id req-c133101bfad841098ac5b4891bedc10d

@'
import json
import sqlite3

c = sqlite3.connect('file:data/nh_router.db?mode=ro', uri=True)
c.row_factory = sqlite3.Row
rid = 'req-c133101bfad841098ac5b4891bedc10d'
r = c.execute('select id,session_id,config_version,timestamp from request_logs where request_id=?', (rid,)).fetchone()
attempts = c.execute('''
select id,attempt_no,leg_id,provider_id,model_id,status_code,error_class,
       error_code,script_action,latency_ms,provider_request_id,error_wire_shape_json
from request_attempts where request_log_id=? order by attempt_no
''', (r['id'],)).fetchall()
print(json.dumps([dict(x) for x in attempts], ensure_ascii=False, indent=2))
neighbors = c.execute('''
select r.id,datetime(r.timestamp,'unixepoch','+7 hours') as completed_local,
       r.request_id,r.input_tokens,r.cached_tokens,r.prefix_hash,r.latency_ms,
       a.provider_request_id,a.status_code,a.script_action,a.error_wire_shape_json
from request_logs r join request_attempts a on a.request_log_id=r.id
where r.session_id=? and a.leg_id='CFLAI-1' order by r.id
''', (r['session_id'],)).fetchall()
print(json.dumps([dict(x) for x in neighbors], ensure_ascii=False, indent=2))
v = c.execute('select committed_at,snapshot_json from routing_versions where version=?', (r['config_version'],)).fetchone()
s = json.loads(v['snapshot_json'])
print('snapshot_committed_at', v['committed_at'])
print(json.dumps(s['leg_overrides']['CFLAI-1'], ensure_ascii=False, indent=2))
'@ | python.exe -
```

`request_logs.timestamp` của target là `1797392316.9240947`, ứng với **thời điểm hoàn tất** `10:38:36.924 +07:00`. Diagnostic đầu lúc `10:37:53.490` ghi elapsed `5 ms`. Không dùng timestamp hoàn tất làm giờ gửi đầu tiên. Snapshot `152` được commit ở `1797391958.0862575`, tức `10:32:38.086 +07:00`, trước request chính.

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

### 3.1. Hai lần gửi của target

| Attempt / ATT | Leg | HTTP / Hành động | Latency attempt | `provider_request_id` |
|---|---|---|---:|---|
| `1 / 84695` | `CFLAI-1` | `404 model_not_found` / `next_leg` | `525.173 ms` | `984ea2d1-dfdc-4d4f-be14-bb2ff413cfa0` |
| `2 / 84696` | `OPENMINHDS-1` | `200` | `42,720.217 ms` | `04ff6892-328e-4238-85eb-7825653efa53` |

Attempt đầu: `error_class=4xx`, `error_code` và `error_message` rỗng; loại lỗi upstream vẫn có trong `error_wire_shape_json.error_type`. Key chỉ đối chiếu bằng fingerprint `eae183079feb8ed0`, masked `sk-••••••••e2ba`. Không lấy trường message rỗng làm bằng chứng không có lỗi.

Diễn biến diagnostic:

| Giờ UTC | ID / Event | Bằng chứng |
|---|---|---|
| `03:37:53.490` | `329114 / NH_REQUEST_DEADLINE_STARTED` | Request budget `600 s`, chưa dispatch |
| `03:37:53.511` | `329121 / NH_PROVIDER_BUDGET_RESERVED` | Dự phòng provider khác `60 s`, candidate `CFLAI-1` |
| `03:37:53.522` | `329122 / sidecar_issuer_mismatch` | WARNING khi nạp `tool_crypto` khác issuer; không phải bằng chứng nguyên nhân `404 model_not_found` |
| `03:37:54.195` | `329125 / NH_PROVIDER_FAILOVER_SELECTED` | `dispatch_count=2`, `same_pair_retry_count=0`, `route_change_count=1`, elapsed `710 ms` |
| `03:38:36.923` | `329128 / NH_WIRE_TRACE` | `recovered`, không anomaly; upstream thành công `93` events, client `84` events, đều có terminal/usage |
| `03:38:36.924` | `329129 / NH_REQUEST_RECOVERY_SUCCEEDED` | `buffered`, `completed=true`, `last_failure=upstream_http_404`, downstream commit `43,438 ms` |

### 3.2. Cùng session và cùng leg thất bại

Đã đối chiếu toàn bộ `12` request trong chuỗi quan sát: `11` request trước target và target. Không có request sau target trên cùng session/leg trong kết quả truy vấn tại lúc điều tra. Tất cả attempt `CFLAI-1` dưới đây là `404 model_not_found → next_leg`, cùng fingerprint `eae183079feb8ed0`, còn kết quả cuối là `200` qua `OPENMINHDS-1`.

| RL | Hoàn tất local `+07:00` | Input / Cached | Cache phản hồi thành công | Latency request (ms) | Latency `404` (ms) |
|---:|---|---:|---:|---:|---:|
| `64943` | `10:30:49` | `3,596 / 2,816` | `78.31%` | `8,397.29` | `462.01` |
| `64947` | `10:31:23` | `54,108 / 37,760` | `69.79%` | `42,462.34` | `553.32` |
| `64953` | `10:31:50` | `54,562 / 44,109` | `80.84%` | `25,128.81` | `541.19` |
| `64956` | `10:32:12` | `54,803 / 43,588` | `79.54%` | `20,553.41` | `524.23` |
| `64966` | `10:33:21` | `57,097 / 45,312` | `79.36%` | `65,588.73` | `592.53` |
| `64974` | `10:34:01` | `62,285 / 49,397` | `79.31%` | `35,614.87` | `806.19` |
| `64983` | `10:34:52` | `62,299 / 49,792` | `79.92%` | `50,535.37` | `660.67` |
| `64985` | `10:35:32` | `63,358 / 50,048` | `78.99%` | `28,559.08` | `538.57` |
| `64990` | `10:36:11` | `64,028 / 51,127` | `79.85%` | `38,059.70` | `790.88` |
| `64997` | `10:37:15` | `63,768 / 51,584` | `80.89%` | `54,403.57` | `1,055.68` |
| `65000` | `10:37:52` | `64,048 / 50,934` | `79.52%` | `36,087.32` | `948.07` |
| **`65001`** | **`10:38:36`** | **`64,197 / 51,891`** | **`80.83%`** | **`43,433.55`** | **`525.17`** |

RL `64943` có prefix `0110710f9f386d5fe01a6a8d158a499b`, turn `turn_1_fd9b3a38`; `11` request còn lại có prefix `fe21588ce7cd309fdd168789fe54e392`, turn `turn_4_4e5c993e`. `prior_session_turns=0` cho cả chuỗi. Cache trên thuộc phản hồi của leg thành công, không đo được cache của attempt `404`.

Định danh upstream của các lần `404`, theo RL để tra chéo độc lập:

| RL | `provider_request_id` |
|---:|---|
| `64943` | `f1bbe82b-e890-4998-bc12-a0e8ff5c2e1e` |
| `64947` | `a50e813e-64eb-4ec9-b6e5-e3de250e3153` |
| `64953` | `4dc8bc0a-a21b-4afb-80e0-e267099a4994` |
| `64956` | `84668a49-425b-4440-a7f1-dd1e44952ed7` |
| `64966` | `67266fe3-d247-48ff-866f-a4b025e90daf` |
| `64974` | `17efddff-e8fa-463d-a737-ced024770fbb` |
| `64983` | `ad48ffc2-90a1-4dab-b898-de2d3be90fd0` |
| `64985` | `3f8da364-2f82-4450-862e-5d7ce19c14ae` |
| `64990` | `c403f282-b4bd-4ff7-ad43-e9de40822193` |
| `64997` | `9d6c8ca7-3184-49c1-865a-e44787e18d61` |
| `65000` | `44481ee7-e420-4b0c-ab5e-53122119a3e2` |
| `65001` | `984ea2d1-dfdc-4d4f-be14-bb2ff413cfa0` |

Không có sequence drift trong chuỗi (`drift_count=0`); cảnh báo khác issuer xuất hiện từ RL `64953`. Không gán nhân quả giữa cảnh báo này và `404` chỉ từ sự đồng xuất hiện.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

Snapshot `152` gán `cli-dsh.TEXT_TOOL → tpl-dsh`; hai leg đầu là `CFLAI-1 → OPENMINHDS-1`. Cấu hình leg lưu trong `leg_overrides.CFLAI-1.fields.error_script`:

```json
{
  "4xx": [
    {"action": "retry", "times": 1, "delay_ms": 2000},
    {"action": "next_key"},
    {"action": "next_leg"}
  ],
  "custom_rules": [
    {
      "id": "cr-mxog9bfj-1",
      "name": "502 - Upstream request failed",
      "enabled": true,
      "status_codes": [502],
      "body_pattern": "Upstream request failed",
      "steps": [
        {"action": "retry", "times": 4, "delay_ms": 3000},
        {"action": "next_key"},
        {"action": "next_leg"}
      ]
    }
  ]
}
```

Đường xử lý:

1. [error_script_classifier/atom.py:149](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L149) có `if code in (404, 405):` rồi trả `FailureClassification("4xx", f"upstream_http_{code}", code, is_client_4xx=False, force_next_leg=True, ...)`. Lý do trong code là `endpoint/method/model mismatch (leg/provider config)`.
2. [error_script_engine/atom.py:114](../../../app/atoms/L2_domain/error_script_engine/atom.py#L114) bỏ custom matching khi `unified and classification.force_next_leg`; ở nhánh không unified vẫn không có rule `404` phù hợp trong snapshot này. Tại dòng `126`, điều kiện `custom_rule is None and classification.force_next_leg and classification.error_class != "turn_limit"` trả thẳng `next_leg` trước khi lấy `eff_script[classification.error_class]` ở dòng `144`.
3. [upstream_stream_outcome/atom.py:188](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L188) nối classifier với `step_error_script`, lưu quyết định vào trace. [upstream_http_executor/atom.py:210](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L210) nhận `next_leg` rồi thoát vòng key của leg hiện tại. Đây là hành động thực thi, không chỉ nhãn trên UI.
4. [test_L2_error_script_classifier.py:142](../../../tests/atoms/test_L2_error_script_classifier.py#L142) có regression cho cả `404/405`, hai key khả dụng, đòi `next_leg` và `mutations == ()`. Đây là test có sẵn được đọc để đối chiếu hợp đồng; phiên này không sửa test.
5. Tiền lệ [INV-20261129-002](INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md) và ghi chú `0.5.20` trong [AGENTS.md](../../../AGENTS.md) ghi rõ việc tách `404/405` sang `next_leg` không phạt key. Không suy ra đây là một regression mới chỉ vì khác chuỗi `4xx` đang hiển thị.

**Tác động hai chế độ (`IR-03`):** attempt lỗi là HTTP `404` với body JSON, trước nội dung SSE; không có frame lỗi để `StreamEmitter`, `tap_passthrough`, `PreCommitSseShield` hoặc observer sequence xử lý. Nhánh HTTP/classifier được dùng trước chỗ tách tap/replay, nên cùng lỗi HTTP áp dụng cùng ngoại lệ ở cả hai mode. Target thành công có `src_proto=openai`, `dst_proto=openai_responses`, tương ứng dịch/replay (`tap_mode=False`); quan sát `93 → 84` events có terminal và usage. Không chạy mô phỏng mới cho `tap_mode=True`, không khẳng định đã kiểm chứng live mode đó hoặc receipt socket/client.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| `404` thuộc `4xx` nên chắc chắn chạy `retry → next_key` đã cấu hình | Classifier vẫn ghi lớp `4xx` nhưng đặt `force_next_leg=True`; engine xử lý ngoại lệ trước chuỗi bước `4xx` |
| Không thấy `next_key` chứng tỏ mọi key khác bị gate hoặc cooldown | Quyết định đã là `next_leg` ngay sau lần gửi đầu; request không thử key thứ hai. Không cần giả thuyết hết key để giải thích |
| `200 recovered` chứng minh ChatFlowAI không có sự cố | `200` thuộc OpenMinds; ChatFlowAI có `12/12` attempt `404 model_not_found` trong chuỗi |
| `model_not_found` chứng minh mọi key đều không hỗ trợ model | Chỉ quan sát một fingerprint; provider có thể giới hạn model theo key. Cần bằng chứng provider để phân định |
| Cache `80.83%` là cache của attempt ChatFlowAI | Usage ghi nhận từ phản hồi thành công trên OpenMinds; attempt `404` không có usage để so cache |

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

**Phán quyết đã hiệu chỉnh:** `ROUTER_OR_BRIDGE_BUG` cho việc bỏ qua chuỗi `4xx` đã lưu. Người dùng yêu cầu xóa xử lý riêng ngoài bảng kịch bản; ngoại lệ từ `0.5.20` vì vậy bị loại ở `0.8.34`. Việc upstream trả `model_not_found` vẫn là vấn đề riêng chưa rõ nguyên nhân; không dùng lỗi upstream để biện minh cho hành động router trái cấu hình.

| Nhóm | Hướng xử lý cụ thể | Cache-Safe / `tap_mode=False/True` |
|---|---|---|
| **Khuyến nghị làm ngay — đã sửa source** | Xóa `404/405 → force_next_leg`; HTTP thuộc lớp `4xx` thường. Guard stream và adapter buffered cũ giữ quyền của bảng kịch bản, gồm custom rules. `standard → stop`; `retry(1) → next_key → next_leg` thực thi theo thứ tự đã lưu | Retry cùng cặp giữ nguyên URL/header/payload; đổi key chỉ theo script, vẫn qua gate và `IssuerFence`. Cả tap/replay đạt test ngoại tuyến |
| **Tùy chọn tối ưu** | Dùng `provider_request_id` đối chiếu khả dụng model với ChatFlowAI khi cần phân định upstream; chưa gọi probe tốn hạn mức hoặc sửa catalog | Đọc log không đổi cache; đổi model/key/protocol cần đánh giá cache/issuer riêng |
| **Giữ nguyên theo thiết kế** | Giữ ngân sách byte/thời gian/lượt gửi, chốt sau commit, auth/quota/policy/turn-limit, warning issuer và kiểm tra sequence; không thêm mutation tự động chỉ vì 404 | Không sửa tiền tố, bộ lọc SSE, shield hay translator. Các chốt này vẫn áp dụng trước khi gửi lại theo script |

Phạm vi sửa hiện tại là HTTP `404/405` trước SSE, không phải kiểm toán lại mọi ngoại lệ khác. Không thay bảng cấu hình live: request mới dùng chính chuỗi đã lưu khi tiến trình nạp source mới.

Đã truy vấn DB read-only, đối chiếu snapshot `152`, chuỗi `12` request, mã nguồn và test hiện có; tạo hồ sơ này và thêm cả dòng danh mục lẫn tra ngược triệu chứng vào [INDEX.md](../INDEX.md). Phiên điều tra không sửa source, credential, catalog hay process đang phục vụ.

Kiểm chứng tài liệu: `git diff --check` trên phần thay đổi tài liệu không báo lỗi; `python.exe -m pytest -q tests/test_design_spec.py` đạt **`15 passed in 2.50s`**. Đã đọc lại đủ `9` mục của hồ sơ và đối chiếu hai mục mới trong chỉ mục. Kết quả này không thay thế kiểm chứng upstream hoặc bản phần mềm live.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Yêu cầu xóa ngoại lệ `404/405` đã được thực hiện trong source `0.8.34`. Mở lại nếu HTTP này vẫn bỏ qua retry/next_key đã lưu khi còn key và ngân sách, hoặc script `stop` vẫn chuyển tuyến.
- Mở lại điều tra upstream khi cùng model/API thành công bằng key khác trong cùng thời điểm; bằng chứng đó có thể chứng minh `model_not_found` phụ thuộc credential.
- Mở lại thành bug log/executor nếu `script_action=next_leg` nhưng thực tế có lần gửi key thứ hai của cùng leg trước đó, hoặc HTTP lỗi được đổi thành completion thành công giả.
- Dừng trước live probe tốn hạn mức, giải mã secret hoặc thay dữ liệu live ngoài phạm vi điều tra.

## 8. Chưa làm / Chưa verify

- Chưa có raw upstream message (chỉ giữ shape `message=str(len=78)`), chưa phân định tên model / quyền model theo key / API route nội bộ của ChatFlowAI.
- Chưa xác minh số phiên bản phần mềm trong process lúc request xảy ra; probe `/health` cục bộ đã timeout `3 s`, và không tìm thấy startup event tương ứng trong DB.
- Chưa thử credential khác trên upstream thật, chưa gọi upstream trả phí, chưa sửa catalog hoặc Error Script live; source đã sửa ở `0.8.34`. Không dùng snapshot routing `152` làm bằng chứng bản phần mềm.
- Đã kiểm tap/replay ngoại tuyến qua translator thật; chưa nghiệm thu receipt client hoặc upstream live. Không có bất thường SSE trong lỗi `404` để thêm ignore rule.

## 9. Tài liệu & Mã nguồn liên quan

### Bằng chứng bản vá `0.8.34`

- RED trước khi sửa production: `29 failed, 50 deselected in 7.32s`, sau khi sửa hai lỗi fixture (DB tạm chưa khởi tạo và `max_retries=5` vượt trần 4). Đây là lần RED dùng làm bằng chứng.
- GREEN ban đầu: `120 passed in 7.13s` cho classifier/engine/outcome/budget và tích hợp `404/405`; caller/recovery/custom-rules/wire và B1–B9 `175 passed, 1 deselected in 38.73s`. B10 loại vì đồng bộ version bắt buộc chạm `ui/` (dirty sẵn); không sửa guard để che kết quả.
- UI: `npm run build` PASS (`222` modules, bundle `0.8.34`); Vitest `49 files / 261 tests` PASS. Không sửa `ui/src/`, chưa rebuild executable native hoặc triển khai/restart process phục vụ.
- Lần cuối dùng hồ sơ stream runtime `direct`/`buffered` thật (không chỉ bật cờ `ExecutionOptions`) và hai nhánh legacy: `python.exe -m pytest -q tests/integration/test_http_4xx_script.py tests/test_design_spec.py --tb=short` đạt `31 passed in 15.66s` (`16` ca tích hợp + `15` guard tài liệu/version). Python/Web/native manifests cùng `0.8.34`, bundle có literal version; ba atom production lần lượt `238/248/249` dòng. `git -c core.whitespace=cr-at-eol diff --check` sạch; check mặc định báo CRLF của CHANGELOG là trailing whitespace.
- Test tích hợp dựng request `404/405` liên tiếp, bắt buộc thứ tự `main-c0 → main-c0 → main-c1 → main-c1 → backup-c0`, hành động `retry → next_key → retry → next_leg`. Hai lần retry giữ nguyên bytes request; đổi key/leg không sửa payload. Test tap và replay thật, direct/buffered mới/cũ, SQLite tạm và MockTransport; không gọi provider ngoài.

- [INVESTIGATION-GUIDE.md](../INVESTIGATION-GUIDE.md): quy trình `IR-01..IR-05`, phân biệt usage theo attempt thành công.
- [INV-20261129-002](INV-20261129-002-xing5-turn-limit-failover-to-cli1-404-misclassified.md): tiền lệ chính sách `404/405` từ `0.5.20`.
- [error_script_classifier/atom.py](../../../app/atoms/L2_domain/error_script_classifier/atom.py#L149), [error_script_engine/atom.py](../../../app/atoms/L2_domain/error_script_engine/atom.py#L126): thứ tự phân loại và chọn hành động.
- [upstream_stream_outcome/atom.py](../../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L188), [upstream_http_executor/atom.py](../../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L210): nối quyết định và chuyển leg.
