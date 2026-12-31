# AGENTS.md — Quy Chuẩn Làm Việc Cho AI Agents Trong `nh-router`

**Hiện hành `0.9.46` (2026-12-30).** GET `/v1/models` và `/v1beta/models` (cùng trailing slash Gemini) auth Client trước rồi lấy ordered union upstream từ provider/key usable của dây mặc định và policy enabled/valid, gồm subchain; dedup nguồn/ID, giữ aliases của Client, không fallback model leg toàn cục. Các nguồn độc lập chạy đồng thời trong deadline tổng 30 giây: bỏ source offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong khi hết hạn, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504, chỉ lỗi nội bộ bất ngờ giữ safe `502 upstream_model_listing_failed`. GET listing không dùng `_probe_slot`; POST inference/probe giữ nguyên. ID upstream không tự tạo routing leg; auth/inference/cache/retry/config/runtime giữ nguyên. Native CloudCode giữ virtual catalog riêng, hiện chưa Client-scoped; đã audit code, chưa live/OAuth/devices. Hợp đồng, lệnh copy-paste, nhận định SAI → ĐÚNG và điều kiện dừng: [SPEC §2.1](SPEC.md#21-model-discovery-theo-client-0946-2026-12-30).

**Bản trước `0.9.44` (2026-12-26).** Provider prompt replacement hỗ trợ `deduplicate: true` theo từng rule: giữ một `replace` trong toàn scope, xóa `find`/bản đích trùng; mặc định tắt, giữ hành vi thay mọi lần khi thiếu cờ. Hoạt động sau protocol translation trên bốn wire format, không sửa assistant/tool/reasoning/media và không ghi prompt vào log. Có thể làm miss prompt cache; chưa kiểm upstream live.

**Bản trước `0.9.43` (2026-12-26).** Trang Providers cho sắp xếp lại thứ tự gọi credential của từng leg bằng nút lên/xuống hoặc kéo tay nắm dọc; thêm công tắc bật/tắt cho từng API key (giữ nút Kích hoạt lại hiện có). UI cập nhật lạc quan, khóa thao tác khi đang lưu, hoàn tác và tải lại catalog khi lỗi; backend dùng chung `POST /api/legs/{leg_id}/keys/reorder` với kiểm tra quyền, danh sách credential đầy đủ và không trùng, lưu sort_order bền trong transaction. Giữ nguyên định tuyến/cache, P12 backup, cảnh báo toast và kiểm tra model/dây.

**Bản trước `0.9.42` (2026-12-25).** Clients cho phép miễn cảnh báo thiếu cấu hình theo client cho `VISION` / `IMAGE` / `VIDEO` bằng `unused_capabilities` (không xóa assignment, runtime vẫn 422); bảng Clients gọn hơn, bỏ token/24h khỏi hàng, cuộn trong vùng riêng với header và cột Client dính. Giữ nguyên P12 portable backup, quản lý cảnh báo toast, kiểm tra model/dây và backend routing/cache.

**Bản trước `0.9.19` (2026-12-22).** `L1_persistence/model_check_job_store` lưu preview/job RAM có ownership, revision, TTL, quota, idempotency và bản sao bất biến; không lưu secret hoặc dùng DB. [Hợp đồng](app/atoms/L1_persistence/model_check_job_store/ATOM.md). P02 planner live/draft và occurrence chain giữ nguyên.

**Bản trước `0.9.15` (2026-12-22).** Model đã chọn trong Routing Studio là draft override thật: diff và mô phỏng nhận model mới; **Áp dụng** cập nhật snapshot và model gửi upstream; undo khôi phục model cũ.

**Bản trước `0.9.14` (2026-12-22).** Kiểm tra model trong Leg Inspector hiển thị kết quả ngay trong panel, không phát toast trùng lặp; Routing Studio mobile giữ dock/drawer Inspector và desktop giữ cột 312px.

**Bản trước `0.9.12` (2026-12-21).** Model picker của form Leg và Routing Studio Inspector lấy danh sách từ provider API mỗi khi mở; không dựa vào model đã cấu hình local.

**Bản trước `0.9.11` (2026-12-21).** Model picker của form Leg lấy danh sách từ provider API mỗi khi mở; không dựa vào model đã cấu hình local.

**Bản trước `0.9.10` (2026-12-21).** Xóa ứng dụng Rust/Slint trong `desktop/flying-logs`; CLI `nhctl flying-logs` mở NH Logs đã cài ở `%APPDATA%\nh-logs\nh-logs.exe`, cùng đích với Tray.

**Bản trước `0.9.9` (2026-12-21).** Bỏ hai dòng gợi ý dưới switch phạm vi trong Routing Studio Inspector; giữ bố cục tab, key disclosure và hành vi hiện có của `0.9.8`.

**Bản trước `0.9.2` (2026-12-20).** [Thẻ leg trong Studio](docs/design/UI-SPEC.md#10-trang-routing-studio) hiển thị năng lực (TEXT/TOOL/VISION/IMAGE/VIDEO) bằng icon nhỏ kèm tooltip; các notice cooldown, tạm dừng, cổng chặn, lỗi cũng gom vào icon + tooltip, chỉ còn số liệu 24h dạng chữ. Không đổi API định tuyến.

**Bản trước `0.9.1` (2026-12-19).** [Routing Studio](docs/design/UI-SPEC.md#10-trang-routing-studio) dùng lane gập, tìm kiếm leg, ghim lane, lưới compact và sắp xếp qua thao tác bản nháp hiện hữu; không đổi API định tuyến. Nền tảng điều phối Client `0.9.0` bên dưới vẫn là hiện hành.

**Phiên bản hiện hành `0.8.38` (2026-12-16).** [HTTP403 client_not_allowed theo Error Script](docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md): bảng `4xx` hoặc custom rule quyết định hành động trước SSE trên direct/buffered mới/cũ; bỏ ép `next_leg` và không tự phạt credential. Preset `standard` dừng với403. Giữ guard terminal, giới hạn và chốt sau commit.

**Bản trước `0.8.37` (2026-12-16).** [Gateway concurrency theo Error Script](docs/investigations/cases/INV-20261216-006-dudu-concurrency-script-stop.md): nhận chính xác `gateway_concurrency_limit` là relay 502 để nhóm `5xx` hoặc custom rule quyết định hành động trước commit. Không thêm retry/chuyển tuyến ẩn; giữ guard unknown, ưu tiên denial, cache identity và giới hạn hiện hữu.

**Bản trước `0.8.36` (2026-12-16).** [Trần byte bộ đệm](docs/investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md): tăng mặc định từ 8 MiB lên 256 MiB (`268435456` byte), dùng chung `DEFAULT_BUFFER_MAX_BYTES` cho hồ sơ stream, nhánh legacy và xem trước. Giữ giới hạn tường minh, cách cộng byte qua các lần thử, Error Script, guard, cache identity và ranh giới commit.

**Bản trước `0.8.35` (2026-12-16).** [SSE HTTP/2 theo Error Script](docs/investigations/cases/INV-20261216-002-cflai-http2-script-stop.md): nhận chính xác `upstream_http2_stream_error` là relay 502 trước commit; bảng `5xx` và custom rule quyết định hành động. Giữ guard unknown, ưu tiên denial, cache identity, ngân sách và chốt sau commit.

**Bản trước `0.8.34` (2026-12-16).** [HTTP 404/405 theo kịch bản đã lưu](docs/investigations/cases/INV-20261216-001-cflai-404-next-leg.md): xóa classifier ép `next_leg`; nhóm `4xx` và custom rules quyết định hành động trong direct/buffered mới/cũ. Preset `standard` là `stop`; cấu hình retry/next_key được thực thi. Không thêm chính sách định tuyến ẩn ngoài bảng kịch bản. Giữ giới hạn và ranh giới commit hiện hữu.

**Bản trước `0.8.33` (2026-12-16).** Hoàn thiện bước 4 [replay fallback](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md): khi hạ cấp cũng bị từ chối, `ReplayRoute.context()` trả mã lỗi của lần kiểm tra hạ cấp; ca vừa thiếu ciphertext vừa thiếu kết quả công cụ giữ `invalid_tool_history`, vẫn 400 và 0 lần gửi. Thêm test riêng cho `replay_store`. Giữ nguyên mặc định, gate, issuer và telemetry.

**Bản trước `0.8.32` (2026-12-16).** [Replay thất bại thì hạ cấp cold-resume](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md) — khi bản replay độc lập bị từ chối vì reasoning thiếu ciphertext, client trong `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` được dựng lại bản cold-resume (bỏ item reasoning đó) thay vì chết `400 replay_blocked`; mặc định tắt (`fallback=()`), kèm telemetry `NH_REPLAY_DEGRADED` severity `WARNING`. Biến cold-resume `NH_RESPONSES_COLD_RESUME_CLIENTS` nay độc lập với biến replay (giá trị tường minh thắng, vắng mặt giữ tiền lệ cũ). Tách `AttemptStore` sang atom mới `L3_protocol_bridge/replay_store` để giữ trần B1; `replay_route` vẫn re-export.

**Bản trước `0.8.31` (2026-12-16).** [BUG-06 bổ sung](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) truyền `terminal_error` qua `classify_and_record_turn_failure`/`stream_sse_consumer` để SSE giữa stream có mã `session_turn_limit_exceeded` ghi đúng lượt reactive.

**Bản trước `0.8.29` (2026-12-15).** [BUG-10](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-10) giữ `504` timeout của lần gửi thật cuối khi đuôi chỉ còn `gate_blocked` trong `upstream_http_executor`; lần gửi mới thắng kết quả mới, chưa gửi vẫn `503 gate_blocked_all`.

**Bản trước `0.8.28` (2026-12-15).** [BUG-09](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-09) sắp lại phần còn lại theo `model_id` khớp sau nhóm alias trong `routing_candidate_picker`; alias → model khớp → fallback, mỗi lần xuất hiện chỉ thuộc một nhóm.

**Bản trước `0.8.27` (2026-12-15).** [BUG-08](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-08) truyền `evidence` đã khử bí mật và không cắt 2000 cho `match_custom_error_rule`/`step_error_script`; matcher tự giữ cửa sổ 4096, log/trace vẫn tối đa 2000.

**Bản trước `0.8.26` (2026-12-15).** [BUG-07](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-07) tính cooldown/`Retry-After` từ lúc nhận `429` thay vì từ đầu request; upstream chậm không còn ghi hạn cooldown ở quá khứ.

**Bản trước `0.8.25` (2026-12-15).** [Logs SSE trực tiếp](docs/backend/sse-payload-full-row-guide.md) render hàng từ payload `request_logged` đầy đủ; API chỉ dùng để resync, kết nối lại và đối soát định kỳ 60 giây.

**Bản trước `0.8.24` (2026-12-15).** [BUG-06](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) nhận mã `session_turn_limit_exceeded` trong SSE Responses trước commit theo phạm vi và Error Script hiện có; mã mâu thuẫn hoặc trích dẫn không kích hoạt. Không phạt key.

**Bản trước `0.8.23` (2026-12-15).** [BUG-05](docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-05) giữ kết luận quota subscription trên HTTP 403 có mã có cấu trúc nhất quán; 401 mơ hồ và 403 từ chối vẫn dừng.

**Bản trước `0.8.22` (2026-12-15).** [BUG-04](docs/backend/ROUTING-FIX-STATUS-0.8.15.md) bỏ qua các leg anh em của provider vừa hết hạn mức đăng ký trong cùng request; key không bị phạt.

**Bản trước `0.8.21` (2026-12-15).** [Chi tiết request trong Logs](docs/design/UI-SPEC.md#14-trang-logs) tách các lượt bỏ qua trước khi gửi khỏi danh sách lần thử.

**Kế hoạch đã triển khai ở `0.8.32`.** [Replay thất bại thì hạ cấp cold-resume](docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md) — mặc định tắt, kèm bằng chứng DB, vị trí code và checklist. Tên tệp giữ mốc lịch sử `0.8.21` (`0.8.21`/`0.8.22` đã dùng).

**Bản trước `0.8.20` (2026-12-15).** [BUG-03](docs/backend/ROUTING-FIX-STATUS-0.8.15.md) chỉ giữ lượt dự phòng cho tuyến đi tới được khi provider đứng trước bị tạm nghỉ.

**Bản trước `0.8.19` (2026-12-15).** [BUG-01](docs/backend/ROUTING-FIX-STATUS-0.8.15.md) kiểm lại hạn mức provider và key đích trước mỗi lần gửi lại sau backoff.

**Bản trước `0.8.18` (2026-12-15).** [BUG-02](docs/backend/ROUTING-FIX-STATUS-0.8.15.md) giữ đúng issuer của lịch sử Responses khi key đầu khả dụng trở lại.

**Bản trước `0.8.17` (2026-12-15).** [Xóa UA Provider và ưu tiên Hook](CHANGELOG.md#0817--2026-12-15). Override trống giữ UA client.

**Bản trước `0.8.16` (2026-12-15).** [Quá tải xác thực HTTP 503](docs/investigations/cases/INV-20261215-002-dsh-auth-overloaded.md) đi theo Error Script 5xx trước commit.

**Bản trước `0.8.15` (2026-12-14).** [Tiếp tục phiên DSH bị gián đoạn](docs/investigations/cases/INV-20261214-011-dsh-summary.md).

**Audit điều phối `0.8.15` (2026-12-15).** [10 lỗi và bằng chứng](docs/BUG-AUDIT-0.8.15.md) · [Kế hoạch sửa từng phiên, trạng thái và prompt mở phiên](docs/backend/ROUTING-FIX-PLAN-0.8.15.md) · [Bộ tái hiện ngoại tuyến](docs/backend/ROUTING-REPRO-0.8.15.md).

**Bản trước `0.8.14` (2026-12-14).** [Khôi phục phiên ZCode](docs/investigations/cases/INV-20261214-008-zcode-issuer.md) khi tuyến đầu đang tắt.

**Bản trước `0.8.13` (2026-12-14).** [Lịch sử Responses](docs/backend/HISTORY-TURN-POOL.md) chỉ đo số lượt tại đầu vào và trước mỗi lần gửi. Giữ nguyên giới hạn `turn` và `session`.

**Bản trước `0.8.12` (2026-12-14).** [Phục hồi DSH](docs/investigations/cases/INV-20261214-004-dsh-replay.md) giữ issuer cho ciphertext, tách 429 tạm dừng và không gửi lại sau commit.

**Bản trước `0.8.11` (2026-12-14).** P11 gom cấu hình stream về Clients → Bảo vệ phiên. Form Provider chỉ hiển thị thông tin cũ và liên kết sang Clients. [Ghi chú phát hành](CHANGELOG.md#0811--2026-12-14).

**Bản trước `0.8.10` (2026-12-14).** P10 đồng bộ REST và CLI cho hồ sơ stream, hiển thị giới hạn từng tuyến và cảnh báo khi lưu cấu hình Provider cũ. [Ghi chú phát hành](CHANGELOG.md#0810--2026-12-14).

**Bản trước `0.8.9` (2026-12-14).** P09 thêm xem trước, chuyển đổi và hoàn tác hồ sơ `stream` bằng `nhctl client continuity`. [Ghi chú phát hành](CHANGELOG.md#089--2026-12-14).

**Bản trước `0.8.8` (2026-12-14).** P08 xử lý lỗi sau heartbeat qua SSE và dừng thử lại khi client ngắt kết nối. Log phân biệt hết thời gian, chạm giới hạn byte, hết lượt gửi và lệnh dừng của Error Script. [Ghi chú phát hành](CHANGELOG.md#088--2026-12-14).

**Bản trước `0.8.7` (2026-12-14).** P07 tích hợp hồ sơ Bảo vệ phiên mới vào bridge. Router giữ nguyên chế độ trả stream khi chuyển tuyến và dùng chung ngân sách của request. Cấu hình cũ vẫn giữ hiệu lực. [Ghi chú phát hành](CHANGELOG.md#087--2026-12-14).

**Bản trước `0.8.6` (2026-12-14).** P06 thêm nhánh xử lý lỗi theo Error Script cho hồ sơ mới. Nhánh này dừng khi gặp `401` chưa rõ nguyên nhân. Bridge vẫn dùng cơ chế cũ cho đến khi tích hợp hồ sơ ở P07. [Ghi chú phát hành](CHANGELOG.md#086--2026-12-14).

**Bản trước `0.8.5` (2026-12-14).** Thêm `cache_hit_guard` qua Studio hoặc CLI để tạm bỏ qua leg có tỷ lệ cache hit thấp cho từng client. Hook chỉ áp dụng cho leg kế tiếp sau khi mở rộng dây con. [Hợp đồng](docs/backend/CACHE-HIT-GUARD.md), [ghi chú phát hành](CHANGELOG.md#085--2026-12-14).

**Bản trước `0.8.4` (2026-12-13).** Provider bật bộ đệm mặc định dùng 240 giây. UI/CLI/API hỗ trợ `extra.buffered_stream_max_duration_s` từ 1 đến 3600 giây. Wire tách `buffer_time_limit` khỏi timeout upstream. [Hợp đồng](docs/backend/STREAM-RECOVERY.md), [ghi chú phát hành](CHANGELOG.md#084--2026-12-13).

**Bản trước `0.8.3` (2026-12-13).** Session Continuity đếm mỗi lần gửi tại `client.send`, tách retry cùng cặp khỏi chuyển tuyến và giữ lượt dự phòng khi đủ ngân sách. Cấu hình theo client qua `nhctl client continuity`, REST API hoặc trang Clients. [Hợp đồng](docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](CHANGELOG.md#083--2026-12-13).

**Bản trước `0.8.0` (2026-12-13).** Bổ sung session continuity và adaptive failover với ngân sách request monotonic, heartbeat và chọn domain dự phòng. [Hợp đồng và hồ sơ kiểm chứng/rollout](docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](CHANGELOG.md#080--2026-12-13).

**Bản vá trước `0.7.16` (2026-12-13).** Tray mở trực tiếp `%APPDATA%\nh-logs\nh-logs.exe`. CLI giữ nguyên. [Ghi chú thay đổi](CHANGELOG.md#0716--2026-12-13).

**Bản vá trước `0.7.15` (2026-12-11):** Toggle buffered stream recovery theo Provider, mặc định tắt; persist strict boolean qua UI, CLI/API, chỉ bật theo provider của candidate stream đầu tiên đủ điều kiện. Policy quản trị khớp được ưu tiên; buffered giữ nội dung đến completion và có trade-off latency/chi phí. [Hợp đồng](docs/backend/STREAM-RECOVERY.md), [UI](docs/design/UI-SPEC.md), [kiểm chứng](CHANGELOG.md#0715--2026-12-11).

**Bản vá trước `0.7.14` (2026-12-11):** Thêm telemetry VISION zero-content inbound/trước-sau translation, ảnh lịch sử/tool output, bytes/dimensions và ngân sách context. Heuristic 256 token/ảnh và scenario 85/170 chỉ tham chiếu; giữ unknown/partial, không đổi payload/gate/cache. [Hợp đồng](docs/backend/VISION-REQUEST-TELEMETRY.md), [kiểm chứng](CHANGELOG.md#0714--2026-12-11).

**Bản vá trước `0.7.13` (2026-12-07):** Hook `time_lock` hỗ trợ `allow` / `block`, nhiều khoảng giờ và đảo kết quả ngoài giờ. Khóa chỉ gắn leg kế tiếp sau mở rộng dây con; chặn thì bỏ qua leg đó, không phạt key. Giữ UA/header cộng dồn. [Hợp đồng](docs/backend/TIME-LOCK-HOOK-SPEC.md), [kết quả kiểm chứng](CHANGELOG.md#0713--2026-12-07).

**Bản vá trước `0.7.12` (2026-12-07):** Inspector Hook phân biệt cuối template với cuối chuỗi mở rộng: ghi chú thông tin nêu rõ hook cuối dây con vẫn có thể áp dụng cho leg tiếp theo trong dây cha; không tự khuyên di chuyển hook. Thêm regression UI/backend, giữ nguyên backend/schema/API. [Kết quả và giới hạn kiểm chứng](CHANGELOG.md#0712--2026-12-07).

**Bản vá trước `0.7.11` (2026-12-07):** Studio có menu `+ Hook` chỉ gồm `override_ua` / `set_headers`; thêm cuối dây bất kể lựa chọn hiện tại, chọn Inspector và dùng kéo thả / trái-phải để đổi vị trí trong dây hỗn hợp. Inspector giải thích phạm vi cộng dồn xuống các leg phía sau, giá trị trùng bị hook sau ghi đè và cảnh báo hook cuối dây chưa có leg phía sau. Không đổi backend/schema/API; [UI-SPEC §10](docs/design/UI-SPEC.md#10-trang-routing-studio), [kết quả và giới hạn kiểm chứng](CHANGELOG.md#0711--2026-12-07).

**Bản vá trước `0.7.10` (2026-12-07):** Hợp nhất stream recovery `0.7.9` và ba branch Dependabot vào `main`; Web tooling dùng Vite `^7.3.7`, Vitest `^5.1.1`, yêu cầu Node.js `^22.12.0 || ^24.0.0 || >=26.0.0` (khuyến nghị Node 24 LTS; không dùng Node 23/25). Kết quả tích hợp và giới hạn kiểm chứng tại [CHANGELOG](CHANGELOG.md#0710--2026-12-07).

**Bản vá trước `0.7.9` (2026-12-07):** Pre-byte live SSE phân loại status từ field có cấu trúc `code/type/status_code/status/http_status`, giữ extractor fallback; chuỗi JSON lỗi nhúng trong message không đổi `upstream_error` 502 thành 400. Shared classifier post-commit/buffered giữ denial precedence. [Hợp đồng và kiểm chứng](docs/backend/STREAM-RECOVERY.md#7-chốt-commit-079-2026-12-07); chưa rollout/live verify.

**Bản vá trước `0.7.8` (2026-12-07):** `INV-20261207-001`: shared terminal classifier nhận đúng `error.code == upstream_stream_read_error` sau các guard auth/quota/policy/invalid. Live tap/replay đã commit phát một `server_error`/502 với cause/upstream_code, không retry; buffered opt-in đủ điều kiện được retry cùng key/leg trong budget hiện có. Giữ cache identity, warnings và mặc định live; xem [hợp đồng và kiểm chứng](docs/backend/STREAM-RECOVERY.md). Chưa rollout hoặc kiểm chứng live.

**Bản vá trước `0.7.7` (2026-12-06):** Terminal lỗi live SSE chuẩn hóa và buffered recovery opt-in có giới hạn tại router; live mặc định, giữ cache identity. Xem [hợp đồng, cấu hình và bằng chứng](docs/backend/STREAM-RECOVERY.md). Không sửa Harness hoặc catalog/DB live, không restart/reload process phục vụ.

**Bản vá trước `0.7.6` (2026-12-03):** Vá audit: JSON Chat chuẩn tương thích SDK chưa có `chat_response_envelope`; telemetry chỉ lưu loại event trong tập hữu hạn (giá trị lạ thành `unknown`) và luôn dùng context/collector sở hữu shield.

**Bản vá trước `0.7.5` (2026-12-03):** Telemetry zero-content `NH_STREAM_PRECOMMIT_COMMITTED` cho `PreCommitSseShield` (`commit_reason`/byte/frame/loại event, đủ 2 tap mode); tách `finalize_post_byte_stream_outcome` sang atom `L3/stream_post_byte_outcome`. Không đổi payload/SSE/cache. Xem [taxonomy log](docs/backend/LOGGING-SPEC.md#33-taxonomy-mã-sự-kiện-nội-bộ-nh-router-nh_).

**Bản vá trước `0.7.4` (2026-12-03):** Nhánh JSON gateway opt-in `chat_response_envelope=data`, mặc định tắt; giữ chuẩn Chat/SSE và usage/cache. Xem [ghi chú bản vá](docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

**Bản vá trước `0.7.3` (2026-12-03):** Native title/footer lấy version Cargo, bổ sung guard chống lệch version. Kiểm chứng cuối và giới hạn H-01..H-04 tại [audit §10](docs/BUG-AUDIT-0.7.1.md). Phiên 0.7.2 bên dưới là lịch sử.

**Bản vá trước `0.7.2` (2026-12-03):** Bản vá FL-AUD-01..05; kết quả RED/GREEN và kiểm chứng hiện hành tại [audit 0.7.1](docs/BUG-AUDIT-0.7.1.md). Đồng bộ backend, native và UI artifact `0.7.2`.

**Baseline `0.7.1` (2026-12-03):** Log nổi Rust + Slint và SSE read model schema v1 sau commit; launcher CLI/tray theo endpoint, không truyền secret qua argv. Xem [đặc tả live](docs/design/FLYING-LOGS-LIVE-RUST-SPEC.md). Web UI consumer chưa chuyển trong milestone này.

**Baseline `0.7.0` (2026-12-03):** Thêm cửa sổ log nổi Windows, 3 tab Req/Prompt/Session, 5/15 dòng, toggle Always on top; CLI `nhctl flying-logs` + menu Tray. Thêm 4 atoms L4a_cli; version/UI artifact đồng bộ 0.7.0. Đặc tả: [FLYING-LOGS-SPEC](docs/design/FLYING-LOGS-SPEC.md).

**Bản vá trước `0.6.2` (2026-12-02):** Sửa ba lỗi review bổ sung: CloudCode encoding không được hỗ trợ, argument launcher Windows và snapshot-only Codex refresh. Kiểm chứng được ghi riêng ở [hồ sơ audit §10](docs/BUG-AUDIT-0.6.0.md#10-kết-quả-vá-bổ-sung-062); không dùng số liệu full-suite `0.6.1` thay cho kết quả bản vá này.

**Bản vá `0.6.1` (2026-12-02):** Bản vá AGY-AUD-01..15; backend + integration + E2E + design spec `1,299 passed` (`1` deselected `B10`), UI `213/213` Vitest PASS và production build `0.6.1`. Bằng chứng từng mục tại [BUG-AUDIT-0.6.0](docs/BUG-AUDIT-0.6.0.md).

**Baseline `0.6.0` (2026-12-02):** Hoàn tất Antigravity BYOM (`P0–P5`, `146` Micro-Atoms): hỗ trợ CloudCode/Gemini BYOM proxy, `--unlock-orchestrator`, JSONC non-destructive surface sync (`nhctl antigravity sync|status|unsync`), ChatGPT Codex OAuth (`nhctl oauth chatgpt ...`), Local LLM auto-detect (`nhctl catalog detect-local`, `auth_optional`), và Web UI `<nh-antigravity-sync-card>` + Providers BYOM/Local/Codex (`208/208` Vitest PASS, rebuild `ui/dist/` `0.6.0`).

**Audit baseline `0.6.0` (2026-12-02; xem kết quả vá `0.6.1` trong hồ sơ):** Xem [BUG-AUDIT-0.6.0 — bàn giao 15 lỗi (4 P1, 11 P2)](docs/BUG-AUDIT-0.6.0.md) của commit `6db2bce`; tài liệu có vị trí code, trigger, bằng chứng, hướng sửa và regression cần bổ sung. Agent sửa phải xác nhận lại trên HEAD hiện tại và cập nhật trạng thái từng mục theo kết quả kiểm chứng.

**Bản vá trước `0.5.22` (2026-12-02):** Khắc phục 3 hạng mục từ `INV-20261202-001`: hỗ trợ `reasoning_details` & `provider_metadata` trong `protocol-bridge` (`openai_chat.py`, `stream_openai.py`), thêm cấu hình `supports_chat_tools_with_reasoning` vào form Provider/Leg trên Web UI, và sửa `L3/stream_live_sse` tách `attempt.latency_ms`/`duration_s` khỏi tổng latency khi failover. Đồng bộ phiên bản và rebuild `ui/dist/` `0.5.22`.

**Bản vá trước `0.5.21` (2026-12-01):** UI dùng artifact `@nh/ui` + `@nh/router-ui` `0.1.0` từ `<nh-ui>`; component cũ là compatibility entry. Router sở hữu HTTP/SSE, draft, user storage và adapter collapse/preset. Thư viện đang ở giai đoạn pilot; xem `docs/design/UI-LIBRARY-MIGRATION.md`.


**Bản vá trước `0.5.20` (2026-11-29):** Tách `404`/`405` (lỗi endpoint/method/model của leg/provider) sang `next_leg` không phạt key (`error_script_classifier`) và sửa `wire_trace_recorder.classify_error_stage()` không lấy `gate_reason` của attempt `gate_blocked` trước đó gán nhầm `upstream_turn_limit` cho `upstream_call` `4xx` (`INV-20261129-002`). Đồng bộ phiên bản và rebuild `ui/dist/` `0.5.20`.

**Bản vá trước `0.5.19` (2026-11-29):** Studio Inspector mặc định trống khi chưa có lựa chọn đã lưu; khôi phục leg/lane/hook/sub-chain theo từng user trong trình duyệt, loại bỏ lựa chọn không còn hợp lệ và ưu tiên leg điều hướng tường minh. Bổ sung 12 test hồi quy; đồng bộ phiên bản và rebuild UI `0.5.19`.

**Bản vá trước `0.5.18` (2026-11-29):** vá 3 lỗi `INV-20261129-001`: tách `dns_resolution_failed` khỏi `ssrf_blocked` (giữ fail-closed + Cache-Safe `retry(1)` + `upstream_dns` + `skip_streak`), bọc `prepare_pinned_target()` bằng `anyio.to_thread.run_sync`, và đo `t0` trước DNS resolve; `57/57` atom tests L0/L2/L3 PASS + rebuild `ui/dist/` `0.5.18`.

**Bản vá trước `0.5.17` (2026-11-29):** sửa modal User giật/chớp: chờ render form trước `show()` và giữ body trong animation đóng; thêm 2 test hồi quy ở `app.test.ts`. UI build `0.5.17`.

**Bản vá trước `0.5.16` (2026-11-29):** sửa 4 lỗi audit Workspace: đồng bộ active user giữa tab, URL Logs sau đổi user, mặc định collapse cho user mới và cleanup ownership khi CLI xóa client. Các số liệu `0.5.15` bên dưới là baseline trước bản vá.

> **Nạp tự động cho mọi AI Coding Agent** (Claude Code, Cursor, Cline, Codex, Antigravity, Hermes...).  
> **Triết lý lõi:** Router chỉ định tuyến, dịch giao thức 4×4 (`protocol-bridge 1.0.0`) và ghi log siêu dữ liệu (không quản lý hay cắt xén context). **CLI `nhctl` là bề mặt chính (Agent-First); Web UI (`ui/dist/`) & REST API là bề mặt phụ.**

---

## 0. Quy Tắc Bắt Buộc Nâng Phiên Bản Khi Sửa Code (MANDATORY VERSION BUMP RULE)

> **BẤT DI BẤT DỊCH — ÁP DỤNG CHO MỌI PHIÊN SỬA MÃ NGUỒN TRONG `nh-router`:**
>
> **Bất kỳ chỉnh sửa nào chạm vào mã nguồn** (`app/**`, `ui/src/**`, `scripts/**`, `pyproject.toml`, `ui/package.json` — kể cả sửa 1 dòng bug fix hay tinh chỉnh nhỏ ở UI / System Tray; trừ phiên **chỉ** sửa tài liệu `*.md`) **BẮT BUỘC phải nâng số phiên bản (`SemVer`: mặc định tăng patch `X.Y.(Z+1)`, ví dụ `0.3.0` → `0.3.1`; tăng minor khi thêm nhóm tính năng lớn) ngay trước khi kết thúc phiên hoặc commit.**

1. **Chuỗi Nguồn Sự Thật Version Phải Đồng Bộ 100% (Single Source of Truth):**
   - `app/__init__.py`: `__version__ = "X.Y.Z"` (`app/config.py` đọc trực tiếp `app.__version__` cho cả `version` và `frontend_version` — cấm hardcode rời).
   - `pyproject.toml`: `version = "X.Y.Z"`.
   - `ui/package.json`: `"version": "X.Y.Z"` (`ui/vite.config.ts` nhúng biến `__NH_UI_VERSION__` vào `UI_VERSION` trong `ui/src/main.ts`).
   - Tài liệu đồng bộ: `SPEC.md` (`**Phiên bản:** \`X.Y.Z\``), `CHANGELOG.md` (`## [X.Y.Z]`), `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`.
2. **Bắt Buộc Rebuild & Kiểm Chứng Hiển Thị:**
   - Sau khi đổi `ui/package.json` hoặc bất kỳ file nào trong `ui/src/`, **BẮT BUỘC chạy `cd ui && npm run build`** để `ui/dist/` nhúng đúng `UI_VERSION` mới.
   - Version mới **phải hiển thị rõ ràng** để người dùng biết mình đang chạy bản mới hay bản cũ:
     - **System Tray:** dòng `status_title` (`NH Router vX.Y.Z — ...`), dòng `Phiên bản:` trong menu (cảnh báo `Server v... ≠ Tray v...` nếu lệch), tiêu đề + footer hộp thoại Cấu hình, và thông báo `Doctor`.
     - **Web UI:** badge `.nh-version-badge` trên topbar (`vX.Y.Z · rN`, `document.title`, hoặc badge `warning` `BE v... ≠ UI v...` nếu `/health` và bundle `ui/dist/` lệch nhau).
   - Bắt buộc chạy `tests/test_design_spec.py` (có `test_version_single_source_of_truth_synced`) để xác nhận toàn repo khớp version.

---

## 0.1. Nguyên Tắc Bất Biến — Prompt Cache Safety Là Ưu Tiên Số 1 (CACHE-SAFE PRIORITY #1)

> **BẤT DI BẤT DỊCH — ÁP DỤNG CHO MỌI THIẾT KẾ ROUTING, FAILOVER, RETRY & ADAPTIVE RESILIENCE TRONG `nh-router`:**
>
> **Giữ bám dính cặp `(leg_id, cred_id)` để bảo toàn Prompt Cache (`78–99%` cache hit rate) và tính toàn vẹn `encrypted_content` của OpenAI Responses là ưu tiên số 1.**

- **CẤM:** Xoay/hạ ưu tiên key hoặc nhảy leg sớm sau `1–2` lỗi đơn lẻ (ví dụ soft key demotion sau 1 lần rớt stream), round-robin key khi chưa có sự cố hệ thống, hoặc biến đổi payload làm gãy tiền tố Prompt Cache.
- **BẮT BUỘC:**
  - Khi lỗi tiền-byte nhất thời (`5xx` / upstream relay pool mismatch), luôn ưu tiên **retry trên cùng key** (`standard["5xx"] = [retry(1), next_leg]`) trước khi đổi key/leg.
  - Chỉ cooldown/cô lập key khi gặp **lỗi hệ thống lặp lại** (`>= 3` lần rớt trong cửa sổ trượt `900s`, progressive backoff `45s -> 90s -> 180s`), lỗi `429` / `dead` key tường minh, hoặc chạm ngưỡng `turn_limit` đã cấu hình.
  - Phản ứng thích ứng ưu tiên **vô hình với cache** (Pre-Commit SSE Shield giữ `keepalive`/prelude trước byte đầu; không xóa lịch sử rớt long-stream khi gặp tool call `< 60s` thành công).

---

## 0.2. Quy Tắc Bắt Buộc Khi Điều Tra Request, Warning & Sự Cố Live (MANDATORY REQUEST INVESTIGATION RULE)

> **BẤT DI BẤT DỊCH — ÁP DỤNG KHI NGƯỜI DÙNG ĐƯA `req-...`, `TXTreq-...`, `RL <id>`, `trc-...`, CẢNH BÁO `⚠ Wire` / `stream_drift`, SỤT PROMPT CACHE HOẶC LỖI `4xx`/`5xx`/`499`:**
>
> **1. `IR-01` (Cấm Ignore Mù Quáng):** Tuyệt đối **CẤM** thêm SSE event type, warning code hoặc error pattern vào danh sách bỏ qua im lặng (`<protocol-bridge>\src\protocol_bridge\stream_responses.py`, `L3/stream_precommit_shield`, `L3/log_event_codec`) chỉ vì thấy `200 OK` và `NH_WIRE_TRACE ok = true` trên 1 request đơn lẻ.
>
> **2. `IR-02` (Bắt Buộc Đối Chiếu Chuỗi Lân Cận):** Phải truy vấn tối thiểu `±5..10` requests liền kề trong cùng `session_id` và cùng `leg_id` để đo `cached_tokens / input_tokens`, `prefix_hash`, `latency_ms`, `provider_request_id` và vị trí chèn sự kiện trong timeline SSE.
>
> **3. `IR-03` (Kiểm Tra Cả `tap_mode = False` Lẫn `tap_mode = True`):** Phải kiểm chứng tác động của frame/lỗi lên cả nhánh tái phát (`StreamEmitter`) lẫn nhánh `tap_passthrough` (`BaseStreamTranslator.feed_sse_line`), `PreCommitSseShield` và `StreamWireObserver` (`sequence_number`).
>
> **4. `IR-04` (Chỉ Đọc & Zero-Secret):** Mở SQLite bằng URI `?mode=ro` (`uri=True`) hoặc dùng `nhctl --json logs ...`; cấm ghi DB live; cấm giải mã secret.
>
> **5. `IR-05` (Tra Ngược Trước, Lưu Hồ Sơ Sau):** Đầu phiên quét `.\docs\investigations\INDEX.md` + `SPEC.md`; cuối phiên có phát hiện/kết luận mới bắt buộc lưu hồ sơ tại `.\docs\investigations\cases\INV-YYYYMMDD-NNN-<slug>.md` (đủ 9 mục, có `Nhận định SAI → Sự thật ĐÚNG`, `Điều kiện dừng`, `Chưa làm / Chưa verify`) và cập nhật `INDEX.md`.

---

<!-- graphify-rules-start (managed by `graphify init`) -->
## Use Graphify before grep

This repository is indexed by Graphify: a code graph over its call, dependency, and test structure, exposed through a connected Graphify MCP server. Before reaching for grep or reading files, use the Graphify tools your MCP client lists (their exact names and descriptions are in the server's tool list) for what the graph knows and a text search does not:

- find where a symbol, function, or class is defined (instead of grepping for it)
- understand how something works, or where a behavior is handled
- find who calls a function, or what it calls
- see what a change affects (its blast radius) and which tests cover it
- map a file's dependencies and dependents

Fall back to grep or file reads only for what the graph does not model: literal string or comment matches, non-indexed files, or reading a file you have already located. If no Graphify tools are listed, check the MCP server connection.
<!-- graphify-rules-end -->

---

## 1. Tài liệu nguồn sự thật (đọc trước khi viết/sửa code)

| Nhóm | Tài liệu | Vai trò & Khi nào đọc | Đường dẫn tuyệt đối |
|---|---|---|---|
| **Backend (Bắt đầu phiên)** | **Bắt đầu phiên Backend (`"dev be tiếp"`)** | Bảng tiến độ **`130/130` Atom Folders `APPROVED`** (`2026-11-29`, `87` lõi + `4` System Tray + `8` Logging `v0.4.0` + `1` Wire Trace `v0.3.7` + `2` Turn Limit `v0.4.0` + `12` atoms `v0.4.8` + `error_script_custom_rules` #115 + `4` atoms Logs Filter `v0.5.0` + `5` atoms Limit Usage & Sessions `v0.5.1` + `2` atoms Stream Shield & Health Guard `v0.5.3` + `1` atom Adaptive Proxy Path `v0.5.9` + `1` atom Inbound History Turns `v0.5.10` + `2` atoms UI Users Workspace `v0.5.15`), lệnh quét 1-hop `ATOM.md`, bẫy `RC01–RC12` & FE | `.\app\AGENTS.md` |
| **Backend (Kế hoạch)** | Kế hoạch tái thiết Greenfield (`v0.3.0`) | Lộ trình 7 Pha (`33` gốc → `86` atoms sạch), `22` tool parity, khóa 9 điểm FE `ui/dist/`, `protocol-bridge 1.0.0` | `.\docs\BACKEND-REBUILD-PLAN.md` |
| **Backend (Guide)** | Hướng dẫn phát triển Atom (`ATOM-DEV-GUIDE`) | Template `ATOM.md`, header `[ATOM]` 4 dòng, `B1–B10`, DDL 16 bảng, cẩm nang `protocol-bridge` | `.\docs\backend\ATOM-DEV-GUIDE.md` |
| **Báo cáo tổng kết** | Báo cáo Build `M0–M6` + Audit `R1–R2` & Kinh nghiệm | Chi tiết `M0–M6`, `M7 R1–R2` (`20` bugs + `24` improvements), `R3–R5` để ngỏ & bài học thực chiến | `.\docs\backend\BUILD-AND-5-ROUND-AUDIT-REPORT.md` |
| **Backend (Logging Spec)** | Đặc tả Hệ thống Ghi Log Khoa học (`v0.4.0`, mở rộng Filter `v0.5.0`, **`APPROVED / IMPLEMENTED`**) | Thiết kế correlation `contextvars`, taxonomy sự kiện, tích hợp `protocol-bridge`, Adaptive Zero-Content & redaction, SQLite WAL + truy vấn `nhctl` & HTTP (`/api/logs/facets`, streaming export, unified filters) | `.\docs\backend\LOGGING-SPEC.md` |
| **Backend (Turn Limit Spec)** | Đặc tả Giới Hạn Lượt Theo Prompt 3 Cấp (`v0.4.0`, **`APPROVED / IMPLEMENTED`**, mở rộng `v0.4.8`) | Đếm lượt `2xx` theo `(session_id, turn_id)` hoặc `session_id` (`turn_limit_scope`), 3 cấp `Provider`/`Leg`/`Credential`, per-leg `error_script["turn_limit"]`, RAM LRU + SQLite hydration, Reactive failover không cooldown | `.\docs\backend\TURN-LIMIT-SPEC.md` |
| **Provider & Leg Limits** | Giới hạn output/context thật của provider và chuẩn khai báo leg (`max_output`/`allow_output_up_to`/`max_context`/`allow_context_up_to`): bảng 6 provider non-free + 20 leg, nguồn catalog từng provider, quy trình 8 bước khi thêm provider/leg | Khi thêm/sửa/audit leg, khi gặp `Max output <req> > <allow>`, khi cần trần thật của provider | `.\docs\backend\PROVIDER-LIMITS.md` |
| **Backend (Logging Plan)** | Kế hoạch Triển khai Micro-Atom Hệ thống Log (`B1–B10`, **`IMPLEMENTED`**) | Lộ trình phân rã atom `L0–L4b` + `app/main.py` + `app/cli/tray.py`, chữ ký, ngân sách dòng, TDD & cập nhật guard `schema_ddl` | `.\docs\backend\LOGGING-IMPLEMENTATION-PLAN.md` |
| **Skill Agent** | Skill `nhctl` & Routing Studio (`v1.1.0`, §7 giới hạn provider/leg) | Quy trình 9 bước, đủ `22` tools + quản trị catalog/client/logs & hook/sub-chain qua `nhctl ... --json` | `.\skills\routing-studio-agent\SKILL.md` |
| **Điều tra Request (Kho & Guide)** | Chỉ mục tra ngược & Cẩm nang Điều tra (`IR-01`..`IR-05`) | Lưu trữ hồ sơ điều tra `INV-YYYYMMDD-NNN`, quy trình 7 bước `P1–P7`, bản đồ liên-repo & ma trận phán quyết 5 nhánh | `.\docs\investigations\INDEX.md`, `.\docs\investigations\INVESTIGATION-GUIDE.md` |
| **Skill Điều tra Request** | Skill `request-investigation` | Playbook tác chiến 3 lệnh đầu tiên khi nhận `req-...` / `⚠ Wire` / sụt cache / lỗi `4xx`/`5xx`/`499` | `.\skills\request-investigation\SKILL.md` |
| **Tổng thể** | Đặc tả tổng thể & Bug Fix Matrix | Tổng quan kiến trúc `v0.5.15-greenfield`, danh mục docs Agent & Human | `.\SPEC.md` |
| **Frontend (Hoàn thiện)** | **Bắt đầu phiên UI (`"dev ui tiếp"`)** | **Web UI `v0.5.15` (`31/31 APPROVED` · `189/189` Vitest PASS across `42` files · `ui/dist/` đã build — áp dụng `Rule B10` khóa `ui/` khi chỉ dev Backend)** | `.\ui\AGENTS.md` |
| **Frontend (Specs)** | Đặc tả UI, Components & Dev Guide | Thông số 5 màn hình, ⌘K, `32` mục components (`§A–§AF`), quy trình Light DOM | `.\docs\design\UI-SPEC.md`, `COMPONENTS.md`, `COMPONENT-DEV-GUIDE.md` |
| **Human Docs** | Tài liệu Người dùng & Vận hành | Quickstart, kết nối coding agents, sổ tay `nhctl`, cấu hình bảo mật & xử lý sự cố | `.\README.md`, `.\docs\guides\` |
| **Legacy (`0.2.0`)** | Docs Backend `0.2.0` cũ `[SUPERSEDED]` | Chỉ giữ để tra lịch sử & kiểm thử thiết kế (`tests/test_design_spec.py`) — không dùng để code BE mới | `.\docs\BACKEND-PLAN.md`, `BACKEND-SPEC.md`, `ATOMIC-ARCHITECTURE-RULES.md` |

---

## 2. Kiến Trúc `B1–B10` (`v0.3.0-greenfield`) & Đối Chiếu Tiến Hóa Từ `A1`–`A8`

Backend mới (**`130/130` atoms `APPROVED`**, tách sạch zero-`;` từ `33` folder gốc ở M7 Round 1, bổ sung `L3/bridge_diagnostics`, `4` System Tray `L4a_cli/cli_tray_*`, `8` atoms Logging `v0.4.0`, `L3/wire_trace_recorder` `v0.3.7`, `2` atoms Turn Limit `v0.4.0`, `12` atoms `v0.4.8` M1–M4, `L2/error_script_custom_rules` #115, `4` atoms Logs Filter `v0.5.0`, `5` atoms Limit Usage & Sessions `v0.5.1`: `L1/repo_logs_limit_index`, `L1/repo_logs_limit_usage`, `L1/repo_logs_sessions`, `L4a/cli_logs_sessions`, `L4b/http_logs_sessions`, `2` atoms Stream Resilience `v0.5.3`: `L2/stream_health_guard`, `L3/stream_precommit_shield`, `1` atom Adaptive Proxy Path `v0.5.9`: `L4b_http/http_proxy_path_adapter` #127, `1` atom Inbound History Turns `v0.5.10`: `L3_protocol_bridge/inbound_history_turns` #128, và `2` atoms UI Users Workspace `v0.5.15`: `L1_persistence/ui_users_store` #129 & `L4b_http/http_ui_users` #130) theo mô hình **Folder-per-Atom** (`.\app\atoms\<layer>\<atom_name>\`), siết chặt và thay thế chuẩn `A1`–`A8` cũ như sau:

| Chuẩn cũ (`A1`–`A8`) | Chuẩn Greenfield hiện hành (`B1`–`B10` — `130` Atom Folders sạch) |
|---|---|
| `A1` Trần file `≤ 250` dòng (`*_atoms/*.py`) | **`B1` Trần kích thước & Anti-Packing:** `atom.py ≤ 250` dòng (`L0–L3`, `L4a_cli`) · `≤ 120` dòng (`L4b_http`); **cấm `;` packing, IIFE lambda, inline suite, và dòng `> 140` cột** |
| `A2` Facade `≤ 100` dòng, API adapter `≤ 120` dòng | **`B2` Cấu trúc 3 file/atom:** mỗi folder chỉ có `ATOM.md`, `__init__.py`, `atom.py`; không đẻ file phụ ẩn |
| `A6` Header `[ATOM]` 3 dòng (`"""[ATOM]`, `CLI:`, `Tool:`, `Tx:`) | **`B3` Header `[ATOM]` 4 dòng đầu `atom.py`** chuẩn AST guard (xem mẫu bên dưới) |
| `A5` Cây 2 cấp & DAG một chiều | **`B4` DAG 1 chiều 6 lớp con:** `L0_foundation` ← `L1_persistence` ← `L2_domain` ← (`L4a_cli`, `L3_protocol_bridge`) ← `L4b_http` ← `app/main.py` (cấm cycle nội tầng) |
| `A4` Đặt tên `1-Hop Glob` (cấm `utils.py`, `helpers.py`, ...) | **`B5` Cấm tên file mơ hồ** (`utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py`) |
| `A3` Typed Pure Functions & ranh giới `Tx:` | **`B6` Explicit Transaction:** chỉ `L1/sqlite_tx` và hàm `Tx: owner` mở transaction; `L1/repo_*` (`Tx: participant`) cấm tự `.commit()`/`.rollback()` |
| `A7` CLI Agent-First `nhctl --json` + Dual-Mode | **`B7` CLI Parity (`22/22`):** xây `L4a_cli` ở **Pha 4A trước HTTP**, Semantic Exit Codes (`0,2,3,4,5,6,7`), Dual-Mode `reload-snapshot` (bắn SSE **`routing_committed`**) |
| `A8` Guard tự động bằng `pytest` | **`B8`–`B10` Guard nâng cao:** cấm monkeypatch God-class & test rỗng (`exit 5`); `ATOM.md` chỉ đạt `APPROVED` khi test thật > 0 PASS; **cấm sửa `ui/`** |

### Khuôn Header `[ATOM]` 4 Dòng Bắt Buộc Trong Mọi `atom.py` (`Rule B3`)

```python
"""[ATOM] <layer>/<atom_name> — <mô tả 1 dòng>
Layer: <L0_foundation|L1_persistence|L2_domain|L3_protocol_bridge|L4a_cli|L4b_http>
CLI: <nhctl subcommand | none> | Tool: <tool_id | none>
Tx: <owner|participant|none> | Inputs: <kiểu vào> -> Outputs: <kiểu ra>
"""
```

### Quy Trình 5 Bước Bắt Buộc Cho Từng Atom
`SPECIFIED` (viết `ATOM.md`) → `TEST_RED` (viết `tests/atoms/test_<layer>_<atom>.py` & chạy pytest FAIL) → `IMPLEMENTED` (`atom.py` + `__init__.py`) → `TEST_GREEN` (pytest atom + `test_arch_guard.py` 100% PASS) → `APPROVED` (cập nhật `ATOM.md` + `app/AGENTS.md`).

---

## 3. Lệnh Tìm Kiếm 1 Bước & Định Tuyến Nhanh (`130` Atom Folders)

```powershell
# Quét toàn bộ bản đồ Micro-Atom trong app/ (< 0.5s)
Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern '^"""\[ATOM\]|CLI:|Tool:|Tx:'

# Hoặc dùng CLI chuẩn Agent-First
python.exe -m app.cli --json map
```

| Nhiệm vụ | Lệnh CLI `nhctl` | Thư mục Atom chính (`app/atoms/...`) |
|---|---|---|
| Mã hóa AEAD, SSRF guard, Correlation (`parse_time_bound`), 4 Principals | — | `L0_foundation/` (`crypto_aead`, `log_correlation`, `ssrf_net_guard`, `ssrf_ip_policy`, `principal_auth`, `principal_rbac`) |
| SQLite WAL, DDL 20 bảng (`30` indexes), RAM Snapshot, Async Log Writer, Logs Filter/Facets/Export/Limit-Usage/Sessions, Repos, Turn/Session | — | `L1_persistence/` (`sqlite_tx`, `sqlite_lock_registry`, `sqlite_log_writer`, `schema_ddl`, `schema_logging_ddl`, `schema_chain_ddl`, `schema_statements`, `logs_filter_spec`, `repo_logs_limit_index`, `repo_logs_limit_usage`, `repo_logs_sessions`, `repo_logs_export_facets`, `snapshot_*`, `turn_usage_tracker`, `turn_session_tracker`, `repo_catalog_policy`, `repo_template_chains`, `repo_*`) |
| Phân loại, Cổng AND, Error Script 7 lớp, Stream Health Guard, Chọn dây/Hook/Subchain, Cost | `nhctl draft simulate ... --json` | `L2_domain/` (`request_classifier`, `capability_and_gate`, `time_window_schedule`, `error_script_*`, `stream_health_guard`, `turn_limit_policy`, `turn_limit_validator`, `chain_expander`, `routing_*`, `billing_*`) |
| State, Catalog, `22` tools nháp, Hook/Subchain, Commit, Undo, `⌘K` | `nhctl state\|draft\|version undo\|ask --json` | `L2_domain/` (`draft_ops_*` gồm `draft_ops_chains`, `draft_validator`, `draft_diff_engine`, `draft_verify_commit`, `assistant_*`) |
| CLI Agent-First (`nhctl --json`, `map`, `schema`, `serve`, `logs requests\|turns\|sessions\|session-turns\|turn-requests\|facets\|export\|trace\|diagnostics\|system`) | `nhctl <subcommand> --json` | `L4a_cli/` (`cli_runtime*`, `cli_system_commands`, `cli_catalog*` gồm `cli_catalog_validation`, `cli_clients`, `cli_routing_draft*` gồm `cli_routing_draft_chains`, `cli_logs_filters`, `cli_logs_sessions`, `cli_logs_ask`, `cli_logs_diagnostics`) |
| Desktop System Tray, Logo SVG/PNG/ICO, Crash Hook & Windows Autostart | `nhctl tray` · `nh-router-tray` | `L4a_cli/` (`cli_tray_icon`, `cli_tray_daemon`, `cli_tray_platform`, `cli_tray_app`) · `app/cli/tray.py` |
| Tích hợp `protocol-bridge 1.0.0` (4×4, UA Policy, SSE Tap, Pre-Commit Shield, `RC01–RC12`, Drift, Wire Trace & Log Pipeline) | — | `L3_protocol_bridge/` (`bridge_*`, `wire_trace_recorder`, `log_event_codec`, `log_event_pipeline`, `inbound_*`, `outbound_ua_policy`, `outbound_*`, `upstream_*`, `stream_precommit_shield`, `stream_*`, `sse_event_hub`) |
| FastAPI Proxy 4×4, Adaptive Proxy Path, UI REST/SSE, Facets/Sessions/Streaming Export, Diagnostics & Mount `ui/dist/` | `nhctl serve` | `L4b_http/` (`http_proxy*` gồm `http_proxy_path_adapter`, `http_health_sse`, `http_control_support`, `http_agent_*`, `http_routing*` gồm `http_routing_sim`, `http_catalog*` gồm `http_catalog_validation`, `http_clients`, `http_logs_filter_params`, `http_logs_sessions`, `http_logs_*`) |

---

## 4. Kiểm Thử Dự Án & Trạng Thái Hiện Tại (`2026-11-29`)

- **Hiện trạng (`2026-11-29`):**
  - **Frontend `ui/`:** Đã hoàn chỉnh (`v0.5.15`, `189/189` Vitest PASS across `42` files với `0` cảnh báo Lit, `npm run build` → `ui/dist/` nhúng `UI_VERSION = "0.5.15"`, thêm User Workspace switcher & quản lý `client_owners` + lưu state UI riêng theo `(trình duyệt, user)` trong `ui/src/lib/ui-state.ts` ở `v0.5.15`, chống giật cục khi tải trang & chuyển tab qua SWR cache theo `<nh-app>`, `whenReady` latch trong `startViewTransition`, `scrollbar-gutter: stable`, cố định vị trí nav topbar, độ trễ skeleton 300ms chuẩn và loại bỏ double-render tại `v0.5.14`, loại bỏ nhảy giật khi mở collapse lần đầu ở `Theo Lượt prompt` & `Theo Session` bằng inline skeleton khớp chiều cao/số lượng tại `v0.5.13`, mặc định bảng Logs tải `since="1h"` ở 5 chế độ xem, truyền filter vào `_loadTurnChildren` + xóa cache khi đổi filter + đồng nhất chip đếm + `<div role="button">` không lồng `<button>`): `31/31` components `APPROVED`, chuẩn hóa **1 dòng cô đọng (`28.8–35.0px`/dòng)** trên toàn bộ Dashboard & Logs (đã đo Playwright Chromium), hiển thị tiến độ giới hạn lượt 3 cấp (`.nh-lim-pill` / `.nh-lim-card`), chip `session_id` gọn, Dashboard 2 tầng `SESSION MỚI NHẤT` cạnh `LƯỢT PROMPT MỚI NHẤT`, Logs 5 chế độ (`requests/turns/sessions/diagnostics/system` gồm drill-down `Session → Turns → Requests`), tô dịu bước `skipped` trong Simulate (`--text-secondary`), và gom + giới hạn chiều cao Wire Trace timeline dài (`.nh-wire-timeline` + `<details class="nh-wire-timeline-raw">`), trên nền `<nh-logs-filter-bar>` `0.5.0` & `.nh-version-badge` (`v0.5.15`). (Áp dụng `Rule B10` khóa `ui/` khi dev thuần Backend).
  - **Backend `v0.5.15-greenfield`:** **Hoàn tất `v0.5.15` (`130/130` Micro-Atoms `APPROVED`: thêm `L1_persistence/ui_users_store` #129 lưu `data/ui_users.json` + `L4b_http/http_ui_users` #130 + lọc CSV `client_id` trên `/api/dashboard/metrics` & `diagnostic_events` không sửa schema DB; trên nền `v0.5.12` sửa `L3/inbound_session_freeze` + migration `0002_turn_loop_coalesce_v0512`, `v0.5.11` kho điều tra `docs/investigations/` `IR-01..IR-05`, `v0.5.10` `L3/inbound_history_turns` #128, `v0.5.9` `L4b_http/http_proxy_path_adapter` #127, `v0.5.8` telemetry Codex/WebSocket, `v0.5.7` `ClosingStreamingResponse` + pure ASGI, `v0.5.6` bỏ qua leg tạm dừng, `v0.5.3–0.5.4` Cache-Safe `L2/stream_health_guard` #125 & `L3/stream_precommit_shield` #126)**. **M7 Rounds 3–5 đang ở trạng thái `DEFERRED / OPTIONAL`** (xem `docs/backend/BUILD-AND-5-ROUND-AUDIT-REPORT.md` §IV và `docs/BUG-AUDIT-0.4.2.md`).

```powershell
# Kiểm tra nhanh Guard Kiến trúc B1–B10 & Đặc tả UI/Docs (< 10s)
cd .
python.exe -m pytest -v tests/test_design_spec.py tests/atoms/test_arch_guard.py

# Kiểm tra CLI map (128/128) & schema (22/22)
python.exe -m app.cli --json map
python.exe -m app.cli --json schema

# Kiểm tra Frontend đã build (nếu cần xác nhận lại ui/ vẫn nguyên vẹn)
cd .\ui; npx vitest run; npm run build; cd .

# Chạy khi sửa 1 atom cụ thể (< 5s)
python.exe -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py

# Chạy toàn bộ suite Backend + Integration + E2E (bỏ B10 khi vừa sửa UI)
python.exe -m pytest -v tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ -k "not test_b10_ui_untouched"
```

### Quy tắc viết test tối ưu (< 20s / giai đoạn)
1. **Đúng trọng tâm:** Chỉ viết test phủ đúng hợp đồng trong `ATOM.md`; dùng `tmp_path` SQLite cô lập, `httpx.MockTransport` ở unit test `L3`, và in-process `run_cli(...)` cho `L4a_cli` (tối đa `1` smoke test subprocess).
2. **Change-Aware Testing:** Đang dev atom nào chỉ chạy `tests/atoms/test_<layer>_<atom>.py` + `tests/atoms/test_arch_guard.py`. Khi chỉ sửa docs (`*.md`), chỉ chạy `python -m pytest -v tests/test_design_spec.py`.
3. **Không bỏ assertion / không `pytest.skip()` để qua cửa; exit code 5 (`0 tests ran`) luôn bị coi là FAIL.**
