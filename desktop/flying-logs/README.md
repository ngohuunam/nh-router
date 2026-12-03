# NH Router native Flying Logs 0.7.3

Native title/footer derive from Cargo package version; final acceptance evidence is recorded in ../../docs/BUG-AUDIT-0.7.1.md §10.

Windows Rust + Slint executable consuming completed-request metadata from the authenticated router SSE stream. No SQLite, Python runtime, WebView, historical-log API requests, polling, reconnect, or replay. The normal window is empty until a new `request_logged` schema-v1 event arrives.

## Build and launch

Prerequisites: Rust MSVC toolchain >=1.95, Visual Studio C++ Build Tools and Windows SDK. Tested toolchain: rustc/cargo 1.99.0, x86_64-pc-windows-msvc. Slint and slint-build are pinned to **exactly 1.19.1** in Cargo.toml/Cargo.lock. Winit + software renderer is selected explicitly in code; no GPU renderer is required. HTTPS uses Windows Schannel through reqwest native-tls.

```powershell
cargo fmt --check
cargo test --locked
cargo clippy --all-targets --locked -- -D warnings
cargo build --release --locked
```

Artifact: `target/release/nh-flying-logs.exe`. The Python CLI/tray launcher discovers this location or `NH_FLYING_LOGS_EXE`. The executable uses the Windows GUI subsystem and opens no console.

The launcher starts `nh-flying-logs.exe --config-stdin`, sends the following JSON on a private anonymous stdin pipe, then closes that pipe:

```json
{"url":"http://127.0.0.1:8080","admin_token":"","expanded":false}
```

`expanded` is optional and defaults to false. URL must be a bare HTTP(S) origin without embedded credentials/path/query/fragment. Never put credentials in argv, a public environment variable, a fixture, or a diagnostic log. Configuration is limited to 64 KiB and Debug redacts the token. `--db` is rejected; it never opens a database. A named Windows mutex is keyed by normalized endpoint (not the credential); a duplicate endpoint exits 1. Fatal configuration/startup failure exits 7 after a native error dialog.

The worker makes one `POST /api/sse/ticket` with Origin plus optional Bearer credential, then one `GET /api/events?ticket=...`. Ticket request has a 10-second timeout; the live stream has no total timeout. Proxy discovery and redirects are disabled. Response bodies, credentials, tickets and reqwest URL-bearing errors are never rendered or logged. Changing tabs, row count or topmost uses RAM only.

## Interface

The frameless window has Req / Prompt / Session tabs, 4/15 row control, topmost toggle (initially on), accessible About Slint button and close button. The blank strip between tabs and actions is a native drag area. Escape closes the details/About overlay first, then the window; Alt+F4 is handled by the native window. Keys 1/2/3 switch tabs. Click a row (or focus it and press Enter/Space) for scrollable full metadata and every limit entry; close that overlay with its button or Escape.

Rows are compact and **single-line only**: one 22px row shows clock, client · leg · model with its status, tokens, cache, cost and limit counter. The compact view shows 4 rows; the 15-row view keeps the same single-line density.

Initial width is one third of the monitor workarea width in logical pixels, clamped to 460–720 logical pixels (minimum resizable width 380 logical pixels), then converted to physical pixels using the monitor DPI. Window height is computed in logical pixels from chrome plus rows (90 + 4×22 = 178px compact, 90 + 15×22 = 420px expanded), scaled to physical pixels, and clamped to the workarea.

A centered `AboutSlint` widget is reachable from the top-level `?` / About Slint control. Do not remove this control or hide its widget when distributing under the Slint Royalty-free license.

Rows use backend-selected `primary_limit`; `allow` is the displayed denominator. All `limit_usage` entries are retained and available in details, including target label/id, scope, used, allow, max and exceeded. No client aggregate or counter arithmetic is performed. Revisions replace snapshots only when newer for their exact identity. Requests use request_id, prompts use (session_id, turn_id), sessions use session_id. Every tab retains at most 15 rows, sorted by row time, revision and ID.

Network parsing runs on a separate thread. Shared state is bounded to 45 retained rows and at most one pending event-loop callback; bursts coalesce to the latest snapshots. SSE frame/line limit is 1 MiB. The UI renders on data or interaction changes; there is no continuous refresh timer.

Windows placement uses monitor workarea, per-window DPI and a 12 logical pixel inset. Initial placement is bottom-right. Expansion preserves the lower edge and clamps height/width to that monitor workarea; short workareas scroll the list. Window width can be resized using its 4px native resize border. The FL-AUD-05 regression checks scales 1.0/1.5/2.0, logical initial width limits, scaled height/inset, the 380 logical pixel resize minimum, negative origins and moved-window anchors. `cargo test --locked --offline` passed 18 tests on 2026-12-03 (5 geometry, 9 contract, 4 transport). Device coverage and benchmark numbers are recorded by the root acceptance report; pure geometry tests do not establish physical multi-monitor/DPI verification.

## Explicit deterministic test mode

```powershell
.\target\release\nh-flying-logs.exe --fixture ..\..\tests\fixtures\flying-logs\request-logged-v1.json --expanded
```

`--fixture PATH` is an explicit local test input and cannot be combined with live configuration. It accepts one frozen `{event,data}` envelope, a JSON array of envelopes, or JSONL envelopes; the file is bounded to 64 MiB and each event to 1 MiB. It never starts a demo automatically. Fixture mode bypasses the endpoint mutex so multiple test windows can be measured independently.

Optional `--ready-file PATH` is a measurement-only completion marker. If the renderer supports presentation notifications it writes `presented`; Slint 1.19.1 software rendering uses a one-shot snapshot draw and writes `software-snapshot-rendered` after that draw succeeds. This fallback measures completed software rendering and includes the extra snapshot work; it does not claim a precise display presentation timestamp. It adds no periodic timer. For normal-path transport benchmarks use an authenticated local fake ticket/SSE server and `--config-stdin`, as the repository acceptance harness does.

## Licensing and distribution

Slint framework is **not MIT**. The selected framework license is **Slint Royalty-free Desktop, Mobile, and Web Applications License 2.0**, appropriate to this desktop application with its accessible AboutSlint widget. Official exact-version terms:

- https://github.com/slint-ui/slint/blob/v1.19.1/LICENSE.md
- https://github.com/slint-ui/slint/blob/v1.19.1/LICENSES/LicenseRef-Slint-Royalty-free-2.0.md

Other Rust dependencies retain their individual licenses. Preserve applicable third-party notices when packaging/distributing the executable. This directory does not change the repository's own source license.
