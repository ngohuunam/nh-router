# Verification evidence

## 2026-12-31 — Kiểm tra trước commit 0.9.46

> Agent: **Codex** · Session Ref: `01a2ca85-a7b2-7193-b3d5-2b21f3d8d560`

Phạm vi gồm các thay đổi từ 0.9.40 tới 0.9.46 trên Windows. Chạy từ `D:\Code\nh-router` trong PowerShell.

```powershell
npm --prefix ui run build
npm --prefix ui test -- src/__tests__/app-toast-warning-manager.test.ts src/__tests__/app.test.ts src/__tests__/client-route-policy.test.ts src/__tests__/client-waiver.test.ts src/__tests__/clients-continuity.test.ts src/__tests__/nh-toast-warning-manager.test.ts src/__tests__/nh-toast.test.ts src/__tests__/provider-key-order.test.ts src/__tests__/provider-protocol.test.ts src/__tests__/screens.test.ts src/__tests__/studio-compact.test.ts src/__tests__/studio-drag.test.ts src/__tests__/studio-mobile-inspector.test.ts src/__tests__/studio-model-check.test.ts src/__tests__/studio-selection.test.ts src/__tests__/studio-time-lock.test.ts src/__tests__/toast-warning-prefs.test.ts
python -m pytest -q tests/atoms/test_L0_prompt_text_replace.py tests/atoms/test_L1_repo_catalog_clients.py tests/atoms/test_L1_repo_catalog_cred_order.py tests/atoms/test_L1_repo_catalog_creds.py tests/atoms/test_L1_repo_catalog_policy.py tests/atoms/test_L1_repo_catalog_providers.py tests/atoms/test_L1_repo_routing_snapshot.py tests/atoms/test_L1_schema_ddl.py tests/atoms/test_L1_schema_statements.py tests/atoms/test_L2_draft_ops_engine.py tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_outbound_translator.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_catalog_key_order.py tests/atoms/test_L4b_http_catalog_keys.py tests/atoms/test_L4b_http_clients.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/atoms/test_L4b_http_proxy.py tests/e2e/test_tier1_cli_and_control_plane.py tests/e2e/test_tier1_proxy_4x4_and_security.py tests/integration/test_app_main.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"
```

- Build đạt, Vite 7.3.8 xử lý 236 module trong 4,01 giây. Đã kiểm tra `ui/dist/assets/main-BHIsgAzW.js` chứa `0.9.46`.
- Vitest đạt 141/141 test trong 17 file, 41,79 giây. Pytest đạt 436 test, 1 deselected trong 228,06 giây. Cả ba lệnh trả exit 0.
- B10 kiểm tra Git yêu cầu cây UI sạch. Chạy riêng sau commit bằng `python -m pytest -q tests/atoms/test_arch_guard.py::test_b10_ui_untouched`. Dừng trước push nếu lệnh lỗi hoặc số test đạt khác 1.
- Chưa kiểm full suite, dịch vụ upstream/OAuth live, trình duyệt hoặc thiết bị thật trong lần này. Các ảnh QA Clients và Providers thuộc các phiên trước dùng dữ liệu mô phỏng.

## 2026-12-30 — Best-effort Client model discovery (0.9.46, completed)

Agent: Codex. Coordinator/Session Ref: `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`.
Plan: [CLIENT-MODELS-BEST-EFFORT-PLAN](backend/CLIENT-MODELS-BEST-EFFORT-PLAN.md). Ledger: `D:/Code/nh-router/.client-models-best-effort.plan.json`.

Final checkpoint: **DONE** on 2026-12-30, no active workers, blocked jobs or pending dispatch. A, B, R1, R2 and Gate `@1` completed. The continuation heartbeat `1ba5adc4-602a-44d2-b7bf-0044c7848980` was paused after the final finish event; the former Coordinator heartbeat is also paused. Earlier pending-status snapshots below and in release-time documents describe the state before this closeout; the final receipt below is authoritative. No commit, push, live configuration change or serving-process reload was performed.

User correction supersedes the 0.9.45 all-or-error product decision below: offline/failed sources must be skipped; healthy results and valid Client aliases must remain available, with HTTP 200 and an empty catalog when nothing is available. Existing 0.9.45 receipts remain historical evidence, not verification of this new behavior.

Current run: A Impl completed in independent chat `01a2c5bd-2b74-7853-af44-54bd58b514c2`. Shared module has 112 lines and retains the HTTP/export interfaces. Synthetic RAM/mock self-check: 6 scenarios, exit 0. Old-contract test run: **49 passed, 14 failed in 8.94 seconds**, exit 1; 13 failures require the superseded 502/504 behavior and one requires sequential cancellation. These are not a PASS receipt; A Test chat `01a2c5c1-9993-7ca2-a4d8-b6faf4059622` owns replacement regressions for the newly requested behavior. Release/build and Gate are not yet verified.

Native supervisor `30d1495b-baa6-47a6-9508-21be354da62b` is bound to this Coordinator and ledger. Initial ledger schema validation rejected wildcard ownership before creating the ledger; corrected to the concrete `ui/dist` build directory, then initialization and host supervision validation exited 0. No worker was dispatched on the invalid schema.

A Test receipt (`01a2c5c1-9993-7ca2-a4d8-b6faf4059622`): **116 passed, 9 failed in 14.58 seconds**, exit 1. Breakdown: Client L3 38 passed, helper 3 passed, HTTP 75 passed / 9 failed. The actual HTTP regression found a real implementation gap hidden by mock-only L3 checks: `_probe_slot` serializes credentials for one provider and can consume both global slots while waiting for that provider lock. A hanging first credential therefore prevents healthy later sources from reaching HTTP. No assertion was weakened. R1 recovery `01a2c5c7-f7f1-7ab0-84ec-81477795d4c0` owns only the listing helper, its ATOM and helper tests; GET listing will stop sharing inference POST probe slots. The first failure-event submission omitted required classification fields and was rejected before ledger mutation; the classified event then registered this recovery successfully.

R1 completed: **128 passed in 17.46 seconds**, exit 0, using A's exact three-file verify command. Breakdown: Client L3 38, helper 6 (3 new starvation/cancellation regressions), HTTP 84. Original A HTTP assertions were unchanged. GET listing no longer uses `_probe_slot`; POST inference/probe locking, public signature, auth, SSRF and bounds remain unchanged. `git diff --check` exit 0. Independent verification and release Gate still pending; do not add this run's count to later reruns.

R1 independent Verify (`01a2c5cc-d278-72c0-a5be-6135f18260ad`): **128 passed in 17.21 seconds**, exit 0; no writes or concrete issue. A Test #2 after recovery (`01a2c5ce-e3dd-76a1-bcd6-cb9e6551b2b0`): **128 passed in 17.70 seconds**, exit 0; existing tests/assertions unchanged. These are separate runs of the same command, not 256 tests. A final Verify, release synchronization/build and Gate remain pending.

A final independent Verify (`01a2c5d0-a5ea-7ef1-873a-4ce7261daa3f`): **128 passed in 16.44 seconds**, exit 0, one run. No concrete gap found in Client eligibility, per-source/decrypt error isolation, independent GETs, common deadline/partial results, stable order/dedup/aliases, cancellation cleanup or three-route auth/isolation/empty responses. No files changed. Release B and Gate are next.

B release synchronization (`01a2c5d3-4a34-7d30-83e7-8872b38a4ddb`): version manifests, two lock roots and current docs updated to 0.9.46; original plan marked historical/superseded and Muse case/INDEX corrected without altering measurements. `npm --prefix ui run build`: **exit 0, 236 modules, Vite 2.88 seconds** (total wall time not measured). Bundle `ui/dist/assets/main-BHIsgAzW.js` contains 0.9.46; a standard-parser check confirmed five manifest version values and eight valid asset references, exit 0. Initial multi-file editing stopped at a SPEC line-ending match assertion; already completed files were preserved and only remaining edits continued. No source/test assertion or live-state changes in B. B independent Verify and final Gate pending.

Continuation Coordinator/Session Ref: `01a2c5e6-d6de-7f52-a621-cc83670bbb9b`. Host confirmed the former Coordinator `01a2c517-524e-7723-a7b3-fe7cfad9fb1e` stopped with `systemError`; its heartbeat `30d1495b-baa6-47a6-9508-21be354da62b` was paused before takeover. New heartbeat `1ba5adc4-602a-44d2-b7bf-0044c7848980` is bound to this chat/root/ledger/capacity and passed the CLI proof guard. B Verify #1 returned a PASS receipt but its lease expired before collection; host confirmed it idle, so the Coordinator recorded release rather than a late finish. Its receipt remains historical. Only independent B verification is handed off to fresh chat `01a2c5f6-3aac-78a3-859f-707bf3e94589`; completed Impl/Test work is preserved.

B independent Verify #2 (`01a2c5f6-3aac-78a3-859f-707bf3e94589`) completed within its lease: fresh `npm --prefix ui run build` **exit 0, 236 modules, Vite 4.20 seconds, command duration 24.531 seconds**. Coordinator inspected the actual command receipt before finish. Five manifest/lock version values equal `0.9.46`; `main-BHIsgAzW.js` contains that version, and eight HTML asset references (six unique) exist. Current release/contract sections, SPEC secondary version/Bug Fix Matrix and historical superseded all-or-error notes were independently checked. No source/test/doc edits; only the authorized build artifacts were regenerated. Worker confirmed stopped; B is DONE and final Gate is READY.

Gate #1 (`01a2c5fb-37d6-7191-ad1b-2c6a095e2a17`) ran the exact plan command once: **194 passed, 1 failed, 1 deselected, 0 skipped/warnings in 102.42 seconds, command duration 109.194 seconds, exit 1**. Design/version guards passed. B9 found `app/atoms/L3_protocol_bridge/upstream_model_catalog/ATOM.md: invalid Status 'VERIFIED'`; the file also lacks the structured `Passed: M/N` required for approved metadata. Coordinator inspected the raw failure and registered R2, scoped to that Markdown file only: use `APPROVED` and truthful `Passed: 6/6` from the six helper tests already recorded in R1. No assertion/source change or added exclusion is authorized. This failed Gate is preserved; R2 Verify and a fresh final Gate are required.

R2 Recovery (`01a2c600-ac11-7253-b741-f45e921f2e22`) changed exactly two metadata fields in the helper ATOM: `Status: APPROVED` and `Passed: 6/6`. Test File, original verification date/receipt and behavioral contract were preserved. Coordinator inspected the actual two-line patch and B9 output: **1 passed, 9 deselected in 4.90 seconds, command duration 16.076 seconds, exit 0**. This is one targeted guard, not six newly executed helper tests. No code/test/assertion change or version bump/build. R2 independent Verify is next; final Gate remains pending.

R2 independent Verify (`01a2c604-149f-75e0-83d0-c3b4afe7498e`): **1 passed, 9 deselected in 2.26 seconds, command duration 4.304 seconds, exit 0**; no writes, worker stopped. Coordinator inspected the raw receipt and finished R2. The ledger invalidated A Verify because the corrected ATOM is also an R1 output under A; A must be independently reverified before the final Gate. Completed Impl/Test work is not replayed.

A post-R2 Verify #2 (`01a2c606-688b-78d2-9069-287e9f419e3f`): **128 passed in 18.42 seconds, command duration 21.711 seconds, exit 0**, one run; no writes or concrete contract gap, worker stopped. Coordinator checked the raw receipt. Ledger next requires B Verify #3 after the dependency invalidation, then the final Gate. During A setup, one wait call used an incorrect thread ID and returned no match before start; the real host-created ID was then used. No ledger/event or work was sent to the incorrect ID.

B post-R2 Verify #3 (`01a2c609-558d-7e90-b394-e498a1a10ef5`) completed a fresh build: **exit 0, 236 modules, Vite 3.65 seconds, command duration 26.026 seconds**. Its subsequent metadata-read command failed with exit 1: `ConvertFrom-Json: The provided JSON includes a property whose name is an empty string, this is only supported using the -AsHashTable switch.` This is the same PowerShell lockfile-parser pitfall documented in the 0.9.45 closeout below; the successful build does not prove the missing checks. Worker explicitly stopped/host idle; Coordinator inspected both raw receipts, released the incomplete role and handed off only five version values, embedded bundle version and HTML asset checks to a fresh independent session using Python's standard parsers. No build replay or source/data edits are needed.

B handoff Verify #4 (`01a2c60e-42d6-7400-8589-3a9da9a6b31e`) completed only the missing read-only checks using Python standard parsers: **exit 0, Python 0.242989 seconds, command 1.167 seconds**. All five version values are `0.9.46`; `main-BHIsgAzW.js` embeds that version. Each HTML has four valid local references; total eight references/six unique files. No writes, rebuild or pytest. Coordinator inspected the raw JSON/assert receipt and combined it with Verify #3's already completed build; B is DONE. Ledger now permits final Gate #2.

Final Gate #2 (`01a2c610-731d-7842-a0a9-eca5329cb0f5`): **195 passed, 1 deselected, 0 failed/skipped/warnings in 77.95 seconds, command duration 82.839 seconds, exit 0**. The exact plan command ran once in that session; Coordinator inspected the raw output before finish while the lease was valid. Version/design guards and architecture guards B1–B9 passed. B10 alone was deselected under the pre-existing mandatory version/UI-build waiver; no assertion was weakened and no new skip/xfail was added. This is one targeted Gate, not the sum of earlier reruns or a full-suite result. Worker confirmed no writes and stopped. The resulting protected CLI decision was `DONE`, empty active/blocked/spawn, with PAUSE for the exact continuation heartbeat; the host update returned `PAUSED`.

Copyable final commands from the repository root (each line is a separate verification stage, not a full-suite command):

```powershell
Set-Location 'D:/Code/nh-router'
python -m pytest -q tests/atoms/test_arch_guard.py -k test_b9_atom_md_approved_contract
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py
npm --prefix ui run build
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'
```

NOT_VERIFIED: authenticated live Harness Fetch, real upstream/OAuth discovery, native CloudCode live interoperability or Client scoping, real devices/browsers, serving-process reload/deployment, full backend suite and Vitest. OpenAI/Gemini discovery routes were checked offline through the targeted tests above; native CloudCode retains its separate virtual catalog. GET source concurrency no longer shares the inference slot and has not been load-tested live. No live DB/config writes, secret access, commit/push or restart were performed. Stop if reopening requires auth/inference/contract changes or a second failure with the same cause; preserve the completed ledger and historical receipts.

## 2026-12-30 — Client upstream model discovery (completed, 0.9.45)

Agent: Codex. Coordinator/Session Ref: `01a2c4c0-b670-7e92-8875-677fdad400a6`.
Continuation Coordinator/Session Ref: `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`.
Plan: [CLIENT-UPSTREAM-MODELS-PLAN](backend/CLIENT-UPSTREAM-MODELS-PLAN.md). Ledger: `D:/Code/nh-router/.client-upstream-models.plan.json`.

Final checkpoint on 2026-12-30: ledger `DONE`, no active workers or blocked jobs. A, B, C, Recovery R1 and the final Gate have completed. The former Coordinator was confirmed stopped with `session_turn_limit_exceeded`; its heartbeat `43bd9fe4-e0a1-4d60-a696-16009922c690` was paused before takeover. The continuation heartbeat `412f9efd-e424-4e70-86ad-527dc078764c` was paused after DONE. No commit, push, live configuration change or server reload was performed.

Outcome: authenticated Client discovery lists the ordered union of real upstream catalogs for its assigned/policy chains and keys, plus its valid routing aliases. OpenAI and Gemini discovery share one L3 owner. Native CloudCode virtual catalogs retain their separate contract.

Observed receipts (each row is a separate run, never add reruns together):

| Stage | Result on 2026-12-30 | Evidence owner |
|---|---|---|
| A Test | 30 passed in 2.64 seconds, exit 0 (27 new + 3 existing) | `01a2c4d5-e996-7ae3-aca8-8ed99cce605f` |
| A Verify after documentation scope amendment | 30 passed in 3.20 seconds, exit 0 | `01a2c4e3-da30-75d1-91d1-1426cb427ff9` |
| B Test, primary verification | 76 passed in 27.89 seconds, exit 0 | `01a2c4e2-dbd9-7132-8003-2e18af611f31` |
| B targeted E2E | 6 passed in 17.23 seconds, exit 0; OpenAI/Gemini catalog, auth styles/admin denial, credential/client-token rotation | same B Test chat |
| C Verify #1 | Build exit 0, 236 modules, Vite 2.89 seconds, wall 15.799 seconds; semantic review failed on stale documentation | `01a2c51f-f0b9-7690-85ac-b88cefd446e1` |
| C documentation correction | Corrected the SPEC version label and HTTP ATOM pending-status line; build exit 0, 236 modules, Vite 2.87 seconds, wall 14.088 seconds | `01a2c524-1f18-7943-bc51-b8d699ff833c` |
| Gate #1 | 129 passed, 1 failed, 1 deselected, 0 skipped/warnings in 76.14 seconds, wall 78.627 seconds, exit 1; B9 missing `Passed: M/N` in the new ATOM contract | `01a2c52c-97e1-7c52-ab03-3ee5de7b98dd` |
| R1 independent Verify | B9 guard: 1 passed in 2.27 seconds, wall 4.33 seconds, exit 0; added only truthful `Passed: 27/27` metadata | `01a2c531-c3cb-7032-be77-1be9f3816fd3` |
| Final A Verify after R1 | 30 passed in 2.79 seconds, wall 5.10 seconds, exit 0 | `01a2c532-e77d-70e0-a62e-0a74a36c6aa9` |
| Final B Verify after R1 | 76 passed in 32.75 seconds, exit 0 | `01a2c534-5f1c-7362-aa35-57befa32ea48` |
| Final C Verify after R1 | Build exit 0, 236 modules, Vite 2.77 seconds, wall 14.200 seconds; all version sources and both lock roots are 0.9.45; bundle and references confirmed by a supplemental 0.800-second check, exit 0 | `01a2c536-3acc-7d62-8847-95c79b60124d` |
| Final Gate #2 | **130 passed, 1 deselected, 0 failed/skipped/warnings in 40.99 seconds, wall 43.314 seconds, exit 0** | `01a2c539-1823-7aa2-8528-cb167d517d11` |

Copyable primary commands from the repository root:

```powershell
Set-Location 'D:/Code/nh-router'
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py
python -m pytest -q tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'
```

The final Gate includes the design/version single-source test and architecture guards B1–B9. The one deselected test is B10 under the plan's existing mandatory version/UI-build waiver, not an added skip or weakened assertion. The production artifact is `D:/Code/nh-router/ui/dist/assets/main-BqMWoMHj.js`, with embedded version `0.9.45`; `index.html` references existing JS/CSS artifacts. These are targeted results, not a full-suite claim.

Sai → Đúng: the former OpenAI handler listed every enabled leg on every active provider. The new handler authenticates the Client before using its chain-scoped upstream credentials. Upstream catalog IDs are independent of a leg's configured inference model. Old fixture callbacks returned chat JSON for GET catalog requests; they now return faithful model-list responses. B's first run had 43 passed and 33 fixture-setup errors in 32.22 seconds (exit 1): the new test provider omitted required `auth_mode`/`billing_mode`; adding those fields fixed setup without weakening assertions.

Closeout corrections: `http_proxy/ATOM.md` still claimed B/E2E were pending despite recorded PASS receipts, and SPEC's secondary label was `v0.9.29-greenfield`; both now reflect the completed receipts/current `v0.9.45-greenfield`. A prose PASS receipt alone does not satisfy B9: the new ATOM also needs `Passed: 27/27` for its Client test file, separate from the 3 helper tests in the 30-test command. Recovery R1 changed only that one metadata line. C's final lock inspection initially failed because PowerShell `ConvertFrom-Json` rejected the lockfile's empty-string package key; Python's standard JSON parser completed only the missing lock/artifact checks in the same active Verify session, without another build or data change.

Checks use isolated test data, HTTP MockTransport or loopback fixtures. No live keys/DB were inspected or decrypted, no real upstream fetch was used as test evidence, and no serving process was restarted.

Stop on a second failure with the same cause, invalid supervision proof, missing ownership or an incompatible catalog contract; preserve the ledger and existing worker IDs. No commit/push/reset/clean.

NOT_VERIFIED: authenticated live Harness fetch, real upstream/OAuth discovery, native CloudCode live interoperability or Client scoping, real devices/browsers, server reload/deployment. Full backend suite and Vitest were not run for this closeout; no UI source logic changed. The final Gate and UI build above are verified. Native CloudCode retains its separate virtual-catalog contract; upstream discovery IDs still do not create inference routing legs.

## 2026-12-30 — Live Fetch 502 follow-up: Muse local unavailable

Agent/Session Ref: Codex / `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`. Case: [INV-20261230-001](investigations/cases/INV-20261230-001-client-model-discovery-muse-offline.md). Evidence cutoff `05:20:36Z` (`12:20:36 +07:00`).

Both local and screenshot Tailscale `/health` return HTTP 200, version `0.9.45`, routing version `411`, catalog revision `23301`. The masked token identifies `cli-uncen`; its assignments include A6 for TEXT_TOOL/VISION and Muse for IMAGE. Runtime GET-listing previews (no inference job started): A6TUP-3 HTTP 200, 197 models in 1.175 seconds; MUSE-1 HTTP 500 in 2.282 seconds, runtime log `All connection attempts failed`. Direct TCP `127.0.0.1:18610` returned `ConnectionRefusedError` / Windows 10061. The shared all-or-error Client catalog therefore fails when Muse is included. This is a live availability failure; it does not invalidate the offline Gate receipts above.

No source/test changes, live DB writes, secret inspection/decryption, inference, restart, tunnel launch or assignment changes. Preview records are RAM/TTL only. No original screenshot request ID or successful authenticated Harness refetch was captured; restoring Muse and retrying Fetch remains NOT_VERIFIED. Only documentation was updated, so no pytest/Vitest/full-suite rerun. The copyable health/TCP checks, nine-section investigation and reopening conditions are in the linked case.
