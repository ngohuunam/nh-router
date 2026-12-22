# Handoff — P01

## Trạng thái

P01 hoàn tất ở mức tài liệu: hợp đồng kiến trúc, ownership, snapshot/stale, deadline, protocol budgets, process/lifecycle, CLI exit codes, atom/test map, requirement coverage §7–8 và dirty-work boundary được khóa trong [CONTRACT.md](CONTRACT.md). Không sửa product source/test/UI/version; không gọi upstream hoặc restart server. Chạy kiểm tra docs bắt buộc, kết quả ở mục Kiểm tra bên dưới.

## Quyết định chính cho P02–P08

- Owner là server-derived `(principal, actor_id)`, không phải UI user/workspace; `ui:local` hiện chia sẻ một actor cho local admins. `CATALOG_MUTATE` cho preview/start/cancel; `CATALOG_READ` cho list/get.
- Effective live/draft view phải được dựng trong một read transaction; draft model override là target thực, nhưng không commit. Preview TTL 60s bắt đầu khi hoàn tất. Listing chỉ ở leg-model preview, timeout riêng 30s; job deadline 10 phút bắt đầu khi start được accept và gồm queue + toàn bộ send/read.
- Store/limiter RAM chỉ an toàn một process; release v1 bắt buộc single-worker. Không có worker-affinity evidence cho external deployment; P08 phải fail closed nếu không chứng minh được một process.
- Mỗi item tối đa một send; không retry/rotate/Error Script. OAuth refresh không chạy trong v1 vì đường refresh hiện ghi credential/snapshot; token hết hạn là skip/reauth-required. Auth-optional chỉ theo provider flag tường minh.
- Protocol không có output cap hữu hiệu trên wire => unsupported, 0 sends. Hiện Anthropic có `max_tokens=16`; OpenAI Chat/Responses/Gemini không có cap; Codex adapter xóa fields cap nên unsupported đến khi fixtures chứng minh cap.
- B4 DAG là bắt buộc; CLI L4a không import L3/L4b. P07 dùng injection/composition boundary cho offline mode; online gọi control API. Không tạo import ngược.

## Dirty state / bảo toàn

Baseline `f645cd0812aa95a5ff751f072fb56926b35704b3`, branch `main`, working tree đã có nhiều modified và untracked paths trước P01. Chi tiết danh mục và lệnh cấm reset/clean/stage/ghi đè xem CONTRACT.md §4. P01 chỉ tạo `docs/plans/model-health-check/execution/CONTRACT.md` và file handoff này. Dirty `upstream_model_probe`, tests, `UI-SPEC.md`, version/docs và artifacts không được coi là của P01 hoặc chỉnh sửa trong các pha sau nếu chưa kiểm diff.

## Kiểm tra và đầu vào pha sau

- P01 đối chiếu các source paths, test hiện hữu, Autopilot plan và nguồn §§1–9; `git status --short` xác nhận dirty tree có sẵn. Chạy kiểm tra docs bắt buộc từ repo root: `python.exe -m pytest -v tests/test_design_spec.py` — **15 passed**.
- P02 đọc lại CONTRACT.md, dirty diff (đặc biệt `routing_overlay_view`, draft/probe liên quan), `ATOM.md`, tests/guards và fixtures. Cần chứng minh draft A→B tạo target B và snapshot stale chính xác trước khi tạo planner. Handoff không thay quyền P02 và không cho phép dựa vào source plan như quyền chạy lệnh.
- Chưa có blocker P01. Giới hạn multi-worker và protocol budgets là release guard/unsupported semantics đã quyết định, không phải open question để P02 tự đoán.
