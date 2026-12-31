# Client upstream model discovery — implementation plan

Date: 2026-12-30. Owner: Coordinator chat `01a2c4c0-b670-7e92-8875-677fdad400a6`.
Root: `D:/Code/nh-router`. Ledger: `.client-upstream-models.plan.json`.
User authorized independent named chats for each atom and the union of upstream catalogs for providers/keys in the authenticated Client's chains.

## Completion checkpoint — 2026-12-30

**Historical contract / superseded:** plan này đã hoàn thành ở `0.9.45`; các receipts và checkpoint bên dưới giữ nguyên. Phần all-or-error (source lỗi 502 / tổng deadline 504) chỉ là lịch sử, được [CLIENT-MODELS-BEST-EFFORT-PLAN.md](CLIENT-MODELS-BEST-EFFORT-PLAN.md) thay thế từ `0.9.46`: nguồn độc lập đồng thời trong 30 giây, giữ nguồn khỏe đã hoàn thành theo thứ tự, bỏ nguồn lỗi/deadline, all-fail HTTP 200 aliases/empty; GET listing tách slot POST. Auth/scoping/dedup/aliases, inference/cache/config/runtime và Native CloudCode riêng giữ nguyên. Không mở lại ledger hoàn tất; [Gate #2 của `0.9.46`](../EVIDENCE.md) đã đạt ngày 2026-12-30.

Status: **DONE, release 0.9.45**. Continuation Coordinator: `01a2c517-524e-7723-a7b3-fe7cfad9fb1e`, after the original Coordinator stopped at its session turn limit. Existing history and completed Impl/Test work were preserved.

- Final A Verify: 30 passed in 2.79 seconds, exit 0. Final B Verify: 76 passed in 32.75 seconds, exit 0.
- Final C Verify: production build exit 0, 236 modules, Vite 2.77 seconds, wall 14.200 seconds. Metadata, lock roots, bundle version and artifact references confirm 0.9.45.
- Final Gate: **130 passed, 1 deselected (B10 waiver), 0 failed/skipped/warnings in 40.99 seconds**, wall 43.314 seconds, exit 0.
- Ledger has no active or blocked jobs. Both the original and continuation supervision heartbeats are PAUSED. No commit, push, server reload or live configuration change.

Closeout included a C documentation correction (stale B/E2E pending text and the secondary SPEC version label), then Recovery R1 after Gate #1 found a missing B9 metadata field. The final receipts supersede the initial NOT_VERIFIED list below; live upstream/Harness/OAuth, devices and deployment remain NOT_VERIFIED. Full receipt history, failure causes and commands: [EVIDENCE](../EVIDENCE.md).

### Recovery atom R1 — restore the approved ATOM metadata contract

- Outcome: the Client catalog's APPROVED ATOM contract satisfies B9 using its actual test count.
- Deps: A, B, C. Owner: dedicated Recovery session `01a2c52f-f54f-7cf1-9325-f5a72dfbc72b`; independent Verify session `01a2c531-c3cb-7032-be77-1be9f3816fd3`.
- Reads: this plan; `app/atoms/L3_protocol_bridge/client_model_catalog/ATOM.md`; `tests/atoms/test_arch_guard.py` B9 function; `tests/atoms/test_L3_client_model_catalog.py` if needed for the count.
- Owns: only `app/atoms/L3_protocol_bridge/client_model_catalog/ATOM.md`. Contract: add `Passed: 27/27` for the linked Client test file; preserve historical receipts and live NOT_VERIFIED. The separate 3 helper tests are not counted in that field. No code, test, API, runtime or data change.
- Verify: `python -m pytest -q tests/atoms/test_arch_guard.py::test_b9_atom_md_approved_contract`.
- Budget: 10 minutes per role, review at 8 tool batches; one documentation line, no waiver needed.
- Done: independent guard passed 1 test in 2.27 seconds, wall 4.33 seconds, exit 0. A/B/C were reverified after R1 before the final Gate. Rollback is removal of that metadata line only; it would intentionally fail B9 again. Stop on a second failure with the same cause.

## Outcome and non-goals

Harness model discovery returns real upstream model IDs fetched with the matching provider credential, scoped to the authenticated Client. Existing Client routing aliases remain discoverable.

No changes to inference model selection, routing, cache identity, retry, credential order/status, live configuration, live database, server lifecycle, or external deployment. Do not commit or push. Preserve all pre-existing workspace edits.

## Contract

- Authenticate the Client with the existing proxy authentication before upstream access. Never forward the Client token upstream.
- Select sources only from that Client's default assignments across TEXT_TOOL/VISION/IMAGE/VIDEO and enabled valid route-policy templates, including nested subchains. Ignore disabled chain occurrences, disabled legs, inactive providers, and unusable disabled/dead credentials. Respect existing credential availability semantics; do not modify cooldowns or quotas.
- Query every distinct relevant provider/credential pair; the same provider/key used by multiple legs must not cause duplicate listing calls. Keep distinct keys distinct, because their model access can differ. Local auth-optional providers use the existing no-key behavior.
- Reuse `L3_protocol_bridge/upstream_model_catalog.list_upstream_models`, SSRF pinning, bounded reads, protocol auth builders, and runtime secret handling. Decryption may occur only in normal runtime code or isolated tests; do not inspect/decrypt live secrets during this task.
- Return the ordered union of upstream IDs, with exact-ID deduplication and standard OpenAI model metadata. Preserve the existing authenticated Client's enabled valid routing aliases; never fall back to globally configured leg model IDs.
- Bound the entire listing operation to 30 seconds. No retry, pagination, persistence, or inference call. If any selected source fails, return a sanitized 502 (`upstream_model_listing_failed`); a total timeout returns 504 (`upstream_model_listing_timeout`). Never return a silently incomplete success. Cancellation propagates and closes pending upstream requests.
- No eligible sources means an empty upstream catalog, with existing valid Client aliases retained. Discovery does not promise that every upstream model already has a corresponding routing leg.
- Apply equivalent Client-scoped upstream discovery to OpenAI `/v1/models` and Gemini `/v1beta/models` (including its trailing-slash route). Preserve required Gemini response shape and supported methods. Audit native CloudCode/Antigravity catalog paths; retain their purpose-specific virtual models and report any independent limitation without expanding inference behavior.
- Existing auth errors and zero-secret error responses remain intact. State ownership stays with existing snapshot/store atoms.

## Atom map and ownership

Capacity 1, one wave, dependency order A -> B -> C -> Gate. Each Impl, Test, Verify, and Gate uses a fresh independent chat. No subagents. Each worker may read project instructions automatically supplied by the host.

### A — Produce the Client's upstream model catalog

- Deps: none. Owner roles: separate Impl and Test chats.
- Reads: this plan; `app/AGENTS.md`; `app/config.py`; `app/atoms/L1_persistence/snapshot_records/atom.py`; `app/atoms/L2_domain/route_policy/atom.py`; `app/atoms/L2_domain/chain_expander/atom.py`; `app/atoms/L2_domain/routing_overlay_view/atom.py`; `app/atoms/L3_protocol_bridge/upstream_model_catalog/atom.py`; `app/atoms/L3_protocol_bridge/upstream_model_catalog/ATOM.md`; `app/atoms/L3_protocol_bridge/outbound_translator/atom.py`; `app/atoms/L3_protocol_bridge/outbound_probe_and_pin/atom.py`; `app/atoms/L3_protocol_bridge/cloudcode_catalog_injector/atom.py`; `tests/atoms/test_L3_upstream_model_catalog.py`.
- Impl owns: `app/atoms/L3_protocol_bridge/client_model_catalog/atom.py`, `__init__.py`, `ATOM.md` within that new folder.
- Test owns: `tests/atoms/test_L3_client_model_catalog.py`.
- Interface: `async list_client_models(snapshot, client) -> list[dict[str, object]]`; `ClientModelCatalogError` exposes `status_code` and `code` with a generic safe message. Use this interface in B. No hidden mutable cache.
- Verify: `python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py`.
- Budget: implementation target <=150 logical lines, hard architecture limit <=250 physical lines; 15 minutes per role, review at 8 tool batches. Waiver for additional batches if required to preserve trust-boundary and cancellation tests; report actual evidence.
- Done: isolated tests prove correct provider/key pairing, union across distinct keys, same-key deduplication across legs, Client isolation, nested chains/policies, disabled-source filtering, auth-optional source, aliases, bounded error handling, and cancellation. No live upstream calls.

### B — Serve the catalog through model discovery endpoints

- Deps: A verified. Owner roles: separate Impl and Test chats.
- Reads: this plan; A output and test; `app/atoms/L4b_http/http_proxy/atom.py`; `app/atoms/L4b_http/http_proxy/ATOM.md`; `app/atoms/L4b_http/http_proxy_auth/atom.py`; `app/atoms/L4b_http/http_cloudcode_proxy/atom.py`; `app/atoms/L4b_http/http_cloudcode_proxy/ATOM.md`; `app/atoms/L3_protocol_bridge/cloudcode_catalog_injector/atom.py`; the test files below. Literal caller search for `/v1/models` or `/v1beta/models` is allowed to identify affected assertions/fixtures.
- Impl owns: `app/atoms/L4b_http/http_proxy/atom.py`, `app/atoms/L4b_http/http_proxy/ATOM.md`, `app/atoms/L4b_http/http_cloudcode_proxy/atom.py`, `app/atoms/L4b_http/http_cloudcode_proxy/ATOM.md`.
- Test owns: `tests/atoms/test_L4b_client_model_discovery.py`, `tests/atoms/test_L4b_http_proxy.py`, `tests/atoms/test_L4b_http_cloudcode_proxy.py`, `tests/integration/test_client_routing_policy.py`, `tests/integration/test_studio_model_change.py`, `tests/integration/test_app_main.py`, `tests/e2e/conftest.py`, `tests/e2e/test_tier1_proxy_4x4_and_security.py`, `tests/e2e/test_tier1_cli_and_control_plane.py`, `tests/e2e/test_tier4_real_world_workloads.py`. Change only genuinely affected fixtures/assertions; never weaken existing inference/auth tests. The existing Gemini discovery test was identified during caller audit and added before B started.
- Verify: `python -m pytest -q tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py`.
- Budget: retain <=120 lines per HTTP atom; 20 minutes per role, review at 8 tool batches. Waiver for more than one test file: existing discovery callers must move together with the endpoint contract; only two source files change, with one shared L3 owner.
- Done: both HTTP shapes use A after authentication, all four token transports remain supported, Client token is never forwarded, no upstream call on auth failure, errors are sanitized, existing aliases remain scoped, affected direct callers have faithful upstream fixtures. Report whether any named E2E caller needs a separate targeted check.

### C — Synchronize the release metadata

- Deps: B verified. Owner: dedicated Impl chat; dedicated Verify chat runs the build.
- Reads: this plan; A/B output; `CHANGELOG.md`; `README.md`; `SPEC.md`; `AGENTS.md`; `app/AGENTS.md`; `ui/AGENTS.md`; `app/__init__.py`; `pyproject.toml`; `ui/package.json`; `ui/package-lock.json`; `tests/test_design_spec.py`; `docs/backend/CLIENT-ROUTE-POLICY.md`; `docs/guides/USER-GUIDE.md`; `docs/guides/OPERATIONS.md`.
- Owns: the four version sources/manifests above; the seven release/project documents above; `docs/backend/CLIENT-ROUTE-POLICY.md`, `docs/guides/USER-GUIDE.md`, `docs/guides/OPERATIONS.md` only when their text describes affected discovery; `ui/dist/` generated by the existing build. Do not edit unrelated UI source or dependencies.
- Verify: `npm --prefix ui run build`.
- Budget: 15 minutes per role. Waiver for >2 source/manifests: repository version synchronization is mandatory and cannot ship partially. Expected patch is 0.9.44 -> 0.9.45; if another writer changes it meanwhile, stop and report rather than overwrite.
- Done: version sources match, affected docs explain Client-scoped live catalogs/error behavior and the limit about inference legs; CHANGELOG includes Agent/Session Ref and truthful NOT_VERIFIED. Existing edits are preserved. Production bundle builds with the synchronized version.
- Release-document ownership amendment before C starts: C also reads/writes `app/atoms/L3_protocol_bridge/client_model_catalog/ATOM.md`, `app/atoms/L4b_http/http_proxy/ATOM.md`, and `app/atoms/L4b_http/http_cloudcode_proxy/ATOM.md` to record the actual completed A/B verification receipts and final status. No source ownership changes; A/B writers have finished before C, through deps.

## Gate and evidence

Gate command (fresh read-only chat):

```powershell
Set-Location 'D:/Code/nh-router'
python -m pytest -q tests/atoms/test_L3_client_model_catalog.py tests/atoms/test_L3_upstream_model_catalog.py tests/atoms/test_L4b_client_model_discovery.py tests/atoms/test_L4b_http_proxy.py tests/atoms/test_L4b_http_cloudcode_proxy.py tests/integration/test_client_routing_policy.py tests/integration/test_studio_model_change.py tests/integration/test_app_main.py tests/test_design_spec.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'
```

B10 exclusion follows the repository's documented version/UI rebuild workflow; all other architecture guards remain required. Gate must report actual test count >0, exit code, duration, and raw failures. No added skip/xfail or assertion weakening. Only Coordinator updates `docs/EVIDENCE.md` from real receipts. Do not use old full-suite counts as this change's evidence.

## Risks, rollback, and NOT_VERIFIED

- Each fetch now contacts upstreams and can fail/timeout. Large or unsupported listings retain the existing helper's bounds and errors; no hidden static fallback.
- Upstream model availability does not create routing legs; inference continues using each configured leg's model.
- Native CloudCode virtual catalogs and live OAuth providers require explicit audit; do not claim live interoperability from mocked tests.
- The workspace was already dirty across backend, UI, docs, and tests. Preserve those edits; do not reset, clean, commit, push, restart, or write live SQLite.
- Stop on a second failure with the same cause, missing required ownership, incompatible shared contract, or failed supervision proof. Record the blocker and preserve the ledger.
- Rollback is removal of this task's isolated catalog changes plus restoration of its small endpoint hunks; do not reset whole dirty files.
- Initially NOT_VERIFIED: every test/build above, live authenticated Harness fetch, real upstream/OAuth responses, real devices/browser variants, server reload/deployment.
