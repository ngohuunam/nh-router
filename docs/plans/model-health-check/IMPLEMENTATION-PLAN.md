# Kế hoạch kiểm tra model theo leg và kiểm tra dây

**Ngày:** 2026-12-22 · **Trạng thái:** Đã triển khai v1 trong `0.9.23`; kiểm chứng offline đã chạy, nghiệm thu browser/live còn giới hạn.

**Mốc khảo sát:** HEAD `f645cd0812aa95a5ff751f072fb56926b35704b3`; working tree có thay đổi chưa commit, các tệp version đang ghi `0.9.17`. Khi triển khai phải đọc lại diff và version hiện tại, không reset hoặc ghi đè công việc có sẵn.

## 1. Mục tiêu và phạm vi đã thống nhất

Hai tính năng tách biệt:

| Thao tác | Đối tượng thực sự được gọi | Vị trí kết quả |
|---|---|---|
| **Kiểm tra tất cả model** | Các model API provider công bố, dùng cấu hình và một credential của leg được chọn | Leg Inspector → Chẩn đoán |
| **Kiểm tra dây** | Model hiệu lực của mỗi lần xuất hiện leg trong dây sau mở rộng dây con | Ngay dưới vùng thao tác của dây |

Không có ma trận dây × tất cả model × tất cả key. Kiểm tra dây không quét model API; kiểm tra model không tự đổi model của leg. Giữ nút kiểm tra một model hiện có, làm rõ nhãn **Kiểm tra model hiện tại**.

Hướng bố cục: [quyết định Inspector](direction-approved.md), [prototype được chọn](design-demos/dir-1-inspector.html). Form xuất phát từ hai phạm vi thật của thao tác: kết quả theo leg đặt cạnh leg, kết quả theo dây đặt cạnh dây; không thiết kế lại Studio.

### Những giới hạn phải hiện rõ

- Đây là **gọi thử sinh văn bản tối thiểu**, có thể tốn token; không phải chỉ GET danh sách model hay ping mạng.
- Thành công chỉ chứng minh model trả văn bản ở thời điểm test với credential và cấu hình đã ghi nhận. Không chứng minh vision/tool/image/video, stream dài, context/output tối đa, cache hit hoặc mọi key đều tốt.
- Test dây là kiểm tra độc lập từng leg, **không phải một request failover chạy xuyên dây**, không chứng minh một client/request thật sẽ vượt mọi gate.
- Không tự commit draft, chọn model, bật/tắt leg, đổi key status, xóa cooldown, cập nhật wallet, last_ping, usage/health routing hoặc thứ tự dự phòng.
- Phiên lập kế hoạch không gọi upstream thật, không ghi DB live, không restart dịch vụ.

## 2. Hiện trạng và điểm tái sử dụng

| Hiện trạng đã đọc | Hệ quả thiết kế |
|---|---|
| [HTTP check-model](../../../app/atoms/L4b_http/http_catalog_model_check/atom.py) có `load_model_check_context()` và `POST /api/legs/{leg_id}/check-model`; timeout `(0,300]`, mặc định 30s, quyền `CATALOG_MUTATE` | Giữ tương thích endpoint cũ. Không lấy code chọn key này dùng nguyên xi cho batch: hiện có thể chọn key không active nếu hết active. |
| [Probe model](../../../app/atoms/L3_protocol_bridge/upstream_model_probe/atom.py) có `check_model_http(prov, leg, cred, secret, timeout_s=30.0)`; đọc phản hồi có trần byte, SSRF pinning, redaction; hỗ trợ bốn protocol và Codex | Tái sử dụng vận chuyển/phân tích phản hồi; truyền bản sao cấu hình hiệu lực, không sửa catalog để thử model khác. Audit riêng lỗi SSE terminal và giới hạn sinh trước khi dùng cho batch. |
| [Studio](../../../ui/src/screens/screen-studio.ts) `_loadProviderModels()` đang gọi `POST /api/providers/{provider_id}/probe`; `_checkModel()` gọi endpoint theo leg ID | Batch cần nguồn model không ghi trạng thái và dùng đúng credential của leg. Endpoint hiện tại đọc catalog, chưa nhận model draft; không được gắn nhãn kiểm tra draft khi thực ra gọi model cũ. |
| [Chain expander](../../../app/atoms/L2_domain/chain_expander/atom.py) giữ thứ tự occurrence, hook context, dây con thiếu và cycle | Dùng expander hiện hữu; không chỉ lặp `leg_ids` ở cấp dây cha hoặc deduplicate bằng leg ID. Bổ sung đường dẫn occurrence cho báo cáo nếu cần. |
| [UI-SPEC §10](../../design/UI-SPEC.md#10-trang-routing-studio) quy định Inspector desktop 312px, mobile drawer, kết quả inline không toast trùng | Giữ bố cục, focus và phản hồi tại chỗ. |
| CLI có provider probe/key test nhưng chưa có lệnh tương đương batch generation check | Cần CLI parity trước HTTP, không dùng key test vì có nhánh tái kích hoạt key. |

Đây là bằng chứng khảo sát, không phải cam kết rằng probe hiện tại đã phủ đủ mọi trường hợp của batch.

## 3. UX được đề xuất chốt cho v1

### 3.1. Leg Inspector → Chẩn đoán

1. **Kiểm tra model hiện tại** tiếp tục là thao tác riêng, nêu rõ nguồn live/draft và model sẽ gửi.
2. Thêm **Kiểm tra tất cả model…**. Mở khối cấu hình inline, chưa phát request sinh nội dung.
3. Chọn credential active thuộc leg (mặc định active đầu theo thứ tự cấu hình; hiện label và ID, tuyệt đối không hiện secret). Dùng đúng credential đó lấy danh sách model mới từ provider API.
4. Hiện số lượng model, trạng thái danh sách đầy đủ/chưa rõ, nguồn dữ liệu và thời gian lấy; cảnh báo “Sẽ gửi tối đa N lượt gọi sinh văn bản, có thể tính phí”. Không dùng danh sách model local làm fallback im lặng.
5. **Bắt đầu kiểm tra N model** mới tạo job. Danh sách cố định từ preview đã duyệt; tìm kiếm/lọc bảng chỉ đổi hiển thị, không âm thầm thu hẹp phạm vi test.
6. Hiện `Đã xong x/N · Đạt p · Lỗi f · Bỏ qua s`, **Dừng kiểm tra**, lọc trạng thái và kết quả từng model: tên, trạng thái, ms, lỗi ngắn. Chi tiết mở theo hàng: protocol, credential, thời điểm, mã lỗi an toàn, phản hồi đã khử bí mật.
7. **Kiểm tra lại mục lỗi** là một run mới với xác nhận số request; không tự chạy lại. **Dùng model này** nếu bổ sung phải là nút riêng, chỉ ghi draft qua luồng đổi model sẵn có; không tự áp dụng live.

Empty/error: thiếu key active → hướng dẫn thêm/chọn key; model API lỗi/rỗng → hiện đúng nguyên nhân và tải lại; model không hỗ trợ sinh text → “Không hỗ trợ phép thử văn bản”, không kết luận model hỏng. Model hiện tại không có trong danh sách API vẫn kiểm tra được bằng nút một model; không tự chèn nó vào rồi tuyên bố đó là danh sách provider.

### 3.2. Vùng dây

- Thêm **Kiểm tra dây…** tại nhóm thao tác của lane mở. Không đặt trong thao tác “kiểm tra mọi model” của Inspector.
- Preview liệt kê theo thứ tự sau mở rộng: vị trí, dây con/đường dẫn, leg, **model hiệu lực**, trạng thái bật/tắt và credential đã chọn. Không gọi model listing ở luồng này.
- Mặc định bỏ qua leg/provider/occurrence đang tắt và key không active; vẫn hiển thị hàng và lý do, không bỏ khỏi mẫu số. Có tùy chọn tường minh **Gọi thử cả leg/provider đang tắt** trước khi bắt đầu; không tự bật lại cấu hình, không tự dùng key dead/cooldown.
- Mỗi occurrence được kiểm tra riêng: cùng leg ở hai vị trí có thể chịu hook UA/header khác nhau. Hiện “N vị trí / M leg khác nhau”, không khử trùng theo `leg_id`.
- Kết quả đặt dưới nhóm thao tác lane, có tóm tắt và các hàng giữ nguyên thứ tự dây dù phản hồi về lệch thứ tự. Chọn hàng mở đúng leg trong Inspector; vẫn giữ báo cáo dây.
- Tiếp tục kiểm tra các leg khác khi một leg lỗi; chỉ dừng mục đang xếp hàng khi người dùng hủy hoặc gặp giới hạn toàn job. Không dừng ở leg đầu thành công.
- Nguồn mặc định là cấu hình **đang hiển thị**: có draft thì test snapshot draft, không có draft thì snapshot live. Badge nguồn + revision luôn hiện; cho chọn live rõ ràng nếu cần đối chiếu. Không tự lưu/commit draft.
- Cycle, dây con thiếu, leg tham chiếu thiếu: preview báo lỗi cấu trúc và chặn bắt đầu, 0 request sinh nội dung. Dây rỗng hiện “Không có leg để kiểm tra”.

### 3.3. Trạng thái, stale và accessibility

- UI giữ job theo scope/ID; đổi leg/dây không gán kết quả cũ sang đối tượng mới. Trở lại scope cũ có thể xem run đang chạy.
- Đóng drawer/chuyển tab trong ứng dụng không đồng nghĩa đã hủy; chỉ nút **Dừng kiểm tra** hủy job. Đổi user phải xóa view/cache và không truy cập job của user trước.
- Đổi cấu hình/draft/credential sau preview: start trả `409 stale_preview`, yêu cầu xem lại; đổi sau khi job bắt đầu không thay request đã đóng băng. Kết quả cũ gắn “Cấu hình đã thay đổi”, không tô xanh như trạng thái hiện hành.
- Giữ live region `polite` cho tóm tắt, không đọc lại cả bảng mỗi khi một hàng xong; dùng progress có nhãn và số lượng, không chỉ màu. Nút thật, nhãn rõ, focus không bị kéo theo polling.
- Desktop giữ Inspector 312px; mobile dùng drawer hiện có. Danh sách model xếp hàng dọc, tên dài xuống dòng; báo cáo dây có vùng cuộn riêng có nhãn khi cần, không làm toàn trang tràn ngang. Touch target ≥44px, reduced motion, sáng/tối; không toast lặp kết quả inline.

## 4. Hợp đồng kiểm tra và chính sách an toàn

Các giá trị dưới đây là **mặc định đề xuất cho triển khai**, chưa phải tính năng đã có.

### 4.1. Nguồn dữ liệu, model và credential

- Backend dựng cấu hình hiệu lực bằng overlay/snapshot hiện hữu; browser/CLI chỉ gửi ID, nguồn và revision, không gửi base URL/header/secret tùy ý.
- Một batch theo leg dùng một credential cố định. Chọn tự động chỉ trong tập active, không dead và không đang pause/cooldown tại thời điểm gửi; nếu không có thì không gọi. Không tự thử key thứ hai khi key đầu lỗi.
- Trong batch dây, mỗi leg chốt một key active bằng cùng quy tắc; giữ key đó trong run. Recheck trạng thái bị thu hồi/pause trước mỗi lần gửi, chỉ bỏ qua mục không còn được phép, không xoay key.
- Leg auth-optional chỉ được test không key khi cấu hình chính thức cho phép; không suy ra được phép từ việc thiếu credential. OAuth dùng cơ chế token hiện hữu, không đưa token vào job response; tách lỗi cần refresh khỏi kết luận model hỏng.
- Model listing dùng cùng credential/protocol với leg, không ngầm dùng key của leg khác cùng provider. Hỗ trợ phân trang theo adapter hiện có; nếu API chỉ trả một phần/không có metadata đầy đủ thì ghi `listing_complete: false/unknown`, gọi là “mọi model API trả về”, không cam kết toàn bộ provider.
- Dedupe model ID trùng chính xác, giữ thứ tự, không đổi hoa/thường hay gộp alias. V1 tối đa **200 mục/job**; vượt giới hạn trả lỗi rõ ràng trước start, không cắt danh sách im lặng. Không gửi request tiếp để né giới hạn này.

### 4.2. Phép thử và ý nghĩa kết quả

- Một lần gửi tối đa mỗi mục, **không retry/next_key/next_leg ẩn**, không chạy Error Script production. Đây là diagnostic run độc lập, không sửa cache affinity của request thật.
- Dùng prompt cố định, không lịch sử hội thoại, không tool, không tự đổi protocol khi thất bại. Giữ tương thích chỉ dẫn probe/Codex hiện có. Áp dụng provider prompt replacements đúng pipeline đã lưu; audit parity thay vì giả định probe đã làm điều này.
- Với kiểm tra dây, áp dụng UA/header hook đã mở rộng theo đúng thứ tự/cơ chế runtime; không nhận header tùy ý từ client. Gate theo client, history, context, time/cache được báo là ngoài phạm vi phép thử; không giả vờ mô phỏng đầy đủ. Không sử dụng session thật hay cập nhật bộ đếm gate/cache của routing.
- Cần hard output cap hữu hạn theo protocol/model. Mặc định đề xuất 64 output tokens nếu endpoint hỗ trợ; reasoning/Codex phải có budget tương thích đã kiểm thử. Không dùng một field cap cho mọi protocol, không tự bỏ trần khi upstream từ chối. Chưa có budget hữu hạn được hỗ trợ → `unsupported_probe`, chưa gửi request.
- Timeout toàn mục **30s** (đề xuất cấu hình 1–120s), deadline job **10 phút** bao gồm hàng đợi/listing/đọc body. Phân biệt timeout với cancel, network/HTTP, phản hồi không hợp lệ và không hỗ trợ. Trần byte tái sử dụng probe hiện hữu.
- `passed`: HTTP thành công + protocol hợp lệ + có văn bản + không có terminal error. Không bắt buộc khớp đúng từ `OK`; nhưng HTTP 200 chứa lỗi/SSE terminal fail không được coi là pass chỉ vì đã có text delta.
- Model image/video/embedding-only không nhận phép thử text được đánh dấu `unsupported` nếu có bằng chứng từ metadata/cấu hình. Khi metadata thiếu, ghi rõ đang thử text; lỗi chỉ là `probe_failed`, không khẳng định mọi chức năng của model hỏng.

### 4.3. Điều phối, hủy và bảo mật

- Chạy mặc định tuần tự (**concurrency=1**); v1 không thêm slider concurrency. Chia sẻ limiter toàn process: tối đa 2 upstream probe đang gửi, tối đa 1 probe/provider. Áp dụng cả listing và một-model check mới để tránh lách limiter bằng nhiều tab.
- Một user có một batch đang hoạt động; trùng `client_run_id` trả cùng job, không gửi lại khi double-click hoặc mất phản hồi start. Giới hạn đề xuất tối đa 4 batch toàn process, hàng đợi rõ ràng; trả 429 khi vượt quota quản trị.
- V1 job lưu RAM, không thêm DB schema: giữ tối đa 20 job đã kết thúc, TTL 30 phút; không evict job active, không giữ secret trong lịch sử kết quả. Khi hết capacity thì từ chối start. Restart process mất job: UI báo “Phiên kiểm tra không còn tồn tại”, không báo thành công/thất bại giả.
- Hủy phải có API phía server: ngừng mục chưa gửi, cancel task/đóng stream đang chờ; trả trạng thái `cancelled` sau cleanup. Không hứa hoàn tiền hay chắc chắn upstream đã dừng xử lý. Không coi HTTP abort ở browser là đủ để hủy backend.
- Mỗi job gắn principal/user; list/get/cancel/export kiểm tra ownership và quyền. Tái sử dụng auth/origin/CSRF guard quản trị, không mở endpoint public. Preview/start dùng quyền tương đương `CATALOG_MUTATE` vì có thể gọi upstream tính phí; không hạ quyền chỉ vì không ghi DB.
- Không trả secret, header xác thực, request body/raw upstream body. Lỗi và reply phải redaction trước khi cắt độ dài; reply tối đa 200 ký tự. Nội dung model/credential là văn bản, không render HTML. Không log prompt/reply/secret; diagnostic metadata tách khỏi thống kê routing production.

## 5. API và CLI đề xuất

Đây là tên/hợp đồng mới dự kiến; chưa tồn tại. HTTP adapter không chứa vòng lặp điều phối.

### 5.1. Preview → start → poll/cancel

```http
POST /api/model-checks/preview
{ "scope": "leg_models", "leg_id": "L1", "source": "draft",
  "draft_id": "D1", "expected_revision": 7, "cred_id": "C1" }

POST /api/model-checks/preview
{ "scope": "chain", "template_id": "T1", "source": "live",
  "expected_version": 42, "include_disabled": false }

POST /api/model-checks
{ "preview_id": "P1", "client_run_id": "unique-ui-action-id", "timeout_s": 30 }

GET  /api/model-checks/{job_id}
POST /api/model-checks/{job_id}/cancel
GET  /api/model-checks?active=true
```

- Preview trả `preview_id`, hạn dùng 60s, scope, nguồn/revision, model listing completeness, các item/skip reason, request count tối đa và warnings. Preview leg có gọi model-listing API; preview chain không gửi request upstream. Không có generation request trước start.
- Start xác minh preview thuộc user, chưa hết hạn, revision/config/key chưa stale; dùng đối tượng server đã xác thực. Một preview chỉ tạo một job; retry start cùng token trả cùng job trong thời hạn idempotency. ID ngẫu nhiên không thể thay thế ownership check.
- HTTP `202` khi nhận job, `400/422` input/config không hợp lệ, `403` không quyền, `404` không tồn tại/không thuộc user, `409` stale, `410` preview hết hạn, `429` quota. Lỗi từng model nằm trong item, không làm GET job trả HTTP 500.
- Poll mỗi 1s khi hiển thị; backoff khi lỗi/ẩn tab, dừng khi terminal. Response chỉ metadata an toàn; luôn có revision job tăng để bỏ response cũ. Chưa cần SSE endpoint mới.
- Nút test một model cũ không bị bỏ; thêm scope nội bộ `leg_model` cho luồng dùng snapshot draft. Endpoint cũ giữ response shape và nghĩa catalog để không phá consumer hiện hữu, đánh dấu nguồn chính xác.

### 5.2. Dạng dữ liệu tối thiểu

```text
CheckJob:
  id, scope, owner_scope, source, source_revision, config_fingerprint,
  status: queued | running | cancelling | completed | cancelled | timed_out,
  revision, started_at, finished_at, expires_at,
  total, completed_count, passed, failed, skipped, unsupported, cancelled_count,
  listing_complete?, items[]

CheckItem:
  item_id, order, occurrence_path?, leg_id, provider_id, model_id,
  cred_id?, cred_label?, protocol, source_revision,
  status: queued | running | passed | failed | skipped | unsupported | cancelled,
  started_at?, finished_at?, latency_ms?, http_status?,
  error_code?, safe_message?, safe_reply?
```

- Fingerprint là định danh cấu hình đã chuẩn hóa, không trả hash/secret chứa credential material. Dùng revision credential nội bộ để phát hiện stale, không công bố secret hash.
- `completed_count` đếm mọi item terminal; tổng các nhóm terminal phải khớp. Timeout item là `failed/timeout`, timeout job giữ trạng thái riêng và đánh dấu item chưa gửi `skipped/job_deadline`.
- `completed` nghĩa đã xử lý hết, **không** nghĩa mọi mục pass. UI chỉ ghi “Tất cả mục đã gửi đều đạt” khi thật sự như vậy, đồng thời vẫn báo số bỏ qua/unsupported. Có skipped/unknown thì không kết luận toàn dây hoạt động.

### 5.3. CLI Agent-First

```powershell
nhctl --json leg check-models LEG_ID --preview
nhctl --json leg check-models LEG_ID --cred-id CRED_ID --confirm
nhctl --json chain check TEMPLATE_ID --source live --preview
nhctl --json chain check TEMPLATE_ID --source draft --draft-id DRAFT_ID --confirm
nhctl --json model-check status JOB_ID
nhctl --json model-check cancel JOB_ID
```

Tên parser cần đối chiếu cây CLI hiện tại tại P2; không ghi đè subcommand có sẵn. Mặc định preview, `--confirm` mới generation. `--wait`/Ctrl+C phải gọi cancellation thật; không ngầm bỏ run đang chạy. Với server đang chạy, CLI dùng cùng coordinator/job store qua control API theo dual-mode hiện có; offline chạy cùng executor trong process CLI và không hứa status job qua process khác. Dùng semantic exit codes dự án; xác định mapping partial/timeout/cancel trong help và test, không tự chọn số mới.

## 6. Phân rã triển khai theo pha

Các tên atom bên dưới là dự kiến. Dùng `graphify_patterns`, đọc `ATOM.md`, guards và diff hiện tại trước khi quyết định tên/ràng buộc import. Không tạo God-module hay nhét thêm vào atom đã sát trần.

| Pha | Phạm vi | Tiêu chí thoát |
|---|---|---|
| **P0 — Khóa hợp đồng** | Đọc lại working tree; xác nhận resolver draft/live, auth-optional/OAuth, limiter và metadata model; viết `ATOM.md` + tests RED cho planner/result schema | Fixture chứng minh model draft khác live; không gọi mạng thật; danh sách việc chưa hỗ trợ minh bạch |
| **P1 — Backend dùng chung** | L2 `model_check_plan` dựng item thuần từ effective config/expanded chain; L1 `model_check_job_store` giữ RAM có lock/TTL/owner; L3 `upstream_model_catalog` liệt kê model không persist; L3 executor/coordinator chia nhỏ theo B1 | MockTransport chứng minh request model/key/hook đúng, không state mutation; limiter/deadline/cancel/redaction/idempotency đạt |
| **P2 — CLI trước HTTP** | L4a adapter preview/run/status/cancel, kiểm parser/help/JSON/exit code và dual-mode; sửa probe một-model tối thiểu để dùng guard mới mà vẫn tương thích | CLI có thể thực hiện cả hai scope bằng fixture; `--preview` 0 generation; không dùng provider/key probe có side effect |
| **P3 — HTTP** | L4b adapter mỏng cho endpoints, auth/origin/ownership, đăng ký router trong composition root; chia adapter nếu quá 120 dòng | Integration auth/stale/cancel/poll/legacy response pass; không được start với preview user khác |
| **P4 — Studio** | Hai entry point độc lập; module state/API/result riêng thay vì tăng tiếp `screen-studio.ts`; reuse token/components; snapshot source, inline result, cancellation/recovery | Vitest và Chromium desktop/mobile sáng/tối; không kết quả nhầm leg/dây, không double generation/toast, không tràn hoặc phá drawer |
| **P5 — Nghiệm thu/phát hành** | Full relevant suites, version đồng bộ theo quy tắc repo, build `ui/dist/`, cập nhật UI-SPEC/CLI help/guide/CHANGELOG/AGENTS | Kết quả/giới hạn có bằng chứng; kiểm version mismatch; live smoke chỉ khi được người dùng cho phép |

Mỗi atom theo `SPECIFIED → TEST_RED → IMPLEMENTED → TEST_GREEN → APPROVED`, đúng ba file, header, DAG, Tx và trần dòng B1–B10. Không import helper của HTTP vào CLI/L3; logic chia sẻ nằm dưới adapter. Chỉ docs ở phiên này nên **không bump version**; mỗi phiên triển khai chạm source phải bump/build theo quy tắc repo, không chờ đến P5 mới bump các phiên trước.

## 7. Ma trận kiểm thử bắt buộc

### 7.1. Đúng phạm vi

- Batch leg: listing bằng credential của leg, khử ID trùng, không lấy local fallback, pagination thiếu/unknown, model rỗng/ngoài API, trên 200 mục, listing 401/403/429/timeout; không generation ở preview.
- Dây A→B→C: đúng ba model hiệu lực, không gọi listing; B lỗi vẫn test C. Một leg xuất hiện hai lần với hook khác tạo hai item đúng thứ tự. Dây con sâu/diamond, cycle, thiếu template/leg, dây rỗng.
- Draft đổi model A→B: preview và request test gửi B, live chưa đổi vẫn A; test không commit và không sửa catalog. Chọn live gửi A; sửa draft trong lúc run không đổi target B đã đóng băng.
- Leg/provider tắt, occurrence tắt, key dead/pause, auth-optional, OAuth hết hạn, không key hợp lệ: đúng skip/failure, không xoay key/tái kích hoạt.
- UA/header cộng dồn qua subchain, hook một-leg tiêu thụ đúng; không đổi nguồn cache/session thật. Prompt replacement parity và budget trên bốn protocol/Codex.

### 7.2. Vận chuyển và tính trung thực

- JSON đúng/sai, HTTP 200 error envelope, SSE delta rồi terminal fail, completion rỗng, malformed frames, HTTP 4xx/5xx, network/DNS/SSRF/redirect, response quá trần byte, upstream treo, timeout bao gồm read body.
- Một item nhiều nhất một lần gửi; không retry ẩn sau reconnect, double-click hoặc retry start do mất mạng. Output cap hiện trên wire, không bị bỏ khi model không nhận field.
- Redaction trước truncate: secret nằm đầu/cuối thông báo, credential label/model độc hại không thực thi HTML. Không prompt/reply/secret trong log, không ảnh hưởng metrics production.
- Chụp trước/sau DB/state kiểm provider last_ping/wallet, leg/model, key status/cooldown, routing snapshot, usage/health đều không bị đổi bởi phép thử; cho phép riêng hoạt động quản trị OAuth đã được quy định nếu bắt buộc, không giả vờ hoàn toàn read-only.

### 7.3. Job, UI và quyền

- Hủy khi queued/đang resolve DNS/đọc stream; không gửi item kế; cleanup tài nguyên, không nuốt cancellation thành lỗi mạng; hết deadline cả job.
- TTL/capacity/concurrency global/provider, nhiều user, ownership get/list/cancel, origin/CSRF, stale preview/start, credential bị thu hồi, process restart và job mất.
- UI đổi leg/dây/user giữa hai response, request poll về ngược thứ tự, đóng/mở drawer, resume qua active jobs; lỗi API/poll không xóa kết quả đã có hoặc tự start lại.
- Keyboard Tab/Escape/focus restore, `aria-live`/progress, reduced motion; 1440px và 390/320px sáng/tối; tên model dài, 200 hàng, zoom 200%, không document overflow. Không khẳng định screen reader thật PASS nếu chỉ kiểm DOM.

### 7.4. Lệnh kiểm chứng khi triển khai

```powershell
python.exe -m pytest -v tests/atoms/test_L2_model_check_plan.py tests/atoms/test_L1_model_check_job_store.py
python.exe -m pytest -v tests/atoms/test_L3_upstream_model_probe.py tests/atoms/test_L4b_http_catalog_model_check.py
python.exe -m pytest -v tests/atoms/test_arch_guard.py tests/test_design_spec.py -k "not test_b10_ui_untouched"
```

Thêm tên test mới theo atom thực tế của P1–P3, không coi các đường dẫn dự kiến là đã có. UI chạy Vitest có mục tiêu rồi toàn suite và `npm run build` tại `ui/`. Trước phát hành chạy suite backend/integration/e2e liên quan và guard version. Exit 5, test skip để qua cửa hoặc artifact cũ không phải bằng chứng PASS.

## 8. Điều kiện nghiệm thu tổng thể

- [ ] Hai nút/luồng riêng, đúng vị trí hướng Inspector; không thêm Test Lab.
- [ ] Test model gọi mọi mục provider đã công bố trong preview, với một credential đúng leg; không đổi model cấu hình.
- [ ] Test dây chỉ gọi model hiệu lực của từng occurrence; giữ dây con/hook/thứ tự, không dừng khi gặp pass hoặc fail đầu tiên.
- [ ] Nguồn draft/live chính xác trên UI, preview, request wire và kết quả.
- [ ] Có số request/chi phí cảnh báo trước generation, output budget hữu hạn, limiter, timeout, hủy thật và idempotency.
- [ ] Pass/fail/skipped/unsupported/stale trung thực; thiếu bằng chứng không được tô thành “toàn dây hoạt động”.
- [ ] Không mutate routing/catalog/key health/wallet/usage, không lộ secret; quyền và ownership có test.
- [ ] CLI parity, HTTP integration, UI responsive/accessibility cơ bản, regressions và version/build đều đạt.
- [ ] Ghi rõ phần chưa live verify; chỉ live smoke một phạm vi nhỏ sau xác nhận provider/leg và chi phí, không chạy tất cả upstream chỉ để nghiệm thu.

## 9. Ngoài phạm vi và rủi ro còn lại

- Chưa làm: chạy định kỳ, tự sửa model lỗi, tự failover, test toàn bộ key, lịch sử dài hạn/DB, xuất báo cáo, benchmark token/giá và kiểm chứng khả năng tool/vision/image/video.
- API listing không nhất thiết công bố mọi model credential dùng được. Vì vậy không thể bảo đảm “mọi model của provider” nếu provider không cung cấp dữ liệu đầy đủ.
- Kết quả phụ thuộc thời điểm và credential; không dùng làm policy định tuyến hay tự giảm ưu tiên key. Shared provider/credential có thể rate-limit giữa các process; limiter RAM v1 chỉ bảo đảm trong một process.
- Job RAM không sống qua restart/multi-worker. Nếu deployment thực tế dùng nhiều worker, P0 phải chứng minh request job có affinity hoặc chuyển job store/coordinator sang hạ tầng dùng chung trước khi phát hành; không triển khai RAM độc lập rồi trả 404 ngẫu nhiên.
- Prototype là minh họa, chưa qua polish thị giác đầy đủ. Trước production phải kiểm tra lại trên giao diện thật bằng fixture, không lấy ảnh mock thay bằng chứng tính năng.

## 10. Tình trạng triển khai và giới hạn

Đã triển khai backend preview/job, coordinator, HTTP/CLI và UI inline cho kiểm tra model theo leg và occurrence của dây. Các endpoint batch không thay thế endpoint kiểm tra một model. Job/limiter v1 nằm trong RAM; vận hành phát hành cần một process duy nhất. Chưa gọi upstream thật hoặc restart dịch vụ.

Kiểm chứng implementation ngày 2026-12-22: xem `execution/HANDOFF.md` và `execution/CONTRACT.md` để biết lệnh, kết quả và giới hạn chính xác. Hai test cũ trong `test_L3_upstream_model_probe.py` vẫn đòi OpenAI payload không có `max_tokens`, trong khi batch-safe probe nay gửi cap hữu hạn `max_tokens=16`; cần cập nhật assertion theo wire contract mới nếu lần chạy cuối vẫn xác nhận khác biệt này. Chưa có bằng chứng browser đa kích thước/theme/zoom hoặc screen reader thật. Không coi các giới hạn này là nghiệm thu đầy đủ.
