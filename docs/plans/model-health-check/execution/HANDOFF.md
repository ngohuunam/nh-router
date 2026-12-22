# Handoff — Triển khai v1 (P01–P13)

## Trạng thái

Các pha triển khai P02–P13 đã hoàn tất ở mức v1: planner, store/job, wire probe, coordinator, HTTP/CLI và UI inline. Hợp đồng kiến trúc, ownership, snapshot/stale, deadline, protocol budgets và dirty-work boundary được ghi trong [CONTRACT.md](CONTRACT.md). Không gọi upstream thật hoặc restart server.

## Quyết định chính cho P02–P08

- Owner là server-derived `(principal, actor_id)`, không phải UI user/workspace; `ui:local` hiện chia sẻ một actor cho local admins. Người dùng xác nhận các UI profile cùng admin context có chung quyền xem/hủy job; UI chỉ xóa view/cache khi đổi profile, không phải security isolation. `CATALOG_MUTATE` cho preview/start/cancel; `CATALOG_READ` cho list/get.
- Effective live/draft view phải được dựng trong một read transaction; draft model override là target thực, nhưng không commit. Preview TTL 60s bắt đầu khi hoàn tất. Listing chỉ ở leg-model preview, timeout riêng 30s; job deadline 10 phút bắt đầu khi start được accept và gồm queue + toàn bộ send/read.
- Store/limiter RAM chỉ an toàn một process; release v1 bắt buộc single-worker. Không có worker-affinity evidence cho external deployment; P08 phải fail closed nếu không chứng minh được một process.
- Mỗi item tối đa một send; không retry/rotate/Error Script. OAuth refresh không chạy trong v1 vì đường refresh hiện ghi credential/snapshot; token hết hạn là skip/reauth-required. Auth-optional chỉ theo provider flag tường minh.
- Protocol không có output cap hữu hiệu trên wire => unsupported, 0 sends. Hiện Anthropic có `max_tokens=16`; OpenAI Chat/Responses/Gemini không có cap; Codex adapter xóa fields cap nên unsupported đến khi fixtures chứng minh cap.
- B4 DAG là bắt buộc; CLI L4a không import L3/L4b. P07 dùng injection/composition boundary cho offline mode; online gọi control API. Không tạo import ngược.

## Dirty state / bảo toàn

Mốc khảo sát của source plan là `f645cd0812aa95a5ff751f072fb56926b35704b3`; HEAD được quan sát khi thực hiện P01 là `7d3cb0d3d80fd016d7178b91ba9f438eb97e1e12`. Working tree đã có nhiều modified và untracked paths trước P01. Chi tiết danh mục và lệnh cấm reset/clean/stage/ghi đè xem CONTRACT.md §4. P01 chỉ ghi hai deliverables `docs/plans/model-health-check/execution/CONTRACT.md` và `docs/plans/model-health-check/execution/HANDOFF.md`; dirty `upstream_model_probe`, tests, `UI-SPEC.md`, version/docs và artifacts không được coi là của P01 hoặc chỉnh sửa trong các pha sau nếu chưa kiểm diff.

## Kiểm tra và giới hạn

- Backend model-check suite tại lượt tích hợp: `python -m pytest -q tests/atoms/test_L2_model_check_plan.py tests/atoms/test_L1_model_check_job_store.py tests/atoms/test_L3_upstream_model_probe.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L3_model_check_coordinator.py tests/atoms/test_L4a_cli_model_checks.py tests/atoms/test_L4b_http_catalog_model_check.py tests/atoms/test_L4b_http_model_checks.py` — **58 passed**.
- UI regression: `npx vitest run src/__tests__/studio-model-check.test.ts` — **9 passed**; `npm run build` — **227 modules**, version `0.9.23`.
- `python -m pytest -q tests/test_design_spec.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` — **24 passed, 1 deselected**. B10 bị loại vì phiên này có sửa UI như yêu cầu tính năng.
- Một lần chạy nhầm tên test file (`tests/atoms/test_L3_model_check_wire.py`) dừng trước khi thu test; đúng tên là `test_L3_model_check_coordinator.py`. Không tính lần gọi sai này là bằng chứng.
- Chưa có Chromium/browser evidence cho responsive/theme/200% zoom, chưa kiểm screen reader thật, chưa gọi provider live. Job và limiter RAM v1 yêu cầu single-worker; chưa có bằng chứng deployment topology. UI state/view chưa tách module riêng như kế hoạch P4 dự kiến. UI focused test vượt 10s (14.5s test body); cần lưu ý nếu áp ngưỡng suite cũ.
- Root cause test probe hai assertions cũ đã được đồng bộ với wire cap mới `max_tokens=16`; stream-required retry vẫn tối đa một retry riêng theo hợp đồng probe.
- P01 ghi nhận quyền UI theo authenticated `(principal, actor_id)`, không cô lập backend giữa hai profile UI cùng admin context; UI xóa state khi chuyển profile.
- Working tree có thay đổi trước phiên và tiếp tục dirty; không stage, reset, clean hoặc commit.
