# Audit logic điều phối nh-router 0.8.15

**Ngày 15/12/2026 · `main` · `7668ac08b0f334cf76323a0d1aadc55e8004db07` · 6 P1 và 4 P2.**

Đã tái hiện cả 10 lỗi ngoại tuyến. Phần dưới ghi lại kết quả tại thời điểm audit. Xem [kế hoạch sửa từng phiên](backend/ROUTING-FIX-PLAN-0.8.15.md) để biết trạng thái hiện hành, phạm vi sửa và cách tiếp tục. [Phụ lục pytest](backend/ROUTING-REPRO-0.8.15.md) lưu đủ mã để chạy lại từ checkout, kể cả khi tệp tạm ban đầu đã mất.

## Cách đọc bằng chứng

- **P1** có thể làm gián đoạn phiên, mất tuyến dự phòng hoặc vượt hạn mức. **P2** ảnh hưởng thời điểm mở lại key, lựa chọn tuyến, khớp luật hoặc nguyên nhân lỗi trả về. Mức ưu tiên dựa trên tác động của tình huống đã dựng. Chưa đo tần suất trên lưu lượng thật.
- `A`, `A1`, `A2`, `B`, `C` là leg. `P`, `Q` là provider. Mũi tên biểu diễn thứ tự gọi upstream trừ khi ghi rõ đó là thứ tự ứng viên. Gate chặn không tiêu lượt gửi. `test_NN_` tương ứng với `BUG-NN`.
- Các số dòng trỏ vào mã tại commit trên. Khi mã dịch dòng, tìm theo hàm. Không dùng dữ liệu thật, không đổi cấu hình đang phục vụ, không gọi provider thật, không sửa runtime trong phiên audit.

| ID | Mức | Hành vi đã quan sát | Kết quả cần đạt |
|---|---|---|---|
| [BUG-01](#bug-01) | P1 | Retry A sau khi P đã dùng đủ lượt, tổng `2/1` | Chọn B, P giữ `1/1` |
| [BUG-02](#bug-02) | P1 | Biết key gốc nhưng trả `400 issuer_mismatch` | Dùng đúng `A-c1`, trả 200 |
| [BUG-03](#bug-03) | P1 | Dành thời gian cho tuyến không thể tới, `429` với 0 lần gửi | Gọi `td-2` một lần, trả 200 |
| [BUG-04](#bug-04) | P1 | Sau 402 vẫn gọi A2 cùng provider hết quota | `A1 → B` |
| [BUG-05](#bug-05) | P1 | Hồ sơ mới gặp 403 hết quota thì dừng | `A → B`, lưu hạn quota provider |
| [BUG-06](#bug-06) | P1 | SSE chỉ gọi A, 400, chưa ghi hết lượt phiên | `A → B`, P hết lượt đúng phiên |
| [BUG-07](#bug-07) | P2 | Vừa nhận 429 thì cooldown đã hết 5 giây | Còn đủ 45 giây |
| [BUG-08](#bug-08) | P2 | Pattern ở offset 2.200 làm thực thi `A → A` | `A → B` như mô phỏng |
| [BUG-09](#bug-09) | P2 | Alias tắt làm thứ tự khả dụng thành `[A,C]` | `[C,A]`, ưu tiên model khớp |
| [BUG-10](#bug-10) | P2 | Gate cuối che timeout thành `503 gate_blocked_all` | `504 final_error` |

## BUG-01

### Retry bỏ qua hạn mức vừa thay đổi

**Tái hiện.** Provider P có `allow_requests_per_turn=max_requests_per_turn=1`. Trong lúc request đầu đang đợi A, một request khác cùng phiên và lượt hoàn thành 200 trên A. Bộ đếm đã là 1 trước khi request đầu nhận 503. Lần retry vẫn gửi A và thành công, đưa P lên 2. Ca bổ sung dùng hai turn khác nhau trong cùng phiên với scope `session` cũng đạt `2/1` sau khi nạp lại SQLite.

**Nguyên nhân.** [`_run_route` xét gate trước vòng lặp](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L75-L94). Nhánh [`retry` và `next_key`](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L197-L203) quay lại vòng trong với danh sách cũ. Hạn mức đã thay đổi trước lần gửi kế tiếp. Ca này không đòi hỏi đặt chỗ cho các request chưa hoàn tất.

**Tiêu chí.** Với `next_leg`, gọi B và giữ P ở 1. Với `stop`, trả 400 đúng chính sách. Kiểm [cổng ba cấp](backend/TURN-LIMIT-SPEC.md#L62-L83) và chỉ tính lần gửi thật.

## BUG-02

### Router bỏ qua issuer đã biết khi key đầu khả dụng trở lại

**Tái hiện.** Một leg có `A-c0` và `A-c1`, replay khác issuer tắt. `A-c0` tạm nghỉ 30 giây. Lượt đầu dùng `A-c1`, trả 200 và lưu dấu nguồn của `ENC_B`. Ở giây 31, cả hai key đều khả dụng. Lượt kế tiếp trả `400 replay_blocked` với `issuer_mismatch` trước khi gửi. Khi tạm nghỉ `A-c0` lần nữa, cùng lịch sử qua `A-c1` thành công.

**Nguyên nhân.** [`ReplayRoute.bind`](../app/atoms/L3_protocol_bridge/replay_route/atom.py#L101-L128) xác định issuer qua tất cả key, nhưng [executor khởi tạo cursor từ `cand.credentials[0]`](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L89-L94). Khi key này sai issuer, [nhánh `ReplayBlocked`](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L213-L215) bỏ cả leg.

**Tiêu chí.** Dùng đúng nguồn còn đủ điều kiện trong cùng leg, giữ nguyên lịch sử và `prompt_cache_key`. Khi không có nguồn hợp lệ, giữ nguyên [quy tắc replay](../app/atoms/L3_protocol_bridge/replay_route/ATOM.md#L13-L19). Không đổi issuer để làm test xanh.

## BUG-03

### Router giữ phần dự phòng cho một provider sẽ bị bỏ qua

**Tái hiện.** Dây `td-2 → XING-8 → XING-1`, hai leg cuối cùng thuộc `relay`. Mỗi leg có một key. Key `XING-8` đang pause 120 giây. Hạn đầu 285 giây, reserve 75 giây, cap `td-2` 50 giây. Router tính `XING-1` là dự phòng nên bỏ `td-2`. Đến `XING-8`, provider `relay` bị loại cho cả request. Kết quả là 429 và 0 dispatch. Bỏ `XING-1` khỏi dây thì `td-2` trả 200 trong 1 giây.

**Nguyên nhân.** [`has_backup`](../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L40-L53) lọc từng key nhưng không mô phỏng trạng thái provider bị thêm vào `paused` tại [`eligible_candidate`](../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L56-L63). [`RouteGuard.skip`](../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L96-L110) dựa vào kết quả đó để trừ reserve.

**Tiêu chí.** Dự phòng chỉ hợp lệ nếu đi tới được theo đúng thứ tự dây. Giữ quy tắc bỏ các leg cùng provider sau pause trong [hợp đồng xử lý pause](investigations/cases/INV-20261214-004-dsh-replay.md#L91-L95). Không hạ reserve toàn cục.

## BUG-04

### Quota subscription đã lưu nhưng chưa có hiệu lực với request đang chạy

**Tái hiện.** `A1` và `A2` thuộc P, `B` thuộc Q. `A1` trả HTTP 402 `quota exceeded`. SQLite đã lưu `quota_exhausted_until` trong tương lai. Mô phỏng chặn `A2` và gọi B. Thực thi vẫn gửi `A2`. Khi cho cả hai leg của P trả 402, chuỗi thực là `A1 → A2 → B`. Tại thời điểm gửi `A2`, snapshot vừa nạp lại đã ghi P hết quota.

**Nguyên nhân.** [Ghi quota](../app/atoms/L2_domain/error_script_classifier/atom.py#L211-L215) cập nhật DB và có thể công bố snapshot mới. [`RouteGuard.exclude`](../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L177-L186) thiếu trạng thái loại P trong chính request giữ snapshot cũ. [Mô phỏng](../app/atoms/L2_domain/routing_selector/atom.py#L130-L136) đã cập nhật quota riêng cho provider.

**Tiêu chí.** Sau khi nhận `provider_quota_exhausted`, bỏ các leg của P trong request, kể cả khi dò dự phòng. Giữ nguyên key, không áp dụng quy tắc này cho `topup` hoặc 429 thông thường. [Test mô phỏng đối chứng](../tests/atoms/test_L2_routing_selector.py#L549-L574).

## BUG-05

### Hồ sơ stream mới ghi đè kết luận hết quota khi nhận 403

**Tái hiện.** A thuộc provider subscription, B thuộc provider độc lập. A trả 403 với `error.code=insufficient_quota`, `type=permission_error`. Cả `direct` và `buffered` của hồ sơ mới đều dừng ở A với 403. Đối chứng dùng 429 cùng nội dung hoặc 403 với live cũ đều gọi B và trả 200.

**Nguyên nhân.** [Classifier](../app/atoms/L2_domain/error_script_classifier/atom.py#L106-L116) đã trả `provider_quota_exhausted`. [`guard_stream_failure`](../app/atoms/L2_domain/error_script_engine/atom.py#L42-L50) xử lý 403 thành `upstream_denial` trước khi xét chuyển leg. Khác BUG-04, lỗi xảy ra trước khi quyết định quota được chuyển tới executor.

**Tiêu chí.** Bảo toàn quota provider khi có bằng chứng rõ. Giữ hành vi dừng với 401 mơ hồ và 403 từ chối thật theo [hợp đồng stream](backend/STREAM-RECOVERY.md#L292-L297).

## BUG-06

### SSE trước commit bỏ sót mã lỗi giới hạn phiên

**Tái hiện.** Trước nội dung đầu, A trả event `error` có `status_code=400`, `code=session_turn_limit_exceeded`, `message="Reached 105 turns"`. Router ghi `4xx / stop`, trả 400, trạng thái P hết lượt phiên là `False`. Đổi sang HTTP JSON cùng mã hoặc chỉ đổi message SSE thành `turn limit exceeded` thì `A → B`, 200 và trạng thái là `True`.

**Nguyên nhân.** [SSE giữ terminal có cấu trúc](../app/atoms/L3_protocol_bridge/stream_live_sse/atom.py#L43-L54). [`handle_attempt_failure`](../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L181-L190) gửi phần message vào [nhận diện hạn mức](../app/atoms/L2_domain/error_script_classifier/atom.py#L91-L96), nên mã trong terminal không được xét ở nhánh này.

**Tiêu chí.** Cùng bằng chứng rõ phải cho cùng quyết định trước commit. Đánh dấu đúng scope, không phạt key toàn cục. Sau khi đã phát nội dung, không gửi lại.

## BUG-07

### Cooldown bắt đầu trước khi nhận phản hồi 429

**Tái hiện.** Script `cooldown_key` bật `respect_retry_after`. Sau 50 giây upstream trả 429 kèm `Retry-After: 45`. Kiểm tra SQLite với generation khớp thấy `cooldown_until − thời_điểm_nhận = −5 giây`. Không có độ trễ thì còn đủ 45 giây. Header trả cho client vẫn là 45 ở cả hai trường hợp.

**Nguyên nhân.** [`_run_route` lấy `ts` một lần](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L52). [Script nhận `now=ts`](../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L207-L210) và [tính `cd_ts = ts + cd_secs`](../app/atoms/L2_domain/error_script_engine/atom.py#L161-L168).

**Tiêu chí.** Với delta, cộng từ thời điểm nhận lỗi. Với HTTP-date, giữ đúng thời điểm tuyệt đối theo giới hạn hiện hành. `RequestBudget` tiếp tục dùng đồng hồ monotonic từ ingress.

## BUG-08

### Cắt nội dung để ghi log làm thay đổi Error Script

**Tái hiện.** Rule 503 có `body_pattern="queue is full"`, hành động `next_leg`. Với 1.900 ký tự đứng trước pattern, cả hai đường gọi B. Với 2.200 hoặc 4.000 ký tự, mô phỏng chọn B nhưng runtime retry A. Với 4.100 ký tự, cả hai retry A như giới hạn đã công bố.

**Nguyên nhân.** [Matcher](../app/atoms/L2_domain/error_script_custom_rules/atom.py#L169-L175) đọc 4.096 ký tự. [Caller](../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L181-L210) dùng `clean_err = evidence[:2000]` cho cả quyết định và log.

**Tiêu chí.** Dùng cửa sổ [4.096 ký tự](../app/atoms/L2_domain/error_script_custom_rules/ATOM.md#L18-L19) trên dữ liệu đã che bí mật cho việc khớp luật. Không mở rộng nội dung lưu log.

## BUG-09

### Alias bị tắt vẫn làm mất ưu tiên của model khớp

**Tái hiện.** Dây `A → B → C`. A là fallback, B có alias `planner` nhưng tắt trên dây, C có `model_id=planner`. Yêu cầu `planner` cho thứ tự đủ điều kiện `[A,C]`. Gỡ alias ở B thì thứ tự trở về `[C,A]`.

**Nguyên nhân.** [`_reorder_antigravity_or_model`](../app/atoms/L2_domain/routing_candidate_picker/atom.py#L82-L92) trả ngay khi tìm thấy alias. Phần còn lại chưa đi qua [`reorder_steps_for_requested_model`](../app/atoms/L2_domain/chain_expander/atom.py#L102-L111).

**Tiêu chí.** [Ưu tiên alias → model_id → fallback](backend/ANTIGRAVITY-BYOM-SPEC.md#L97-L101), giữ thứ tự ổn định trong từng nhóm và các hook đã gắn với từng lần xuất hiện.

## BUG-10

### Gate cuối dây che lỗi timeout của lần gửi thực

**Tái hiện.** `XING-8` có cap 10 giây, đồng hồ giả đến giây 11 khi nhận phản hồi. `td-2` bị gate VISION chặn. Trace ghi lần gửi đầu 504 rồi `gate_blocked`, kết quả trả `503 gate_blocked_all`. Bỏ riêng leg bị chặn thì 504.

**Nguyên nhân.** [Nhánh kết thúc `_run_route`](../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L216-L231) so `attempts[-1].error_message` với `limited.code`. Dòng cuối có thể chỉ là một gate. [`RouteGuard.exhausted`](../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L188-L200) khi đó trả 503.

**Tiêu chí.** Giữ 504 của lần gửi cuối khi sau đó chỉ có gate bị chặn. Nếu một lần gửi sau có kết quả mới, dùng kết quả mới. Khi thật sự không có lần gửi nào và mọi gate đều chặn, giữ 503.

## Kiểm chứng tại mốc audit

Windows, Python 3.14, `httpx.MockTransport`, `OfflineExchange`, `Incident`, đồng hồ giả cho các mốc thời gian và SQLite tạm. Ca 09 đi qua selector thuần. Các fixture dùng chung nằm tại [OfflineExchange](../tests/integration/test_stream_recovery_contract.py#L64-L105) và [Incident](../tests/integration/test_continuity_incident.py#L32-L82).

Lệnh gốc từ thư mục gốc repo đạt **254 passed in 17.84s**, exit 0.

```powershell
C:\Python314\python.exe -B -m pytest -q -p no:cacheprovider tests/atoms/test_L3_continuity_route.py tests/atoms/test_L2_routing_candidate_picker.py tests/atoms/test_L2_routing_selector.py tests/atoms/test_L2_session_continuity.py tests/atoms/test_L2_cache_pause.py tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_L2_error_script_custom_rules.py tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L3_replay_route.py tests/integration/test_continuity_incident.py
```

Bộ [10 ca bổ sung](backend/ROUTING-REPRO-0.8.15.md) chạy riêng đạt trạng thái **RED**, `10 failed in 21.47s`, exit 1. Tất cả dừng ở assertion cuối của ca tương ứng. Không cộng hai lượt chạy thành kết quả toàn suite. Chưa kiểm chứng trên provider thật, chưa sửa hoặc triển khai. Cập nhật bằng chứng sau sửa trong [sổ bàn giao](backend/ROUTING-FIX-PLAN-0.8.15.md#nhật-ký-bàn-giao).
