# AGENTS.md — `app/` — Điểm Vào Phiên Làm Việc Backend (`v0.9.46-greenfield`)

**Hiện hành `0.9.46` (2026-12-30).** GET `/v1/models` và `/v1beta/models` (cùng trailing slash Gemini) auth Client trước rồi lấy ordered union upstream từ provider/key usable của dây mặc định và policy enabled/valid, gồm subchain; dedup nguồn/ID, giữ aliases của Client, không fallback model leg toàn cục. Các nguồn độc lập chạy đồng thời trong deadline tổng 30 giây: bỏ source offline/network/HTTP/parse/decrypt lỗi hoặc chưa xong khi hết hạn, giữ kết quả khỏe đã hoàn thành theo thứ tự nguồn. Tất cả nguồn lỗi vẫn HTTP 200 aliases/empty; không source 502/504, chỉ lỗi nội bộ bất ngờ giữ safe `502 upstream_model_listing_failed`. GET listing không dùng `_probe_slot`; POST inference/probe giữ nguyên. ID upstream không tự tạo routing leg; auth/inference/cache/retry/config/runtime giữ nguyên. Native CloudCode giữ virtual catalog riêng, hiện chưa Client-scoped; đã audit code, chưa live/OAuth/devices. Hợp đồng, lệnh copy-paste, nhận định SAI → ĐÚNG và điều kiện dừng: [SPEC §2.1](../SPEC.md#21-model-discovery-theo-client-0946-2026-12-30).

**Bản trước `0.9.44` (2026-12-26).** `prompt_text_replace` nhận boolean tùy chọn `deduplicate` trong mỗi `providers.extra.prompt_replacements`. Khi true, toàn scope giữ một bản đích đã có (hoặc thay lần `find` đầu tiên nếu chưa có), xóa các lần cũ/trùng; thiếu hoặc false giữ hành vi cũ. L0 chỉ sửa text đủ điều kiện sau dịch giao thức, giữ cấu trúc/cache marker, trả số lần thay/xóa để L3 telemetry chỉ ghi protocol và rule ID/count. Không ghi prompt/rule text vào log, không sửa định tuyến hoặc catalog live.

**Bản trước `0.9.43` (2026-12-26).** Thêm `POST /api/legs/{leg_id}/keys/reorder` (quyền ghi catalog/provider, kiểm tra toàn bộ credential hiện có, không trùng và không rỗng) cùng `repo_catalog_policy.reorder_leg_credentials`: cập nhật `sort_order` tuần tự trong một transaction, trả danh sách credential đã sắp xếp. Đổi thứ tự chỉ đổi ưu tiên gọi key theo thứ tự lưu, không xoay key, không đổi gate/Error Script/cache identity. API key tiếp tục bật/tắt qua PATCH credential hiện có. Không thêm bảng, migration hay thay đổi schema; CLI/HTTP catalog hiển thị thứ tự mới.

**Bản trước `0.9.42` (2026-12-25).** `clients.unused_capabilities_json` (`NOT NULL DEFAULT '[]'`) lưu miễn cảnh báo theo client cho `VISION` / `IMAGE` / `VIDEO`; migration SQLite, CRUD, `PATCH /api/clients/{id}`, `/api/routing/state` và draft state đều đọc/ghi trường này. Chỉ chấp nhận tập loại tùy chọn duy nhất, không nhận `TEXT_TOOL`. Đây là metadata giao diện: không xóa assignment, không tạo dây, không đổi gate/routing/cache và runtime vẫn trả 422 nếu loại chưa nối thực sự được gọi. Khi draft commit gán template cho loại đang waived, snapshot mutation tự gỡ waiver tương ứng để metadata không mâu thuẫn assignment. Hợp đồng: [repo_catalog_clients](app/atoms/L1_persistence/repo_catalog_clients/ATOM.md), [http_clients](app/atoms/L4b_http/http_clients/ATOM.md), [repo_routing_snapshot](app/atoms/L1_persistence/repo_routing_snapshot/ATOM.md).

**Bản trước `0.9.19` (2026-12-22).** `L1/model_check_job_store` giữ preview/job RAM có owner `(principal, actor_id)`, TTL, revision, admission quota và idempotent start; không DB/secret. Hợp đồng: `app/atoms/L1_persistence/model_check_job_store/ATOM.md`. P02 planner live/draft giữ nguyên.

**Bản trước `0.9.15` (2026-12-22).** Draft model override được xác thực, đưa vào diff/mô phỏng và snapshot commit; undo khôi phục `model_id`, để upstream dùng đúng model đã chọn trong Routing Studio.

**Bản trước `0.9.14` (2026-12-22).** Đồng bộ version với bản vá UI Routing Studio: kết quả kiểm tra model hiển thị inline trong Inspector, không phát toast trùng lặp; Inspector mobile giữ dock + drawer, bộ chọn nhanh Dây/Leg và vùng cuộn riêng. Không thay đổi mã backend/API.

**Bản trước `0.9.12` (2026-12-21).** Form Leg và Routing Studio Inspector gọi provider API để lấy model khi mở picker; không dùng danh sách model local làm nguồn.

**Bản trước `0.9.11` (2026-12-21).** Form Leg gọi provider API để lấy model khi mở picker; không dùng danh sách model local làm nguồn.

**Bản trước `0.9.10` (2026-12-21).** CLI `nhctl flying-logs` mở NH Logs đã cài tại `%APPDATA%\nh-logs\nh-logs.exe`; bỏ launcher native Rust/Slint riêng trong repo.

**Bản trước `0.9.9` (2026-12-21).** UI bỏ hai dòng gợi ý dưới switch phạm vi trong Inspector; backend, draft và API định tuyến không đổi.

**Bản trước `0.9.2` (2026-12-20).** Phiên bản đồng bộ với UI thẻ leg dùng icon + tooltip; backend/CLI và API định tuyến không đổi. Nền tảng Routing Studio `0.9.1` bên dưới giữ nguyên.

**Phiên bản hiện hành `0.8.38` (2026-12-16).** [HTTP403 client_not_allowed theo Error Script](../docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md): classifier giữ `4xx/client_not_allowed`, không ép hành động; guard stream và adapter đệm cũ giữ bảng `4xx`/custom rule cho HTTP403 trước SSE. `standard` dừng403, giữ không tự tăng streak/phạt key, giới hạn và terminal guards.

**Bản trước `0.8.37` (2026-12-16).** [Gateway concurrency theo Error Script](../docs/investigations/cases/INV-20261216-006-dudu-concurrency-script-stop.md): `error_script_evidence` nhận mã chính xác `gateway_concurrency_limit` là relay502; bảng `5xx` hoặc custom rule quyết định retry/next_key/next_leg/stop trước commit. Giữ ưu tiên denial, guard unknown, cache identity, giới hạn và ranh giới commit.

**Bản trước `0.8.36` (2026-12-16).** [Trần byte bộ đệm](../docs/investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md): `L2_domain/stream_recovery_policy` định nghĩa `DEFAULT_BUFFER_MAX_BYTES = 256 * 1024 * 1024`; hồ sơ stream, nhánh legacy và xem trước cùng dùng mặc định 256 MiB. Giá trị cấu hình tường minh và cách cộng byte upstream/đầu ra qua các lần thử giữ nguyên; không đổi Error Script, guard, cache identity hoặc ranh giới commit.

**Bản trước `0.8.35` (2026-12-16).** [SSE HTTP/2 theo Error Script](../docs/investigations/cases/INV-20261216-002-cflai-http2-script-stop.md): shared evidence nhận chính xác `upstream_http2_stream_error`; guard không ép dừng lỗi relay này trước commit. Giữ bảng `5xx`/custom rule, cache identity và các giới hạn hiện hữu.

**Bản trước `0.8.34` (2026-12-16).** [HTTP 404/405 theo Error Script](../docs/investigations/cases/INV-20261216-001-cflai-404-next-leg.md): classifier không ép `next_leg`; guard stream và adapter buffered cũ chuyển quyền quyết định cho nhóm `4xx` hoặc custom rule. Không thêm chính sách định tuyến ẩn ngoài bảng kịch bản. Giữ giới hạn byte/thời gian/lượt gửi và chốt sau commit.

**Bản trước `0.8.33` (2026-12-16).** `ReplayRoute.context()` giữ mã lỗi của lần kiểm tra hạ cấp ngay cả khi payload vẫn bị từ chối, đúng hợp đồng bước 4 [replay fallback](../docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md). Ca `missing_and_broken` trả `invalid_tool_history`, không gửi request, không phát event hạ cấp. Bổ sung test riêng cho `replay_store`; không đổi hành vi staging, issuer hay gate.

**Bản trước `0.8.32` (2026-12-16).** [Replay fallback](../../docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md): `responses_replay.compatible_payload(..., drop_ciphertext=True)` chỉ nới cửa thiếu ciphertext; `replay_route.ReplayRoute.context()` thử lại bản hạ cấp chỉ khi client nằm trong cả replay lẫn fallback, và `prepare()` phát đúng một `NH_REPLAY_DEGRADED` (`WARNING`, `replay_blocked_reason`, `degraded_to='cold_resume'`). `session_continuity.event()` nhận thêm `severity` mặc định `INFO`. Atom `L3_protocol_bridge/replay_store` mới chứa `AttemptStore`/`digest_id` tách từ `replay_route` để giữ trần B1. `app/config.py` tách biến cold-resume độc lập khỏi replay và thêm `NH_RESPONSES_REPLAY_FALLBACK_CLIENTS` (mặc định rỗng).

**Bản trước `0.8.31` (2026-12-16).** [BUG-06 bổ sung](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06): `upstream_attempt_io` truyền `terminal_error` xuống classifier và `stream_sse_consumer` truyền terminal khi chốt live SSE; mã `session_turn_limit_exceeded` nhất quán giữa stream nay ghi đúng lượt reactive.

**Bản trước `0.8.29` (2026-12-15).** [BUG-10](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-10): `upstream_http_executor` giữ `504` timeout của lần gửi thật cuối khi đuôi chỉ còn `gate_blocked`; đối chiếu bằng `last_dispatched_attempt`, lần gửi mới thắng kết quả mới, chưa gửi vẫn `503 gate_blocked_all`.

**Bản trước `0.8.28` (2026-12-15).** [BUG-09](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-09): `routing_candidate_picker` sắp lại phần còn lại theo `model_id` khớp sau nhóm alias; thứ tự alias → model khớp → fallback, mỗi lần xuất hiện thuộc một nhóm.

**Bản trước `0.8.27` (2026-12-15).** [BUG-08](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-08): `upstream_stream_outcome` truyền `evidence` đã khử bí mật cho `match_custom_error_rule` và `step_error_script`, giữ `clean_err` tối đa 2000 ký tự cho log/trace/persist.

**Bản trước `0.8.26` (2026-12-15).** [BUG-07](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-07): executor truyền `failure_ts` lúc nhận lỗi; `upstream_stream_outcome` dùng mốc này cho Error Script, cache-pause và lưu mutation, giữ mốc đầu request cho trace/gate/quota.

**Bản trước `0.8.25` (2026-12-15).** [repo_logs_live](../atoms/L1_persistence/repo_logs_live/ATOM.md) phát `tags` trong payload SSE cho request/prompt/session (session luôn `[]`) để Logs render trực tiếp, không cần gọi API tags.

**Bản trước `0.8.24` (2026-12-15).** [BUG-06](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-06) thêm `confirmed_terminal_turn_limit` trong `error_script_evidence` và cho `is_turn_limit_error` xét mã terminal SSE nhất quán; `error_script_classifier` giữ terminal_error xuyên các nhánh, áp dụng phạm vi cuối, không cooldown key.

**Bản trước `0.8.23` (2026-12-15).** [BUG-05](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#bug-05) thêm `confirmed_subscription_quota` trong `error_script_evidence`; `error_script_engine` chỉ giữ quota trên HTTP 403 khi bằng chứng nhất quán.

**Bản trước `0.8.22` (2026-12-15).** [BUG-04](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md) thêm pause hạn mức theo provider cho request hiện tại trong `ReplayRoute`, đọc bởi `has_backup` và `eligible_candidate`. Không đổi cách ghi attempt, đếm lượt gửi và xử lý replay.

**Bản trước `0.8.21` (2026-12-15).** [Logs](../docs/design/UI-SPEC.md#14-trang-logs) đọc `skipped_leg_id` từ diagnostics sẵn có. Giữ nguyên cách ghi attempt, đếm lượt gửi và xử lý replay.

**Bản trước `0.8.20` (2026-12-15).** [continuity_route](atoms/L3_protocol_bridge/continuity_route/ATOM.md) dò dự phòng theo thứ tự dây. Khi mọi key qua gate của một leg đều tạm nghỉ, lần dò bỏ qua các leg sau cùng provider. Giữ nguyên trần gửi và thời hạn pause.

**Bản trước `0.8.19` (2026-12-15).** [continuity_route](atoms/L3_protocol_bridge/continuity_route/ATOM.md) kiểm lại hạn mức provider và key đích trước mỗi lần gửi lại sau backoff. Hết lượt thì ghi `gate_blocked` rồi chuyển leg, không trừ lượt gửi.

**Bản trước `0.8.18` (2026-12-15).** [replay_route](atoms/L3_protocol_bridge/replay_route/ATOM.md) ưu tiên issuer đã xác minh trong cùng leg. [continuity_route](atoms/L3_protocol_bridge/continuity_route/ATOM.md) áp dụng cùng quy tắc cho gửi và dò dự phòng.

**Bản trước `0.8.17` (2026-12-15).** [Codex Responses](atoms/L3_protocol_bridge/outbound_translator/ATOM.md) giữ UA từ Hook trước Provider ở lần gửi đầu và RC11. Override trống giữ UA client.

**Bản trước `0.8.16` (2026-12-15).** [Phân loại quá tải 503 và ghi mã HTTP gốc](../docs/investigations/cases/INV-20261215-002-dsh-auth-overloaded.md).

**Bản trước `0.8.15` (2026-12-14).** L3 [responses_replay](atoms/L3_protocol_bridge/responses_replay/ATOM.md) xử lý lượt DSH bị ngắt.

**Bản trước `0.8.14` (2026-12-14).** L3 [replay_route](atoms/L3_protocol_bridge/replay_route/ATOM.md) kiểm tra nguồn của lịch sử ZCode.

**Bản trước `0.8.13` (2026-12-14).** L3 [history_turn_diagnostics](atoms/L3_protocol_bridge/history_turn_diagnostics/ATOM.md) đo `H` trong từng request Responses, gồm cả replay và RC11. [Phạm vi kiểm chứng](../docs/backend/HISTORY-TURN-POOL.md).

**Bản trước `0.8.12` (2026-12-14).** L2 `cache_pause` điều phối cooldown và probe. L3 `responses_replay` kiểm tra lịch sử và L3 `replay_route` kiểm tra issuer, gate, wire và sidecar. [Hồ sơ kiểm chứng](../docs/investigations/cases/INV-20261214-004-dsh-replay.md).

**Bản trước `0.8.11` (2026-12-14).** P11 sử dụng [REST quản trị](../docs/backend/SESSION-CONTINUITY.md#rest-quản-trị) trên Web. Backend chỉ đồng bộ phiên bản.

**Bản trước `0.8.10` (2026-12-14).** P10 dùng cùng phép tính `effective_streams` cho REST và CLI. GET dùng snapshot của router, CLI tính theo DB và môi trường cục bộ. [Hợp đồng](../docs/backend/SESSION-CONTINUITY.md#rest-quản-trị).

**Bản trước `0.8.9` (2026-12-14).** P09 dùng chung schema `stream` cho SQLite và runtime. CLI xem trước và chuyển đổi riêng từng client, giữ cờ provider để hoàn tác. [Ghi chú phát hành](../CHANGELOG.md#089--2026-12-14).

**Bản trước `0.8.8` (2026-12-14).** P08 chỉ gửi `http.response.start` một lần và báo lỗi qua SSE sau heartbeat. Khi client ngắt kết nối, router dừng thử lại, trả slot và ghi kết quả một lần. Log phân biệt hết thời gian, chạm giới hạn byte, hết lượt gửi và lệnh dừng của Error Script. [Ghi chú phát hành](../CHANGELOG.md#088--2026-12-14).

**Bản trước `0.8.7` (2026-12-14).** P07 nối hồ sơ mới vào `stream_and_response_bridge`. `RequestBudget` quản lý thời gian và lượt gửi. Bộ đệm cộng dồn số byte qua các lần thử và chỉ công bố kết quả cùng sidecar của lần thành công. [Ghi chú phát hành](../CHANGELOG.md#087--2026-12-14).

**Bản trước `0.8.6` (2026-12-14).** P06 thêm nhánh xử lý lỗi theo Error Script cho hồ sơ mới. Nhánh này dừng nếu `401` chưa rõ nguyên nhân. Bridge giữ cơ chế cũ. P07 sẽ tích hợp hồ sơ vào bridge. [Ghi chú phát hành](../CHANGELOG.md#086--2026-12-14).

**Bản trước `0.8.5` (2026-12-14).** `cache_hit_guard` chỉ xét leg kế tiếp sau khi mở rộng dây con. Router tính tỷ lệ cache hit theo tổng token của từng cặp client–leg. Khi xét mở lại, mỗi quy tắc đếm cả các request hợp lệ của client đó trên leg dự phòng trong cùng dây. [Hợp đồng](../docs/backend/CACHE-HIT-GUARD.md), [ghi chú phát hành](../CHANGELOG.md#085--2026-12-14).

**Bản trước `0.8.4` (2026-12-13).** Thời gian đệm theo provider mặc định 240 giây, nhận số nguyên 1–3600. Wire ghi `buffer_time_limit` từ attempt cuối. [Hợp đồng](../docs/backend/STREAM-RECOVERY.md), [ghi chú phát hành](../CHANGELOG.md#084--2026-12-13).

**Bản trước `0.8.3` (2026-12-13).** `RequestBudget` đếm lượt gửi thật cho live và buffered, gồm RC11 live. Retry cùng cặp và chuyển tuyến có chỉ số riêng. [Hợp đồng](../docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](../CHANGELOG.md#083--2026-12-13).

| Atom bổ sung trong 0.8.1 | Tx | Dòng `atom.py` | Kiểm thử độc lập | Trạng thái |
|---|---|---:|---:|---|
| [L1_persistence/repo_client_continuity](atoms/L1_persistence/repo_client_continuity/ATOM.md) | participant | 96 | 23/23 | APPROVED |
| [L2_domain/client_continuity](atoms/L2_domain/client_continuity/ATOM.md) | owner | 137 | 21/21 | APPROVED |
| [L4a_cli/cli_client_continuity](atoms/L4a_cli/cli_client_continuity/ATOM.md) | owner | 92 | 6/6 | APPROVED |
| [L4b_http/http_client_continuity](atoms/L4b_http/http_client_continuity/ATOM.md) | none | 72 | 5/5 | APPROVED |

**Bản trước `0.8.0` (2026-12-13).** Bổ sung session continuity và adaptive failover với ngân sách request monotonic, heartbeat và chọn domain dự phòng. [Hợp đồng và hồ sơ kiểm chứng/rollout](../docs/backend/SESSION-CONTINUITY.md), [ghi chú phát hành](../CHANGELOG.md#080--2026-12-13).

**Bản vá trước `0.7.16` (2026-12-13).** `cli_tray_app` mở `%APPDATA%\nh-logs\nh-logs.exe` bằng `open_path_in_os`. CLI và vòng đời NH Logs độc lập với thao tác này. [Kiểm chứng](../CHANGELOG.md#0716--2026-12-13).

**Bản vá trước `0.7.15` (2026-12-11):** Provider `extra.buffered_stream_recovery` kích hoạt policy buffered mặc định cho candidate streaming đầu tiên đủ routing/credential gates; policy env khớp có precedence, explicit tuple nội bộ override/tắt. HTTP wait giám sát disconnect cả khi chỉ bật provider. Giữ default live và cache identity; xem [hợp đồng](../docs/backend/STREAM-RECOVERY.md), [kiểm chứng](../CHANGELOG.md#0715--2026-12-11).

**Bản vá trước `0.7.14` (2026-12-11):** Telemetry VISION zero-content qua 3 atoms mới `L0/vision_image_probe`, `L0/vision_payload_metrics`, `L3/vision_request_diagnostics` (tổng 164). Gắn log inbound và trước/sau translation, giới hạn scan/header, giữ unknown và token reference tách usage thực. [Hợp đồng](../docs/backend/VISION-REQUEST-TELEMETRY.md), [kiểm chứng](../CHANGELOG.md#0714--2026-12-11).

**Bản vá trước `0.7.13` (2026-12-07):** Thêm hook `time_lock` và policy thời gian thuần L0, lưu trong JSON `template_items`, dùng chung gate live/mô phỏng. Khóa chỉ tiêu thụ ở leg mở rộng kế tiếp (kể cả leg disabled), nhiều khóa liên tiếp kết hợp AND; không cooldown key. [Hợp đồng](../docs/backend/TIME-LOCK-HOOK-SPEC.md), [kiểm chứng](../CHANGELOG.md#0713--2026-12-07).

**Bản vá trước `0.7.12` (2026-12-07):** Đồng bộ version với bản vá thông tin Inspector Hook. Regression xác nhận hook cuối dây con vẫn truyền header sang leg tiếp theo của dây cha, không tác động ngược lên leg trước đó; giữ nguyên logic backend/schema/API. [Kết quả và giới hạn kiểm chứng](../CHANGELOG.md#0712--2026-12-07).

**Bản vá trước `0.7.11` (2026-12-07):** Đồng bộ version với UX Hook của Studio; không thay logic backend, scope hook, schema hoặc API. Hook tiếp tục cộng dồn xuống các leg phía sau, giá trị trùng được hook sau ghi đè; [UI-SPEC §10](../docs/design/UI-SPEC.md#10-trang-routing-studio). Kết quả test/build và giới hạn kiểm chứng tại [CHANGELOG](../CHANGELOG.md#0711--2026-12-07).

**Bản vá trước `0.7.10` (2026-12-07):** Hợp nhất stream recovery `0.7.9` và Dependabot vào `main`, đồng bộ version backend/Web/native; kết quả tích hợp tại [CHANGELOG](../CHANGELOG.md#0710--2026-12-07).

**Bản vá trước `0.7.9` (2026-12-07):** Pre-byte live chỉ phân loại structured `code/type/status_code/status/http_status`, không lấy message nhúng JSON làm denial; fallback extractor khi chưa có status. Buffered ưu tiên shared terminal classifier trước extractor, giữ terminal exception trước `TimeoutError` và outward 4xx auth/quota; shared error-script classifier không để timeout lấn 400..499. Shared classifier/formatter sau commit, budgets và cache identity giữ nguyên. [Hợp đồng và kiểm chứng](../docs/backend/STREAM-RECOVERY.md); chưa rollout/live verify.

**Bản vá trước `0.7.8` (2026-12-07):** Shared terminal classifier khớp exact `error.code == upstream_stream_read_error` sau guard auth/quota/policy/invalid (`INV-20261207-001`). Live đã commit chỉ phát một terminal `server_error`/502 giữ cause/upstream_code; buffered opt-in đủ điều kiện retry cùng key/leg với budget hiện có. [Hợp đồng và bằng chứng](../docs/backend/STREAM-RECOVERY.md); chưa rollout/live verify.

**Bản vá trước `0.7.7` (2026-12-06):** Terminal lỗi SSE live chuẩn hóa và buffered recovery opt-in có giới hạn; live mặc định, giữ payload/cache identity, không sửa Harness/runtime/catalog live. [Hợp đồng và kiểm chứng](../docs/backend/STREAM-RECOVERY.md).

**Bản vá trước `0.7.6` (2026-12-03):** Vá audit: JSON Chat chuẩn tương thích SDK chưa có `chat_response_envelope`; telemetry chỉ lưu loại event trong tập hữu hạn (giá trị lạ thành `unknown`) và luôn dùng context/collector sở hữu shield.

**Bản vá trước `0.7.5` (2026-12-03):** Telemetry zero-content `NH_STREAM_PRECOMMIT_COMMITTED` trong `L3/stream_precommit_shield` (`commit_reason`, frame/byte, loại event, `tap_mode`), và tách `finalize_post_byte_stream_outcome` sang atom mới `L3/stream_post_byte_outcome` (`153` atoms). Không đổi payload/SSE/cache identity.

**Bản vá trước `0.7.4` (2026-12-03):** Nhánh JSON gateway opt-in `chat_response_envelope=data`, mặc định tắt; giữ chuẩn Chat/SSE và usage/cache. Xem [ghi chú bản vá](../docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

**Bản vá trước `0.7.3` (2026-12-03):** Native title/footer lấy version Cargo, bổ sung guard chống lệch version. Kiểm chứng cuối và giới hạn H-01..H-04 tại [audit §10](../docs/BUG-AUDIT-0.7.1.md). Phiên 0.7.2 bên dưới là lịch sử.

**Bản vá trước `0.7.2` (2026-12-03):** Vá FL-AUD-01..05: giữ identity log khi redaction, publication sau commit có giới hạn và ack riêng, exact group lookup, launcher theo endpoint và geometry DPI native. Bằng chứng mới ghi tại [audit](../docs/BUG-AUDIT-0.7.1.md).

**Baseline `0.7.1` (2026-12-03):** Backend bundle SSE schema v1 dùng read model chung API và chỉ phát sau commit; CLI/tray mở executable Rust qua stdin cấu hình kín. Kết quả test mới và atoms bổ sung được ghi sau kiểm chứng; giữ lịch sử Tk 0.7.0.

**Baseline `0.7.0` (2026-12-03):** Thêm 4 atoms L4a_cli `cli_flying_logs`, `cli_flying_platform`, `cli_flying_window`, `cli_flying_app` cho desktop log nổi chỉ đọc; `nhctl flying-logs`, launcher pythonw và menu tray. Đặc tả: [FLYING-LOGS-SPEC](../docs/design/FLYING-LOGS-SPEC.md).

**Bản vá trước `0.6.2` (2026-12-02):** Sửa CloudCode encoding khi thiếu decoder, argument launcher Windows và snapshot-only Codex refresh; giữ DB-authoritative refresh và cache identity. Xem [hồ sơ audit §10](../docs/BUG-AUDIT-0.6.0.md#10-kết-quả-vá-bổ-sung-062).

**Bản vá `0.6.1` (2026-12-02):** Sửa audit AGY-AUD-01..15 theo [hồ sơ RED/GREEN](../docs/BUG-AUDIT-0.6.0.md), giữ sticky credential/cache identity. Đồng bộ UI build `0.6.1`.

**Baseline `0.6.0` (2026-12-02):** **`146/146` Micro-Atoms `APPROVED`** (130 baseline + 16 atoms `P0–P4`: `L1/repo_antigravity_settings`, `L2/antigravity_jsonc_merge`, `L2/antigravity_surface_sync`, `L3/gemini_replay_cache`, `L3/cloudcode_catalog_injector`, `L3/cloudcode_proxy_upstream`, `L3/codex_oauth_flow`, `L3/codex_token_refresh`, `L3/codex_quota_client`, `L3/local_llm_detector`, `L4a/cli_antigravity`, `L4a/cli_oauth_chatgpt`, `L4b/http_cloudcode_proxy`, `L4b/http_antigravity`, `L4b/http_oauth_chatgpt`, `L4b/http_local_llm` — xem [ANTIGRAVITY-BYOM-SPEC.md](../docs/backend/ANTIGRAVITY-BYOM-SPEC.md)). Đồng bộ UI `0.6.0`.

**Bản vá trước `0.5.22` (2026-12-02):** Sửa `L3/stream_live_sse` (`atom.py` `249` dòng, `12/12` PASS) tách `attempt.latency_ms` & `duration_s` khỏi tổng latency request khi failover (`INV-20261202-001`), đồng bộ `protocol-bridge` (`reasoning_details` & `provider_metadata`) và UI `0.5.22`.

**Bản vá trước `0.5.21` (2026-12-01):** UI dùng artifact `@nh/ui` + `@nh/router-ui` `0.1.0` từ `<nh-ui>`; component cũ là compatibility entry. Router sở hữu HTTP/SSE, draft, user storage và adapter collapse/preset. Thư viện đang ở giai đoạn pilot; xem `docs/design/UI-LIBRARY-MIGRATION.md`.


**Bản vá trước `0.5.20` (2026-11-29):** Tách `404`/`405` thành `is_client_4xx=False`, `force_next_leg=True` không phạt key trong `L2/error_script_classifier`, và sửa `L3/wire_trace_recorder.classify_error_stage()` không gán nhầm `upstream_turn_limit` cho `upstream_call` `4xx` sau `gate_blocked` (`INV-20261129-002`).

**Bản vá trước `0.5.19` (2026-11-29):** Studio Inspector mặc định trống khi chưa có lựa chọn đã lưu; khôi phục leg/lane/hook/sub-chain theo từng user trong trình duyệt, loại bỏ lựa chọn không còn hợp lệ và ưu tiên leg điều hướng tường minh. Bổ sung 12 test hồi quy; đồng bộ phiên bản và rebuild UI `0.5.19`.

**Bản vá trước `0.5.18` (2026-11-29):** vá 3 lỗi `INV-20261129-001` (`upstream_attempt_io`, `upstream_stream_outcome`, `wire_trace_recorder`, `upstream_http_probe`): tách `dns_resolution_failed` khỏi `ssrf_blocked` (giữ fail-closed + Cache-Safe `retry(1)` + `skip_streak` + nhãn `upstream_dns`), bọc `prepare_pinned_target()` bằng `anyio.to_thread.run_sync(partial(...))`, và đặt `t0` trước DNS để ghi đúng `attempt.latency_ms`.

**Bản vá trước `0.5.17` (2026-11-29):** đồng bộ phiên bản với bản sửa vòng đời modal User trên UI; không thay đổi logic backend.

**Bản vá `0.5.16` (2026-11-29):** CLI xóa client dọn ownership như HTTP, tránh gán nhầm client tạo lại cùng ID. Đồng bộ UI `0.5.16` sửa active user giữa tab, URL Logs và mặc định collapse; số liệu `0.5.15` bên dưới là baseline.

> **Đọc file này ĐẦU TIÊN khi mở phiên `"dev be tiếp"` hoặc chạm vào `.\app\`.**  
> Đây là điểm vào điều phối triển khai Backend greenfield theo kiến trúc **130 Folder-per-Atom**, **Agent-First (`nhctl`)**, **100% tương thích FE đã build (`ui/dist/`)**, và **`protocol-bridge-conformant: 1.0.0`**.

---

## 0. Bạn Đang Ở Đâu (Đọc 30 Giây — Cập Nhật `2026-11-29`)

- **QUY TẮC BẮT BUỘC NÂNG VERSION (`MANDATORY VERSION BUMP RULE` — xem `.\AGENTS.md` §0):** Mọi chỉnh sửa code (BE hoặc UI) đều PHẢI tăng `SemVer` đồng bộ trong `app/__init__.py` (`app/config.py` đọc trực tiếp), `pyproject.toml`, `ui/package.json`, build lại `ui/dist/` khi sửa UI, và đồng bộ docs để pass `tests/test_design_spec.py::test_version_single_source_of_truth_synced`.
- **NGUYÊN TẮC BẤT BIẾN — CACHE-SAFE PRIORITY #1 (`.\AGENTS.md` §0.1):** Mọi thiết kế routing/retry/adaptive PHẢI giữ bám dính `(leg_id, cred_id)` để bảo toàn Prompt Cache và `encrypted_content`; **CẤM** xoay/hạ ưu tiên key sớm sau `1–2` lỗi đơn lẻ; chỉ cooldown khi gặp lỗi hệ thống lặp lại (`>= 3` lần trong `900s`) hoặc `429`/dead/`turn_limit`.
- **Phiên bản mục tiêu:** `0.5.15` (`v0.5.15-greenfield` — **`130/130` atoms `APPROVED`**, **Pha 0–6 (`M0–M6`) DONE** + **M7 Quality Rounds 1–2 DONE** + **Sync `protocol-bridge` (`41` exports, `wire_trace`, `"include"`, `keepalive`, Codex/WebSocket telemetry)** + **System Tray** + **Logging `v0.4.0`** + **Wire Trace `0.3.7`** + **Audit `0.3.8` (`BUG-01..20`)** + **Backlog `0.3.9` (`REM-01..20`, `EX-04`)** + **Turn Limit 3 cấp `0.4.0–0.4.1/0.4.7`** + **Audit sâu `0.4.2` (`BUG-21..77`, đóng `D3`, `D4`, `EX-02`, `EX-03`)** + **Probe URL fix `0.4.4`** + **Nâng cấp `0.4.8` (`M1–M4 + M6`) & `0.4.9–0.4.16`** + **Đại tu Filter Logs `v0.5.0`** + **Limit Usage 3 cấp & Bảng Sessions `v0.5.1`** + **UI 1-Line Dense Rows `v0.5.2`** + **Pre-Commit SSE Shield & Cache-Safe Stream Resilience `v0.5.3–0.5.4` (`2` atoms mới, `0` thay đổi DDL)** + **Wire Timeline Compact UI `v0.5.5`** + **Bỏ qua lặng lẽ leg tạm dừng & Simulate `skipped` `v0.5.6`** + **Deterministic Stream Close & ContextVar Isolation `v0.5.7`** + **SSE Telemetry No-Op & Cross-Dedupe 4-Tuple `v0.5.8`** + **Adaptive Proxy Path Normalization & SPA 405 Diagnostics `v0.5.9` (`L4b_http/http_proxy_path_adapter` #127)** + **Mid-Session Resume Turn Sync `v0.5.10` (`L3_protocol_bridge/inbound_history_turns` #128 + `request_logs.prior_session_turns` + `ext_hwm` trong `turn_session_tracker`/`turn_usage_tracker` & telemetry `limit_usage`)** + **Kho Điều Tra Request `docs/investigations/` & Default Logs `1h` `v0.5.11`** + **Turn Loop Coalesce `v0.5.12` (`L3/inbound_session_freeze` lọc synthetic user + `L1/schema_logging_ddl` & `L1/schema_ddl` migration `0002_turn_loop_coalesce_v0512`)** + **Logs Inline Collapse Skeleton `v0.5.13`** + **Page Load & Tab Switch SWR Stability `v0.5.14`** + **UI Users Workspace & Per-Browser State `v0.5.15` (`L1/ui_users_store` #129 & `L4b/http_ui_users` #130 + CSV `client_id` metrics/diagnostics filter, `0` thay đổi DDL)**, `L0_foundation` `6`, `L1_persistence` `32`, `L2_domain` `27`, `L3_protocol_bridge` `24`, `L4a_cli` `19`, `L4b_http` `22`, cộng `app/main.py` & `app/cli/tray.py`; **M7 Rounds 3–5 đang ở trạng thái `DEFERRED / OPTIONAL`**).
- **Trạng thái Frontend (`ui/`):** Web UI (`31/31` component `APPROVED`, `42` file · `189/189` Vitest PASS với `0` cảnh báo Lit, `ui/dist/` đã build `v0.5.15`, User Workspace switcher & quản lý `client_owners` + lưu state UI riêng theo `(trình duyệt, user)` trong `ui/src/lib/ui-state.ts` ở `v0.5.15`, chống giật cục tải trang & chuyển tab với SWR cache + `whenReady` latch + `scrollbar-gutter: stable`, loại bỏ nhảy giật collapse lần đầu ở `Theo Lượt prompt` & `Theo Session`, mặc định Logs `since=1h`, truyền filter vào `_loadTurnChildren` + xóa cache khi đổi filter + đồng nhất chip đếm + `<div role="button">`). **TUYỆT ĐỐI CẤM SỬA `.\ui\`** khi chỉ dev Backend thuần túy (`Rule B10`). Backend phải mount `ui/dist/` tại `"/"` ở `app/main.py` và khớp 100% REST/SSE hợp đồng đã khóa.
- **Hai bề mặt Backend:**
  1. **Bề mặt chính (Primary — Agent-First):** CLI `nhctl ... --json` (`L4a_cli`, xây ở **Pha 4A** ngay sau `L2_domain`, trước HTTP).
  2. **Bề mặt phụ (Secondary — UI & Proxy):** HTTP Proxy 4×4 + REST/SSE (`L4b_http`, xây ở **Pha 5**) phục vụ `ui/dist/` và coding agents từ xa.
- **Tích hợp lõi:** Gói `protocol-bridge` (`v1.0.0` tại `<protocol-bridge>`, **đã cài editable** vào `python.exe` ở Pha 0).

> [!CAUTION]
> **CẢNH BÁO PHA 0 — PHẢI GIỮ `app/AGENTS.md`:**  
> Khi thực thi Pha 0 xóa toàn bộ code backend cũ/mock trong `.\app\` (`110` file `.py` cũ), **CHỈ XÓA các file/thư mục code legacy** — **TUYỆT ĐỐI KHÔNG XÓA `.\app\AGENTS.md`**.

---

## 1. Thứ Tự Đọc Tài Liệu Trước Khi Code Atom

| # | Tài liệu | Đường dẫn tuyệt đối | Khi nào bắt buộc |
|---|---|---|---|
| 1 | File này (`app/AGENTS.md`) | `.\app\AGENTS.md` | Mọi phiên làm việc Backend |
| 2 | Hướng dẫn triển khai Atom & `protocol-bridge` | `.\docs\backend\ATOM-DEV-GUIDE.md` | Mọi atom (template `ATOM.md`, header `[ATOM]`, DDL, SDK wiring) |
| 3 | Kế hoạch tái thiết Greenfield | `.\docs\BACKEND-REBUILD-PLAN.md` | Rà lộ trình 7 Pha, 22 tool parity, 9 điểm khóa FE & `RC01–RC12` |
| 4 | Agent Skill & CLI `nhctl` Contract | `.\skills\routing-studio-agent\SKILL.md` | Khi code `L2_domain`, `L4a_cli`, `L4b_http` |
| 5 | `ATOM.md` trong thư mục atom đích | `.\app\atoms\<layer>\<atom>\ATOM.md` | Luôn đọc/viết đầu tiên ở Bước 1 mỗi atom |
| 6 | Đặc tả Hệ thống Ghi Log Khoa học (`v0.4.0`, **`APPROVED / IMPLEMENTED`**) | `.\docs\backend\LOGGING-SPEC.md` | Khi thiết kế/triển khai correlation, event taxonomy, `protocol-bridge` diagnostics, Adaptive Zero-Content, SQLite WAL & `nhctl` / HTTP query |
| 7 | Kế hoạch Triển khai Micro-Atom Hệ thống Log (**`IMPLEMENTED`**) | `.\docs\backend\LOGGING-IMPLEMENTATION-PLAN.md` | Khi triển khai hoặc kiểm thử các atom logging (`P0–P5` theo `B1–B10`) |
| 8 | Kho hồ sơ, Chỉ mục & Skill Điều tra Request (`IR-01`..`IR-05`) | `.\docs\investigations\INDEX.md`, `INVESTIGATION-GUIDE.md`, `.\skills\request-investigation\SKILL.md` | Bắt buộc đọc ĐẦU TIÊN khi điều tra `req-...`, cảnh báo `protocol-bridge`, sụt Prompt Cache hoặc bug từ live log |

---

## 2. Cơ Chế `"dev be tiếp"` & Bảng Tiến Độ `130` Atom Folders (`130/130 APPROVED`)

Khi người dùng nói **`"dev be tiếp"`** (hoặc bắt đầu phiên mới), chạy ngay 2 lệnh quét 1-hop sau để biết chính xác tiến độ thật trên đĩa:

```powershell
# Quét trạng thái Status của toàn bộ ATOM.md hiện có trong app/atoms/
Get-ChildItem .\app\atoms -Recurse -Filter ATOM.md -ErrorAction SilentlyContinue | Select-String -Pattern '^Status:'

# Quét nhanh toàn bộ header [ATOM] của các atom đã viết code
Get-ChildItem .\app\atoms -Recurse -Filter atom.py -ErrorAction SilentlyContinue | Select-String -Pattern '^"""\[ATOM\]|Layer:|CLI:|Tx:'
```

Làm đúng **1 atom tiếp theo chưa đạt `APPROVED`** theo thứ tự Pha `0 → 1 → 2 → 3 → 4A → 4B → 5 → 6`:

**Pha 0–6, System Tray, Logging `v0.4.0`, Wire Trace `0.3.7`, Audit `0.3.8`, Backlog `0.3.9`, Turn Limit `0.4.0`, Nâng cấp `v0.4.8` M1–M4, `v0.4.14–0.4.16`, Filter Logs `v0.5.0`, Limit Usage + Sessions `v0.5.1`, Stream Resilience `v0.5.3–0.5.4`, Adaptive Proxy Path `v0.5.9`, Mid-Session Resume Turn Sync `v0.5.10`, & UI Users Workspace `v0.5.15` (`L0_foundation` 6/6, `L1_persistence` 32/32, `L2_domain` 27/27, `L3_protocol_bridge` 24/24, `L4a_cli` 19/19, `L4b_http` 22/22 + `app/main.py` & `app/cli/tray.py`):** `DONE` (`2026-11-29` — `130/130` atoms `APPROVED`, `0` `;`, `0` IIFE lambdas, `0` inline suites, `<= 140` body cols, `0` intra-layer cycles).

| Pha | Tầng (`Layer`) | # | Atom Folder (`app/atoms/<layer>/<atom>/`) | Test File (`tests/atoms/...`) | Trạng thái (`2026-11-28`) |
|---|---|---:|---|---|---|
| **Pha 1** | `L0_foundation` | 1 | `L0_foundation/crypto_aead` | `test_L0_crypto_aead.py` | `APPROVED` (`249L`, `16/16`) |
| **Pha 1** | `L0_foundation` | 2 | `L0_foundation/principal_auth` | `test_L0_principal_auth.py` | `APPROVED` (`242L`, `13/13`) |
| **Pha 1** | `L0_foundation` | 3 | `L0_foundation/principal_rbac` | `test_L0_principal_rbac.py` | `APPROVED` (`229L`, `3/3`) |
| **Pha 1** | `L0_foundation` | 4 | `L0_foundation/ssrf_ip_policy` | `test_L0_ssrf_ip_policy.py` | `APPROVED` (`209L`, `2/2`) |
| **Pha 1** | `L0_foundation` | 5 | `L0_foundation/ssrf_net_guard` | `test_L0_ssrf_net_guard.py` | `APPROVED` (`149L`, `10/10`) |
| **Pha 2** | `L1_persistence` | 6 | `L1_persistence/repo_catalog_clients` | `test_L1_repo_catalog_clients.py` | `APPROVED` (`190L`, `9/9`) |
| **Pha 2** | `L1_persistence` | 7 | `L1_persistence/repo_catalog_creds` | `test_L1_repo_catalog_creds.py` | `APPROVED` (`249L`, `7/7`) |
| **Pha 2** | `L1_persistence` | 8 | `L1_persistence/repo_catalog_legs` | `test_L1_repo_catalog_legs.py` | `APPROVED` (`249L`, `7/7`) |
| **Pha 2** | `L1_persistence` | 9 | `L1_persistence/repo_catalog_providers` | `test_L1_repo_catalog_providers.py` | `APPROVED` (`244L`, `7/7`) |
| **Pha 2** | `L1_persistence` | 10 | `L1_persistence/repo_logs_metrics` | `test_L1_repo_logs_metrics.py` | `APPROVED` (`237L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 11 | `L1_persistence/repo_logs_query` | `test_L1_repo_logs_query.py` | `APPROVED` (`140L`, `10/10`) |
| **Pha 2** | `L1_persistence` | 12 | `L1_persistence/repo_logs_tags_wallet` | `test_L1_repo_logs_tags_wallet.py` | `APPROVED` (`249L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 13 | `L1_persistence/repo_logs_write` | `test_L1_repo_logs_write.py` | `APPROVED` (`248L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 14 | `L1_persistence/repo_routing_drafts` | `test_L1_repo_routing_drafts.py` | `APPROVED` (`200L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 15 | `L1_persistence/repo_routing_records` | `test_L1_repo_routing_records.py` | `APPROVED` (`215L`, `2/2`) |
| **Pha 2** | `L1_persistence` | 16 | `L1_persistence/repo_routing_snapshot` | `test_L1_repo_routing_snapshot.py` | `APPROVED` (`239L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 17 | `L1_persistence/repo_row_codec` | `test_L1_repo_row_codec.py` | `APPROVED` (`242L`, `3/3`) |
| **Pha 2** | `L1_persistence` | 18 | `L1_persistence/schema_ddl` | `test_L1_schema_ddl.py` | `APPROVED` (`179L`, `10/10`) |
| **Pha 2** | `L1_persistence` | 19 | `L1_persistence/schema_statements` | `test_L1_schema_statements.py` | `APPROVED` (`237L`, `2/2`) |
| **Pha 2** | `L1_persistence` | 20 | `L1_persistence/snapshot_ram_cache` | `test_L1_snapshot_ram_cache.py` | `APPROVED` (`227L`, `15/15`) |
| **Pha 2** | `L1_persistence` | 21 | `L1_persistence/snapshot_records` | `test_L1_snapshot_records.py` | `APPROVED` (`211L`, `5/5`) |
| **Pha 2** | `L1_persistence` | 22 | `L1_persistence/sqlite_lock_registry` | `test_L1_sqlite_lock_registry.py` | `APPROVED` (`185L`, `2/2`) |
| **Pha 2** | `L1_persistence` | 23 | `L1_persistence/sqlite_tx` | `test_L1_sqlite_tx.py` | `APPROVED` (`238L`, `12/12`) |
| **Pha 3** | `L2_domain` | 24 | `L2_domain/assistant_ask_nl` | `test_L2_assistant_ask_nl.py` | `APPROVED` (`93L`, `7/7`) |
| **Pha 3** | `L2_domain` | 25 | `L2_domain/assistant_nl_matchers` | `test_L2_assistant_nl_matchers.py` | `APPROVED` (`216L`, `2/2`) |
| **Pha 3** | `L2_domain` | 26 | `L2_domain/assistant_nl_ops_parser` | `test_L2_assistant_nl_ops_parser.py` | `APPROVED` (`198L`, `2/2`) |
| **Pha 3** | `L2_domain` | 27 | `L2_domain/billing_and_cost` | `test_L2_billing_and_cost.py` | `APPROVED` (`131L`, `8/8`) |
| **Pha 3** | `L2_domain` | 28 | `L2_domain/billing_pricing_resolver` | `test_L2_billing_pricing_resolver.py` | `APPROVED` (`229L`, `3/3`) |
| **Pha 3** | `L2_domain` | 29 | `L2_domain/capability_and_gate` | `test_L2_capability_and_gate.py` | `APPROVED` (`160L`, `13/13`) |
| **Pha 3** | `L2_domain` | 30 | `L2_domain/draft_diff_engine` | `test_L2_draft_diff_engine.py` | `APPROVED` (`209L`, `5/5`) |
| **Pha 3** | `L2_domain` | 31 | `L2_domain/draft_ops_engine` | `test_L2_draft_ops_engine.py` | `APPROVED` (`70L`, `6/6`) |
| **Pha 3** | `L2_domain` | 32 | `L2_domain/draft_ops_legs` | `test_L2_draft_ops_legs.py` | `APPROVED` (`246L`, `8/8`) |
| **Pha 3** | `L2_domain` | 33 | `L2_domain/draft_ops_read` | `test_L2_draft_ops_read.py` | `APPROVED` (`247L`, `2/2`) |
| **Pha 3** | `L2_domain` | 34 | `L2_domain/draft_ops_templates` | `test_L2_draft_ops_templates.py` | `APPROVED` (`227L`, `2/2`) |
| **Pha 3** | `L2_domain` | 35 | `L2_domain/draft_validator` | `test_L2_draft_validator.py` | `APPROVED` (`245L`, `6/6`) |
| **Pha 3** | `L2_domain` | 36 | `L2_domain/draft_verify_commit` | `test_L2_draft_verify_commit.py` | `APPROVED` (`236L`, `10/10`) |
| **Pha 3** | `L2_domain` | 37 | `L2_domain/error_script_classifier` | `test_L2_error_script_classifier.py` | `APPROVED` (`235L`, `6/6`) |
| **Pha 3** | `L2_domain` | 38 | `L2_domain/error_script_engine` | `test_L2_error_script_engine.py` | `APPROVED` (`207L`, `8/8`) |
| **Pha 3** | `L2_domain` | 39 | `L2_domain/error_script_rules` | `test_L2_error_script_rules.py` | `APPROVED` (`248L`, `4/4`) |
| **Pha 3** | `L2_domain` | 40 | `L2_domain/request_classifier` | `test_L2_request_classifier.py` | `APPROVED` (`227L`, `9/9`) |
| **Pha 3** | `L2_domain` | 41 | `L2_domain/routing_candidate_picker` | `test_L2_routing_candidate_picker.py` | `APPROVED` (`233L`, `9/9`) |
| **Pha 3** | `L2_domain` | 42 | `L2_domain/routing_overlay_view` | `test_L2_routing_overlay_view.py` | `APPROVED` (`244L`, `5/5`) |
| **Pha 3** | `L2_domain` | 43 | `L2_domain/routing_selector` | `test_L2_routing_selector.py` | `APPROVED` (`250L`, `21/21`) |
| **Pha 3** | `L2_domain` | 44 | `L2_domain/time_window_schedule` | `test_L2_time_window_schedule.py` | `APPROVED` (`136L`, `2/2`) |
| **Pha 4A** | `L4a_cli` | 45 | `L4a_cli/cli_catalog` | `test_L4a_cli_catalog.py` | `APPROVED` (`194L`, `10/10`) |
| **Pha 4A** | `L4a_cli` | 46 | `L4a_cli/cli_catalog_legs_keys` | `test_L4a_cli_catalog_legs_keys.py` | `APPROVED` (`241L`, `7/7`) |
| **Pha 4A** | `L4a_cli` | 47 | `L4a_cli/cli_catalog_providers` | `test_L4a_cli_catalog_providers.py` | `APPROVED` (`250L`, `5/5`) |
| **Pha 4A** | `L4a_cli` | 48 | `L4a_cli/cli_clients` | `test_L4a_cli_clients.py` | `APPROVED` (`152L`, `5/5`) |
| **Pha 4A** | `L4a_cli` | 49 | `L4a_cli/cli_logs_ask` | `test_L4a_cli_logs_ask.py` | `APPROVED` (`242L`, `7/7`) |
| **Pha 4A** | `L4a_cli` | 50 | `L4a_cli/cli_routing_draft` | `test_L4a_cli_routing_draft.py` | `APPROVED` (`215L`, `7/7`) |
| **Pha 4A** | `L4a_cli` | 51 | `L4a_cli/cli_routing_draft_handlers` | `test_L4a_cli_routing_draft_handlers.py` | `APPROVED` (`244L`, `2/2`) |
| **Pha 4A** | `L4a_cli` | 52 | `L4a_cli/cli_runtime` | `test_L4a_cli_runtime.py` | `APPROVED` (`139L`, `14/14`) |
| **Pha 4A** | `L4a_cli` | 53 | `L4a_cli/cli_runtime_core` | `test_L4a_cli_runtime_core.py` | `APPROVED` (`243L`, `3/3`) |
| **Pha 4A** | `L4a_cli` | 54 | `L4a_cli/cli_system_commands` | `test_L4a_cli_system_commands.py` | `APPROVED` (`229L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 55 | `L3_protocol_bridge/bridge_capability_resolver` | `test_L3_bridge_capability_resolver.py` | `APPROVED` (`216L`, `2/2`) |
| **Pha 4B** | `L3_protocol_bridge` | 56 | `L3_protocol_bridge/bridge_client_pool` | `test_L3_bridge_client_pool.py` | `APPROVED` (`222L`, `14/14`) |
| **Pha 4B** | `L3_protocol_bridge` | 57 | `L3_protocol_bridge/bridge_diagnostics` | `test_L3_bridge_diagnostics.py` | `APPROVED` (`247L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 58 | `L3_protocol_bridge/inbound_adapter` | `test_L3_inbound_adapter.py` | `APPROVED` (`193L`, `17/17`) |
| **Pha 4B** | `L3_protocol_bridge` | 59 | `L3_protocol_bridge/inbound_session_freeze` | `test_L3_inbound_session_freeze.py` | `APPROVED` (`249L`, `3/3`) |
| **Pha 4B** | `L3_protocol_bridge` | 60 | `L3_protocol_bridge/outbound_probe_and_pin` | `test_L3_outbound_probe_and_pin.py` | `APPROVED` (`240L`, `6/6`) |
| **Pha 4B** | `L3_protocol_bridge` | 61 | `L3_protocol_bridge/outbound_translator` | `test_L3_outbound_translator.py` | `APPROVED` (`198L`, `23/23`) |
| **Pha 4B** | `L3_protocol_bridge` | 62 | `L3_protocol_bridge/outbound_wire_headers` | `test_L3_outbound_wire_headers.py` | `APPROVED` (`228L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 63 | `L3_protocol_bridge/sse_event_hub` | `test_L3_sse_event_hub.py` | `APPROVED` (`116L`, `2/2`) |
| **Pha 4B** | `L3_protocol_bridge` | 64 | `L3_protocol_bridge/stream_and_response_bridge` | `test_L3_stream_and_response_bridge.py` | `APPROVED` (`248L`, `22/22`) |
| **Pha 4B** | `L3_protocol_bridge` | 65 | `L3_protocol_bridge/stream_live_sse` | `test_L3_stream_live_sse.py` | `APPROVED` (`245L`, `11/11`) |
| **Pha 4B** | `L3_protocol_bridge` | 66 | `L3_protocol_bridge/stream_log_flusher` | `test_L3_stream_log_flusher.py` | `APPROVED` (`241L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 67 | `L3_protocol_bridge/stream_sse_consumer` | `test_L3_stream_sse_consumer.py` | `APPROVED` (`239L`, `8/8`) |
| **Pha 4B** | `L3_protocol_bridge` | 68 | `L3_protocol_bridge/upstream_attempt_io` | `test_L3_upstream_attempt_io.py` | `APPROVED` (`236L`, `8/8`) |
| **Pha 4B** | `L3_protocol_bridge` | 69 | `L3_protocol_bridge/upstream_exec_types` | `test_L3_upstream_exec_types.py` | `APPROVED` (`249L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 70 | `L3_protocol_bridge/upstream_http_executor` | `test_L3_upstream_http_executor.py` | `APPROVED` (`248L`, `26/26`) |
| **Pha 4B** | `L3_protocol_bridge` | 71 | `L3_protocol_bridge/upstream_http_probe` | `test_L3_upstream_http_probe.py` | `APPROVED` (`243L`, `4/4`) |
| **Pha 4B** | `L3_protocol_bridge` | 72 | `L3_protocol_bridge/upstream_stream_outcome` | `test_L3_upstream_stream_outcome.py` | `APPROVED` (`247L`, `3/3`) |
| **Pha 5** | `L4b_http` | 73 | `L4b_http/http_agent_auth` | `test_L4b_http_agent_auth.py` | `APPROVED` (`77L`, `4/4`) |
| **Pha 5** | `L4b_http` | 74 | `L4b_http/http_agent_gateway` | `test_L4b_http_agent_gateway.py` | `APPROVED` (`76L`, `2/2`) |
| **Pha 5** | `L4b_http` | 75 | `L4b_http/http_catalog` | `test_L4b_http_catalog.py` | `APPROVED` (`64L`, `7/7`) |
| **Pha 5** | `L4b_http` | 76 | `L4b_http/http_catalog_keys` | `test_L4b_http_catalog_keys.py` | `APPROVED` (`116L`, `9/9`) |
| **Pha 5** | `L4b_http` | 77 | `L4b_http/http_catalog_legs` | `test_L4b_http_catalog_legs.py` | `APPROVED` (`114L`, `6/6`) |
| **Pha 5** | `L4b_http` | 78 | `L4b_http/http_catalog_probe` | `test_L4b_http_catalog_probe.py` | `APPROVED` (`103L`, `3/3`) |
| **Pha 5** | `L4b_http` | 79 | `L4b_http/http_clients` | `test_L4b_http_clients.py` | `APPROVED` (`104L`, `4/4`) |
| **Pha 5** | `L4b_http` | 80 | `L4b_http/http_control_support` | `test_L4b_http_control_support.py` | `APPROVED` (`120L`, `3/3`) |
| **Pha 5** | `L4b_http` | 81 | `L4b_http/http_health_sse` | `test_L4b_http_health_sse.py` | `APPROVED` (`113L`, `10/10`) |
| **Pha 5** | `L4b_http` | 82 | `L4b_http/http_logs_dashboard` | `test_L4b_http_logs_dashboard.py` | `APPROVED` (`114L`, `4/4`) |
| **Pha 5** | `L4b_http` | 83 | `L4b_http/http_logs_tags_export` | `test_L4b_http_logs_tags_export.py` | `APPROVED` (`119L`, `4/4`) |
| **Pha 5** | `L4b_http` | 84 | `L4b_http/http_proxy` | `test_L4b_http_proxy.py` | `APPROVED` (`118L`, `12/12`) |
| **Pha 5** | `L4b_http` | 85 | `L4b_http/http_proxy_auth` | `test_L4b_http_proxy_auth.py` | `APPROVED` (`120L`, `5/5`) |
| **Pha 5** | `L4b_http` | 86 | `L4b_http/http_routing` | `test_L4b_http_routing.py` | `APPROVED` (`62L`, `11/11`) |
| **Pha 5** | `L4b_http` | 87 | `L4b_http/http_routing_drafts` | `test_L4b_http_routing_drafts.py` | `APPROVED` (`74L`, `2/2`) |
| **Desktop** | `L4a_cli` | 88 | `L4a_cli/cli_tray_icon` | `test_L4a_cli_tray_icon.py` | `APPROVED` (`195L`, `3/3`) |
| **Desktop** | `L4a_cli` | 89 | `L4a_cli/cli_tray_daemon` | `test_L4a_cli_tray_daemon.py` | `APPROVED` (`245L`, `5/5`) |
| **Desktop** | `L4a_cli` | 90 | `L4a_cli/cli_tray_platform` | `test_L4a_cli_tray_platform.py` | `APPROVED` (`239L`, `8/8`) |
| **Desktop** | `L4a_cli` | 91 | `L4a_cli/cli_tray_app` | `test_L4a_cli_tray_app.py` | `APPROVED` (`248L`, `5/5`) |
| **Log v0.4.0** | `L0_foundation` | 92 | `L0_foundation/log_correlation` | `test_L0_log_correlation.py` | `APPROVED` (`240L`, `5/5`) |
| **Log v0.4.0** | `L1_persistence` | 93 | `L1_persistence/schema_logging_ddl` | `test_L1_schema_logging_ddl.py` | `APPROVED` (`117L`, `1/1`) |
| **Log v0.4.0** | `L1_persistence` | 94 | `L1_persistence/repo_logs_diagnostics` | `test_L1_repo_logs_diagnostics.py` | `APPROVED` (`250L`, `4/4`) |
| **Log v0.4.0** | `L1_persistence` | 95 | `L1_persistence/sqlite_log_writer` | `test_L1_sqlite_log_writer.py` | `APPROVED` (`247L`, `3/3`) |
| **Log v0.4.0** | `L3_protocol_bridge` | 96 | `L3_protocol_bridge/log_event_codec` | `test_L3_log_event_codec.py` | `APPROVED` (`222L`, `2/2`) |
| **Log v0.4.0** | `L3_protocol_bridge` | 97 | `L3_protocol_bridge/log_event_pipeline` | `test_L3_log_event_pipeline.py` | `APPROVED` (`237L`, `5/5`) |
| **Log v0.4.0** | `L4a_cli` | 98 | `L4a_cli/cli_logs_diagnostics` | `test_L4a_cli_logs_diagnostics.py` | `APPROVED` (`131L`, `4/4`) |
| **Log v0.4.0** | `L4b_http` | 99 | `L4b_http/http_logs_diagnostics` | `test_L4b_http_logs_diagnostics.py` | `APPROVED` (`87L`, `6/6`) |
| **Wire 0.3.7** | `L3_protocol_bridge` | 100 | `L3_protocol_bridge/wire_trace_recorder` | `test_L3_wire_trace_recorder.py` | `APPROVED` (`246L`, `5/5`) |
| **Turn 0.4.0** | `L1_persistence` | 101 | `L1_persistence/turn_usage_tracker` | `test_L1_turn_usage_tracker.py` | `APPROVED` (`249L`, `7/7`) |
| **Turn 0.4.0–0.4.1** | `L2_domain` | 102 | `L2_domain/turn_limit_policy` | `test_L2_turn_limit_policy.py` | `APPROVED` (`240L`, `9/9`) |
| **v0.4.8 M1** | `L1_persistence` | 103 | `L1_persistence/schema_chain_ddl` | `test_L1_schema_chain_ddl.py` | `APPROVED` (`71L`, `2/2`) |
| **v0.4.8 M1** | `L1_persistence` | 104 | `L1_persistence/repo_catalog_policy` | `test_L1_repo_catalog_policy.py` | `APPROVED` (`248L`, `6/6`) |
| **v0.4.8 M1** | `L1_persistence` | 105 | `L1_persistence/repo_template_chains` | `test_L1_repo_template_chains.py` | `APPROVED` (`220L`, `4/4`) |
| **v0.4.8 M1** | `L1_persistence` | 106 | `L1_persistence/turn_session_tracker` | `test_L1_turn_session_tracker.py` | `APPROVED` (`248L`, `4/4`) |
| **v0.4.8 M2** | `L2_domain` | 107 | `L2_domain/turn_limit_validator` | `test_L2_turn_limit_validator.py` | `APPROVED` (`92L`, `3/3`) |
| **v0.4.8 M2** | `L2_domain` | 108 | `L2_domain/chain_expander` | `test_L2_chain_expander.py` | `APPROVED` (`249L`, `7/7`) |
| **v0.4.8 M2** | `L2_domain` | 109 | `L2_domain/draft_ops_chains` | `test_L2_draft_ops_chains.py` | `APPROVED` (`250L`, `4/4`) |
| **v0.4.8 M3** | `L3_protocol_bridge` | 110 | `L3_protocol_bridge/outbound_ua_policy` | `test_L3_outbound_ua_policy.py` | `APPROVED` (`230L`, `5/5`) |
| **v0.4.8 M4** | `L4a_cli` | 111 | `L4a_cli/cli_catalog_validation` | `test_L4a_cli_catalog_validation.py` | `APPROVED` (`66L`, `3/3`) |
| **v0.4.8 M4** | `L4a_cli` | 112 | `L4a_cli/cli_routing_draft_chains` | `test_L4a_cli_routing_draft_chains.py` | `APPROVED` (`207L`, `2/2`) |
| **v0.4.8 M4** | `L4b_http` | 113 | `L4b_http/http_catalog_validation` | `test_L4b_http_catalog_validation.py` | `APPROVED` (`97L`, `4/4`) |
| **v0.4.8 M4** | `L4b_http` | 114 | `L4b_http/http_routing_sim` | `test_L4b_http_routing_sim.py` | `APPROVED` (`107L`, `1/1`) |
| **v0.4.14–0.4.15** | `L2_domain` | 115 | `L2_domain/error_script_custom_rules` | `test_L2_error_script_custom_rules.py` | `APPROVED` (`249L`, `7/7`) |
| **v0.5.0 Logs** | `L1_persistence` | 116 | `L1_persistence/logs_filter_spec` | `test_L1_logs_filter_spec.py` | `APPROVED` (`244L`, `5/5`) |
| **v0.5.0 Logs** | `L1_persistence` | 117 | `L1_persistence/repo_logs_export_facets` | `test_L1_repo_logs_export_facets.py` | `APPROVED` (`248L`, `5/5`) |
| **v0.5.0 Logs** | `L4a_cli` | 118 | `L4a_cli/cli_logs_filters` | `test_L4a_cli_logs_filters.py` | `APPROVED` (`237L`, `4/4`) |
| **v0.5.0 Logs** | `L4b_http` | 119 | `L4b_http/http_logs_filter_params` | `test_L4b_http_logs_filter_params.py` | `APPROVED` (`118L`, `5/5`) |
| **v0.5.1 Lim/Sess** | `L1_persistence` | 120 | `L1_persistence/repo_logs_limit_index` | `test_L1_repo_logs_limit_index.py` | `APPROVED` (`203L`, `1/1`) |
| **v0.5.1 Lim/Sess** | `L1_persistence` | 121 | `L1_persistence/repo_logs_limit_usage` | `test_L1_repo_logs_limit_usage.py` | `APPROVED` (`162L`, `6/6`) |
| **v0.5.1 Lim/Sess** | `L1_persistence` | 122 | `L1_persistence/repo_logs_sessions` | `test_L1_repo_logs_sessions.py` | `APPROVED` (`235L`, `3/3`) |
| **v0.5.1 Lim/Sess** | `L4a_cli` | 123 | `L4a_cli/cli_logs_sessions` | `test_L4a_cli_logs_sessions.py` | `APPROVED` (`100L`, `2/2`) |
| **v0.5.1 Lim/Sess** | `L4b_http` | 124 | `L4b_http/http_logs_sessions` | `test_L4b_http_logs_sessions.py` | `APPROVED` (`79L`, `2/2`) |
| **v0.5.3–0.5.4** | `L2_domain` | 125 | `L2_domain/stream_health_guard` | `test_L2_stream_health_guard.py` | `APPROVED` (`153L`, `6/6`) |
| **v0.5.3–0.5.4** | `L3_protocol_bridge` | 126 | `L3_protocol_bridge/stream_precommit_shield` | `test_L3_stream_precommit_shield.py` | `APPROVED` (`247L`, `19/19`, audit `0.7.6`) |
| **v0.5.9 Proxy** | `L4b_http` | 127 | `L4b_http/http_proxy_path_adapter` | `test_L4b_http_proxy_path_adapter.py` | `APPROVED` (`114L`, `71/71`) |
| **v0.5.10 Resume** | `L3_protocol_bridge` | 128 | `L3_protocol_bridge/inbound_history_turns` | `test_L3_inbound_history_turns.py` | `APPROVED` (`141L`, `15/15`) |
| **v0.5.15 Users** | `L1_persistence` | 129 | `L1_persistence/ui_users_store` | `test_L1_ui_users_store.py` | `APPROVED` (`224L`, `6/6`) |
| **v0.5.15 Users** | `L4b_http` | 130 | `L4b_http/http_ui_users` | `test_L4b_http_ui_users.py` | `APPROVED` (`90L`, `4/4`) |


### Kiểm chứng `0.8.38` (2026-12-16)

HTTP403 `client_not_allowed` theo bảng4xx/custom: RED9ca unit/contract và21ca tích hợp trước sửa; GREEN cụm chính200PASS (B1–B9/design,1B10deselected),35ca tích hợp mới,409ca caller/stream/quota và59ca kiểm lại tích hợp/guard/design. Classifier/engine/budget238/250/250dòng, giữ `IMPLEMENTED` chờ B10 trên cây sạch sau version-sync bắt buộc. Web build222modules,49files/261testsPASS; GET bundle0.8.38 thành công, backend `/health` lúc19:55vẫn0.8.37. [Biên nhận và giới hạn](../docs/investigations/cases/INV-20261216-007-xing8-client-not-allowed.md#bản-vá0838--đưa-http403-client_not_allowed-về-bảng-đã-lưu); chưa restart hoặc kiểm upstream thật.

### Kiểm chứng `0.8.37` (2026-12-16)

`gateway_concurrency_limit` đi qua bảng Error Script: RED13lỗi trước sửa; cụm chính evidence/classifier/engine/terminal/budget/integration/B1–B9/design đạt `341 passed, 1 deselected`, caller/recovery/telemetry/shield/cache-pause đạt `172 passed`. Web build222modules, Vitest49files/261tests; bundle0.8.37. Giữ `IMPLEMENTED` cho evidence vì B10 loại khi đồng bộ version UI bắt buộc. [Kết quả và giới hạn](../docs/investigations/cases/INV-20261216-006-dudu-concurrency-script-stop.md#10-bản-vá-0837-theo-yêu-cầu-người-dùng); backend live chưa restart.

### Kiểm chứng `0.8.36` (2026-12-16)

Tăng mặc định byte `8 → 256 MiB`: 6 ca mới RED trước sửa; cụm chính/caller 151 ca chức năng PASS. Lần tích hợp có 174 PASS và một lỗi B9 do định dạng biên nhận hai ATOM replay có sẵn; đã chạy lại replay 82 PASS và chuẩn hóa biên nhận. B1–B9/design-version kiểm lại đạt `24 passed, 1 deselected`; B10 loại vì đồng bộ version UI bắt buộc. Stream công cụ rawSSE>8MiB hoàn tất và giữ nguyên tham số ở tap/replay; boundary256MiB và override nhỏ vẫn chặn đúng. Web build222modules, Vitest49files/261tests. Các atom sửa source giữ `IMPLEMENTED` chờ B10 trên cây sạch. [Cơ sở, kết quả và giới hạn](../docs/investigations/cases/INV-20261216-004-cflai-buffer-byte-limit.md#bản-vá-0836--tăng-mặc-định-theo-yêu-cầu-người-dùng). Chưa rollout.

### Kiểm chứng `0.8.35` (2026-12-16)

SSE `upstream_http2_stream_error` theo bảng đã lưu: cụm evidence/engine/classifier/terminal/cache-pause/budget, 13 ca tích hợp mới và B1–B9/design/version đạt `302 passed, 1 deselected`; caller/recovery/commit/telemetry đạt `245 passed`. Web build `222` modules, Vitest `49 files / 261 tests` PASS. Atom evidence vẫn `243` dòng và `IMPLEMENTED` vì B10 bị loại khi đồng bộ phiên bản UI bắt buộc. [Bằng chứng và giới hạn](../docs/investigations/cases/INV-20261216-002-cflai-http2-script-stop.md#bằng-chứng-bản-vá-0835); chưa rollout.

### Kiểm chứng `0.8.34` (2026-12-16)

`404/405` tuân theo bảng Error Script: cụm classifier/engine/outcome/budget/tích hợp đạt `120 passed`; caller/recovery/custom-rules/wire và B1–B9 đạt `175 passed, 1 deselected`. Hồ sơ stream runtime direct/buffered mới/cũ cùng tap/replay và guard tài liệu/version đạt `31 passed`. Ba atom production có `238/248/249` dòng; giữ `IMPLEMENTED` vì B10 bị loại khi đồng bộ version UI bắt buộc trên cây dirty. Web build `0.8.34` đạt `222` modules, Vitest `261/261`. [Bằng chứng và giới hạn](../docs/investigations/cases/INV-20261216-001-cflai-404-next-leg.md#bằng-chứng-bản-vá-0834); chưa rollout.

### Replay fallback `0.8.32–0.8.33` · đối chiếu tài liệu bước 8

[Bàn giao bước 5–7](../docs/backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md) ghi cụm hồi quy `382 passed, 1 deselected`; full suite bước 7 trên `d07b114` (`0.8.34`) đạt `2840 passed, 1 deselected` và B10 riêng `1 passed`. Bước 8 trên `171d8d9` (`0.8.35`) xác nhận code/test của `replay_route`, `responses_replay`, `replay_store`, `session_continuity` cùng cấu hình không đổi từ mốc đó. Cập nhật `replay_route/ATOM.md` sang `APPROVED` dựa trên bằng chứng đã lưu; ba atom còn lại giữ `APPROVED`. Đây là phiên chỉ sửa Markdown, không chạy lại full suite, không nâng version và chưa kiểm live/chất lượng session dài. Các trạng thái `IMPLEMENTED` ở các mục BUG cũ bên dưới là lịch sử của chính các mốc đó.

### Kiểm chứng `0.8.20` (2026-12-15)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L3_protocol_bridge/continuity_route` | 14/14 | IMPLEMENTED |

BUG-03 đạt ca 03 của [bộ tái hiện](../docs/backend/ROUTING-REPRO-0.8.15.md#L168-L175), `162/162` ca dự phòng/replay/pause/sự cố và `112/112` ca hồi quy issuer, retry, executor, ngân sách và bridge. Chờ kiểm lại B10 trên cây tích hợp sạch trước khi chuyển atom sang `APPROVED`. [Nhật ký và giới hạn kiểm chứng](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao).

### Kiểm chứng `0.8.19` (2026-12-15)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L3_protocol_bridge/continuity_route` | 13/13 | IMPLEMENTED |
| `L3_protocol_bridge/upstream_http_executor` | 32/32 | IMPLEMENTED |

BUG-01 đạt `5/5` ca [turn_limit_recheck](../tests/integration/test_turn_limit_recheck.py) và `46/46` ca `test_continuity_incident`. Ca 01 của [bộ tái hiện](../docs/backend/ROUTING-REPRO-0.8.15.md#L128-L147) đạt. Chờ kiểm lại B10 trên cây tích hợp sạch trước khi chuyển hai atom sang `APPROVED`. [Nhật ký và giới hạn kiểm chứng](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao).

### Kiểm chứng `0.8.18` (2026-12-15)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L3_protocol_bridge/replay_route` | 57/57 | IMPLEMENTED |
| `L3_protocol_bridge/continuity_route` | 13/13 | IMPLEMENTED |

BUG-02 đạt cả 15 ca `issuer_fence`. Chờ kiểm lại B10 trên cây tích hợp sạch trước khi chuyển hai atom sang `APPROVED`. [Nhật ký và giới hạn kiểm chứng](../docs/backend/ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao).

### Kiểm chứng `0.8.16` (2026-12-15)

Ngoại tuyến đạt 34/34 ca [error_script_evidence](atoms/L2_domain/error_script_evidence/ATOM.md) và 7/7 ca [wire_trace_recorder](atoms/L3_protocol_bridge/wire_trace_recorder/ATOM.md). Bốn ca bridge kiểm tra `retry(2)` cùng cặp rồi chuyển leg trong cả `direct` và `buffered`, có và không có alias công cụ.

### Kiểm chứng `0.8.14` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Phạm vi |
|---|---|---|
| `L3_protocol_bridge/replay_route` | 36/36 | Tuyến tắt, nguồn đã biết, mất thông tin nguồn, live và buffered |

### Kiểm chứng P10 `0.8.10` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L1_persistence/repo_client_continuity` | 31/31 | APPROVED |
| `L2_domain/client_continuity` | 25/25 | APPROVED |
| `L2_domain/stream_migration` | 7/7 | APPROVED |
| `L4a_cli/cli_client_continuity` | 9/9 | APPROVED |
| `L4a_cli/cli_catalog_providers` | 9/9 | APPROVED |
| `L4b_http/http_client_continuity` | 7/7 | APPROVED |
| `L4b_http/http_catalog` | 9/9 | APPROVED |

Đạt 368 ca gồm B1–B9 và [đối chiếu REST với CLI](../tests/integration/test_unified_recovery_rest.py). [B10 và bàn giao P11](../docs/backend/UNIFIED-RECOVERY-PLAN.md).

### Kiểm chứng P09 `0.8.9` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L0_foundation/stream_delivery` (mới) | 8/8 | APPROVED |
| `L1_persistence/repo_client_continuity` | 30/30 | APPROVED |
| `L2_domain/continuity_policy` | 33/33 | APPROVED |
| `L2_domain/stream_migration` (mới) | 5/5 | APPROVED |
| `L2_domain/client_continuity` | 24/24 | APPROVED |
| `L4a_cli/cli_client_continuity` | 9/9 | APPROVED |

Đạt 320 ca gồm B1–B9 và [chuyển đổi qua CLI với SQLite tạm, ASGI và snapshot](../tests/integration/test_unified_recovery_cli.py). [Bàn giao P10](../docs/backend/UNIFIED-RECOVERY-PLAN.md).

### Kiểm chứng P08 `0.8.8` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L2_domain/session_continuity` | 9/9 | APPROVED |
| `L3_protocol_bridge/upstream_http_executor` | 32/32 | APPROVED |
| `L3_protocol_bridge/stream_and_response_bridge` | 24/24 | APPROVED |
| `L3_protocol_bridge/bridge_error_response` | 4/4 | APPROVED |
| `L3_protocol_bridge/stream_live_sse` | 39/39 | APPROVED |
| `L3_protocol_bridge/stream_log_flusher` | 5/5 | APPROVED |
| `L4b_http/http_proxy_heartbeat` | 11/11 | APPROVED |
| `L4b_http/http_proxy_wait` | 8/8 | APPROVED |

Đạt 686 ca hồi quy gồm B1–B9, [8 ca HTTP](../tests/integration/test_unified_recovery_http.py) và [12 ca telemetry](../tests/integration/test_unified_recovery_telemetry.py). Kết quả B10 và [bàn giao P09](../docs/backend/UNIFIED-RECOVERY-PLAN.md).

### Kiểm chứng P07 `0.8.7` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L2_domain/continuity_policy` | 33/33 | APPROVED |
| `L2_domain/client_continuity` | 22/22 | APPROVED |
| `L3_protocol_bridge/continuity_route` | 8/8 | APPROVED |
| `L3_protocol_bridge/stream_recovery_budget` | 41/41 | APPROVED |
| `L3_protocol_bridge/stream_buffered_recovery` | 5/5 | APPROVED |
| `L3_protocol_bridge/stream_and_response_bridge` | 24/24 | APPROVED |

Đạt 46 ca [mô phỏng sự cố](../tests/integration/test_continuity_incident.py) và 9 ca [giới hạn tại bridge](../tests/integration/test_unified_recovery_bridge.py). [Bàn giao P08](../docs/backend/UNIFIED-RECOVERY-PLAN.md).

### Kiểm chứng P06 `0.8.6` (2026-12-14)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L2_domain/error_script_evidence` | 23/23 | APPROVED |
| `L2_domain/error_script_engine` | 25/25 | APPROVED |
| `L3_protocol_bridge/upstream_exec_types` | 4/4 | APPROVED |
| `L3_protocol_bridge/upstream_stream_outcome` | 6/6 | APPROVED |

Đạt 14 ca tích hợp [quyết định lỗi stream](../tests/integration/test_unified_recovery_errors.py). Cờ nội bộ `unified_stream_errors` mặc định tắt. Xem [bàn giao P07](../docs/backend/UNIFIED-RECOVERY-PLAN.md).

### Hook cache hit `0.8.5` (2026-12-14)

| Atom mới | Tx | Kiểm thử độc lập | Trạng thái |
|---|---|---:|---|
| [L2_domain/cache_hit_guard](atoms/L2_domain/cache_hit_guard/ATOM.md) | none | 7/7 | APPROVED |

Thêm 4 ca tích hợp qua `tests/integration/test_cache_hit_guard.py` cho JSON, live SSE, buffered SSE, retry, reload snapshot và SQLite tạm. [Quy tắc](../docs/backend/CACHE-HIT-GUARD.md).

### Bộ đệm provider và Wire `0.8.4` (2026-12-13)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L1_persistence/repo_catalog_policy` | 10/10 | APPROVED |
| `L3_protocol_bridge/stream_recovery_budget` | 39/39 | APPROVED |
| `L3_protocol_bridge/wire_trace_recorder` | 6/6 | APPROVED |

### Kiểm chứng P05 `0.8.3` (2026-12-13)

| Atom | Số ca đạt ngoại tuyến | Trạng thái |
|---|---:|---|
| `L2_domain/session_continuity` | 6/6 | APPROVED |
| `L3_protocol_bridge/continuity_route` | 7/7 | APPROVED |
| `L3_protocol_bridge/stream_recovery_budget` | 33/33 | APPROVED |
| `L3_protocol_bridge/upstream_http_executor` | 31/31 | APPROVED |
| `L3_protocol_bridge/upstream_http_probe` | 13/13 | APPROVED |

### Session Continuity & Adaptive Failover `0.8.0` (2026-12-13)

Thêm 11 atoms, tổng `175` (baseline `164`). Một ngân sách monotonic cho toàn request (`L2/continuity_policy` + `L2/session_continuity`) thay cho timeout rời rạc theo attempt; `L3/continuity_route` giới hạn từng attempt theo ngân sách còn lại, giữ reserve cho provider độc lập và loại failure domain đã loop; `L2/error_script_evidence` gom bằng chứng có cấu trúc (`error.code`, `status_code`) để `request_loop_detected` của relay thành lỗi hạ tầng chứ không phải payload client. Live, buffered và JSON dùng chung classifier đó (`L3/stream_progress`, `L3/stream_live_sse`, `L3/stream_buffered_recovery`, `L3/stream_terminal_error`, `L3/stream_post_byte_outcome`). `L4b/http_proxy` tách thành `http_proxy_response` + `http_proxy_heartbeat`, giám sát `http.disconnect` trước headers cho cả ba chế độ; `http_flight_policy` + `http_singleflight` gộp retry trùng chỉ khi client cung cấp idempotency key tường minh. `L3/issuer_fence` chặn gửi `encrypted_content` sang issuer khác. Không đổi DDL, không mutate routing/catalog/credential, giữ cache identity trên same-pair retry. Hợp đồng/cấu hình/rollback: [SESSION-CONTINUITY](../docs/backend/SESSION-CONTINUITY.md); tái hiện incident: [CONTINUITY-INCIDENT](../docs/backend/CONTINUITY-INCIDENT.md).

| # | Atom | Test File `tests/atoms/` | Kết quả riêng |
|---|---|---|---|
| 165 | `L2_domain/continuity_policy` | `test_L2_continuity_policy.py` | `APPROVED`, `12/12` (2 hàm), `96L` |
| 166 | `L2_domain/session_continuity` | `test_L2_session_continuity.py` | `APPROVED`, `4/4`, `183L` |
| 167 | `L2_domain/error_script_evidence` | `test_L2_error_script_evidence.py` | `APPROVED`, `22/22` (4 hàm), `98L` |
| 168 | `L3_protocol_bridge/continuity_route` | `test_L3_continuity_route.py` | `APPROVED`, `4/4` (2 hàm), `149L` |
| 169 | `L3_protocol_bridge/bridge_error_response` | `test_L3_bridge_error_response.py` | `APPROVED`, `4/4` (1 hàm), `72L` |
| 170 | `L3_protocol_bridge/stream_progress` | `test_L3_stream_progress.py` | `APPROVED`, `5/5`, `180L` |
| 171 | `L3_protocol_bridge/issuer_fence` | `test_L3_issuer_fence.py` | `APPROVED`, `7/7` (3 hàm), `30L` |
| 172 | `L4b_http/http_proxy_response` | `test_L4b_http_proxy_response.py` | `APPROVED`, `3/3`, `111L` |
| 173 | `L4b_http/http_proxy_heartbeat` | `test_L4b_http_proxy_heartbeat.py` | `APPROVED`, `6/6`, `86L` |
| 174 | `L4b_http/http_flight_policy` | `test_L4b_http_flight_policy.py` | `APPROVED`, `38/38` (7 hàm), `90L` |
| 175 | `L4b_http/http_singleflight` | `test_L4b_http_singleflight.py` | `APPROVED`, `10/10` (8 hàm), `119L` |

Integration đi kèm: `tests/integration/test_continuity_deadline.py` (3), `test_continuity_relay.py` (3), `test_continuity_http.py` (4), `test_continuity_protocol.py` (5 hàm / 57 scenario 4 giao thức × json/live/buffered), `test_continuity_flight.py` (5), `test_continuity_incident.py` (5). Tất cả offline, fake clock + `httpx.MockTransport` + ASGI fixture, không chờ thời gian thật.

### Provider buffered recovery opt-in `0.7.15` (2026-12-11)

Không thêm atom (tổng giữ `164`). `providers.extra.buffered_stream_recovery` (bool strict, mặc định tắt) lưu qua shared `L1/repo_catalog_policy.merge_provider_extra`; CLI `provider add|create|update --buffered-stream-recovery|--no-buffered-stream-recovery`; Web UI switch trong form Provider. Runtime `L3/stream_recovery_budget.resolve_stream_recovery`: policy môi trường khớp thắng, sau đó mới tới strict `true` trên provider của candidate streaming đầu tiên đủ điều kiện (budget mặc định 8 MiB/120s/1 lượt gọi thêm); tuple `ExecutionOptions` tường minh override, `()` tắt. `L4b_http/http_proxy` bật theo dõi disconnect trước headers cả khi chỉ bật qua provider. Không đổi DDL, classifier, shield, cache identity. Hợp đồng: [STREAM-RECOVERY §2.1](../docs/backend/STREAM-RECOVERY.md). Kết quả và giới hạn: [CHANGELOG](../CHANGELOG.md#0715--2026-12-11).

| Atom | Test File `tests/atoms/` | Kết quả riêng (`2026-12-11`) |
|---|---|---|
| `L1_persistence/repo_catalog_policy` | `test_L1_repo_catalog_policy.py` | `8/8` (`250L`) |
| `L1_persistence/repo_catalog_providers` | `test_L1_repo_catalog_providers.py` | `26/26` |
| `L4a_cli/cli_catalog` | `test_L4a_cli_catalog.py` | `10/10` (`210L`) |
| `L4a_cli/cli_catalog_providers` | `test_L4a_cli_catalog_providers.py` | `9/9` (`249L`) |
| `L4b_http/http_catalog` | `test_L4b_http_catalog.py` | `8/8` |
| `L3_protocol_bridge/stream_recovery_budget` | `test_L3_stream_recovery_budget.py` | `29/29` (`175L`) |
| `L4b_http/http_proxy` | `test_L4b_http_proxy.py` | `16/16` (`120L`) |

### Telemetry VISION zero-content `0.7.14` (2026-12-11)

Thêm 3 atoms, tổng `164` (baseline `161`). Ghi metadata ảnh zero-content ở `inbound`, `client_req` (trước translation) và `upstream_req` (sau translation); chỉ phát khi profile là `VISION`, không có collector thì no-op trước mọi scan. Không đổi payload/header/cache identity, không fetch URL/file_id, không decode toàn ảnh. Hợp đồng và cách tra log: [VISION-REQUEST-TELEMETRY](../docs/backend/VISION-REQUEST-TELEMETRY.md). Kết quả và giới hạn: [CHANGELOG](../CHANGELOG.md#0714--2026-12-11).

| # | Atom | Test File `tests/atoms/` | Kết quả riêng |
|---|---|---|---|
| 162 | `L0_foundation/vision_image_probe` | `test_L0_vision_image_probe.py` | `APPROVED`, `58/58`, `180L` |
| 163 | `L0_foundation/vision_payload_metrics` | `test_L0_vision_payload_metrics.py` | `APPROVED`, `34/34`, `203L` |
| 164 | `L3_protocol_bridge/vision_request_diagnostics` | `test_L3_vision_request_diagnostics.py` | `APPROVED`, `12/12`, `73L` |

Gắn tích hợp: `L3/inbound_adapter` (stage `inbound`, trong `bind_log_context` nên vẫn ghi khi gate/unassigned), `L3/upstream_attempt_io.prepare_attempt_wire` (2 stage quanh `translate_for_attempt`, giữ nguyên `tx` trả về), `L3/log_event_codec` (allowlist 5 key đếm số mới; key `*_token` khác vẫn bị redact).

Kiểm chứng: focused + caller **121 passed** (`4.98s`), đo lại cuối phiên **132 passed** (`2.67s`); integration `test_vision_metadata_contract.py` **109 passed** (`4.58s`, đo lại `3.18s`) phủ tap/replay × live/buffered, retry giữ identity, gate `503` vẫn log `inbound`, SQLite roundtrip, không lộ `image_url`/`call_id`, `context_json <= 4096` bytes; caller + architecture **127 passed, 1 deselected** (`66.87s`); design/version **24 passed, 1 deselected** (`20.56s`, gồm `test_arch_guard.py -k "not test_b10_ui_untouched"`). `B10` loại vì `ui/` dirty sẵn + buộc đồng bộ version/rebuild. Chưa rollout, chưa verify upstream/tokenization vendor thật.

### Hook khóa thời gian `0.7.13` (2026-12-07)

Thêm 3 atoms, tổng `161` (baseline `158`); khóa chỉ gắn với leg mở rộng kế tiếp, nhiều khoảng hợp OR và nhiều khóa liên tiếp kết hợp AND. Gate dùng chung cho định tuyến thật và mô phỏng; dữ liệu snapshot bất biến được sao chép đệ quy, không đổi payload hoặc trạng thái key. Hợp đồng và cách dùng: [TIME-LOCK-HOOK-SPEC](../docs/backend/TIME-LOCK-HOOK-SPEC.md). Kết quả tích hợp và giới hạn: [CHANGELOG](../CHANGELOG.md#0713--2026-12-07).

| # | Atom | Test File `tests/atoms/` | Kết quả riêng |
|---|---|---|---|
| 159 | `L0_foundation/time_lock_policy` | `test_L0_time_lock_policy.py` | `APPROVED`, `41/41`, `70L` |
| 160 | `L2_domain/draft_hook_config` | `test_L2_draft_hook_config.py` | `APPROVED`, `5/5`, `51L` |
| 161 | `L2_domain/chain_hook_policy` | `test_L2_chain_hook_policy.py` | `APPROVED`, `4/4`, `98L` |

### Exact terminal code `0.7.8` (2026-12-07)

`INV-20261207-001`: chỉ thêm điều kiện exact `error.code == upstream_stream_read_error` tại shared terminal classifier sau auth/quota/policy/invalid. Không thêm atom; giữ `158` atoms và cache identity. Live đã commit chỉ một `server_error`/502 giữ cause/upstream_code; buffered opt-in đủ điều kiện retry cùng key/leg trong budget trước gate fallback. Sai ở classifier 0.7.7: exact code/message của ca này rơi vào force_stop; đúng từ 0.7.8: exact code được nhận transient sau các guard ưu tiên.

Lệnh từ repo root: `python.exe -m pytest -q tests/atoms/test_L3_stream_terminal_error.py tests/atoms/test_L3_stream_recovery_budget.py tests/atoms/test_L3_stream_live_sse.py`. Bằng chứng agent chính ngày 2026-12-07: RED `13 failed, 96 passed` (`10.81s`) → GREEN `109 passed` (`6.57s`). Integration đã dùng reserved `web_search` + actual mode capture: `38 passed` (`39.80s`), review độc lập `18 passed, 20 deselected` (`30.74s`). Kết quả `38 passed` (`12.28s`) trước đó bị rút khỏi bằng chứng replay vì ordinary tool có alias rỗng. Corrected prepatch emulation RED `13 failed, 25 deselected` (`7.98s`) chạy process riêng, chỉ thay exact-code condition/rebind export trong RAM trước `pytest.main`, không sửa production file; caller suite `116 passed, 1 failed` (`31.02s`): failure shield `test_id479_xingchi_prelude_json_error_delta_held_prebyte_no_leak` kế thừa đòi 502 cho `invalid_request_error` trong khi classifier 0.7.7 trả 400, vẫn fail khi gỡ điều kiện exact-code trong RAM; giữ assertion. Lệnh và bằng chứng đầy đủ tại [STREAM-RECOVERY](../docs/backend/STREAM-RECOVERY.md) và [CHANGELOG](../CHANGELOG.md#078--2026-12-07).

Điều kiện dừng: không đổi assertion/guard hoặc cơ chế auth/quota/policy/invalid để làm xanh ca lệch baseline; báo kết quả thực. Chưa rollout, gọi upstream trả phí hoặc verify live/thiết bị; không thay runtime/catalog/DB. Số liệu 0.7.7 bên dưới là lịch sử.

### Terminal SSE và buffered recovery `0.7.7` (2026-12-06)

Thêm 5 atoms, tổng `158` (baseline `153`); live vẫn là mặc định. Hợp đồng/cấu hình/giới hạn và bằng chứng tại [STREAM-RECOVERY](../docs/backend/STREAM-RECOVERY.md), hồ sơ [INV-20261206-001 §9.2](../docs/investigations/cases/INV-20261206-001-xing5-postcommit-upstream-failure-harness-recovery.md#92-bản-vá-source-077-và-bằng-chứng-mới-2026-12-06). Không sửa Harness, không đổi catalog/DB live hoặc restart/reload process phục vụ.

| # | Atom | Test File `tests/atoms/` | Kiểm chứng mới |
|---|---|---|---|
| 154 | `L2_domain/stream_recovery_policy` | `test_L2_stream_recovery_policy.py` | `17/17`, `73L` |
| 155 | `L3_protocol_bridge/stream_recovery_budget` | `test_L3_stream_recovery_budget.py` | `12/12`, `169L` |
| 156 | `L3_protocol_bridge/stream_buffered_recovery` | `test_L3_stream_buffered_recovery.py` | `4/4`, `135L` |
| 157 | `L3_protocol_bridge/stream_terminal_error` | `test_L3_stream_terminal_error.py` | `40/40`, `84L` |
| 158 | `L4b_http/http_proxy_wait` | `test_L4b_http_proxy_wait.py` | `6/6`, `51L` |

Cụm buffer/executor/consumer/probe/bridge: `106/106` PASS; terminal/live: `62/62` PASS; installed SDK + integration: `35/35` PASS (lần cuối `34.58s`). HTTP disconnect + proxy + architecture: `28 passed, 1 deselected`. Guard kiến trúc cuối: `9 passed, 1 deselected` (`30.48s`). B10 riêng vẫn FAIL đúng thiết kế vì chỉ có `ui/AGENTS.md`, `ui/package.json`, `ui/package-lock.json` thay đổi theo yêu cầu đồng bộ version/build; không sửa hoặc làm yếu guard, không sửa `ui/src/`.

Build Web/native `0.7.7` PASS; UI `213/213` PASS khi truyền CLI `--testTimeout=20000` (default 5s có một Studio timeout; không sửa test/config UI). Kết quả bộ regression rộng và design/version cuối được ghi riêng trong STREAM-RECOVERY; không dùng baseline 52 PASS để chứng minh bản sửa.

### Vá audit `0.7.6` (2026-12-03)

Sáu regression audit đã RED trước sửa và GREEN sau sửa: legacy SDK thiếu capability, EOF flush dưới context request khác, bốn dạng `type` upstream tùy ý. Shield `247L`, `19/19` PASS; consumer + envelope `20/20` PASS. Cụm stream/envelope + architecture + design/version: `81 passed, 1 deselected` trong `33.02s` (B10 được loại riêng vì bump package/build UI bắt buộc). UI `213/213`, build Web `0.7.6` PASS. Chưa chạy lại full-suite backend, chưa restart daemon hoặc kiểm lưu lượng live.

### Telemetry commit của lá chắn SSE `0.7.5` (2026-12-03)

Thêm atom #153 `L3_protocol_bridge/stream_post_byte_outcome` (`91L`, `6/6`) tách `finalize_post_byte_stream_outcome` khỏi `stream_precommit_shield`; lá chắn còn `246L` và có telemetry `NH_STREAM_PRECOMMIT_COMMITTED` (`14/14` PASS). Cụm stream `live_sse` + `sse_consumer` + `shield` + `post_byte` → `40 passed`; `test_arch_guard.py -k "not test_b10_ui_untouched"` → `9 passed, 1 deselected`. Không đổi payload/byte SSE/prompt cache; UI `213/213`, Web/native build `0.7.5` thành công.

| # | Atom | Test File `tests/atoms/` | Kết quả |
|---|---|---|---|
| 153 | `L3_protocol_bridge/stream_post_byte_outcome` | `test_L3_stream_post_byte_outcome.py` | `APPROVED` (`91L`, `6/6`) |

### Vá JSON envelope `0.7.4` (2026-12-03)

`L3_protocol_bridge/stream_sse_consumer` giữ `246` dòng: lấy usage từ envelope sau SDK xác thực, chỉ cho JSON Chat đã opt-in. Test atom + regression envelope: `19/19` PASS; targeted router + guard/design: `101 passed, 1 deselected` (B10 vì đồng bộ version/UI artifact). Không thêm atom, không đổi SSE/request/cache identity. Bridge full `204/204`, Mock Lab `46/46`, Client Simulator `23/23`; UI `213/213`, Web/native build `0.7.4` thành công. [Hợp đồng và giới hạn triển khai](../docs/backend/CHAT-RESPONSE-ENVELOPE-COMPAT.md).

### Bổ sung desktop `0.7.0` (2026-12-03)

Hiện có `150/150` atoms (baseline `146` + `4` desktop). Targeted integration cuối: `89 passed, 1 deselected` (B10 do version/UI build); bốn atoms mới có tổng `45` test PASS, kiến trúc `9/9`, design spec `15/15`. Không dùng số liệu full-suite cũ làm kết quả release này.

| # | Atom `L4a_cli/` | Test File `tests/atoms/` | Kết quả |
|---|---|---|---|
| 147 | `cli_flying_logs` | `test_L4a_cli_flying_logs.py` | `APPROVED` (`107L`, `26/26`) |
| 148 | `cli_flying_platform` | `test_L4a_cli_flying_platform.py` | `APPROVED` (`151L`, `6/6`) |
| 149 | `cli_flying_window` | `test_L4a_cli_flying_window.py` | `APPROVED` (`198L`, `6/6`) |
| 150 | `cli_flying_app` | `test_L4a_cli_flying_app.py` | `APPROVED` (`87L`, `7/7`) |

### Vá audit Flying Logs `0.7.2` (2026-12-03)

FL-AUD-01..05 đã có regression RED/GREEN trên code dirty hiện hành; giữ `152` atoms, không đổi schema SSE v1 hay routing/cache identity. Bằng chứng từng lỗi, benchmark trước–sau và giới hạn kiểm chứng tại [audit §8](../docs/BUG-AUDIT-0.7.1.md). Các số liệu `0.7.1` dưới đây là lịch sử.

| Atom được sửa | Kết quả test hiện hành |
|---|---|
| `L1_persistence/repo_logs_write` | `7/7` PASS; identity/correlation và metadata redaction |
| `L1_persistence/repo_logs_live` | `25/25` PASS; exact lookup, shared batch, catalog identity/limit targets |
| `L1_persistence/logs_filter_spec` | `5/5` PASS; public CSV giữ nguyên, internal exact equality |
| `L1_persistence/sqlite_log_writer` | `9/9` PASS; commit ack độc lập, bounded FIFO, failure/drain |
| `L4a_cli/cli_flying_app` | `13/13` PASS; live endpoint replacement và cleanup |
| `L4a_cli/cli_tray_app` | `8/8` PASS; controller + wrapper thật với fake process |

### Bổ sung live Rust/Slint `0.7.1` (2026-12-03)

Hiện có `152/152` atoms (baseline `150` + `L1_persistence/repo_logs_live` + `L4a_cli/cli_flying_native`). Full regression cuối mã: `1135 passed, 1 deselected` (`B10` vì `ui/` dirty sẵn có) trong `176.71s` — gồm `tests/atoms/`, `tests/integration/` và `tests/test_design_spec.py`. Không dùng lại số liệu `0.7.0`.

| # | Atom | Test File `tests/atoms/` | Kết quả |
|---|---|---|---|
| 151 | `L1_persistence/repo_logs_live` | `test_L1_repo_logs_live.py` | `APPROVED` (`93L`, `16/16` collected in `7` test functions) |
| 152 | `L4a_cli/cli_flying_native` | `test_L4a_cli_flying_native.py` | `APPROVED` (`79L`, `12/12`) |

Sửa đổi trong `0.7.1`: `L1_persistence/sqlite_log_writer` (callback sau commit trả `(pk, secrets)`), `L1_persistence/repo_logs_write` (redaction đệ quy toàn bộ chuỗi metadata trước `INSERT`), `L3_protocol_bridge/stream_log_flusher` (chỉ phát `request_logged` schema v1 khi `log_pk` đã commit), `L4a_cli/cli_flying_app` (`11/11`, launcher native + `--db` từ chối), `L4a_cli/cli_tray_app` (`7/7`, mở native theo endpoint động). Hợp đồng: `docs/design/flying-logs-schema-v1.json`; fixture: `tests/fixtures/flying-logs/request-logged-v1.json`; kiểm chứng đầu-cuối: `tests/integration/test_flying_live_contract.py` và `docs/design/FLYING-LOGS-LIVE-RUST-VERIFICATION.md`.

---

## 3. Quy Trình 5 Bước Cứng Mỗi Atom & Tóm Tắt Luật `B1–B10`

**Mọi atom phải chạy tuần tự 5 bước (CẤM nhảy bước):**
1. **`SPECIFIED`:** Viết `app/atoms/<layer>/<atom>/ATOM.md` trước (I/O types, SQL/JSON/CLI contract, invariants, error cases).
2. **`TEST_RED`:** Viết `tests/atoms/test_<layer>_<atom>.py`, chạy `python -m pytest -v tests/atoms/test_<layer>_<atom>.py` và **xác nhận FAIL** do chưa có implementation.
3. **`IMPLEMENTED`:** Viết `atom.py` (kèm header `[ATOM]` 4 dòng đầu) + `__init__.py` (re-export tường minh).
4. **`TEST_GREEN`:** Chạy `python -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py` → `100% PASS` (số test > 0).
5. **`APPROVED`:** Cập nhật `ATOM.md` (`Status: APPROVED`, số test PASS thực, ngày giờ verify, phần chưa verify) và cập nhật bảng §2 trong `app/AGENTS.md`.

**Tóm tắt luật guard `B1–B10` (chi tiết tại `docs/backend/ATOM-DEV-GUIDE.md` §1):**
- `B1`: `atom.py ≤ 250` dòng (`L0–L3`, `L4a_cli`) · `≤ 120` dòng (`L4b_http`), **cấm `;` statement-packing, cấm IIFE lambda, cấm single-line compound suite, mọi dòng code `≤ 140` cột**.
- `B2`: Mỗi atom folder chỉ có 3 file `ATOM.md`, `__init__.py`, `atom.py`.
- `B3`: 4 dòng đầu `atom.py` có `[ATOM]`, `Layer:`, `CLI:|Tool:`, `Tx:|Inputs:`.
- `B4`: DAG 1 chiều (`L0` ← `L1` ← `L2` ← `L4a_cli` & `L3_protocol_bridge` ← `L4b_http` ← `app/main.py`; cấm `L4a_cli` import `L4b_http` và ngược lại; **cấm cycle nội tầng**).
- `B5`: Cấm tên file/module mơ hồ (`utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py`).
- `B6`: `L1/repo_*` là `Tx: participant`, cấm gọi `.commit()` / `.rollback()`.
- `B7`: `22/22` tool IDs trong `SKILL.md` có ánh xạ đủ trong `L4a_cli/cli_routing_draft`.
- `B8`: Cấm test rỗng / exit 5 / monkeypatch method lên class.
- `B9`: `ATOM.md` ghi `APPROVED` phải có test tồn tại, ngày verify và số test PASS > 0.
- `B10`: Cấm sửa bất kỳ file nào trong `ui/`.

---

## 4. Lệnh Copy-Paste Vận Hành & Kiểm Thử

```powershell
cd .

# Pha 0 — Dọn legacy selective (GIỮ NGUYÊN app/AGENTS.md và ui/, tests/test_design_spec.py!)
# Remove-Item app\__init__.py, app\config.py, app\main.py, app\cli, app\core, app\db, app\adapters, app\api -Recurse -Force
# Remove-Item tests\test_backend_*.py, tests\test_atomic_architecture.py, data\nh_router.db -Force
# pip install -e <protocol-bridge>

# Verify gói protocol-bridge đã cài
python -c "import protocol_bridge; print(protocol_bridge.__version__, len(protocol_bridge.__all__))"

# Verify UI/Docs guard (luôn PASS ở mọi pha)
python -m pytest -v tests/test_design_spec.py

# Verify 1 atom đang phát triển + Architecture Guard B1–B10
python -m pytest -v tests/atoms/test_<layer>_<atom>.py tests/atoms/test_arch_guard.py

# Verify Frontend KHÔNG bị ảnh hưởng (Pha 6)
cd .\ui; npx vitest run; npm run build; cd .

# Pha 6 — Chạy mock_lab black-box từ <protocol-bridge> (sau khi build xong L4b_http + app/main.py)
# $env:PYTHONPATH = "<protocol-bridge>;<protocol-bridge>\src"
# python -m mock_lab verify --list --external-only --json
```

---

## 5. Bảng Bẫy Đã Biết (Anti-Regression — Đọc Trước Khi Code)

| Vùng rủi ro | Cái ĐÃ TỪNG SAI / Bẫy hay gặp | Chuẩn ĐÚNG bắt buộc |
|---|---|---|
| **`RC01` Session Fingerprint** | Băm kèm `endpoint` → client đổi protocol giữa turn bị đứt session | Luôn ưu tiên header phiên / hint payload, fallback `protocol_bridge.compute_prefix_fingerprint(client_id, original_payload)` |
| **`RC02` `issuer_id`** | Dùng raw API key / OAuth token làm `issuer_id` hoặc gộp nhiều org chung 1 `issuer_id` | Dùng chuỗi phẳng ranh giới mật mã `f"{leg_id}:{cred_id}"` (ổn định khi OAuth refresh, đổi khi đổi account/key) |
| **`RC04` Loop & Exception** | Gọi `translate_request()` trước vòng lặp credential; hoặc failover khi gặp `StatelessGuardError` | Gọi `translate_request()` **bên trong** vòng `(leg x cred)`; gặp `(StatelessGuardError, InvalidProtocolPayloadError)` → dừng trả `400` ngay; chỉ `(CapabilityViolationError, UnsupportedFeatureError)` mới được chuyển leg |
| **`RC07` Headers & Suffix** | `{**base, **extra}` làm trùng `"Anthropic-Version"` với `"anthropic-version"`; mất flag `anthropic-beta`; quên `unalias_tools` hoặc `action_suffix` | Merge lowercase case-insensitive + union danh sách `anthropic-beta`; ghép `tx.action_suffix` cho Gemini; truyền `tool_alias_map` sang `unalias_tools` |
| **`RC08` / `RC09` Stream** | Pass-through SSE thô bỏ qua `create_stream_translator()`; hoặc vẫn commit sidecar dù có `event: error` / đứt TCP EOF | Luôn đi qua `create_stream_translator()` (Tap Mode khi `src == dst`), dùng `.feed_sse_bytes()`, gọi `.finalize()`, kiểm `tr.is_complete and tr.terminal_error is None` trước billing/commit |
| **`RC11` Recovery `400`** | Bỏ qua phục hồi chữ ký/prefix của live/JSON thông thường; hoặc áp dụng RC11 làm đổi payload trong buffered recovery opt-in | Live/JSON thông thường trước byte đầu: gọi `build_recovery_request(effective_tx, 400, err_body, ...)`, retry tối đa `1` lần khi `rec` tồn tại. Buffered policy tắt RC11; transient đủ điều kiện có một same-pair retry rồi fallback qua gate trong budget chung, denial dừng; live đã commit không retry mạng. [Hợp đồng](../docs/backend/STREAM-RECOVERY.md) |
| **`RC12` Token Billing** | Cộng `cached_tokens` chồng lên `input_tokens` vào `total_tokens` | `CanonicalUsage` là inclusive: `total_tokens = input_tokens + output_tokens`; `uncached_input = max(0, input_tokens - (cached_tokens or 0) - cache_write_tokens)` |
| **Tách 2 loại `capabilities_json`** | Trộn cờ Allow/Block cổng Studio (`TEXT/TOOL/VISION`) vào config của `protocol-bridge` → lỗi `unknown_capability_key` | Giữ `legs.capabilities_json` riêng cho Routing Gate của UI Studio; thêm cột **`protocol_capabilities_json`** riêng trên `providers` & `legs` cho `resolve_capabilities()` |
| **9 Điểm Khóa FE `ui/dist/`** | Đổi SSE thành `route_state_committed`; bắt buộc `draft_revision` ở `⌘K`; dùng `→` trong `path_summary`; trả `probe.models` dạng object | Phát đúng SSE `"routing_committed"`; cho phép `draft_revision` optional với `ui_admin`; `path_summary` phân tách `" -> "`; `probe` trả `models: list[str]`; xem đủ 9 điểm ở `BACKEND-REBUILD-PLAN.md` §3.2 |

---

## 6. Điều Kiện Dừng & Chưa Làm / Chưa Verify (`2026-11-25`)

- **Điều kiện dừng:** (1) `<protocol-bridge>` không import/cài được hoặc chữ ký SDK lệch `API-REFERENCE.md`; (2) `atom.py` vượt trần `250`/`120` dòng mà chưa tách atom; (3) `RouterConformanceHarness` hoặc `mock_lab` fail mã `RC01–RC12` sau `2` lần sửa; (4) `ui/dist/` lỗi JSON mismatch → báo rõ route + field lệch, cấm tự ý sửa `ui/` khi chỉ dev Backend.
- **Lịch sử hoàn thành & cập nhật (`2026-11-22` → `2026-11-25`):**
  - **Pha 0–5 (`2026-11-22`):** Hoàn tất `33` atom folders gốc (`L0_foundation` 3, `L1_persistence` 6, `L2_domain` 8, `L4a_cli` 5, `L3_protocol_bridge` 5, `L4b_http` 6) + `app/main.py` + `app/config.py` + `nhctl` `22/22` parity (`273/273` PASS).
  - **Pha 6 M6.1 & M6.2 (`2026-11-22..23`):** Hoàn tất `mock_lab` `39/39` External, `RouterConformanceHarness` `7/7+RC11`, live `uvicorn` 8-route + `ui/dist/` (`96/96` UI Vitest PASS), vá `16` lỗi Tier 5 + `24/24` `test_tier5_adversarial.py` (`454/454` Backend/E2E PASS).
  - **M7 Round 1 Iteration 2 (`2026-11-23`):** Tách toàn bộ `28` atom phình/nén dòng thành **`86` Atom Folders sạch `APPROVED`** (`0` `;`, `0` IIFE lambdas, `0` inline suites, `<= 140` body cols, `0` intra-layer cycles), siết chặt `tests/atoms/test_arch_guard.py` (`B1` anti-packing + `B4` intra-layer DFS cycle guard), vá `10` bugs + `12` improvements (`579/579` PASS, Forensic Audit `CLEAN`).
  - **M7 Round 2 (`2026-11-23`):** Vá `10` bugs Security/Auth/CSRF/SSRF/AEAD/Tx + `12` improvements + surgical fix `_split_lf`/event-level `pending` cho `L3/stream_live_sse` (`test_fa6_rc09`), thêm `38` regression tests → **`618/618` Backend+Integration+E2E PASS** (`690.41s`, `0` skipped) + **`108/108` empirical probes PASS**, `ruff` PASS, Forensic Audit `CLEAN` (`TOTAL MISMATCHES: 0`), `ui/` 100% untouched.
  - **Đồng bộ `protocol-bridge 1.0.0` (`@ 66f168f`, `2026-11-23`):** Bổ sung `L3_protocol_bridge/bridge_diagnostics` (`87/87` `APPROVED`), `Settings.bridge_log_level` (`NH_BRIDGE_LOG_LEVEL`), `nhctl doctor` (8 exports, `exports_count == 38`), đấu nối 5 điểm Structured Drift Diagnostics & Opt-In Logging, vá `any_leg_dispatched` `502` precedence / raw `HTTP >= 400` / non-SSE `Content-Type` / Windows live-server `PIPE` deadlock → **`628/628` PASS (`366.33s`, `0` skipped)** + `mock_lab` `39/39` External (`212/212` assertions PASS).
  - **Đấu nối `client_sim`, Vá `AttemptTrace.error_code` & Mở Rộng Omni-Protocol / Chaos (`2026-11-23`):** Bổ sung `AttemptTrace.error_code` (`upstream_exec_types` `239L`, `upstream_stream_outcome` `222L`), thêm `tests/integration/test_client_sim_external.py` (`NhRouterClientSimAdapter`, `3/3` PASS) và nghiệm thu `client_sim` **`23/23` (`252/252` checks, `151` hops)** (`L6-03` 20-turn omni-protocol RAM/SQLite WAL `20` dòng & `iter_live_sse_stream`) cùng live `mock_lab` **`41/41` External (`234/234` assertions)** (`T3-08` `12/12` `200` & `T5-01` `chaos_1` `recovered` `4` attempts `(429, 502, 502, 200)` trên `uvicorn` + `NH_BRIDGE_LOG_LEVEL=DEBUG`); targeted pytest (`test_design_spec + test_arch_guard + test_L3_* + integration`) đạt **`149/150` PASS** (`test_b10_ui_untouched` fail chỉ vì dirty `ui/` sẵn có trước phiên).
  - **System Tray & Bộ Logo NH Router (`2026-11-24`):** Bổ sung `4` atoms `L4a_cli/cli_tray_{icon,daemon,platform,app}` (`91/91` `APPROVED`), xuất bộ logo `assets/logo/{nh-router-logo.svg, nh-router-logo.png, nh-router-icon.ico}`, entrypoint GUI `nh-router-tray` / `nhctl tray` / `scripts/nh-router-tray.pyw`, smoke test khởi chạy `uvicorn app.main:app` thật qua `ManagedRouterProcess` PASS.
  - **Hệ thống Ghi Log Khoa học `v0.4.0` (`P0–P5`, `2026-11-24`):** Bổ sung `8` atoms mới (`99/99` `APPROVED`: `L0/log_correlation`, `L1/schema_logging_ddl`, `L1/sqlite_log_writer`, `L1/repo_logs_diagnostics`, `L3/log_event_codec`, `L3/log_event_pipeline`, `L4a/cli_logs_diagnostics`, `L4b/http_logs_diagnostics`), SQLite WAL `19` bảng + `23` indexes (`0001_logging_v040`), `contextvars` correlation, Adaptive Zero-Content (`user_prompt == ""`), `AsyncSqliteLogWriter` group-commit `done_fut` read-your-writes + SSE post-commit, `499 client_disconnected` + `ShieldedLogFlusher`, rotating JSONL (`nh-router.log`, `nh-router-tray.log`), selective retention + `wal_checkpoint(TRUNCATE)`, `nhctl logs trace|diagnostics|system` & `/api/logs/{requests/{id}/trace,diagnostics,system}` → **`677/679` Full Suite sau edit `app/` cuối + `81/81` Re-Verify (Option A `test_tier2` + `5.0s` poll tray) PASS**.
  - **Đợt Kiểm Toán & Vá 20 Bug `v0.3.8` (`2026-11-25`):** Vá đủ `BUG-01..BUG-16` Backend (`L0_foundation/crypto_aead`, `L1_persistence/{repo_logs_query,sqlite_log_writer,repo_routing_snapshot}`, `L2_domain/draft_ops_legs`, `L3_protocol_bridge/{stream_live_sse,stream_sse_consumer,upstream_attempt_io,upstream_http_executor,outbound_probe_and_pin,stream_and_response_bridge}`, `L4a_cli/{cli_logs_diagnostics,cli_tray_platform,cli_tray_daemon}`, `L4b_http/{http_logs_diagnostics,http_catalog_probe}`) + `BUG-17..BUG-20` UI (`ui/dist/` rebuild `0.3.8`, `114/114` Vitest PASS), đồng bộ `100/100` atoms `APPROVED` (`nhctl --json map`) & `733/734` Full Suite (`733/733` ngoài `test_b10_ui_untouched`).
  - **Xử lý Trọn Vẹn Backlog `0.3.8` (`v0.3.9`, `2026-11-25`):** Vá đủ `20` bug Backend `REM-01..REM-20` (`L1_persistence/{repo_logs_write,repo_catalog_providers,repo_catalog_legs,repo_logs_tags_wallet}`, `L2_domain/{error_script_rules,assistant_ask_nl,draft_validator}`, `L3_protocol_bridge/{upstream_exec_types,stream_log_flusher,stream_sse_consumer,stream_live_sse,stream_and_response_bridge,upstream_stream_outcome,upstream_http_executor,upstream_attempt_io,bridge_diagnostics,log_event_pipeline}`, `app/main.py`, `L4a_cli/{cli_catalog_legs_keys,cli_catalog_providers,cli_tray_app,cli_tray_platform,cli_logs_ask,cli_system_commands}`, `L4b_http/http_agent_auth`) + `5` bug Frontend `REM-21..REM-25` (`UI-04..UI-08`) + `EX-01` & `EX-04`, đồng bộ `tests/e2e/test_tier5_adversarial.py` với `REM-03` (`24/24` PASS), rebuild `ui/dist/` (`UI_VERSION = "0.3.9"`, `129/129` Vitest PASS across `35` files, `tsc` PASS), đồng bộ `100/100` atoms `APPROVED` & **`765/766` Full Suite (`765/765` ngoài `test_b10_ui_untouched`)**.
  - **Đợt Kiểm Toán Sâu 68 Bug `v0.4.2` (`2026-11-25`):** Vá đủ `BUG-21..BUG-77` Backend/Main/Config/Tray (đóng **`D3`** `split_sse_segments`, **`D4`** `read_bounded_bytes` + shielded `aclose`, **`EX-02`** `reset_day=None`, **`EX-03`** `SseHub` `default=str` & sentinel `None`) + `BUG-78..BUG-88` Web UI (`ui/dist/` rebuild `0.4.2`, **`37/37` files · `137/137` Vitest PASS**, `0` cảnh báo Lit), thêm [`docs/BUG-AUDIT-0.4.2.md`](../docs/BUG-AUDIT-0.4.2.md) & [`tests/atoms/test_bugfix_0_4_2.py`](../tests/atoms/test_bugfix_0_4_2.py) (`5/5` PASS), `786 passed, 1 failed` ở full E2E trước sửa `_db_space_metrics` và `6/6` re-verify PASS sau sửa cuối + `test_arch_guard` (`-k "not test_b10_ui_untouched"`) & `test_design_spec` PASS.
  - **Nâng cấp `v0.4.8` M1–M6 & M7 Phase 2 (`2026-11-26`):** Bổ sung `12` atoms (`114/114` `APPROVED`: `L1/schema_chain_ddl`, `L1/repo_catalog_policy`, `L1/repo_template_chains`, `L1/turn_session_tracker`, `L2/turn_limit_validator`, `L2/chain_expander`, `L2/draft_ops_chains`, `L3/outbound_ua_policy`, `L4a/cli_catalog_validation`, `L4a/cli_routing_draft_chains`, `L4b/http_catalog_validation`, `L4b/http_routing_sim`) cho Provider UA 3 chế độ & custom headers, `403 client_not_allowed` failover non-credential, kích hoạt lại key & `disabled`, Hook nodes + Sub-chain lồng nhau chống chu trình (`template_items`), chuyển `turn_limit` (`next_leg`/`stop` HTTP `400` khóa theo active-ceiling) vào per-leg `error_script`, `turn_limit_scope` (`turn`/`session`), Web UI M5 (`39` files · `155/155` Vitest PASS, `npm run build` nhúng `UI_VERSION = "0.4.8"`), khôi phục `data/nh_router.db` (online backup + idempotent migration) & live probe `prov-example-relay` (`cred-e04f23fcb6d7`, `cred-6e452901b1ec`) HTTP `200`, cùng gói vá `M7 Phase 2` (`A1–A6` + `13/13` `tests/e2e/test_v048_tier5_adversarial.py`, `tests/e2e/` `252/252` PASS, `tests/integration/` `22/22` PASS).
  - **Đại tu Hệ thống Filter Logs `v0.5.0` (`2026-11-27`):** Bổ sung `4` atoms mới (`119/119` `APPROVED`: `L1/logs_filter_spec` `244L`, `L1/repo_logs_export_facets` `248L`, `L4a/cli_logs_filters` `237L`, `L4b/http_logs_filter_params` `118L`) + `5` selective/partial indexes trong `schema_logging_ddl` (`30` indexes tổng), chuẩn hóa `parse_time_bound` relative duration, bộ lọc đa chiều/loại trừ/triage/range/sort, `GET /api/logs/facets` + `nhctl logs facets|turn-requests`, keyset streaming export (`4` view × `3` định dạng), đóng parity `diagnostics`/`system`/`trace`, làm giàu SSE `request_logged` `20` trường Zero-Content, và Web UI `<nh-logs-filter-bar>` (`31/31` components `APPROVED`, `40/40` files · `171/171` Vitest PASS, `ui/dist/` nhúng `0.5.0`).
  - **Hiển thị Giới Hạn Lượt 3 Cấp (`limit_usage`), `session_id` & Bảng Theo Dõi Phiên `v0.5.1` (`2026-11-27`):** Bổ sung `5` atoms mới (`124/124` `APPROVED`: `L1/repo_logs_limit_index` `181L`, `L1/repo_logs_limit_usage` `162L`, `L1/repo_logs_sessions` `235L`, `L4a/cli_logs_sessions` `100L`, `L4b/http_logs_sessions` `79L`, `0` thay đổi DDL), làm giàu không N+1 `limit_usage` trên toàn bộ Requests/Turns/Sessions/Dashboard/Export (tôn trọng `2xx`-only, `turn_source`/`session_source != 'fallback'`, `exceeded` chính xác cấp reactive), thêm `GET /api/logs/sessions`, `GET /api/logs/sessions/{session_id}/turns`, `live_activity.sessions`, `export?view=sessions`, `nhctl logs sessions|session-turns`, cùng Web UI `.nh-lim-pill`/`.nh-lim-card`, Dashboard 2 tầng `SESSION MỚI NHẤT` và Logs tab `Theo Session` (`41/41` files · `177/177` Vitest PASS, `63/63` targeted backend pytest PASS, `ui/dist/` nhúng `0.5.1`).
  - **Pre-Commit SSE Shield, Phân Loại Lỗi Relay Pool & Adaptive Mid-Stream Cooldown `v0.5.3` (`2026-11-27`):** Bổ sung `2` atoms mới (`126/126` `APPROVED`: `L2/stream_health_guard` `123L` `5/5` & `L3/stream_precommit_shield` `247L` `5/5`, `0` thay đổi DDL) và đấu nối vào `error_script_classifier`, `capability_and_gate`, `routing_overlay_view`, `stream_live_sse`, `stream_sse_consumer`, `wire_trace_recorder`, `upstream_stream_outcome`: giữ tạm prelude SSE rỗng + delta JSON lỗi trước khi commit HTTP `200` (failover sạch `XING-1 -> FAN-1`), ánh xạ lỗi upstream relay/pool sang retryable `5xx`, chạy post-byte error-script + adaptive burst cooldown RAM (`3/180s -> 45s`, phát `NH_STREAM_BURST_COOLDOWN`), điền `error_code`/`error_wire_shape` + `stage3`, kèm companion fix bảo toàn `"include"` trong `<protocol-bridge>` (`L2` `37` + `L3` `84` targeted pytest + `protocol-bridge` `177` pytest PASS, `ui/dist/` rebuild `0.5.3`).
  - **Cache-Safe Stream Resilience, Pre-Commit Heartbeat Drop & Telemetry Tap-Mode `v0.5.4` (`2026-11-27`, `req-b4e7619ab38642dbb80f0534645cb835`):** Khóa quy chuẩn **Cache-Safe là ưu tiên số 1** trong `AGENTS.md` §0.1 & `SKILL.md` (giữ bám dính `(leg_id, cred_id)` bảo toàn Prompt Cache & `encrypted_content`, cấm xoay key sau 1–2 lỗi đơn lẻ), nâng cấp `L2/stream_health_guard` (`153L`, cửa sổ `900s`, progressive backoff `45s→90s→180s`, `record_mid_stream_success` reset ngay khi `>=60s` hoặc sau `3` `200 OK` ngắn liên tiếp khi chưa cooldown), đồng bộ `L2/routing_candidate_picker` (`225L`), cập nhật `L3/stream_precommit_shield` (`248L`, bỏ qua `keepalive`/`heartbeat` trước commit không ngốn trần `max_frames=16`, giữ `ping` Anthropic byte-exact), `L3/stream_live_sse` (`246L`, truyền `duration_s`), `L3/wire_trace_recorder` (`246L`, nhãn `stage4 stream_tap_passthrough`), bỏ qua `keepalive`/`heartbeat` tại `<protocol-bridge>/src/protocol_bridge/stream_responses.py` (`624L`), và rebuild `ui/dist/` (`0.5.4`).
  - **Adaptive Proxy Path Normalization & SPA 405 Diagnostics `v0.5.9` (`2026-11-28`, `ADAPTIVE-PROXY-PATH-059`):** Bổ sung Atom #127 `L4b_http/http_proxy_path_adapter` (`114L <= 120`, `71/71` tests, `0` thay đổi DDL) gồm `normalize_proxy_path()` & pure ASGI `AdaptiveProxyPathMiddleware` tự chuẩn hóa thiếu `/v1`/`/v1beta`, tiền tố lặp/vendor-compat & dấu `/` thừa/hoa thường sang endpoint chuẩn (không chạm body/cache key, chỉ gắn header `x-nh-adapted-path` khi có rewrite); gắn middleware vào `app/main.py` và ghi chẩn đoán `NH_HTTP_METHOD_NOT_ALLOWED` (`source="http_spa_static"`) trên các nhánh 405 của `_SpaStaticFiles` (`test_app_main.py` `10/10`, `B1–B9` `test_arch_guard.py` `9/9`, `test_design_spec.py` `14/14` PASS; `ui/dist/` rebuild `UI_VERSION = "0.5.9"`).
  - **Mid-Session Resume Turn Sync `v0.5.10` (`2026-11-28`, `SESSION-RESUME-TURN-SYNC-0510`):** Bổ sung Atom #128 `L3_protocol_bridge/inbound_history_turns` (`141L <= 250`, `15/15` tests, zero-copy read-only cho 4 giao thức `openai`/`anthropic`/`gemini_v1beta`/`openai_responses`), thêm cột `request_logs.prior_session_turns INTEGER NOT NULL DEFAULT 0` (`schema_statements`, `repo_logs_write`), bù đơn điệu `ext_hwm = max(prev, max(0, history_turns - tot))` + hydration non-2xx trong `turn_session_tracker`/`turn_usage_tracker` (chỉ `scope="session"`, không đếm trùng lượt router, an toàn failover), nối `inbound_adapter`/`stream_and_response_bridge`/`stream_live_sse`/`stream_log_flusher`, và đồng bộ telemetry `limit_usage` (`repo_logs_limit_index`/`repo_logs_limit_usage`) (`128/128` atoms `APPROVED`, `ui/dist/` rebuild `UI_VERSION = "0.5.10"`, `0` thay đổi `ui/src/`).
- **Chưa làm / Để ngỏ (`DEFERRED / OPTIONAL` theo chỉ thị `2026-11-23`, cập nhật `2026-11-25`):**
  - **M7 Rounds 3–5** (Round 3: Streaming/SSE/CDN SNI pool coalescing/WAL concurrency/bare `uvicorn --port` `daemon.json`; Round 4: Edge cases/CLI-HTTP `post_test_key` RBAC parity/CSV `\r\r\n`/billing/NL parser; Round 5: Adversarial E2E stress) được **tạm hoãn (DEFERRED / OUT-OF-SCOPE)** (`EX-02` và `EX-03` **ĐÃ ĐÓNG** trong `v0.4.2`) — xem chi tiết phạm vi & lệnh tiếp tục tại `.\docs\backend\BUILD-AND-5-ROUND-AUDIT-REPORT.md` §IV và `.\docs\BUG-AUDIT-0.4.2.md`.
