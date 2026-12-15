# ATOM: L1_persistence/repo_logs_live
Status: APPROVED
Layer: L1_persistence
Tx: participant
CLI: none | Tool: none
Test File: tests/atoms/test_L1_repo_logs_live.py
Verified At: 2026-12-03 14:43

Read committed requests and affected prompt/session from shared API query read models in one read transaction. No content/attempt/wire fields. Explicit metadata whitelist; recursively redact display strings with caller known secrets while preserving correlation keys. Snapshot revision is global committed request_logs MAX(id), independent of request timestamps. Groups may include the whole committed batch. Request primary_limit selects current leg then first backend entry; groups select first entry. No limits => null.

API: build_live_logged_event(db_path_or_conn, log_pk, *, known_secrets=()) -> dict | None. Returns None for missing/uncommitted request. Nested row fields frozen in docs/design/flying-logs-schema-v1.json; fixture tests/fixtures/flying-logs/request-logged-v1.json. Mỗi nested row luôn có `tags`: request từ `fetch_tags_map(request)`, prompt từ `format_turn_row` của `query_turn_logs`, session luôn `[]` (API session không gắn tags) — để Web Logs render trực tiếp từ payload SSE mà không cần gọi API tags.

Tests: tests/atoms/test_L1_repo_logs_live.py
- Passed: `25/25` collected cases (`test_L1_repo_logs_live.py`), 2026-12-03. New RED: six comma-ID cases returned null/wrong group, batch builder missing AttributeError, regex-like request IDs collided with UNIQUE constraint; GREEN plus neighboring read models, hydration stores and live integration: `61 passed in 18.40s`, exit 0. Batch query reuse and separate per-event metadata redaction covered.
- Unverified: live network/native display and release-vs-Tk resource measurement, owned by root.

Fix contract 2026-12-03: correlation request/trace/session/turn and catalog client/provider/leg IDs remain exact through persistence and SSE, including limit target_id and providers/legs arrays; generic secret patterns apply to display metadata, never identity. Internal snapshot lookups use exact equality while public CSV filters retain semantics. Batch API build_live_logged_events(db_path_or_conn, requests: Iterable[tuple[int, Iterable[str]]]) returns input-aligned events/None, one snapshot revision and aggregate per distinct group; caller-known secrets redact each event independently.
