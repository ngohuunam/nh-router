# ATOM: L3_protocol_bridge/model_check_coordinator

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none | Tool: none
Test File: tests/atoms/test_L3_model_check_coordinator.py
Verified At: 2026-12-22
Passed: `11/11`

## Responsibility
Run a frozen model-check plan sequentially with a job-wide deadline, process/provider concurrency caps, real task cancellation, and safe public item results. It never persists data or credentials.

## Contract
- One item at a time per job; process-wide upstream cap is 2, with at most 1 active probe per provider.
- The deadline is measured from accepted job start (`JobRecord.started_at`), including coordinator scheduling and time waiting for limiters. Each item is bounded by `item_timeout_s` (default 30s) and remaining job time; no item dispatch begins after expiry.
- Item transitions record `started_at`/`finished_at`; the job payload records execution start and finish timestamps, total and terminal counts, and each update merges against the latest stored payload.
- Failure of one runner item is isolated and later queued items continue. A running item timeout becomes `failed/timeout`; later items continue while the job deadline remains. Deadline expiry makes unsent items `skipped/job_deadline` and the job `timed_out`.
- `CancelledError` is not an item failure. Running/unsent items become `cancelled`; a cancellation observed after runner return also wins over a `passed` result. Cleanup completes before the job becomes terminal `cancelled`.
- The runner result is converted to bounded public reply/message fields; unexpected exceptions produce a generic safe failure.
- Store contract: `cancel_job()` makes queued jobs terminal immediately; `update_payload()` ignores terminal records. The coordinator does not dispatch after observing this state and does not claim to rewrite an already terminal queued-cancel payload. `finish_job()` gives accepted cancellation precedence over completion or timeout.

## Verification
Focused concurrency, item/job deadline, timestamp, safe-payload, item-failure continuation and cancellation-race tests are in `tests/atoms/test_L3_model_check_coordinator.py` (11/11 passed).
