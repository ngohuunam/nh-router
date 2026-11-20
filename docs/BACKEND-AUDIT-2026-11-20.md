# Audit backend smart-ai-router — 20/11/2026

**Mục đích:** quyết định phần nào của backend cũ giữ được cho NH Router, phần nào làm lại, phần nào thiếu hẳn — trước khi viết spec backend mới.
**Cách làm:** chỉ đọc qua muse-bridge (profile `@smart-ai-router`, D:/Code/smart-ai-router, git clean, phiên bản 2.7.77). Đã kiểm kê toàn bộ cây file, đọc schema DB, entry point, API surface và đầu các module lõi. Đây là audit ở mức cấu trúc/module — không phải rà soát từng dòng (riêng các file lớn nhất chỉ đọc được phần đầu qua bridge).
**Kết luận nhanh:** phần "ống nước" (proxy, streaming, chuẩn hoá giao thức, tính tiền, ghi log) đã được tôi luyện qua 95+ đợt vá lỗi và **nên giữ**; phần "bộ não" (cách quyết định route, cách quản lý cấu hình) đi theo mô hình khác hẳn NH Router và **phải làm lại**; toàn bộ khái niệm trung tâm của NH Router (template, cổng thuộc tính dạng dữ liệu, kịch bản lỗi từng leg, bản nháp/commit) **chưa tồn tại** trong backend cũ.

---

## 1. Backend cũ đang có gì

- **Stack:** FastAPI + uvicorn, SQLite, kiến trúc "atoms" (mỗi module một việc): `app/main.py` (khởi động, /health, SSE `/api/events` có vé ticket), `app/api/` (7 file endpoint), `app/core/` (router, provider/client manager, response cache, session tracker, optimizer + 3 nhóm atoms), `app/adapters/` (chuẩn hoá Anthropic↔OpenAI + thực thi upstream), `app/db/` (storage + 8 repo), `app/static/` (dashboard cũ — sẽ bỏ theo quyết định NH).
- **Mô hình dữ liệu (SQLite, 7 bảng):** `sessions`, `request_logs`, `route_telemetry`, `key_states`, `clients`, `client_key_bindings`, `client_tokens`. Riêng **provider/key/pricing lại nằm trong file JSON** (`providers.json`, `apikey_fan_pricing.json`, `stali_pricing.json`) — cấu hình chia hai nơi, hai cơ chế.
- **Log rất giàu:** request_logs có input/output/cached token, `predicted_cached_tokens`, `counted_cost`, `verify_cost`, độ trễ, session_id, **turn_id** (gom lượt prompt), provider/model/client, status_code. Có sẵn endpoint đối soát chi phí `/api/cost-audit/verify` và test đối soát hoá đơn FAN.
- **Test:** ~75 file test, SPEC ghi 1018 test collected — mạng lưới hồi quy dày, phần lớn gắn với từng mã lỗi B49–B95.
- **Tính năng đáng chú ý đã có:** `/api/simulate-route` (mô phỏng route — NH Router cần validate + simulate), SSE sự kiện trực tiếp, probe số dư ví theo key (`wallet_probe.fetch_key_balance`), quota/balance ở mức key, adapter riêng cho từng client (Claude Code, Cline, Codex, Hermes, Qwen…), dự báo cache trước khi gửi (CACHE_STRATEGY.md) để chọn đường rẻ.

## 2. Dấu hiệu "chắp vá" (bằng chứng cụ thể)

1. **SPEC.md là nhật ký vá lỗi:** phiên bản 2.7.77, mỗi bản là một câu chuyện sự cố (B92 restart treo 13 phút, B93 mất dấu body lỗi upstream, B94 rò socket CLOSE-WAIT làm cạn pool, B95 task stream bị bỏ rơi…). Thư mục `docs/` chứa nhiều BUG-AUDIT và báo cáo sự cố riêng.
2. **Artifact không còn source:** trong `__pycache__` có bản biên dịch của cả một phân hệ "chain" (`chain_atoms`, `chain_resolver`, `chain_retry`, `chain_steps`, `chain_repo`, `chain_admin_endpoints`, `error_signatures`, `model_features_repo`…) và test của chúng (`test_chain_*`) — nhưng **file .py tương ứng không còn trong cây source** (git vẫn clean). Tức là đã từng có một nỗ lực làm chain — rất gần khái niệm template của NH — rồi bị gỡ/bỏ dở, để lại artifact không thể đọc lại hay bảo trì.
3. **Rác ở thư mục gốc:** 5+ bản `providers.json.bak*`, 6+ bản sao sqlite kèm -shm/-wal, file `.tmp.json`, CSV usage — cấu hình được sửa tay và sao lưu tại chỗ.
4. **Hai phiên bản Python** (pyc 3.11 và 3.14) lẫn trong cùng cây; nhiều module phình to, `stream_executor.py` phải "rút gọn còn 649 dòng" để tuân một trần dòng nội bộ — vá theo triệu chứng thay vì tách lại cấu trúc.

## 3. Đối chiếu với nhu cầu của NH Router

| # | Nhu cầu backend của NH Router | Trạng thái ở bản cũ | Phán quyết |
|---|---|---|---|
| 1 | Proxy + streaming bền vững (pool kết nối, đóng stream đúng, chống treo khi client ngắt) | Có, đã tôi luyện qua B92–B95 | **GIỮ** gần như nguyên vẹn (upstream_atoms: stream_executor, stream_capacity, graceful_close, http_and_headers) |
| 2 | Chuẩn hoá giao thức Anthropic↔OpenAI, stream translators | Có (norm_atoms) | **GIỮ** |
| 3 | Adapter theo từng ứng dụng client | Có (harness_atoms, 7 adapter) | **BỎ** (chốt 20/11/2026: client định danh thuần bằng token riêng ở trang Clients UI-SPEC §15; chuẩn hóa giao thức chỉ nằm ở `norm_atoms`, không can thiệp file cấu hình cục bộ của ứng dụng client) |
| 4 | Tính chi phí, cache (đọc cache thật + dự báo), đối soát hoá đơn | Có, kèm cost_audit + verify | **GIỮ** logic, đưa vào service layer mới |
| 5 | Probe số dư ví / quota | Có ở mức **key** | **GIỮ + MỞ RỘNG** lên mức provider và gói subscription (chu kỳ lấy, biến động số dư) theo UI-SPEC §12 |
| 6 | Ghi log theo request + theo lượt, lọc, phân trang | Có schema giàu (có turn_id), có endpoint logs/stats | **GIỮ** schema làm nền, bổ sung: lớp lỗi theo từng lần thử và hành trình failover (để Logs §14 lọc theo cả hành trình) |
| 7 | SSE hoạt động trực tiếp | Có `/api/events` | **GIỮ** cơ chế, đổi payload theo UI-SPEC §17 |
| 8 | Mô phỏng route trước khi áp dụng | Có `/api/simulate-route` | **GIỮ** ý tưởng, làm lại theo mô hình template |
| 9 | Engine chạy route | Cũ: quyết định động theo chi phí/session/ưu tiên client (route_decider, cost_comparator, fallback_selector) | **LÀM LẠI** — NH dùng template = dây có thứ tự cố định theo loại request, gán theo ô client × loại; khác hẳn về mô hình |
| 10 | Cổng thuộc tính (gate) Allow/Block theo từng leg | Chỉ có kiểm tra năng lực viết cứng trong code (capability_error_policy: needs-tools, preblock) | **LÀM LẠI** thành dữ liệu khai báo trên từng leg (DESIGN §2) |
| 11 | Kịch bản lỗi riêng từng leg (chuỗi bước theo lớp lỗi) | Không có — failover là chính sách toàn cục trong code (failover_policy: xoay key, cooldown, hết tiền) | **LÀM LẠI** thành engine chạy kịch bản dạng dữ liệu; **giữ các bài học**: cooldown ngắn, nhận diện hết tiền, stream đứt không thử lại, 4xx dừng |
| 12 | Template (dây có tên, dùng chung, gán nhiều nơi) | Không có (phân hệ chain từng tồn tại đã mất source) | **LÀM MỚI** |
| 13 | Bản nháp / validate / commit có kiểm tra phiên bản + lịch sử hoàn tác | Không có — API admin sửa thẳng cấu hình đang chạy | **LÀM MỚI** |
| 14 | Catalog provider/leg/key trong DB, một nguồn sự thật | Đang chia: JSON (provider) + SQLite (client) | **LÀM LẠI** — hợp nhất vào DB; form provider/leg lưu trực tiếp vào catalog (UI-SPEC §13), chỉ phần routing mới qua bản nháp |
| 15 | Một service layer chung cho UI và agent tools (DESIGN §4) | Chưa có — chỉ có REST cho UI cũ | **LÀM MỚI** trên nền các endpoint đã có |
| 16 | Client "Assistant" nội bộ cho hộp lệnh ⌘K | Không có | **LÀM MỚI** (chỉ là một client đặc biệt chạy qua chính router) |
| 17 | Dashboard cũ (static atoms) | Có | **BỎ** — đã chốt làm UI Lit mới |

## 4. Đề xuất lộ trình viết spec backend

1. **Chốt mô hình dữ liệu trước:** provider, leg (model), key, template + leg trong template, client, ô gán (client × loại request), bản nháp + phiên bản, log request/lần thử/lượt. Đây là tài liệu "hợp đồng triển khai" còn thiếu.
2. **Spec engine chạy dây:** thứ tự duyệt, gate AND, kịch bản lỗi dạng dữ liệu (bước: thử lại/cooldown/key kế/leg kế/dừng), quy tắc từng lớp lỗi — viết từ DESIGN §2–§3 + bài học failover cũ.
3. **Danh sách module giữ nguyên** (mục 1–2, 4–8 ở trên — đã bỏ mục 3 harness_atoms) được bê sang theo kiểu bọc lại sau service layer, không sửa ruột — kèm bộ test hồi quy cũ làm lưới an toàn (đặc biệt test stream B94/B95 và đối soát chi phí).
4. **Dọn repo khi khởi tạo NH Router:** không bê .bak/tmp/CSV, không bê __pycache__, chốt một phiên bản Python.

---

*Audit thực hiện read-only ngày 20/11/2026 qua muse-bridge. Mọi phán quyết đều gắn với file/module cụ thể ở trên; các file lớn nhất mới đọc ở mức cấu trúc và phần đầu, chưa rà soát từng dòng.*

---

## 5. Phụ lục — AI Agent Review `BACKEND-PLAN.md` (20/11/2026)

### 5.1. Phạm vi và người thực hiện

Phụ lục này review độc lập bản kế hoạch Backend NH Router tại `docs/BACKEND-PLAN.md`, đối chiếu với `SPEC.md`, `docs/DESIGN.md`, `docs/design/UI-SPEC.md`, `docs/design/COMPONENTS.md` và `skills/routing-studio-agent/SKILL.md`.

> **Giới hạn quan trọng:** Repo `nh-router` hiện chưa có thư mục `app/` hoặc backend runtime. Các mục dưới đây là **lỗi thiết kế, lỗ hổng hợp đồng hoặc quyết định chưa đủ rõ để triển khai**, chưa phải lỗi đã tái hiện trên service đang chạy.

**Các agent audit** (tên theo vai trò trong phiên, kèm loại agent và ID để đối chiếu):

1. **Rà soát logic backend** — `general-purpose`, ID: `agent_2ee41dfa-7cbd-449d-a30a-a7d6f0ddecd9`.
2. **Kiểm tra bảo mật và API** — `general-purpose`, ID: `agent_8030b7eb-4f51-43c3-84ab-46dcb1382cb8`.
3. **Điều phối và tổng hợp** — ZCode main agent (`new-provider/default`) trong phiên review ngày `2026-11-20`.

Chạy lại bộ test đặc tả bằng Git Bash:

```bash
cd /d/Code/nh-router && python -m pytest -q
```

Lần review ngày `2026-11-20`: **10 test pass trong 1,87 giây**. Hai agent cũng kiểm tra các ràng buộc credential/tag bằng SQLite in-memory. Bộ test hiện tại chưa kiểm tra hành vi backend; chưa chạy upstream integration, runtime streaming hoặc benchmark production-scale.

### 5.2. Mười lỗi / rủi ro thiết kế

| Mã | Mức | Phát hiện và bằng chứng | Tác động | Hướng xử lý bắt buộc |
|---|---|---|---|---|
| `BR-01` | P1 | **Thiếu hợp đồng phân quyền control plane.** Kế hoạch công bố draft/commit/undo, catalog mutation, reveal key, logs/export và SSE nhưng chưa quy định principal hoặc quyền cho từng API/tool (`BACKEND-PLAN.md:439-442`, `584-612`). | Client proxy, browser operator và external agent có thể bị trộn quyền; `actor` audit không có nguồn tin cậy. | Tạo permission matrix deny-by-default; kiểm tra quyền trong service dùng chung; xác định draft ownership; bổ sung same-origin/CSRF cho browser và audit actor từ authenticated principal. |
| `BR-02` | P1 | **Client token vừa là bearer credential vừa bị coi là “không bí mật”.** Token lưu nguyên văn trong `clients`, log có `client_token`, API client trả full token (`BACKEND-PLAN.md:251-259`, `315-324`, `598-600`). | Lộ log/API/export là có thể gọi proxy trái phép; rotate có thể làm tăng phạm vi lộ. | Coi token là secret có thể thu hồi: lưu hash, chỉ trả token khi tạo/rotate, log `client_id`/label thay vì token, không đưa token vào snapshot/SSE/export. |
| `BR-03` | P1 | **Outbound URL chưa có trust boundary.** `base_url`, balance path và các API test/discovery/refresh đều cấu hình được, nhưng chưa có chính sách chống SSRF, redirect hoặc DNS rebinding (`BACKEND-PLAN.md:124-139`, `591-597`). | Control plane có thể bị lợi dụng để truy cập mạng nội bộ hoặc gửi credential sang origin ngoài ý muốn. | Dùng outbound policy tập trung; chặn private/link-local/loopback mặc định; kiểm tra đích sau resolve; không forward credential qua redirect khác origin; yêu cầu phê duyệt lại khi origin đổi. |
| `BR-04` | P1 | **Bí mật trong DB và endpoint reveal chưa có chính sách bảo vệ đầy đủ.** `secret_value`/`oauth_refresh_token` chưa có quy định encryption/key management; `confirmed=true` không phải authorization và TTL 30s không thu hồi dữ liệu đã trả (`BACKEND-PLAN.md:187-205`, `596-597`). | Mất DB hoặc quyền đọc DB làm lộ provider key/OAuth; agent có thể bị cấp nhầm quyền reveal. | Mã hóa authenticated encryption bằng key ngoài SQLite; reveal là endpoint privileged, non-cacheable, audited; cấm reveal OAuth token và agent access; đặc tả OAuth state/PKCE/callback/revoke. |
| `BR-05` | P1 | **⌘K “draft-only” chưa được enforce ở server.** Assistant dùng bề mặt tool có `commit`; header nội bộ mới được mô tả như marker chống đệ quy, chưa phải trust boundary (`BACKEND-PLAN.md:570-575`, `613-621`; `DESIGN.md:55-66`). | Model hoặc caller giả mạo header có thể commit/undo/reveal/thay đổi trực tiếp, trái cam kết UI. | Server cấp invocation context riêng; allowlist Assistant chỉ đọc + tạo/sửa draft/validate/simulate/diff; cấm commit/undo/reveal/direct mutation; chỉ UI principal được commit sau xác nhận. |
| `BR-06` | P1 | **Commit không bind với base version đã lưu trong draft.** `routing_drafts.base_version` tồn tại nhưng commit chỉ nêu so sánh `base_version` request với `current_version` (`BACKEND-PLAN.md:278-287`, `540-545`). | Draft tạo từ trạng thái cũ có thể gửi version hiện tại và ghi đè thay đổi mới. | Trong cùng transaction phải kiểm tra `draft.status=open`, draft owner, stored `base_version`, submitted base version, current version và draft revision; commit consume revision đã review. |
| `BR-07` | P1 | **Direct save và draft có thể ghi đè lẫn nhau.** Catalog cập nhật trực tiếp và swap snapshot; draft lại chứa `leg_overrides` rồi áp lên `legs`, nhưng chưa có entity revision/conflict rule (`BACKEND-PLAN.md:102-115`, `499-519`, `540-545`). | Sửa trực tiếp ở Providers & Keys có thể bị commit draft cũ ghi đè; trạng thái catalog mới không được phát hiện là conflict. | Bump revision cho mọi direct save liên quan hoặc lưu revision từng entity; chỉ apply changed fields; recheck precondition trong commit transaction; invalid draft khi leg bị xóa. |
| `BR-08` | P2 | **DDL cho phép credential thuộc leg và provider khác nhau.** `leg_credentials` có FK riêng tới `leg_id` và `provider_id`, không có composite constraint (`BACKEND-PLAN.md:160-164`, `187-192`). | Credential sai provider có thể bị dùng nhầm; xóa provider khác có thể cascade credential không thuộc leg tương ứng. | Bỏ `provider_id` dư thừa và suy ra qua `legs`, hoặc thêm unique `(leg_id, provider_id)` trên `legs` cùng composite FK. |
| `BR-09` | P2 | **Output gate bỏ sót `max_output_tokens` của Responses API.** Classifier chỉ đọc `max_tokens`/`max_completion_tokens` dù có `/v1/responses` (`BACKEND-PLAN.md:409-435`, `580-583`). | Request Responses yêu cầu output lớn bị coi như `0`, có thể vượt `allow_output_up_to`. | Parser theo endpoint/protocol; nhận `max_output_tokens`; phân biệt field omitted với explicit zero; dùng profile typed chung cho live và simulate. |
| `BR-10` | P1 | **Phân loại lỗi và phạm vi quota không nhất quán.** `401/403` chỉ được xử lý nếu nhận diện là insufficient funds, nhưng lỗi credential/provider khác chưa có lớp rõ; quota subscription ở provider lại đi vào action `key_exhausted` đánh dấu từng key chết (`BACKEND-PLAN.md:447-449`, `463-479`). | Có lỗi không có transition; key dùng chung bị “chết” sai hoặc không tự hồi phục sau quota reset. | Classifier ordered/exhaustive; tách `credential_failure`, `provider_quota`, `client_4xx`, `upstream_4xx`; state transition ở đúng scope; định nghĩa recovery/probe và generation check khi key bị rotate. |

### 5.3. Mười cải tiến ưu tiên trước khi viết runtime

| Mã | Cải tiến | Lý do / tiêu chí hoàn thành |
|---|---|---|
| `BI-01` | **Chuẩn hóa một typed contract cho API và agent tools.** | Dùng một schema nguồn cho backend/UI/skill; CI validate mọi ví dụ. Hiện skill dùng `template`/`type` trong khi backend dùng `template_id`/`request_type`, và script có `then` không khớp schema `rules`. |
| `BI-02` | **Đặc tả transaction-to-snapshot publication.** | Ghi DB thành công → publish snapshot đúng thứ tự version → phát SSE → ACK; nêu startup reload và recovery nếu publish thất bại, tránh snapshot mới hơn DB hoặc DB mới hơn proxy. |
| `BI-03` | **Định nghĩa undo như một commit version mới.** | Undo phải validate trên current state, allowlist field được phục hồi, không tự khôi phục credential/token; xử lý rõ deleted client/leg và direct edits sau version cũ. |
| `BI-04` | **Dùng chung evaluator cho route thật và simulate.** | Cùng classifier/gate/error runner; simulate phải hỗ trợ client slot, template preview, ordered failures và các outcome `200`, `403`, `422`, `503`, `final_error`, thay vì chỉ `200`/`5xx`. |
| `BI-05` | **Ghi accounting ở cấp attempt.** | Mỗi upstream attempt cần usage, applied pricing snapshot, provider request ID, cache facts và billing certainty; request/turn totals phải cộng retry/failover, không coi charge chưa biết là zero. |
| `BI-06` | **Chốt semantics của retry/error script.** | Định nghĩa cursor sau `next_key`, scope của retry counter, reclassify lỗi, idempotency/replay boundary và kết quả khi cạn `MAX_ATTEMPTS_PER_LEG`/`MAX_TOTAL_ATTEMPTS`. |
| `BI-07` | **Chốt cửa sổ thời gian và giá.** | Validate overlap hoặc đặt precedence; định nghĩa cửa sổ qua nửa đêm, timezone/DST, default multiplier và bảo đảm live route/simulate dùng cùng instant/rule. |
| `BI-08` | **Thiết kế log lifecycle chống hủy/shutdown.** | `GeneratorExit`/`CancelledError` vẫn finalizes request + attempts exactly once; queue có drain policy, bounded retry và shutdown flush; không giữ turn `('', '')` chung cho request chưa nhóm. |
| `BI-09` | **Đặc tả retention end-to-end.** | Purge theo cutoff 60 ngày theo batch; xóa attempts/tags phụ thuộc, session hash và dữ liệu export/backup theo policy; có metric purge lag/failure và retention riêng cho wallet/reveal/version history. |
| `BI-10` | **Hoàn thiện SSE và đo hiệu năng Logs trước khi materialize.** | SSE cần heartbeat dưới 15s, ticket ngắn hạn/single-use, bounded queue, event ID hoặc REST resync. Benchmark bộ lọc/group-by/export trên dataset 60 ngày trước khi thêm `turns_summary`; giữ query plan/index làm baseline. |

### 5.4. Ma trận kiểm thử chấp nhận tối thiểu

Trước khi bắt đầu Pha 1, cần chuyển các rủi ro trên thành test không hồi quy tối thiểu:

- stale draft commit, sửa cùng draft sau simulate/diff, direct catalog save trong lúc draft mở;
- credential mismatch giữa leg/provider và cascade khi xóa provider;
- `max_output_tokens` của Responses API, field omitted/zero và mọi request type;
- phân biệt provider quota, key exhaustion, credential `401/403`, client `4xx` và stream failure sau từng mốc response;
- không retry sau downstream response commitment; `GeneratorExit`/shutdown vẫn ghi log exactly once;
- không lộ client token/provider secret trong list, log, export, SSE, error body hoặc Assistant context;
- permission matrix cho UI, external agent, Assistant, reveal, commit và undo;
- retention cascade cho request/attempt/tag/session và reconnect/resync SSE;
- cost roll-up khi attempt bị tính tiền nhưng failover thành công;
- benchmark truy vấn Logs trên dataset tối thiểu 300.000 request (60 ngày × 5.000 request/ngày như giả định trong `BACKEND-PLAN.md:640-642`).

### 5.5. Trạng thái sau review

- **Đã xác nhận:** test đặc tả hiện tại `10/10 PASS` ngày `2026-11-20` (sẽ nâng lên `11/11 PASS` sau khi kiểm chứng các hạng mục `BR`/`BI`).
- **Đã vá trên đặc tả (`docs/BACKEND-PLAN.md` `0.2.0-plan-rev2`):** toàn bộ 10 lỗi/rủi ro thiết kế (`BR-01`..`BR-10`) và 10 cải tiến (`BI-01`..`BI-10`) đã được cập nhật đầy đủ vào `docs/BACKEND-PLAN.md` (§2.1, §3, §4, §5, §6, §7.2):
  - Riêng **`BR-02`** áp dụng phương án dung hòa với `UI-SPEC §15` & `COMPONENTS §R`: lưu `token_hash` + `token_ciphertext` + `token_masked` trong `clients`, cho phép `ui_admin` xem/sao chép tự do ở trang Clients như đặc tả, đồng thời **bỏ cột `client_token`** khỏi `request_logs`, SSE, file xuất và bề mặt Agent/Assistant.
- **Chưa triển khai:** toàn bộ `app/`, schema runtime, service layer, proxy executor và API (chờ duyệt bản `0.2.0-plan-rev2` trước khi chạy Pha 1–4).
- **Chưa verify:** upstream integration, OAuth provider thật, streaming cancellation, SSRF policy, encryption/key management và benchmark 300.000 dòng.
