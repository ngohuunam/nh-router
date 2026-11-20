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
| 3 | Adapter theo từng ứng dụng client | Có (harness_atoms, 7 adapter) | **GIỮ** |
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
3. **Danh sách module giữ nguyên** (mục 1–8 ở trên) được bê sang theo kiểu bọc lại sau service layer, không sửa ruột — kèm bộ test hồi quy cũ làm lưới an toàn (đặc biệt test stream B94/B95 và đối soát chi phí).
4. **Dọn repo khi khởi tạo NH Router:** không bê .bak/tmp/CSV, không bê __pycache__, chốt một phiên bản Python.

---

*Audit thực hiện read-only ngày 20/11/2026 qua muse-bridge. Mọi phán quyết đều gắn với file/module cụ thể ở trên; các file lớn nhất mới đọc ở mức cấu trúc và phần đầu, chưa rà soát từng dòng.*
