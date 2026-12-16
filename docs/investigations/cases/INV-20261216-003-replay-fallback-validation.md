# INV-20261216-003 — Replay fallback giữ đúng lỗi lịch sử công cụ khi hạ cấp vẫn bị chặn

| Trường | Giá trị |
|---|---|
| Mã hồ sơ | `INV-20261216-003` |
| Ngày rà soát | 2026-12-16, từ 08:00 UTC (15:00 `+07:00`) |
| Phạm vi | Bước 9 của [kế hoạch replay fallback](../../backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md); lưu các phát hiện của bước 2–8, không có request live mới |
| Request lịch sử đối chiếu | `req-a3c5d43d1ae64ae1bc03705cb5bfc663` (RL 47639), chi tiết tại [INV-20261215-004](INV-20261215-004-dsh-summary-only-replay.md) và [INV-20261215-005](INV-20261215-005-zai-context.md) |
| Session / Turn lịch sử | `session-0429a754-3948-4c3a-9bf7-5035d7fdbafc` / `turn_20_58381b79`; các ca kiểm mới dùng fixture tổng hợp, SQLite tạm và `MockTransport` |
| Client / Tuyến | `cli-dsh`, `cli-zcode`; fixture tắt `XING-8` để buộc dựng lịch sử cho issuer khác, không gọi các provider thật |
| Mã lỗi / Sự kiện | HTTP 400 `replay_blocked` / `invalid_history` / `invalid_tool_history`; `NH_REPLAY_DEGRADED`, `WARNING`, `recovery`, `source=session_continuity` |
| Phiên bản | Triển khai `0.8.32`, bổ sung `0.8.33`; HEAD rà soát `171d8d99963a3b5c35d3df594cd46faf6bcfa1e7` (`0.8.35`), nhánh `main` |
| Phán quyết | `ROUTER_OR_BRIDGE_BUG` — `FIXED_IN_SOURCE 0.8.33`, kiểm chứng ngoại tuyến; chưa xác nhận rollout hoặc client receipt |

## 1. Tóm tắt kết luận

Điều kiện lập hồ sơ bước 9 có phát sinh: kho điều tra đã lưu nguồn gốc `400 invalid_history`, nhưng chưa lưu lỗi phát hiện trong lúc triển khai khi lịch sử **vừa thiếu ciphertext vừa thiếu kết quả công cụ**. Bản `0.8.32` kiểm lần đầu ra `invalid_history`; lần hạ cấp nhận ra `invalid_tool_history` nhưng chỉ chép lý do mới khi có payload. Khi payload vẫn bị từ chối, lỗi trả về giữ nhầm lý do lần đầu. Bản bổ sung `0.8.33` nhận lý do lần hai cả khi payload là `None`: vẫn HTTP 400, **0 lần gửi**, không phát `NH_REPLAY_DEGRADED`.

Hai kết luận triển khai đi kèm cũng cần tra được từ chỉ mục: biến cold-resume tường minh thắng biến replay kể cả replay `off`, còn fallback mặc định rỗng và cần cả replay lẫn fallback cho client tương ứng; sự kiện hạ cấp chỉ phát tối đa một lần ở `prepare()` sau chốt issuer/wire, trước dispatch, không phát khi `can_backup()` dò tuyến. Các nội dung này đã có trong [SPEC, bản vá 0.8.32–0.8.33](../../../SPEC.md#L11) và [bàn giao triển khai](../../backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md), nên phiên này chỉ bổ sung hồ sơ và chỉ mục, không mở bug hoặc patch mới.

## 2. Lệnh tái hiện và kiểm chứng

Chạy từ workspace gốc. Các lệnh sau đọc Git hoặc dùng dữ liệu thử cô lập; không truy vấn DB live, đổi môi trường daemon hay gọi upstream thật.

```powershell
git rev-parse HEAD
git diff 44447af d07b114 -- app/atoms/L3_protocol_bridge/replay_route/atom.py
git diff --exit-code d07b114 HEAD -- app/config.py app/atoms/L3_protocol_bridge/replay_route app/atoms/L3_protocol_bridge/responses_replay app/atoms/L3_protocol_bridge/replay_store app/atoms/L2_domain/session_continuity tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_replay_store.py tests/atoms/test_L2_session_continuity.py
python.exe -B -m pytest -p no:cacheprovider -q tests/atoms/test_L3_replay_route.py::test_replay_degraded_to_cold_resume_when_ciphertext_missing tests/atoms/test_L3_replay_route.py::test_replay_fallback_disabled_keeps_400 tests/atoms/test_L3_replay_route.py::test_replay_still_replays_when_compatible tests/atoms/test_L3_replay_route.py::test_replay_fallback_contrasts tests/atoms/test_L3_replay_route.py::test_cold_resume_env_independent_of_replay_env tests/atoms/test_L3_responses_replay.py::test_drop_ciphertext_never_invents_reasoning tests/atoms/test_L3_responses_replay.py::test_drop_ciphertext_still_refuses_unsafe_history
python.exe -B -m pytest -p no:cacheprovider -v tests/test_design_spec.py
git diff --check
```

Diff lịch sử chỉ ra thay đổi quyết định: `payload, degraded_reason = compatible_payload(...)` trở thành `payload, self.reason = compatible_payload(...)`; việc cập nhật lý do không còn nằm trong `if payload is not None`. Diff so sánh replay giữa `d07b114` và HEAD `171d8d9` rỗng, exit **0**; không dùng kết quả đó để khẳng định full suite đã chạy lại trên HEAD mới.

## 3. Số liệu và chuỗi lân cận

Đây là hồ sơ bổ sung cho kết quả code ngoại tuyến, không phải phép đo một sự cố live mới. Bằng chứng chuỗi cùng session/leg giữ nguyên theo hai hồ sơ gốc, không làm mới số đếm từ DB trong phiên này:

- [INV-20261215-004 §3](INV-20261215-004-dsh-summary-only-replay.md#3-số-liệu-thực-đo--diễn-biến-chuỗi-lân-cận) đã đối chiếu RL 47579, 47581–47599, 47601, 47608–47619, 47638–47639 và 47649–47650: 12 lượt `400 invalid_history` trên 4 phiên, tất cả `dispatch_count=0`; prefix `d39bd236` giữ xuyên chuỗi. Các giá trị này thuộc cutoff RL 47650 ngày 2026-12-15, không phải số liệu hiện tại.
- [INV-20261215-005 §3](INV-20261215-005-zai-context.md#3-số-liệu-thực-đo-và-chuỗi-lân-cận) ghi 10 request trước cùng phiên: ba lượt có usage trên `XING-8` đạt `510181 / 556134 = 91,74%` cache, 6 ID nhà cung cấp phân biệt trên 6 ID có mặt, latency 68–120.808 ms. Hai lượt sau RL 47649–47650 cùng prefix, 808/714 ms, vẫn chặn trước gửi. Các bước chưa gửi có cache N/A.

Kết quả mới chạy tại bước 9: **17 passed trong 6.53s**, exit **0**. Các assertion trong [test tuyến replay](../../../tests/atoms/test_L3_replay_route.py#L461) và [test payload](../../../tests/atoms/test_L3_responses_replay.py#L169) phân biệt:

| Ca ngoại tuyến | Kết quả phải giữ |
|---|---|
| Thiếu ciphertext, replay và fallback bật, lịch sử còn hợp lệ | HTTP 200, đúng 1 request mock, đúng 1 `response.completed`; payload gốc không đổi, wire không chứa reasoning/ciphertext/summary |
| Fallback tắt | HTTP 400 `replay_blocked`, message `invalid_history`, 0 request, không event hạ cấp |
| Replay thường dựng được | Đúng 1 request; `replay_mode=compatible`, không event hạ cấp |
| `broken` hoặc `missing_and_broken` | HTTP 400, message `invalid_tool_history`, 0 request, không event hạ cấp |
| Replay `off`, fallback vẫn bật | HTTP 400, message `issuer_mismatch`, 0 request, không event hạ cấp |
| Năm tổ hợp env | Mặc định giữ replay `('cli-dsh',)`, cold `('cli-zcode',)`, fallback `()`; cold tường minh thắng cả replay `off`; token `off`/`*` trong fallback bị lọc |
| `drop_ciphertext=True` | Không bịa assistant message; vẫn chặn status chưa hoàn tất, khóa lạ, summary sai, thiếu tool output và summary chưa có phản hồi |

Ca hạ cấp thành công còn khóa `prompt_cache_key`, thứ tự `call_id` `c1,c2,c2,c1`, nội dung message/tool output, đúng một event `WARNING` có `replay_blocked_reason=invalid_history`, `degraded_to=cold_resume`; context sự kiện không chứa ciphertext hoặc summary thử nghiệm. Các assertion này không đo tỷ lệ cache hoặc chất lượng trả lời thật.

## 4. Truy vết mã nguồn và cơ chế

- [Cấu hình](../../../app/config.py#L57) dùng chung `_env_clients()`; `_cold_resume_clients()` nhận biến cold tường minh trước khi xét sự hiện diện của biến replay. Ba trường tại [Settings](../../../app/config.py#L129) giữ fallback mặc định rỗng. Nếu chỉ đặt replay mà không đặt cold, cold vẫn `()` theo tiền lệ cũ. Fallback không tự bật replay và không cần client thuộc danh sách cold.
- [`compatible_payload()`](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L161) giữ `drop_ciphertext=False` mặc định. [`_history()`](../../../app/atoms/L3_protocol_bridge/responses_replay/atom.py#L103) chỉ nới điều kiện thiếu ciphertext; các chốt `summary`, `status`, field lạ, `pending`/`seen` và phản hồi còn hiệu lực. Chỉ khi có item thiếu ciphertext thực sự bị bỏ mới trả reason `cold_resume`.
- [`ReplayRoute.context()`](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L155) trả inbound gốc khi cùng issuer hợp lệ. Khi cần dựng lại và replay thường bị từ chối, chỉ client bật cả replay và fallback mới thử lần hai. Dòng nhận `payload, self.reason` tại `:170` là bản sửa lý do lỗi; `degraded_from` chỉ được ghi khi có payload, và `plan is None` vẫn phát `ReplayBlocked(self.reason)`.
- [`can_backup()`](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L123) gọi `context()` và dịch khô, kiểm pause/quota/gate, không phát event hạ cấp. [`prepare()`](../../../app/atoms/L3_protocol_bridge/replay_route/atom.py#L182) kiểm issuer, giao thức và wire rồi phát `NH_ISSUER_REPLAY`; chỉ bản `cold_resume` mới phát `NH_REPLAY_DEGRADED` kèm cờ chống trùng. [`RequestBudget.event()`](../../../app/atoms/L2_domain/session_continuity/atom.py#L192) nhận `severity` mặc định `INFO`, event hạ cấp truyền `WARNING`.
- [`exhausted()`](../../../app/atoms/L3_protocol_bridge/continuity_route/atom.py#L219) vẫn ưu tiên pause 429 khi chưa gửi, sau đó mới trả `400 replay_blocked` nếu bị chặn và chưa dispatch. Bản sửa lý do không thêm cửa gửi hoặc chính sách định tuyến ngoài Error Script.

Lỗi được phát hiện ở bước kiểm lịch sử trước stream, dùng chung trước `tap_mode=False/True`; ca 400 không có frame cho `StreamEmitter`, `tap_passthrough`, `PreCommitSseShield` hay `StreamWireObserver`. Đợt 17 ca ở đây không tự chứng minh ma trận stream hai tap mode đầy đủ. Bằng chứng rộng hơn là các cụm hồi quy đã ghi ở bước 5–7 của kế hoạch; sau commit vẫn không được ghép luồng hoặc gửi lại.

## 5. Nhận định SAI → Sự thật ĐÚNG

- “Fallback bật thì lịch sử nào cũng được gửi” → Sai. Chỉ điều kiện thiếu ciphertext được nới; ca trộn với thiếu tool output vẫn 400, 0 dispatch.
- “Khi hạ cấp thất bại phải giữ `invalid_history` đầu tiên” → Sai. Lần kiểm thứ hai đã vượt chốt ciphertext và nhận ra lỗi công cụ; phải giữ `invalid_tool_history` của lần đó. Bản `0.8.32` giữ nhầm lý do, bản bổ sung `0.8.33` đã sửa.
- “Replay và cold luôn loại trừ nhau” → Sai từ bản vá. Cold tường minh thắng kể cả replay `off`; khi cold vắng mặt vẫn giữ tiền lệ cũ. Fallback là danh sách khác và không tự bật replay.
- “Có `NH_REPLAY_DEGRADED` nghĩa là upstream đã nhận request” → Sai. Event nằm ở `prepare()` sau chốt wire và trước dispatch; phải đối chiếu số lần gửi. Dò dự phòng hoặc fallback bị chặn không phát event.
- “17 test mock hoặc full suite cũ xác nhận session live đã phục hồi” → Sai. Chưa có client receipt, tỷ lệ cache thực hoặc số đo chất lượng session dài sau bản vá.

## 6. Phán quyết, hướng xử lý và hành động

Phán quyết cho lỗi giữ sai lý do là `ROUTER_OR_BRIDGE_BUG`, đã sửa trong source `0.8.33` và tích hợp tại HEAD hiện tại. Đây là kết luận triển khai bổ sung cho nguyên nhân live đã lưu ở hồ sơ gốc, không quy lỗi mới cho provider.

- **Khuyến nghị làm ngay:** dùng hồ sơ này để đối chiếu mã nguồn, cấu hình và telemetry theo [SESSION-CONTINUITY](../../backend/SESSION-CONTINUITY.md); giữ mặc định fallback rỗng. Phiên bước 9 chỉ lưu hồ sơ, thêm chỉ mục và bàn giao kế hoạch. Thay đổi tài liệu không ảnh hưởng prefix/cache hoặc hai tap mode. Nếu vận hành kiểm canary ở phiên được giao riêng, cần xác nhận version/cấu hình thực của daemon và client receipt; `Settings` của shell mới không chứng minh daemon đã nhận env.
- **Tùy chọn tối ưu:** đánh giá riêng `issuer_lock`/`NH_ISSUER_UNAVAILABLE` ở §5.5 của kế hoạch và đo chất lượng/cache trong session dài trước khi quyết định. Đây là đề xuất patch sau, chưa có source; mọi thiết kế vẫn phải giữ cùng cặp `(leg_id, cred_id)` khi hợp lệ và kiểm cả hai tap mode. Không triển khai lựa chọn này trong bước 9.
- **Giữ nguyên theo thiết kế:** giữ issuer fence, validation tool/history, gate context/output, pause/quota, ngân sách request và chốt sau commit; không đổi key/leg sớm hoặc biến summary thành message. Cùng issuer giữ inbound gốc; bản replay độc lập vốn đã bỏ reasoning. Hạ cấp khi được cho phép là thay đổi payload có giới hạn, không cam kết cache hoặc chất lượng bằng đường cùng issuer; hai tap mode dùng chung điều kiện admission.

## 7. Điều kiện dừng / Dấu hiệu cần mở lại

- Ca `missing_and_broken` lại trả `invalid_history`, có dispatch hoặc phát event hạ cấp: mở lại tại `ReplayRoute.context()`/`prepare()`.
- Fallback tự áp dụng cho client ngoài allowlist, replay `off` vẫn vượt issuer fence, hoặc payload cùng issuer bị đổi: dừng canary và kiểm cấu hình/caller.
- Reasoning/summary bị biến thành assistant message, mất hoặc đảo `call_id`, probe phát event, gate/pause/quota bị vượt hoặc có gửi lại sau commit: không mở rộng rollout.
- Nếu kết luận tiếp theo cần request live, thay env/catalog/DB hoặc restart tiến trình phục vụ thì kết thúc phạm vi bước 9 và chỉ làm ở phiên có chỉ thị tương ứng.

## 8. Chưa làm / Chưa verify

Không có truy vấn DB live mới, không tái phát request thật hoặc xác nhận client receipt. Các số liệu chuỗi và cache ở §3 là bằng chứng lịch sử có cutoff; chưa đo chất lượng session dài, cache hit hay hiệu quả canary sau bản vá. Không xác nhận version/env của daemon đang phục vụ.

Không chạy lại full suite hoặc B10 trong bước 9; **2840 passed, 1 deselected** và B10 riêng **1 passed** là bằng chứng bước 7 trên `d07b114` (`0.8.34`). Đợt 17 ca hiện tại không phải ma trận tất cả chế độ direct/buffered/tap/replay. Mục B vẫn để patch sau. Không sửa source, bump version, build UI, đổi cấu hình/live hoặc commit.

## 9. Kiểm chứng ngoại tuyến

- Chạy mới 7 hàm test ở §2 (tham số hóa thành 17 ca) trên HEAD `171d8d9`: **17 passed**, **6.53s**, exit **0**. Đây là kiểm lại kết luận cần lưu hồ sơ, không chạy lại toàn bộ bước 5/7.
- Lịch sử [bàn giao bước 2–4](../../backend/RESPONSES-REPLAY-FALLBACK-PLAN-0.8.21.md) giữ RED **15 failed, 172 passed** trên `b6605c2`, kiểm bản `0.8.32` **185 passed, 2 failed** (một lỗi lý do history, một B10 do UI dirty), sau bổ sung **200 passed, 1 deselected**; các số này không phải lần chạy mới ở bước 9.
- Sau khi thêm hồ sơ/chỉ mục/tiến độ, `tests/test_design_spec.py` đạt **15 passed** trong **2.01s**, exit **0**, gồm guard đồng bộ version và kho điều tra. `git diff --check` exit **0**; đã rà nội dung hồ sơ và diff chỉ mục/kế hoạch. SHA256 9 tệp dirty ngoài phạm vi bước 9 không đổi; HEAD giữ nguyên. Phiên chỉ thêm/sửa 3 tệp Markdown nêu trên, giữ các thay đổi bước 8.
