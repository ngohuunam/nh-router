# Tiến độ sửa lỗi điều phối 0.8.15

**Đã sửa hoặc xác minh có sẵn 6/10. Bước tiếp theo là [BUG-07](ROUTING-FIX-PLAN-0.8.15.md#bug-07).** [Kế hoạch và tiêu chí](ROUTING-FIX-PLAN-0.8.15.md) · [Audit](../BUG-AUDIT-0.8.15.md) · [Bộ tái hiện](ROUTING-REPRO-0.8.15.md).

Cuối mỗi phiên cập nhật dòng của mã được giao, tổng số đã xác minh, bước kế tiếp và nhật ký. Giữ bằng chứng cũ. Chỉ tính `FIXED_VERIFIED` và `ALREADY_FIXED` có regression tương đương vào tổng 10. Đánh dấu `[x]` khi đủ bằng chứng. Giữ `OPEN` nếu chưa tái hiện được, `IN_PROGRESS` nếu còn việc, `BLOCKED` nếu cần can thiệp. Ghi nguyên nhân cụ thể. Trạng thái của `ATOM.md` và biên nhận `handed_off` được theo dõi riêng.

| Xong | Phiên | Mức | Atom chính | Mục tiêu kiểm chứng | Trạng thái |
|---|---|---|---|---|---|
| [x] | [BUG-02](ROUTING-FIX-PLAN-0.8.15.md#bug-02) | P1 | `L3/replay_route` | Đúng issuer trong cùng leg | FIXED_VERIFIED |
| [x] | [BUG-01](ROUTING-FIX-PLAN-0.8.15.md#bug-01) | P1 | `L3/upstream_http_executor` | Kiểm lại hạn mức trước retry | FIXED_VERIFIED |
| [x] | [BUG-03](ROUTING-FIX-PLAN-0.8.15.md#bug-03) | P1 | `L3/continuity_route` | Chỉ dự phòng cho tuyến đi tới được | FIXED_VERIFIED |
| [x] | [BUG-04](ROUTING-FIX-PLAN-0.8.15.md#bug-04) | P1 | `L3/continuity_route` | Loại provider vừa hết quota | FIXED_VERIFIED |
| [x] | [BUG-05](ROUTING-FIX-PLAN-0.8.15.md#bug-05) | P1 | `L2/error_script_engine` | Giữ kết luận quota khi nhận 403 | FIXED_VERIFIED |
| [x] | [BUG-06](ROUTING-FIX-PLAN-0.8.15.md#bug-06) | P1 | `L2/error_script_classifier` | Nhận đúng mã hạn mức SSE | FIXED_VERIFIED |
| [ ] | [BUG-07](ROUTING-FIX-PLAN-0.8.15.md#bug-07) | P2 | `L3/upstream_http_executor` | Tính cooldown từ lúc nhận lỗi | OPEN |
| [ ] | [BUG-08](ROUTING-FIX-PLAN-0.8.15.md#bug-08) | P2 | `L3/upstream_stream_outcome` | Tách độ dài khớp luật khỏi log | OPEN |
| [ ] | [BUG-09](ROUTING-FIX-PLAN-0.8.15.md#bug-09) | P2 | `L2/routing_candidate_picker` | Giữ ưu tiên model sau alias | OPEN |
| [ ] | [BUG-10](ROUTING-FIX-PLAN-0.8.15.md#bug-10) | P2 | `L3/upstream_http_executor` | Giữ timeout khi có gate cuối | OPEN |
| [ ] | [VERIFY](ROUTING-FIX-PLAN-0.8.15.md#verify) | Tổng hợp | Kiểm tra tích hợp | 10 ca và các nhóm hồi quy liên quan | Chờ 10 mã |

## Nhật ký bàn giao

Thêm một hàng khi kết thúc từng phiên. Dẫn tới test chính thức bằng đường dẫn và tên hàm. Ghi lệnh, số đạt/lỗi, phiên bản, build và phần còn thiếu. Báo riêng kết quả B10 trước và sau đồng bộ UI, nêu tệp liên quan và yêu cầu kiểm lại trên cây tích hợp sạch nếu còn vướng. Giữ lại bằng chứng RED ban đầu.

| Ngày | Mã | Phiên bản, HEAD và diff | Atom, regression | RED → GREEN và kiểm tra khác | Chưa xác minh, bước tiếp |
|---|---|---|---|---|---|
| 2026-12-15 | Audit | `0.8.15`, `7668ac0`, chỉ tài liệu | [10 ca](ROUTING-REPRO-0.8.15.md) | 254 test gốc đạt, 10 ca mới RED tại assertion cuối | Chưa sửa và chưa kiểm live. Mở BUG-02 |
| 2026-12-15 | BUG-02 | `0.8.17` → `0.8.18` trên `32b6d49`, có sẵn 22 tệp thay đổi chưa commit, gồm bản vá UA và kế hoạch | `L3/replay_route` và `L3/continuity_route` · [Hồi quy và lệnh](#bug-02) | Ca 02 từ `400` thành `200`, chỉ gửi `A-c1` một lần ở lượt sau. Đạt 85 ca theo thẻ, 198 ca liên quan, 15 đặc tả, 3 Tray và 253 Vitest. Build Web đạt. | B10 còn lỗi trước và sau đồng bộ UI. Hai atom ở `IMPLEMENTED` chờ kiểm lại trên cây tích hợp sạch. Chưa kiểm live. Mở BUG-01. |
| 2026-12-15 | BUG-01 | `0.8.18` → `0.8.19` trên `32b6d49`, có sẵn thay đổi chưa commit gồm bản vá UA, kế hoạch và bản sửa BUG-02 | `L3/continuity_route` và `L3/upstream_http_executor` · [Hồi quy và lệnh](#bug-01) | Ca 01 từ `['A','A']` và `2/1` thành `['A','B']` và `1/1`. Năm ca chính thức `5/5`, `73` ca liên quan đạt, `24` ca đặc tả và guard đạt, Web `253/253` trên `48` tệp, build Web đạt. | B10 còn lỗi trước và sau đồng bộ UI. Hai atom ở `IMPLEMENTED` chờ kiểm lại trên cây tích hợp sạch. Chưa kiểm live, chưa rollout. Mở BUG-03. |
| 2026-12-15 | BUG-03 | `0.8.19` → `0.8.20` trên `32b6d49`, đã có thay đổi chưa commit gồm UA, BUG-02, BUG-01 và tài liệu | `L3/continuity_route` · [Hồi quy và lệnh](#bug-03) | Ca 03 từ `429` với 0 lần gửi thành `200` với một lần gửi `td-2` ở giây 0. Đạt 274 ca định tuyến, 3 ca Tray, 253 ca Web và build. | B10 vẫn lỗi trước và sau đồng bộ UI. Atom ở `IMPLEMENTED` chờ kiểm lại trên cây tích hợp sạch. Chưa kiểm live hoặc triển khai. Mở BUG-04. |
| 2026-12-15 | BUG-04 | `0.8.21` → `0.8.22` trên `32b6d49`, có sẵn thay đổi chưa commit gồm UA, BUG-01..03, tài liệu và bản vá Logs `0.8.21` của phiên song song | `L3/continuity_route` · [Hồi quy và lệnh](#bug-04) | Ca 04 từ hai lần gửi `A1` rồi `A2` sang `A1` rồi `B`. Đạt 18 ca atom, 6 ca tích hợp, 152 ca ba nhóm liên quan và 48 ca đặc tả cùng guard. Build Web đạt. | B10 vẫn lỗi do tệp UI của phiên Logs. Atom ở `IMPLEMENTED` chờ kiểm lại trên cây tích hợp sạch. Chưa kiểm live hoặc triển khai. Mở BUG-05. |

| 2026-12-15 | BUG-05 | `0.8.22` → `0.8.23` trên `32b6d49`, có sẵn thay đổi chưa commit gồm UA, BUG-01..04, tài liệu và bản vá Logs | `L2/error_script_evidence` và `L2/error_script_engine` · [Hồi quy và lệnh](#bug-05) | Ca 05 từ `(403, ['A'])` thành `(200, ['A','B'])`. Regression chính thức từ 21 lỗi thành GREEN. Đạt 150 ca phân loại/tích hợp/guard, 104 ca bổ sung, 5 ca phụ lục 01–05 và 256 ca Vitest. Build Web và badge ngoại tuyến đạt. | B10 vẫn lỗi trước và sau đồng bộ UI. Hai atom ở `IMPLEMENTED` chờ kiểm lại trên cây tích hợp sạch. Chưa kiểm live hoặc triển khai. Mở BUG-06 ở phiên sau. |

| 2026-12-15 | BUG-06 | `0.8.23` → `0.8.24` trên `42de929`, có sẵn kế hoạch thay đổi chưa commit | `L2/error_script_classifier`, `L2/error_script_evidence`, `L2/turn_limit_policy`, `L3/upstream_attempt_io`, `L3/stream_post_byte_outcome` · [Hồi quy và lệnh](#bug-06) | Ca 06 đạt (`1` chọn); regression 12 ca phủ direct/buffered, tap/replay, session/turn/stop. Phụ lục 01–06 đạt `6/6`. Nhóm atom/guard đạt `144` không chọn B10; test theo kế hoạch đạt `77`. Web `256/256`, build và badge tĩnh đạt. | B10 lỗi do đồng bộ ba tệp version UI, chưa chạy trên cây sạch. Chưa full-suite/live/Tray native. Mở BUG-07. |

### BUG-06

- **RED ban đầu.** [Ca 06](ROUTING-REPRO-0.8.15.md#L204-L212) trả 400 thay vì exhausted P và chuyển B. Mệnh đề giới hạn dùng regex trên SSE terminal chỉ chứa message không có từ khóa, dù terminal có `session_turn_limit_exceeded`. Test mới ban đầu có lỗi lấy biến `text` trước khi gán; đã sửa và giữ bằng chứng RED của hai test policy.
- **GREEN trên `0.8.24`.** [confirmed_terminal_turn_limit](../../app/atoms/L2_domain/error_script_evidence/atom.py) nhận mapping và kiểm mã `session_turn_limit_exceeded` khớp status/error/type/upstream_code, không quét JSON trong message hoặc JSON trùng khóa. [is_turn_limit_error](../../app/atoms/L2_domain/turn_limit_policy/atom.py) áp dụng nhánh SSE với status được phép, vẫn giữ regex có cấu hình cho nhánh HTTP. [classify_upstream_failure](../../app/atoms/L2_domain/error_script_classifier/atom.py) nhận `terminal_error` hoặc trích nó từ exception khi SSE; [stream_post_byte_outcome](../../app/atoms/L3_protocol_bridge/stream_post_byte_outcome/atom.py) và [upstream_attempt_io](../../app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py) giữ evidence cho phân loại và ghi reactive. Giới hạn scope và stop áp dụng như HTTP; không đổi nhánh sau commit, không cooldown key.
- **Regression chính thức.** [test_structured_terminal_turn_limit_requires_consistent_status_and_code](../../tests/atoms/test_L2_turn_limit_policy.py#L66) và [test_structured_terminal_turn_limit_rejects_surrounding_conflict](../../tests/atoms/test_L2_turn_limit_policy.py#L73) phủ mã hợp lệ, mã trùng khóa ở root/error/response, trích dẫn và mã/status/type mâu thuẫn. [test_structured_terminal_turn_limit_preserves_scope_and_next_leg](../../tests/integration/test_unified_recovery_errors.py#L127) dùng SSE ngoại tuyến cho 12 tổ hợp direct/buffered × tap tắt/bật × session/turn/stop, kiểm exhaustive gọi A→B, 200/400, một `gate_blocked` khi dừng do giới hạn, đóng stream và không phát payload khi stop.
- **Hồi quy.** Ca phụ lục 06 đạt `1 passed, 9 deselected`. Các phụ lục 01–06 đạt `6 passed, 4 deselected`. Nhóm classifier/evidence/turn-limit/engine/attempt_io/arch_guard (bỏ kiểm B10) đạt `144 passed, 1 deselected`. Các lệnh đích classifier, policy, stream outcome, SSE boundary, turn limit đạt `77 passed`. Nhóm continuity/executor/budget/telemetry/turn-limit-recheck/design đạt `123 passed`. `git diff --check` đạt. Kiểm chứng dùng SQLite tạm và MockTransport/OfflineExchange; không gọi upstream thật.
- **Bản phát hành và giới hạn.** Đồng bộ `0.8.24` trong `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/package-lock.json`, Cargo manifest/lock của gói native, tài liệu và skill. `npm --prefix ui run build` đạt (222 modules, 2,94 giây). Vitest đạt `256/256` trên 48 tệp. Payload `ui/dist/assets/main-*.js` có `0.8.24`, chuỗi badge `nh-version-badge` và tiêu đề; chưa chạy Chromium hay Tray. B1–B9 đạt. B10 lỗi trước và sau đồng bộ, gồm **chỉ** `ui/AGENTS.md`, `ui/package-lock.json`, `ui/package.json` trong lần chạy sau sửa. Phần mod UI chỉ là đồng bộ version, không sửa `ui/src/`, chưa chạy trên cây tích hợp sạch. Các atom giữ `APPROVED`; `turn_limit_policy` đã cập nhật hợp đồng và regression. Không sửa kế hoạch, commit, triển khai hoặc thay DB live. Mở BUG-07.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '06'`:

```powershell
python -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_06_'
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_unified_recovery_errors.py::test_structured_terminal_turn_limit_preserves_scope_and_next_leg
python -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L2_error_script_evidence.py tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'
npm --prefix ui run build
npm --prefix ui test -- --testTimeout=20000
python -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_arch_guard.py::test_b10_ui_untouched
git diff --check
```

### BUG-05

- **RED trên `0.8.22`.** Ca `test_05_quota_403_keeps_provider_classification` của [bộ tái hiện](ROUTING-REPRO-0.8.15.md) trả `(403, ['A'])` thay vì `(200, ['A','B'])`: classifier nhận hạn mức subscription nhưng `guard_stream_failure` ghi đè thành `upstream_denial`. Ca phụ lục đạt `1 failed, 9 deselected`; nhóm regression chính thức trước sửa có `21 failed, 18 passed, 73 deselected`, gồm thiếu helper mới và ca bridge vẫn trả 403.
- **GREEN trên `0.8.23`.** [confirmed_subscription_quota](../../app/atoms/L2_domain/error_script_evidence/atom.py) chỉ nhận mã chính xác `insufficient_quota`, `insufficient_balance`, `insufficient_funds`, `payment_required` tại gốc, `error` hoặc `response.error`, đồng thời kiểm tra các trường mã, loại và trạng thái nhất quán. [guard_stream_failure](../../app/atoms/L2_domain/error_script_engine/atom.py) giữ nguyên kết luận `provider_quota_exhausted`, hạn reset và `force_next_leg` cho HTTP 403 có bằng chứng này. Guard `force_stop` và giới hạn vẫn ưu tiên. Không suy từ văn bản, JSON trong message, mã gần giống hoặc JSON trùng khóa; 401 mơ hồ, 403 thường và denial mâu thuẫn vẫn dừng. Giữ hành vi `client_not_allowed`.
- **Regression chính thức.** [test_confirmed_subscription_quota_requires_exact_consistent_code](../../tests/atoms/test_L2_error_script_evidence.py) kiểm bốn mã, ba dạng envelope và ba kiểu body; `test_quoted_or_conflicting_subscription_quota_is_not_confirmed` kiểm 13 đối chứng. [test_guard_preserves_only_confirmed_403_subscription_quota](../../tests/atoms/test_L2_error_script_engine.py) kiểm tám tham số cùng ưu tiên `force_stop`/giới hạn và không phạt key qua custom rule. [test_http_subscription_quota_403_keeps_provider_verdict](../../tests/integration/test_unified_recovery_errors.py) kiểm direct và buffered: quota 403/429 gửi `A1` rồi `B`, bỏ `A2` cùng provider nhờ BUG-04, trả 200, lưu đúng hạn reset; không khóa key hay tăng streak. Có đối chứng 401, 403 thường, trích dẫn, loại mâu thuẫn và `client_not_allowed`.
- **Hồi quy.** Nhóm classifier/evidence/engine, unified recovery, quota và guard đạt `150 passed, 1 failed` (chỉ B10). Nhóm continuity, stream outcome, budget, telemetry, đặc tả, Tray và guard đạt `104 passed, 1 failed` (chỉ B10). Kiểm lại phụ lục 01–05 đạt `5 passed, 5 deselected`. Các phép thử dùng MockTransport, SQLite tạm và dữ liệu tổng hợp.
- **Phiên bản và hiển thị.** Đồng bộ `0.8.23` ở backend, Web/native manifests, hai lockfile và tài liệu phiên bản. `npm --prefix ui run build` đạt (222 modules); Vitest đạt `256/256` trên 48 tệp. Chromium nạp bản build với `/health` giả xác nhận badge `v0.8.23 · r3`, tiêu đề `NH Router v0.8.23 — Điều phối LLM thông minh`, rồi cảnh báo `BE v9.9.9 ≠ UI v0.8.23` ở cả badge và tiêu đề. Ba ca Tray với mock đạt; chưa kiểm cửa sổ Tray/native đang chạy.
- **Guard và giới hạn.** B10 còn lỗi trước và sau đồng bộ UI, cùng liệt kê `ui/AGENTS.md`, `ui/package-lock.json`, `ui/package.json`, `ui/src/__tests__/m5-features.test.ts`, `ui/src/__tests__/screen-logs-continuity.test.ts`, `ui/src/screens/screen-logs-continuity.css`, `ui/src/screens/screen-logs-continuity.ts`, `ui/src/screens/screen-logs-views.ts`, `ui/src/screens/screen-providers-dialogs.ts`, `ui/src/screens/screen-providers.ts`. Mười tệp đã thay đổi trước phiên; phiên này chỉ đồng bộ ba tệp đầu, giữ nguyên diff `ui/src/`. B1–B9 đạt; không sửa guard. Hai atom giữ `IMPLEMENTED` chờ B10 trên cây tích hợp sạch. Không sửa kế hoạch, commit, gọi upstream thật, thay DB live hoặc triển khai. BUG-06 dành cho phiên sau.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '05'`.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_05_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_error_script_evidence.py tests/integration/test_unified_recovery_errors.py tests/integration/test_provider_quota_in_request.py tests/integration/test_unified_recovery_bridge.py tests/atoms/test_arch_guard.py
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L3_stream_recovery_budget.py tests/integration/test_unified_recovery_telemetry.py tests/atoms/test_arch_guard.py tests/test_design_spec.py tests/atoms/test_L4a_cli_tray_app.py::test_tray_controller_menu_states_and_actions tests/atoms/test_L4a_cli_tray_app.py::test_tray_poll_updates_menu_on_version_change_and_shows_mismatch tests/atoms/test_L4a_cli_tray_daemon.py::test_format_tray_status_and_version_line_match_mismatch_offline
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_01_ or test_02_ or test_03_ or test_04_ or test_05_'
npm --prefix ui run build
npm --prefix ui test -- --testTimeout=20000
git diff --check
```

### BUG-04

- **RED trên `0.8.21`.** [Ca 04](ROUTING-REPRO-0.8.15.md#L177-L198) thất bại vì hai lần gửi `A1` rồi `A2` thay vì `A1` rồi `B`. Leg `A2` cùng provider `P` vẫn được gửi sau khi `A1` trả hạn mức provider, dù `ErrorScriptDecision.provider_quota_until` đã có thời hạn.
- **GREEN trên `0.8.22`.** [exclude](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L195-L202) thêm provider vào `replay.quota_paused` khi `cls.failure_kind == provider_quota_exhausted`; `has_backup` và `eligible_candidate` đọc cùng tập. Pause chỉ sống trong request nên không đọc lại `quota_exhausted_until`; hạn mức đã lưu vẫn chặn request sau. [test_provider_quota_in_request_skips_only_provider_legs](../../tests/atoms/test_L3_continuity_route.py#L92-L127) phủ bốn tham số: hạn mức còn hạn, hạn mức đã qua, `key_exhausted` và `credential_failure`, kèm ca leg anh em chỉ một key và ca `has_backup` không giữ lượt cho provider không tới được. [test_subscription_402_skips_sibling_legs_in_same_request](../../tests/integration/test_provider_quota_in_request.py#L83-L92) và [test_429_insufficient_quota_skips_sibling_legs](../../tests/integration/test_provider_quota_in_request.py#L95-L103) xác nhận `A1` gửi một lần, sau đó `B` trả `200`, `quota_exhausted_until` được lưu và không key nào bị khóa.
- **Hồi quy.** Ca 04 chính thức đạt `1 passed, 9 deselected`. Atom đạt `18/18`, `test_provider_quota_in_request` đạt `6/6` gồm hai tham số `plain-429`, `topup-402`, ca request chỉ một provider và ca mô phỏng khớp thực thi. Ba nhóm liên quan đạt `152/152`. Gộp atom, tích hợp, đặc tả và guard đạt `48 passed`, chỉ lỗi B10. Chỉ dùng `MockTransport`, SQLite tạm và dữ liệu tổng hợp.
- **Phiên bản và hiển thị.** `0.8.22` đồng bộ `app/__init__.py`, `pyproject.toml`, `ui/package.json`, hai mục trong `ui/package-lock.json`, `desktop/flying-logs/Cargo.toml`, `Cargo.lock`, `SPEC.md`, `CHANGELOG.md`, `README.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md` và `skills/routing-studio-agent/SKILL.md`. Build Web đạt, `ui/dist/` nhúng `UI_VERSION = 0.8.22`. Bộ Vitest chạy lại đạt `256/256` trên `48` tệp; lần đầu có một lỗi trong khi phiên Logs `0.8.21` còn sửa `ui/src/`, không tái hiện khi chạy riêng tệp đó (`12/12`).
- **Guard.** B10 vẫn lỗi và liệt kê tệp UI của phiên Logs `0.8.21`, không có tệp nào do bản vá này sửa. Atom có 249 dòng, tối đa 133 cột, không `;`, không suite một dòng. Kiểm lại B10 trên cây tích hợp sạch trước khi duyệt atom. Không commit, gọi provider thật, thay DB live hay triển khai.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '04'`.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_04_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_provider_quota_in_request.py
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_replay_route.py tests/atoms/test_L2_error_script_engine.py tests/integration/test_continuity_incident.py
```

### BUG-03

- **RED trên `0.8.19`.** [Ca 03](ROUTING-REPRO-0.8.15.md#L168-L175) thất bại tại `assert (429, []) == (200, [('td-2', 0)])`. Với trần `td-2` 50 giây và dự phòng 75 giây, `has_backup` đếm `XING-1` dù key duy nhất của `XING-8` đang nghỉ 120 giây và cả hai leg cùng thuộc `relay`. Trong bảy ca mới, ba ca `max_dispatches` 1/2/3 trả `429`, một ca giữ nhầm lượt gửi cuối và ba đối chứng đạt.
- **GREEN trên `0.8.20`.** [has_backup](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L40-L59) sao chép tập provider tạm nghỉ cho mỗi lần dò. Chỉ thêm provider khi còn key sau gate và mọi key đó đều đang nghỉ. [test_backup_pause_is_local_to_ordered_scan](../../tests/atoms/test_L3_continuity_route.py#L55-L89) kiểm tra `skip`, `reserve_last`, thứ tự đảo, key đã loại, `turn_limit → stop`, loop và quyền probe. [test_reserve_only_for_reachable_backup](../../tests/integration/test_continuity_incident.py#L187-L215) xác nhận gửi `td-2` đúng một lần ở giây 0, nhận `200` ở giây 1. Ba đối chứng chọn `XING-8-c1` khi còn key khỏe, `XING-1` khi gate chặn `XING-8`, hoặc `FAN-5` khi có provider thứ ba.
- **Hồi quy.** Ca 03 riêng đạt `1 passed, 9 deselected`. Kiểm lại các ca 01–03 đạt `3 passed, 7 deselected`. Bộ theo thẻ đạt `162/162` gồm 14 ca continuity, 57 replay, 39 cache pause và 52 incident. Thêm `112/112` ca liên quan, gồm kiểm lại issuer và retry. Chạy gộp trên `0.8.20` đạt `274/274`, đã bao gồm bảy ca mới. Chỉ dùng `MockTransport`, SQLite tạm và dữ liệu tổng hợp.
- **Phiên bản và hiển thị.** Hai lockfile khớp. Ba ca Tray đạt và mock xác nhận tiêu đề cùng chân hộp thoại Cấu hình. Build Web đạt, Vitest `253/253` trên 48 tệp. Chromium nạp bản build ngoại tuyến với `/health` giả, xác nhận badge `v0.8.20 · r3`, cảnh báo `BE v9.9.9 ≠ UI v0.8.20` và tiêu đề tương ứng.
- **Guard trước đồng bộ UI** đạt 9, lỗi B10. **Sau đồng bộ và build** đạt 24 gồm B1–B9 và 15 đặc tả, chỉ lỗi B10. Cả hai lần cùng báo `ui/AGENTS.md`, `ui/package-lock.json`, `ui/package.json`, `ui/src/__tests__/m5-features.test.ts`, `ui/src/screens/screen-providers-dialogs.ts` và `ui/src/screens/screen-providers.ts`. Sáu tệp đã thay đổi trước phiên. Trong UI chỉ đồng bộ ba tệp đầu. SHA-256 của ba tệp nguồn UI và kế hoạch không đổi. Atom có 247 dòng, tối đa 133 cột. Kiểm lại B10 trên cây tích hợp sạch trước khi duyệt atom. Không commit, gọi provider thật, thay DB live hay triển khai.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '03'`.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_03_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L3_continuity_route.py::test_backup_pause_is_local_to_ordered_scan tests/integration/test_continuity_incident.py::test_reserve_only_for_reachable_backup
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_replay_route.py tests/atoms/test_L2_cache_pause.py tests/integration/test_continuity_incident.py
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_L3_issuer_fence.py tests/integration/test_turn_limit_recheck.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_recovery_budget.py tests/integration/test_continuity_deadline.py tests/integration/test_unified_recovery_bridge.py
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_arch_guard.py
npm --prefix ui run build
npm --prefix ui test -- --testTimeout=20000
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L4a_cli_tray_app.py::test_tray_controller_menu_states_and_actions tests/atoms/test_L4a_cli_tray_app.py::test_tray_poll_updates_menu_on_version_change_and_shows_mismatch tests/atoms/test_L4a_cli_tray_daemon.py::test_format_tray_status_and_version_line_match_mismatch_offline
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_01_ or test_02_ or test_03_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_arch_guard.py tests/test_design_spec.py
git diff --check
git status --short
```

### BUG-01

- **RED trên cây làm việc `0.8.18`.** [Ca 01](ROUTING-REPRO-0.8.15.md#L128-L147) gửi `A` hai lần và ghi `2/1` tại provider thay vì `['A','B']` và `1/1`. Trong năm ca chính thức mới, bốn lỗi và một đạt: retry provider (`assert (['A','A'], 2) == (['A','B'], 1)`), phạm vi `session`, `stop` trả `200` sau hai lần gửi thay vì `400`, và `next_key` không ghi `gate_blocked` cho key đích. Ca đối chứng retry cùng cặp hợp lệ đạt ngay từ đầu.
- **GREEN trên `0.8.19`.** `RouteGuard.resend_gate` trong [continuity_route](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py) kiểm lại `filter_cand_turn_creds` và `check_cand_turn_gate` cho đúng cặp sắp gửi. Khi bị chặn, `record_gate_block` ghi `gate_blocked` kèm `cred_id` đích; leg bật `stop`/`return_400` nhận `400 session_turn_limit_exceeded` ngay, còn lại executor chuyển leg. Nhánh retry/`next_key` của [upstream_http_executor](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py) gọi gate này trước `reserve_last`, nên lượt gửi bị chặn không bị trừ và không quay lại key đầu. Atom giữ `250` dòng.
- Test chính thức: [test_retry_rechecks_provider_turn_limit_and_fails_over](../../tests/integration/test_turn_limit_recheck.py#L96-L105), [test_retry_rechecks_session_scope_across_turns](../../tests/integration/test_turn_limit_recheck.py#L108-L114), [test_stop_policy_returns_400_without_another_send](../../tests/integration/test_turn_limit_recheck.py#L117-L126), [test_next_key_target_exhausted_is_not_resent](../../tests/integration/test_turn_limit_recheck.py#L129-L149) và [test_valid_same_pair_retry_keeps_cache_identity](../../tests/integration/test_turn_limit_recheck.py#L152-L157).
- Hồi quy liên quan đạt `13/13` continuity, `32/32` executor, `14/14` probe, `46/46` continuity incident, `24/24` bridge, `15/15` issuer fence và `57/57` replay. Ca 01 của phụ lục đạt (`1 passed, 9 deselected`).
- **Guard trước đồng bộ UI** đạt 9, lỗi B10. **Sau đồng bộ và build** đạt 24, gồm 9 guard và 15 đặc tả, chỉ lỗi B10. Cả hai lần báo `ui/AGENTS.md`, `ui/package-lock.json`, `ui/package.json`, `ui/src/__tests__/m5-features.test.ts`, `ui/src/screens/screen-providers-dialogs.ts` và `ui/src/screens/screen-providers.ts`. Sáu tệp này đã thay đổi trước phiên; phiên này đồng bộ ba tệp đầu trong UI. Chạy lại B10 trên cây tích hợp sạch trước khi duyệt atom. Không sửa guard, commit, gọi upstream thật, sửa DB live hoặc triển khai.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '01'`. Lệnh đầu kiểm tra lại đúng ca trên bản đã sửa.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_01_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_turn_limit_recheck.py
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_http_probe.py
& $py -B -m pytest -p no:cacheprovider --tb=short tests/integration/test_continuity_incident.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L3_issuer_fence.py tests/atoms/test_L3_replay_route.py
npm --prefix ui run build
npm --prefix ui test -- --testTimeout=20000
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_arch_guard.py tests/test_design_spec.py
git diff --check
git status --short
```

### BUG-02

- **RED trên cây làm việc `0.8.17`.** [Ca 02](ROUTING-REPRO-0.8.15.md#L150-L165) trả `(400, [], 1)` thay vì `(200, ['A-c1'], 2)` tại assertion cuối. Trong 14 ca chính thức mới, 5 lỗi và 9 đạt. Khi tắt replay, cả live và buffered trả `400`. Khi bật replay, cả hai trả `200` nhưng dùng `A-c0`. `has_backup` bỏ sót issuer ở key thứ ba.
- **GREEN trên `0.8.18`.** Ca 02 đạt, 9 ca phụ lục khác không được chọn. [test_select_known_issuer_among_usable_keys](../../tests/atoms/test_L3_replay_route.py#L323-L338) xác nhận sau 31 giây chỉ gửi `A-c1` một lần với `ENC_B` và `prompt_cache_key` gốc. Với `issuer_scope=provider`, hai key cùng issuer giữ thứ tự `A-c0` trước. [test_unavailable_owner_cannot_rehome_ciphertext](../../tests/atoms/test_L3_replay_route.py#L341-L357) kiểm tra pause, hết lượt phiên và tắt leg trên dây. [test_issuer_selection_for_dispatch_and_backup](../../tests/atoms/test_L3_continuity_route.py#L15-L52) kiểm tra cả hai đường chọn key với nguồn đã biết, bị loại, thiếu một phần, mâu thuẫn và lịch sử không ràng buộc.
- Hồi quy theo thẻ đạt `57/57` replay (gồm ZCode cold resume và DSH), `15/15` issuer fence và `13/13` continuity. Bộ liên quan đạt `198/198` sau sửa trước khi tăng phiên bản. Kiểm tra Tray với mock đạt 3 ca và xác nhận riêng tiêu đề, chân hộp thoại. Hai lockfile khớp. Web đạt `253/253` trên 48 tệp và bundle chính nhúng `0.8.18` cùng `nh-version-badge`.
- **Guard trước đồng bộ UI** đạt 9, lỗi B10. **Sau đồng bộ và build** đạt 24, gồm 9 guard và 15 đặc tả, chỉ lỗi B10. Cả hai lần báo `ui/AGENTS.md`, `ui/package-lock.json`, `ui/package.json`, `ui/src/__tests__/m5-features.test.ts`, `ui/src/screens/screen-providers-dialogs.ts` và `ui/src/screens/screen-providers.ts`. Cả sáu đã thay đổi trước phiên. Phiên này chỉ đồng bộ ba tệp đầu trong UI. Mã băm ba tệp nguồn UI và tệp kế hoạch không đổi qua bước đồng bộ. Chạy lại B10 khi cây tích hợp sạch trước khi duyệt atom. Không sửa guard, commit, gọi upstream thật, sửa DB live hoặc triển khai.

Chạy từ gốc repo sau khi [trích xuất phụ lục](ROUTING-REPRO-0.8.15.md#L11-L27) với `$case = '02'`. Lệnh đầu kiểm tra lại đúng ca trên bản đã sửa.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k 'test_02_'
& $py -B -m pytest -p no:cacheprovider -q --tb=short tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_issuer_fence.py tests/atoms/test_L3_continuity_route.py
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_stream_and_response_bridge.py tests/atoms/test_L2_cache_pause.py tests/atoms/test_L3_responses_replay.py tests/integration/test_continuity_incident.py
& $py -B -m pytest -p no:cacheprovider -q tests/atoms/test_arch_guard.py
npm --prefix ui run build
npm --prefix ui test -- --testTimeout=20000
& $py -B -m pytest -p no:cacheprovider --tb=short tests/atoms/test_arch_guard.py tests/test_design_spec.py
git diff --check
git status --short
```
