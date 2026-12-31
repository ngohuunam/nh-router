# Client model discovery best-effort — 0.9.46

Status: **DONE, 2026-12-30**. Continuation Coordinator: `01a2c5e6-d6de-7f52-a621-cc83670bbb9b`. A, B, R1, R2 and Gate `@1` completed; no active workers or blocked jobs. Final Gate #2: **195 passed, 1 deselected in 77.95 seconds, exit 0**. Build and artifact version `0.9.46` verified; heartbeat paused after DONE. Earlier pending-status snapshots are superseded by the final receipt in [EVIDENCE](../EVIDENCE.md).

## Outcome

Fetch trả HTTP 200 với catalog từ những nguồn Client hoạt động khi một provider lỗi hoặc offline.

## Contract

- Auth Client giữ nguyên; scope assignments/policies/subchains, usable credentials, source dedup và model dedup giữ nguyên.
- Các source chạy đồng thời trong tổng deadline 30 giây. Một source lỗi HTTP/network/parse/decrypt bị bỏ qua. Deadline hủy source chưa xong, giữ source đã hoàn thành; thứ tự kết quả theo thứ tự nguồn ban đầu, không theo thời gian hoàn thành.
- Luôn nối aliases enabled/valid của Client; nếu không có kết quả thì trả aliases hoặc danh sách rỗng trong HTTP 200. Không công khai lỗi/URL/secret upstream.
- External cancellation phải truyền ra ngoài sau khi đóng toàn bộ task con. Không tạo background work sống quá request.
- `/v1/models`, `/v1beta/models`, `/v1beta/models/` dùng chung hợp đồng. Native CloudCode catalog giữ riêng.
- Non-goals: không thêm retry/cache/config/dependency, không thay inference/routing, không sửa DB/config live, không commit/push/restart server.
- Nhận định SAI → ĐÚNG: all-or-error ở 0.9.45 làm một provider offline phá toàn Fetch; từ 0.9.46 lỗi source chỉ loại source đó.

## Atom map / ownership

Tuần tự R1 → A (Test/Verify) → B → Gate, capacity 1; mỗi vai dùng chat độc lập mới. Coordinator chỉ giữ plan, ledger, EVIDENCE. R1 được bổ sung sau khi A Test chứng minh helper slot làm treo source khỏe.

### A — Trả catalog best-effort

- Deps: none; wave 1.
- Reads: plan này; `app/atoms/L3_protocol_bridge/client_model_catalog/{atom.py,__init__.py,ATOM.md}`; `app/atoms/L3_protocol_bridge/upstream_model_catalog/{atom.py,__init__.py}`; `app/atoms/L4b_http/http_proxy/atom.py`; `app/atoms/L4b_http/http_cloudcode_proxy/atom.py`; `tests/atoms/test_L3_client_model_catalog.py`; `tests/atoms/test_L4b_client_model_discovery.py`; `tests/atoms/test_L3_upstream_model_catalog.py`.
- Impl Owns: `app/atoms/L3_protocol_bridge/client_model_catalog/atom.py`, `app/atoms/L3_protocol_bridge/client_model_catalog/ATOM.md`.
- Test Owns: `tests/atoms/test_L3_client_model_catalog.py`, `tests/atoms/test_L4b_client_model_discovery.py`.
- Verify: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py`.
- Done: failures before/after healthy, all failed/aliases/empty, decrypt failure, hanging source plus healthy, stable source order, auth/isolation, cancellation cleanup đều được kiểm; exit 0, >0 tests.
- Budget: 1 source module, 2 regression files; waiver test thứ hai cần kiểm cả shared contract lẫn ba HTTP routes. Không sửa HTTP source.

### B — Phát hành metadata 0.9.46

- Deps: A; wave 1.
- Reads: plan này; các file Owns; `tests/test_design_spec.py`; A receipt được Coordinator cung cấp.
- Owns: `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/package-lock.json`, `ui/dist`, `README.md`, `SPEC.md`, `CHANGELOG.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`, `docs/backend/CLIENT-ROUTE-POLICY.md`, `docs/guides/USER-GUIDE.md`, `app/atoms/L4b_http/http_proxy/ATOM.md`, `app/atoms/L4b_http/http_cloudcode_proxy/ATOM.md`, `docs/backend/CLIENT-UPSTREAM-MODELS-PLAN.md`, `docs/investigations/cases/INV-20261230-001-client-model-discovery-muse-offline.md`, `docs/investigations/INDEX.md`.
- Verify: `npm --prefix ui run build`.
- Done: version đồng bộ 0.9.46, mô tả hiện hành best-effort, lịch sử all-or-error được đánh dấu superseded, build exit 0. Không sửa A ATOM sau A Verify.
- Budget waiver: nhiều manifests/docs chỉ để đồng bộ một release bắt buộc bởi repo; không đổi logic UI. Build là kiểm chứng riêng của B, design/version guards thuộc Gate.

### R1 — Cô lập HTTP listing khỏi slot inference probe

- Origin: A; deps: none; wave 1. A chờ R1, sau đó giữ nguyên Test/Verify và assertions.
- Root cause đã đo: `_probe_slot` trong `upstream_model_catalog` giữ global semaphore 2 + lock từng provider; key treo trước chặn key khỏe, có thể chiếm slot toàn cục trước khi chờ lock provider.
- Contract: GET listing độc lập với slot inference model-check; giữ toàn bộ validation, SSRF pinning, deadline/body/model bounds, auth, cancellation và interface hiện hữu. Bỏ reuse `_probe_slot` khỏi GET listing; không đổi `_probe_slot` hay POST inference/probe.
- Reads: plan này; `app/atoms/L3_protocol_bridge/upstream_model_catalog/{atom.py,ATOM.md,__init__.py}`; `app/atoms/L3_protocol_bridge/upstream_model_probe/atom.py`; `app/atoms/L3_protocol_bridge/client_model_catalog/atom.py`; `app/atoms/L4a_cli/cli_model_checks/atom.py`; `app/atoms/L4b_http/http_model_checks/atom.py`; `tests/atoms/test_L3_upstream_model_catalog.py`; `tests/atoms/test_L4b_client_model_discovery.py`.
- Owns: `app/atoms/L3_protocol_bridge/upstream_model_catalog/atom.py`, `app/atoms/L3_protocol_bridge/upstream_model_catalog/ATOM.md`, `tests/atoms/test_L3_upstream_model_catalog.py`.
- Verify: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py`.
- Done: hồi quy thật với helper HTTP giữ source treo đầu, source khỏe sau cùng provider hoặc provider khác vẫn hoàn thành; toàn bộ tasks đóng; original9 HTTP failures hết, không đổi assertion/test của A.
- Budget: một module + một test + ATOM. Risk: GET listing không còn slot2 của inference; số source hữu hạn theo Client snapshot, mỗi request vẫn có hard bounds; không thêm limiter/options khi chưa có yêu cầu.

### R2 — Khôi phục metadata ATOM theo B9

- Origin: Gate `@1`; deps: A, B; wave 1, capacity 1. Gate đầu chạy 194 passed, 1 failed, 1 deselected trong 102.42 giây, exit 1; lỗi duy nhất là status `VERIFIED` không hợp lệ trong ATOM của helper listing.
- Outcome: metadata approval của helper khớp hợp đồng B9 và receipt thật.
- Reads: plan này; `app/atoms/L3_protocol_bridge/upstream_model_catalog/ATOM.md`; `tests/atoms/test_arch_guard.py`; `tests/atoms/test_L3_upstream_model_catalog.py`; receipt R1 do Coordinator cung cấp.
- Owns: chỉ `app/atoms/L3_protocol_bridge/upstream_model_catalog/ATOM.md`; không sửa source/test hoặc nội dung contract.
- Contract: dùng `Status: APPROVED`, thêm `Passed: 6/6` từ sáu helper tests đã PASS trong R1; giữ đường Test File, ngày và receipt có thật. Không dùng tổng 128 làm số test riêng của helper.
- Verify: `python -m pytest -q tests/atoms/test_arch_guard.py -k test_b9_atom_md_approved_contract`.
- Done: B9 exit 0, đúng 1 test PASS; chỉ metadata tài liệu đổi. Recovery và Verify dùng hai phiên mới, sau đó theo quyết định ledger cho Verify bị invalidation và Gate.
- Budget: một file Markdown, không version bump/rebuild. Dừng nếu cần sửa assertion, source hoặc contract ngoài metadata; giữ failure receipt, không né guard.

## Gate

```powershell
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'
```

Waiver B10: UI version rebuild là yêu cầu repo, B10 cấm UI thay đổi theo baseline giai đoạn cũ; chỉ deselect guard này, không xóa/nới test. Không chạy full suite.

## Dừng / rollback / NOT_VERIFIED

- Dừng nếu cần thay auth, inference, interface hoặc scope ngoài Owns; không né lỗi test.
- Rollback: đảo riêng diff 0.9.46; giữ nguyên dirty changes trước run. Không chạy reset/clean.
- Đã verify ngày 2026-12-30: A post-R2 `128 passed in 18.42s`; B fresh build exit 0, 236 modules, Vite 3.65 giây, command 26.026 giây; năm version values/bundle/tám asset refs hợp lệ; final Gate `195 passed, 1 deselected in 77.95s`, exit 0. Các lần chạy là receipt riêng, không cộng số test.
- Chưa verify: upstream/Harness Fetch live, OAuth/devices, native CloudCode live interoperability, server reload/deployment, full backend suite và Vitest. Không live DB/config writes, commit/push hoặc restart. Receipt và các lỗi parser/metadata đã xảy ra nằm trong `docs/EVIDENCE.md`.
