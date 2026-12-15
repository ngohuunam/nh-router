# Kế hoạch sửa 10 lỗi điều phối theo từng phiên

## Bàn giao hiện tại

- **Bước tiếp theo là [BUG-02](#bug-02)** để giữ phiên Responses khi key đầu hoạt động trở lại. Khi đối chiếu `main` tại `32b6d49` (`0.8.16`, 15/12/2026), sổ tiến độ ghi nhận **0/10** mã đã xác minh.
- Kết quả 254 test gốc đạt và 10 ca tái hiện RED thuộc mốc audit `7668ac0` (`0.8.15`). Bản [0.8.16](../../CHANGELOG.md#0816--2026-12-15) sửa riêng [quá tải xác thực HTTP 503](../investigations/cases/INV-20261215-002-dsh-auth-overloaded.md) và cách Wire ghi mã upstream. Chạy lại từng ca trên HEAD trước khi kết luận.
- [Báo cáo](../BUG-AUDIT-0.8.15.md) lưu bằng chứng trước sửa. [Phụ lục pytest](ROUTING-REPRO-0.8.15.md) lưu 10 ca kiểm thử và lệnh trích xuất. Phiên mới chỉ cần repo và môi trường test của dự án.
- **[Tiến độ và nhật ký bàn giao](ROUTING-FIX-STATUS-0.8.15.md)** là nguồn trạng thái hiện hành. Tệp kế hoạch này giữ cố định trong suốt lần chạy. Các ô `[ ]` mô tả phạm vi ban đầu. Mọi phiên chỉ cập nhật tiến độ trong sổ riêng.

## Chạy bằng DSH Autopilot

Xem [hướng dẫn đăng ký](AUTOPILOT-REGISTER.md). Mỗi phiên chỉ làm mã Host giao. Đọc sổ tiến độ, quy trình chung và thẻ chi tiết đúng mã bên dưới. Đối chiếu bằng chứng của bước trước, kể cả khi tiếp tục sau `checkpoint`. Không tự chọn mã khác, sửa tệp nguồn kế hoạch, commit, push, gọi provider thật, thay DB live hoặc triển khai.

Ở chế độ `handoff`, từng phiên tự chạy kiểm thử. Ghi bằng chứng trong `docs/backend/ROUTING-FIX-STATUS-0.8.15.md`. Kết thúc các lệnh và cập nhật tiến độ trước khi gọi riêng `autopilot_report` làm công cụ cuối cùng. Chỉ dùng `ready_for_review` với `remaining: []` khi đã đáp ứng thẻ và quy trình chung. Dùng `checkpoint` khi còn việc có thể tiếp tục cùng mã, `blocked` khi cần can thiệp. Kết quả `handed_off` chỉ xác nhận bàn giao.

Chạy pytest với `-B -p no:cacheprovider` (có thể đặt `PYTHONDONTWRITEBYTECODE=1` và `PYTEST_ADDOPTS=-p no:cacheprovider` trong tiến trình kiểm thử). Dùng thư mục tạm cho dữ liệu thử. Nếu cần ghi ngoài phạm vi Host cho phép, nêu chính xác tệp và lý do trong báo cáo, không tự mở rộng quyền.

## Prompt mở phiên thủ công

Sao chép đoạn này để xử lý đúng một lỗi. Có thể thay `BUG-02` bằng mã bất kỳ trong bảng.

```text
Đọc @docs/backend/ROUTING-FIX-PLAN-0.8.15.md và chỉ sửa BUG-02 trong phiên này.
Đọc đúng mục audit, chạy ca tái hiện trên code hiện tại, thêm regression chính thức RED rồi sửa atom và kiểm GREEN.
Tuân thủ quy tắc repo về cache, B1–B10, version và build. Chỉ dùng mock và SQLite tạm.
Cập nhật @docs/backend/ROUTING-FIX-STATUS-0.8.15.md, báo kết quả và dừng sau mã này. Không commit, không rollout.
```

Để phiên sau tự chọn theo tiến độ, dùng prompt ngắn sau.

```text
Tiếp tục @docs/backend/ROUTING-FIX-PLAN-0.8.15.md. Làm đúng một phiên còn mở theo @docs/backend/ROUTING-FIX-STATUS-0.8.15.md, ưu tiên phiên dở dang.
Kiểm chứng RED/GREEN, cập nhật bàn giao rồi dừng. Không commit, không rollout.
```

## Thứ tự đề xuất

Mỗi mã tương ứng một lỗi, một ca tái hiện và một phiên sửa. Số mã giữ nguyên theo báo cáo. Ưu tiên phục hồi phiên, hạn mức, dự phòng, rồi đến các quyết định xử lý lỗi. Những phiên cùng đụng `continuity_route`, `upstream_http_executor` hoặc `upstream_stream_outcome` nên làm nối tiếp để tránh ghi đè.

| Xong | Mã | Phạm vi phiên | Điều kiện hoàn thành |
|---|---|---|---|
| [ ] | BUG-02 | [P1 · L3/replay_route](#bug-02) Chọn đúng issuer trong cùng leg | Đạt thẻ BUG-02 và quy trình chung. A-c0 mở lại, chỉ gửi A-c1 một lần và giữ ciphertext. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-01 | [P1 · L3/upstream_http_executor](#bug-01) Kiểm lại hạn mức trước retry | Đạt thẻ BUG-01 và quy trình chung. P vẫn 1/1, xử lý đúng next_leg, next_key và stop. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-03 | [P1 · L3/continuity_route](#bug-03) Chỉ dự phòng cho tuyến đi tới được | Đạt thẻ BUG-03 và quy trình chung. Gửi td-2 ở giây 0, kiểm lại BUG-02. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-04 | [P1 · L3/continuity_route](#bug-04) Loại provider vừa hết quota | Đạt thẻ BUG-04 và quy trình chung. Bỏ A2 sau 402 trên A1, gọi B một lần và ghi đúng hạn reset. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-05 | [P1 · L2/error_script_engine](#bug-05) Giữ kết luận quota khi nhận 403 | Đạt thẻ BUG-05 và quy trình chung. Direct và buffered chuyển tuyến với quota rõ ràng, 403 thường vẫn dừng. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-06 | [P1 · L2/error_script_classifier](#bug-06) Nhận đúng mã hạn mức SSE | Đạt thẻ BUG-06 và quy trình chung. HTTP và SSE cùng scope, không retry sau commit. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-07 | [P2 · L3/upstream_http_executor](#bug-07) Tính cooldown từ lúc nhận lỗi | Đạt thẻ BUG-07 và quy trình chung. Retry-After 45 vẫn còn 45 giây khi nhận 429 trễ 50 giây. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-08 | [P2 · L3/upstream_stream_outcome](#bug-08) Tách độ dài khớp luật khỏi log | Đạt thẻ BUG-08 và quy trình chung. Khớp tối đa 4.096 ký tự, giới hạn log 2.000 ký tự. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-09 | [P2 · L2/routing_candidate_picker](#bug-09) Giữ ưu tiên model sau alias | Đạt thẻ BUG-09 và quy trình chung. Kiểm thứ tự C,A và B,C,A cùng kết quả simulate. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | BUG-10 | [P2 · L3/upstream_http_executor](#bug-10) Giữ timeout khi có gate cuối | Đạt thẻ BUG-10 và quy trình chung. Giữ 504 khi gate chặn đuôi, giữ kết quả mới khi có lần gửi khác. Ghi RED/GREEN vào sổ tiến độ. |
| [ ] | VERIFY | [Nghiệm thu tích hợp](#verify) sau đủ 10 mã | Đối chiếu bằng chứng cả 10 mã, chạy lại phụ lục, bộ gốc, hồi quy, guard và kiểm bản build theo thẻ VERIFY. Ghi kết quả và giới hạn vào sổ tiến độ. |

## Quy trình chung cho một phiên

1. Xem [quy tắc repo](../../AGENTS.md), [quy tắc backend](../../app/AGENTS.md), [hướng dẫn atom](ATOM-DEV-GUIDE.md) và `ATOM.md` của atom liên quan. So `git rev-parse HEAD`, `git status --short`, `git diff --stat` với nhật ký. Giữ thay đổi chưa commit của người dùng. Dùng Graphify tra caller và test, kiểm lại source nếu chỉ mục khác HEAD.
2. Đọc mục cùng mã trong audit. Chạy [đoạn PowerShell trích xuất](ROUTING-REPRO-0.8.15.md#L11-L27) từ thư mục gốc với `$case` bằng hai chữ số cuối của mã. Xác nhận lỗi đúng assertion đã ghi. Nếu lỗi môi trường hoặc fixture, xử lý riêng trước khi kết luận.
3. Xác định phạm vi nhỏ nhất. Trong mỗi thẻ, atom chính là nơi bắt đầu. Các atom liên quan để đối chiếu hợp đồng và chỉ chỉnh khi thực sự cần. Theo trình tự `SPECIFIED → TEST_RED → IMPLEMENTED → TEST_GREEN → APPROVED`. Bổ sung ca tương ứng vào bộ test chính thức, ưu tiên tái sử dụng fixture. Chạy test mới trước khi sửa và ghi RED. Không đưa cả 10 ca còn đỏ vào CI.
4. Sau khi sửa, chạy lại ca riêng, lệnh trong thẻ và test của mọi atom đã chỉnh. Kiểm soát tác động tới các mã đã xong dùng chung hàm. Dùng `tmp_path`, `MockTransport`, đồng hồ giả và dữ liệu tổng hợp. Không thay DB live, gửi request thật hay restart dịch vụ. Không bỏ assertion, dùng `skip` hoặc `xfail` để qua test. Exit 5 là lỗi.
5. Kiểm tra giới hạn 250 dòng, 140 cột, header, DAG và ranh giới transaction. Tại mốc audit `upstream_http_executor` và `routing_candidate_picker` đã 249 dòng, `upstream_stream_outcome` và `upstream_attempt_io` đã 250. Ưu tiên dùng lại hàm có sẵn. Nếu cần tách atom, ghi rõ hợp đồng, test riêng và điểm nối. Không nén dòng hay giấu logic trong `__init__.py`.
6. Với phiên sửa code, kiểm phiên bản hiện tại rồi tăng patch theo quy tắc repo. Đồng bộ backend, `pyproject.toml`, `ui/package.json`, `desktop/flying-logs/Cargo.toml`, lockfile liên quan, `SPEC.md`, `CHANGELOG.md`, `README.md` và các `AGENTS.md` theo quy định. Rebuild UI sau thay đổi phiên bản, kiểm bản nhúng và hiển thị theo quy tắc repo. Giữ nguyên logic UI. Phiên chỉ ghi tài liệu Markdown giữ nguyên phiên bản.
7. Chạy [guard](../../tests/atoms/test_arch_guard.py) trên thay đổi backend trước bước đồng bộ UI và kiểm lại trên trạng thái cuối. [B10](../../tests/atoms/test_arch_guard.py#L749-L766) kiểm cả tệp UI chưa theo dõi. Nếu B10 vướng thay đổi có sẵn hoặc đồng bộ version, ghi rõ tệp và kết quả thực, chờ kiểm lại trên cây tích hợp sạch. Không sửa guard, reset hay tự commit để làm sạch. Cập nhật `ATOM.md`, `app/AGENTS.md` và nhật ký với mức kiểm chứng thực tế.

```powershell
# Từ thư mục gốc. Chạy lại ca đã chọn sau khi sửa trong phiên có $repro và $case.
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k "test_${case}_"
C:\Python314\python.exe -B -m pytest -q tests/atoms/test_arch_guard.py tests/test_design_spec.py
git diff --check
git status --short
```

### Các hành vi phải giữ

- [Bảo vệ phiên](SESSION-CONTINUITY.md#L196-L232) giữ snapshot cấu hình từ ingress, ngân sách monotonic xuyên retry, trần gửi thật kể cả RC11. Không tính lượt cho gate bị chặn. Đừng tăng trần để làm test xanh.
- Duy trì `(leg_id, cred_id)` khi còn hợp lệ. Lỗi 5xx tạm thời với `standard` vẫn ưu tiên retry cùng cặp. Không đổi payload, prefix hay `prompt_cache_key`. Không chuyển ciphertext sang issuer khác. Giữ nguyên điều kiện dựng bản replay độc lập.
- [Hạn mức](TURN-LIMIT-SPEC.md#L62-L83) được áp dụng đúng scope, không phạt key toàn cục vì hết lượt. [Stream](STREAM-RECOVERY.md#L288-L313) không retry sau khi phát nội dung upstream. Giữ chế độ trả kết quả qua chuyển tuyến, chỉ ghi usage và sidecar của lần thành công. Phân biệt heartbeat với nội dung.

### Hồi quy từ 0.8.16

Khi sửa BUG-01, BUG-05, BUG-06 hoặc BUG-08, kiểm lại [phân loại trước commit](../../app/atoms/L2_domain/error_script_evidence/atom.py#L116-L143). Ngoại lệ `5xx` cho `API_KEY_AUTH_OVERLOADED` yêu cầu HTTP 503, trường `code` khớp chính xác và các trường có cấu trúc nhất quán. Chỉ thấy mã trong `message` hoặc terminal SSE là chưa đủ. Giữ `force_stop` khi có bằng chứng từ chối mâu thuẫn.

[Ca tích hợp](../../tests/integration/test_unified_recovery_bridge.py#L22-L46) dùng script `retry(2)` riêng. Khi cặp vẫn hợp lệ, ba lần gửi `main` phải giống nhau, lần thứ tư sang `backup` ở cả `direct` và `buffered`, với tap và replay. Giữ `retry(1)` của `standard`.

```powershell
python -B -m pytest -p no:cacheprovider -q tests/atoms/test_L2_error_script_evidence.py tests/integration/test_unified_recovery_bridge.py -k auth_overload
```

## BUG-02

**Chọn đúng key sở hữu lịch sử** · [Audit](../BUG-AUDIT-0.8.15.md#bug-02) · `test_02_select_known_issuer_among_usable_keys`

- Bắt đầu tại [`ReplayRoute.bind` và `context`](../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L101-L129). Đối chiếu [`eligible_candidate` và `has_backup`](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L40-L81) với [khởi tạo cursor](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L89-L94).
- Khi có một nguồn xác định, tìm key phù hợp trong tập **đã qua gate** của leg trước khi khởi tạo cursor. Dùng cùng cách xét khi dò dự phòng. Tôn trọng `issuer_scope`, key tạm nghỉ, key hết lượt và `chain_enabled`. Giữ thứ tự bình thường khi lịch sử không ràng buộc issuer.
- Nghiệm thu bằng hai lượt trên cùng session. `A-c0` vừa mở lại, lượt sau chỉ gửi `A-c1` một lần, trả 200 và giữ ciphertext gốc. Đối chứng nguồn không còn khả dụng, thiếu hoặc mâu thuẫn, replay tắt, ZCode cold resume, DSH replay, live và buffered. Không ép thử lần lượt mọi key.

```powershell
python -B -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_issuer_fence.py tests/atoms/test_L3_continuity_route.py
```

## BUG-01

**Xét lại lượt trước lần gửi kế tiếp** · [Audit](../BUG-AUDIT-0.8.15.md#bug-01) · `test_01_retry_rechecks_provider_turn_limit`

- Bắt đầu tại [`_run_route`](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L197-L203). Tận dụng [kiểm tra usage](../../app/atoms/L3_protocol_bridge/upstream_attempt_io/atom.py#L175-L204). Đối chiếu [điểm tính dispatch và RC11](../../app/atoms/L3_protocol_bridge/upstream_http_probe/atom.py#L185-L195).
- Kiểm lại provider, leg và key sắp gửi sau backoff và trước lần gửi mới. Nếu key không còn hợp lệ, xử lý đúng script và ràng buộc issuer. Không lấy tùy tiện key đầu. Không mở transaction qua `await` hoặc thay snapshot cấu hình giữa request.
- Nghiệm thu khi request khác đã hoàn tất trước retry. Với `next_leg` phải là `A → B`, P vẫn `1/1`. Với `stop` trả 400 mà không gửi thêm. Kiểm hai scope, `next_key`, không đổi usage khi gate chặn, retry hợp lệ vẫn cùng cặp và số lượt RC11 đúng. Không mở rộng sang cơ chế đặt chỗ đồng thời.

```powershell
python -B -m pytest -q tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_upstream_attempt_io.py tests/atoms/test_L2_turn_limit_policy.py tests/integration/test_turn_limit_e2e.py
```

## BUG-03

**Kiểm tra dự phòng theo đúng thứ tự dây** · [Audit](../BUG-AUDIT-0.8.15.md#bug-03) · `test_03_reserve_only_for_reachable_backup`

- Bắt đầu tại [`has_backup` và `eligible_candidate`](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L40-L81). Đối chiếu `RouteGuard.skip`, `reserve_last`, `ReplayRoute.cooling` và [cách chọn chế độ stream](../../app/atoms/L3_protocol_bridge/stream_recovery_budget/atom.py#L166-L181).
- Khi duyệt trước, theo dõi tạm các provider sẽ bị bỏ qua do mọi key khả dụng trên leg đều pause. Tách biệt với leg không có key do gate khác. Không ghi vào trạng thái thực thi, chiếm probe, gửi HTTP hay phạt key chỉ để kiểm tra dự phòng. Giữ rào `turn_limit → stop` và domain có loop.
- Nghiệm thu `td-2` được gửi tại giây 0, trả 200. Thêm đối chứng một key còn khỏe trên cùng leg, provider thứ ba hợp lệ, cap ngắn hơn reserve, `max_dispatches` 1/2/3. Kiểm lại lựa chọn issuer của BUG-02 nếu đã sửa.

```powershell
python -B -m pytest -q tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_replay_route.py tests/atoms/test_L2_cache_pause.py tests/integration/test_continuity_incident.py
```

## BUG-04

**Áp dụng quota ngay trong request hiện tại** · [Audit](../BUG-AUDIT-0.8.15.md#bug-04) · `test_04_skip_siblings_after_subscription_quota`

- Bắt đầu tại [`RouteGuard.exclude`](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L177-L186). Đối chiếu [quyết định script](../../app/atoms/L2_domain/error_script_engine/atom.py#L124-L132) và [mô phỏng](../../app/atoms/L2_domain/routing_selector/atom.py#L130-L136).
- Khi có `provider_quota_until` hợp lệ, ghi nhận riêng provider hết quota trong request và loại cả khi dò dự phòng. Phân biệt với low-cache pause và loop để giữ đúng mã lỗi. Giữ đường lưu quota hiện có, không truy vấn lại toàn bộ catalog cho từng leg.
- Nghiệm thu P có hai leg, A1 trả 402, A2 không nhận request, B nhận một lần. SQLite ghi đúng hạn reset và không khóa key. Đối chứng 429 `insufficient_quota`, topup, 429 thông thường, P là provider duy nhất và parity với simulate. Chạy lại BUG-03 khi thay `has_backup`.

```powershell
python -B -m pytest -q tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L2_routing_selector.py tests/atoms/test_L2_error_script_classifier.py
```

## BUG-05

**Bảo toàn phân loại quota 403** · [Audit](../BUG-AUDIT-0.8.15.md#bug-05) · `test_05_quota_403_keeps_provider_classification`

- Bắt đầu tại [`guard_stream_failure`](../../app/atoms/L2_domain/error_script_engine/atom.py#L31-L58). Đối chiếu [classifier](../../app/atoms/L2_domain/error_script_classifier/atom.py#L97-L133). BUG-04 xử lý các leg cùng provider sau quyết định. Phiên này tập trung vào quyết định trước khi chạy script.
- Giữ `provider_quota_exhausted`, `quota_exhausted_until` và `force_next_leg` khi có bằng chứng hết quota subscription rõ trên 403. Tránh cho qua mọi 403 hoặc dựa vào một đoạn văn bản trích dẫn. Giữ `force_stop`, 401 mơ hồ, `client_not_allowed` và các luật denial hiện có.
- Nghiệm thu `direct` và `buffered` chuyển `A → B`, trả 200 và lưu quota. Kiểm 403 thông thường vẫn dừng, 429 quota vẫn chuyển, không tăng streak sai. Khi BUG-04 đã xong, thêm A2 cùng P để kiểm kết hợp.

```powershell
python -B -m pytest -q tests/atoms/test_L2_error_script_engine.py tests/atoms/test_L2_error_script_classifier.py tests/integration/test_unified_recovery_errors.py
```

## BUG-06

**Dùng mã hạn mức có cấu trúc từ SSE** · [Audit](../BUG-AUDIT-0.8.15.md#bug-06) · `test_06_sse_turn_limit_accepts_structured_code`

- Bắt đầu tại [`classify_upstream_failure`](../../app/atoms/L2_domain/error_script_classifier/atom.py#L68-L96). Đối chiếu [`is_turn_limit_error`](../../app/atoms/L2_domain/turn_limit_policy/atom.py#L31-L60), [terminal trước commit](../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L152-L164) và nơi ghi reactive trong `upstream_attempt_io`.
- Kiểm tra mã thật trên terminal SSE cùng status được phép. Dùng chung phân loại và cách tính scope với HTTP. Không quét JSON tùy ý trong message, không biến lỗi từ chối hoặc quota khác thành `turn_limit`. Bảo toàn pattern đã cấu hình.
- Nghiệm thu cùng lỗi qua HTTP và SSE đều đánh dấu P hết lượt đúng phiên và gọi B khi `next_leg`. Kiểm `stop`, message không chứa từ khóa, live và buffered, tap và replay. Không phát lại sau commit, không ghi cooldown hay dead vì hạn mức.

```powershell
python -B -m pytest -q tests/atoms/test_L2_error_script_classifier.py tests/atoms/test_L2_turn_limit_policy.py tests/atoms/test_L3_upstream_stream_outcome.py tests/integration/test_sse_boundaries.py tests/integration/test_turn_limit_e2e.py
```

## BUG-07

**Tính thời gian nghỉ từ lúc nhận 429** · [Audit](../BUG-AUDIT-0.8.15.md#bug-07) · `test_07_cooldown_starts_when_429_arrives`

- Bắt đầu tại [mốc `ts` trong `_run_route`](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L52) và [lời gọi `handle_attempt_failure`](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L180-L186). Đối chiếu [`step_error_script`](../../app/atoms/L2_domain/error_script_engine/atom.py#L158-L168).
- Tách mốc nhận lỗi dùng để tính thời hạn khỏi mốc bắt đầu request. Giữ cách tiêm thời gian `now_ts` khi test. Tách đồng hồ tường dùng cho SQLite khỏi đồng hồ monotonic dùng cho ngân sách. Nếu đổi nơi tiêm đồng hồ, ghi rõ trong nhật ký.
- Nghiệm thu độ trễ 0 và 50 giây đều còn 45 giây khi nhận `Retry-After: 45`. Kiểm HTTP-date, header sai hoặc thiếu, cooldown cố định, generation cũ, 429 low-cache và deadline không reset. Dùng SQLite tạm với generation khớp.

```powershell
python -B -m pytest -q tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L2_error_script_custom_rules.py tests/atoms/test_L2_cache_pause.py tests/integration/test_pause_http.py
```

## BUG-08

**Tách chuỗi khớp luật khỏi chuỗi ghi log** · [Audit](../BUG-AUDIT-0.8.15.md#bug-08) · `test_08_match_pattern_within_4096_characters`

- Bắt đầu tại [`handle_attempt_failure`](../../app/atoms/L3_protocol_bridge/upstream_stream_outcome/atom.py#L181-L210). Tận dụng giới hạn của [`match_custom_error_rule`](../../app/atoms/L2_domain/error_script_custom_rules/atom.py#L169-L199).
- Dùng cùng dữ liệu đã che bí mật khi xác định `skip_streak` và khi chạy `step_error_script`. Giữ nguyên giới hạn 2.000 ký tự cho thông điệp lưu, chính sách chỉ ghi metadata, thứ tự first-match và giới hạn 4.096 ký tự khi so khớp.
- Nghiệm thu offset 1.900, 2.200, 4.000 chọn B, offset 4.100 giữ retry A. Kiểm substring và regex, pattern vắt qua biên, rule tắt, log không dài hơn trước. Đối chiếu đường thực với simulate.

```powershell
python -B -m pytest -q tests/atoms/test_L3_upstream_stream_outcome.py tests/atoms/test_L2_error_script_custom_rules.py tests/atoms/test_L2_routing_selector.py tests/integration/test_unified_recovery_telemetry.py
```

## BUG-09

**Ưu tiên model khớp sau nhóm alias** · [Audit](../BUG-AUDIT-0.8.15.md#bug-09) · `test_09_exact_model_precedes_generic_fallback_after_alias`

- Bắt đầu tại [`_reorder_antigravity_or_model`](../../app/atoms/L2_domain/routing_candidate_picker/atom.py#L59-L92). Tận dụng [`reorder_steps_for_requested_model`](../../app/atoms/L2_domain/chain_expander/atom.py#L102-L111) trên phần còn lại sau khi tách nhóm alias.
- Đảm bảo mỗi lần xuất hiện trong dây mở rộng chỉ nằm trong một nhóm. Giữ thứ tự tương đối, hook, `time_lock`, `cache_hit_guard`, `enabled` và hành vi riêng của `gemini-pro-orchestrator`.
- Nghiệm thu khi B tắt thứ tự khả dụng là `[C,A]`, khi B bật là `[B,C,A]`. Kiểm B có lỗi, alias trùng model trên chính leg đó, nhiều model khớp, dây con lặp, không có alias và không chỉ định model. Xác nhận simulate đồng nhất.

```powershell
python -B -m pytest -q tests/atoms/test_L2_routing_candidate_picker.py tests/atoms/test_L2_chain_expander.py tests/atoms/test_L2_routing_selector.py
```

## BUG-10

**Giữ nguyên nguyên nhân lỗi của lần gửi cuối** · [Audit](../BUG-AUDIT-0.8.15.md#bug-10) · `test_10_blocked_tail_preserves_last_timeout`

- Bắt đầu tại [đoạn kết `_run_route`](../../app/atoms/L3_protocol_bridge/upstream_http_executor/atom.py#L216-L231). Đối chiếu [`RouteGuard.limited` và `exhausted`](../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L155-L200) và `last_dispatched_attempt` trong [wire trace](../../app/atoms/L3_protocol_bridge/wire_trace_recorder/atom.py).
- Dựa vào kết quả lần gửi thực gần nhất. Tránh nhận diện bằng so sánh chuỗi message của phần tử cuối. Không giữ timeout cũ khi có lần gửi mới, không lấn `turn_limit → stop` hay mất `Retry-After` của 429.
- Nghiệm thu timeout rồi một hoặc nhiều gate trả 504 và giữ trace từng gate. Kiểm tất cả gate bị chặn từ đầu trả 503, timeout sau đó thành công trả 200, timeout rồi upstream lỗi khác giữ lỗi mới. Đối chiếu HTTP, Wire và log cuối.

```powershell
python -B -m pytest -q tests/atoms/test_L3_upstream_http_executor.py tests/atoms/test_L3_continuity_route.py tests/atoms/test_L3_wire_trace_recorder.py tests/integration/test_continuity_deadline.py tests/integration/test_continuity_incident.py
```

Giữ [ca đối chứng Wire từ 0.8.16](../../tests/atoms/test_L3_wire_trace_recorder.py#L182-L195). Khi upstream trả HTTP 503 rồi gate chặn đuôi và router trả 502, Wire ghi `upstream_res.status_code=503`, `client_res.status_code=502` và nhãn `Upstream HTTP 503`. Nếu lần gửi sau trả 502, Wire phải ghi upstream 502. BUG-10 vẫn cần kiểm riêng mã 504 trả cho client khi lần gửi cuối bị timeout.

## VERIFY

Phiên nghiệm thu sau khi có bằng chứng sửa đủ 10 mã. Kiểm lại đúng bản đã tích hợp và ghi rõ nếu còn thay đổi chưa commit. Chạy cả 10 ca từ [phụ lục](ROUTING-REPRO-0.8.15.md), lệnh gốc ở [cuối audit](../BUG-AUDIT-0.8.15.md#kiểm-chứng-tại-mốc-audit) và bộ hồi quy dưới đây. Nếu fixture được đổi có chủ đích, đối chiếu từng ca với regression chính thức và nêu mọi sai khác. Không cộng dồn số ca trùng nhau.

```powershell
python -B -m pytest -q tests/atoms/ tests/integration/ tests/test_design_spec.py tests/e2e/ --tb=short
git diff --check
git status --short
```

Đối chiếu `turn` và `session`, JSON, live SSE, buffered, tap và replay, không có dự phòng và có dự phòng, trước và sau commit. Kiểm số lượt gửi, cặp được chọn, deadline, sidecar, usage, hành vi disconnect và parity của simulate khi áp dụng. Kiểm guard, version và build cuối. Nếu còn lỗi, ghi lại mã và lệnh tái hiện để mở phiên riêng. Không tự triển khai lên hệ thống thật.

## Nhật ký bàn giao

Đọc và thêm bằng chứng tại [sổ bàn giao](ROUTING-FIX-STATUS-0.8.15.md#nhật-ký-bàn-giao). Giữ nguyên tệp này cho mọi bước kể cả VERIFY.
