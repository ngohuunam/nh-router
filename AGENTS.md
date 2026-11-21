# AGENTS.md — Quy Chuẩn Làm Việc Cho AI Agents Trong `nh-router`

> **Nạp tự động cho mọi AI Coding Agent** (Claude Code, Cursor, Cline, Codex, Antigravity, Hermes...).  
> **Triết lý lõi:** Router chỉ route và ghi log siêu dữ liệu (không cắt xén context). **CLI `nhctl` là bề mặt chính cho Agent; Web UI & REST API là bề mặt phụ.**

---

## 1. Tài liệu nguồn sự thật (đọc trước khi viết/sửa code)

| Tài liệu | Vai trò | Đường dẫn tuyệt đối |
|---|---|---|
| Bộ quy chuẩn Micro-Atom & CLI | Luật kiến trúc `A1`–`A8`, cây thư mục, chuẩn `nhctl --json`, bảng cắt nhỏ atom | `d:\Code\nh-router\docs\ATOMIC-ARCHITECTURE-RULES.md` |
| Kế hoạch Backend (`0.2.0-plan-rev2`) | DDL 13+3 bảng SQLite, phân quyền 4 Principal, SSRF/AEAD, engine định tuyến, APIs | `d:\Code\nh-router\docs\BACKEND-PLAN.md` |
| Đặc tả vận hành Backend (`0.2.0`) | Cấu trúc phân tầng DAG, lệnh chạy/test, bất biến bảo mật & chưa verify | `d:\Code\nh-router\docs\BACKEND-SPEC.md` |
| Đặc tả tổng thể & Bug Fix Matrix | Tổng quan hệ thống & ma trận lỗi đã kiểm chứng | `d:\Code\nh-router\SPEC.md` |
| Skill thao tác Routing Studio | Quy trình 9 bước + 18+ atomic tools cho agent | `d:\Code\nh-router\skills\routing-studio-agent\SKILL.md` |
| Đặc tả UI & Components | Thông số 5 màn hình, hộp lệnh ⌘K, 32 components (`A`–`AF`) | `d:\Code\nh-router\docs\design\UI-SPEC.md` |
| Guide phát triển component UI | Quy trình folder-mỗi-component (Lit + Vite), light DOM bắt buộc, pipeline nghiệm thu `DESIGNED→APPROVED`, ánh xạ `A`–`AF` → folder | `d:\Code\nh-router\docs\design\COMPONENT-DEV-GUIDE.md` |
| **Bắt đầu phiên UI** | Điểm vào bắt buộc khi làm việc trong `ui/` (và khi user gõ **`"dev ui tiếp"`**): tự tìm atom tiếp theo (`§A→§AF`), **quy tắc cứng từng atom** (`Document atom (MWG)` → `Test đỏ` → `Code` → `Test xanh + Browser QA (MWG)` → `Document atom (tự APPROVED)` → `Document toàn dự án`), lệnh verify | `d:\Code\nh-router\ui\AGENTS.md` |

---

## 2. Tám Quy Tắc Cứng (Rules `A1`–`A8` — Tóm tắt bắt buộc)

1. **`A1` — Trần Micro-Atom `≤ 250 dòng`** (mục tiêu `50–180 dòng`). Mỗi file trong `*_atoms/` chỉ làm **1 việc nguyên tử**. Chạm `> 250 dòng` phải tách đôi ngay.
2. **`A2` — Facade `≤ 100 dòng`**, `normalizer.py ≤ 70 dòng`, HTTP API Adapter (`app/api/*.py`) **`≤ 120 dòng`** (chỉ map HTTP ↔ Core/DB, không chứa SQL hay logic nghiệp vụ).
3. **`A3` — Typed Pure Functions & Explicit Transaction:** Không tạo God-Class monkeypatching (`cls.m = atom.m`). Mọi `repo_*` nhận `conn` (`Tx: participant`) và **CẤM tự gọi `conn.commit()`/`rollback()`** — transaction bọc ở atom `Tx: owner` (`with storage.transaction() as conn:`).
4. **`A4` — Đặt tên `1-Hop Glob`:** Cấm tuyệt đối `utils.py`, `helpers.py`, `common.py`, `misc.py`, `base.py`, `service.py`, `manager.py`, `handlers.py`, `models.py`, `schemas.py`, `tools.py`, `core.py`.
5. **`A5` — Cây phẳng 2 cấp dưới `app/` & DAG một chiều:** `app/<layer>/<domain_atoms>/<atom_file>.py`. Không lồng sâu hơn, không import ngược tầng (`db_atoms` không import `core`/`api`/`cli`).
6. **`A6` — Header `[ATOM]` 3 dòng đầu file:** Mọi file trong `*_atoms/` mở đầu bằng `"""[ATOM] ...` / `CLI: ... | Tool: ... | Spec: ...` / `Tx: owner|participant|none | Inputs: ... -> Outputs: ...` để Agent grep 1 lần thấy toàn bản đồ.
7. **`A7` — CLI Agent-First (`nhctl`):** 100% tính năng cấu hình/tra cứu (kể cả 22 tools trong `SKILL.md`) phải gọi được qua `nhctl ... --json` với Semantic Exit Codes (`0`, `2`, `3`, `4`, `5`, `6`, `7`), `next_suggested_commands`, và cơ chế `Dual-Mode` (CLI ghi thẳng SQLite rồi gửi tín hiệu read-only `reload-snapshot` tới Daemon để cập nhật RAM + bắn SSE).
8. **`A8` — Guard tự động bằng `pytest`:** Luôn chạy `python -m pytest -v` trước khi báo xong hoặc commit.

---

## 3. Lệnh Tìm Kiếm 1 Bước & Định Tuyến Nhanh Cho Agent

### Lệnh copy-paste tìm toàn bộ bản đồ Micro-Atom trong < 0.5s (khi `app/` tồn tại)
```powershell
Get-ChildItem app -Recurse -Filter *.py | Select-String -Pattern '^"""\[ATOM\]|CLI:|Tool:|Tx:'
```
*(Hoặc chạy thẳng `nhctl map --json`.)*

### Bảng định tuyến nhanh (`Muốn làm gì → CLI nhctl → Thư mục Micro-Atom`)

| Nhiệm vụ | Lệnh CLI `nhctl` (khi runtime sẵn sàng) | Thư mục Micro-Atom đích |
|---|---|---|
| Xem state, catalog, JSON schema, atom map | `nhctl state show --json`, `nhctl catalog list --json`, `nhctl schema --json`, `nhctl map --json` | `app/core/draft_atoms/`, `app/cli/cli_atoms/` |
| Tạo/sửa template, gán ô, sửa leg/gate/script trên nháp | `nhctl draft ... --json` hoặc `nhctl draft apply -f plan.json --json` | `app/core/draft_atoms/` |
| Validate, simulate, diff, commit, undo | `nhctl draft validate\|simulate\|diff\|commit`, `nhctl version undo` | `app/core/draft_atoms/` |
| Quản trị Provider, Leg, API Key/OAuth, Probe ví | `nhctl provider ... --json`, `nhctl leg ...`, `nhctl key ...` | `app/core/catalog_atoms/` |
| Quản trị Client & Rotate Token | `nhctl client list\|add\|toggle\|rotate-token\|delete --json` | `app/core/catalog_atoms/` |
| Xem Logs Request / Lượt prompt, Tag, Export | `nhctl logs requests\|turns\|show\|tag\|export --json` | `app/db/db_atoms/repo_logs_*` |
| Phân loại request, Cổng AND, Kịch bản lỗi 6 lớp | `nhctl draft simulate ... --json` | `app/core/classify_atoms/`, `gate_atoms/`, `error_atoms/` |
| Giao thức OpenAI/Anthropic/Responses & Streaming B94/B95 | `nhctl serve` | `app/adapters/norm_atoms/`, `upstream_atoms/` |
| Hộp lệnh tiếng Việt (`⌘K` / Terminal) | `nhctl ask "<câu tiếng Việt>" --json` | `app/core/assistant_atoms/` |

---

## 4. Kiểm thử dự án & Quy tắc viết test tối ưu

### Chiến thuật chạy Full Test Suite chia giai đoạn (Fail-fast, mỗi giai đoạn `< 20s`)
Khi cần kiểm thử toàn bộ dự án (hoặc phần backend bị chạm tới), **chạy tuần tự theo vùng thay đổi từ 4 giai đoạn dưới đây** (dừng ngay ở giai đoạn fail để sửa, không chờ chạy dồn một cục; nếu chỉ sửa `ui/`/`docs/`, chỉ chạy Giai đoạn 3 + `tests/test_design_spec.py`):

```powershell
# Giai đoạn 1 (< 3s): Đặc tả, Architecture Guard A1–A8, DB/Security & Routing Engine
python -m pytest -q tests/test_design_spec.py tests/test_atomic_architecture.py tests/test_backend_db_and_security.py tests/test_backend_routing_engine.py

# Giai đoạn 2 (< 5s): Control Plane, Proxy/Streaming, API/SSE & CLI nhctl
python -m pytest -q tests/test_backend_control_plane.py tests/test_backend_proxy_and_streaming.py tests/test_backend_api_and_logs.py tests/test_backend_cli_nhctl.py

# Giai đoạn 3 (< 8s): Frontend Vitest & Type-check/Build
cd d:\Code\nh-router\ui; npx vitest run; npm run build; cd d:\Code\nh-router

# Giai đoạn 4 (< 12s): Benchmark 300.000 dòng (chỉ chạy khi Giai đoạn 1–3 đã xanh 100%)
python -m pytest -q tests/test_backend_benchmark_300k.py
```
*(Trạng thái `2026-11-21`: backend `app/` đã hoàn chỉnh; `ui/` đang phát triển từng atom (`common/button/`, `common/badge/`, `common/form-field/`, `common/segmented/`, `common/table/`, `common/toast/`, `common/empty-state/` `APPROVED`, `ui/showcase.html` sẵn sàng), phần screens còn lại là scaffolding tạm; tổng `pytest` **28/28 PASS** (~14.6s), `vitest` **43/43 PASS**.)*

### Quy tắc bắt buộc khi viết test (Tối ưu thời gian — Cấm test lan man)
1. **Đúng trọng tâm, không lặp thừa:** Chỉ viết test phủ đúng hợp đồng, bất biến và edge-case cốt lõi của atom đang làm; cấm nhân bản nhiều test cùng kiểm tra 1 nhánh logic.
2. **Tránh chi phí khởi tạo nặng lặp lại:**
   - **CLI:** Giữ tối đa **1 smoke test subprocess** cho entrypoint; các case còn lại gọi in-process (`run_cli(...)`).
   - **DB / Seed lớn:** Dùng tập dữ liệu nhỏ nhất đủ chứng minh đúng logic; nếu bắt buộc benchmark số lượng lớn, tạo dữ liệu trực tiếp trong SQLite (`WITH RECURSIVE`) thay vì vòng lặp Python.
   - **UI:** Dùng chung môi trường `jsdom` (`singleThread` + `isolate: false`), dọn DOM bằng `afterEach`, dùng `vi.useFakeTimers()` thay cho `setTimeout` chờ thật.
3. **Chạy test theo phạm vi (Targeted & Change-Aware Testing):**
   - Khi đang dev từng atom, chỉ chạy file test của đúng atom đó (`npx vitest run src/__tests__/nh-<tên>.test.ts` hoặc `pytest tests/test_<tên>.py`).
   - Trước khi báo xong hoặc `git commit`, **agent tự chọn giai đoạn test theo vùng file thay đổi** (hook `pre-commit` chỉ kiểm tra docs/changelog, không chạy test cứng):
     - Chỉ sửa `ui/` hoặc `docs/`: chạy **Giai đoạn 3** (`vitest` + `npm run build`) + `python -m pytest -q tests/test_design_spec.py` (~8s); **không** chạy thừa test DB/CLI/benchmark 300k.
     - Có sửa `app/`, `tests/` backend hoặc `pyproject.toml`: chạy **Giai đoạn 1 + 2 + 4** (và thêm Giai đoạn 3 nếu có chạm `ui/`).
4. **Ngân sách thời gian mỗi giai đoạn `< 20s`:** Mỗi nhóm test trong 4 giai đoạn (và toàn bộ `vitest` `< 10s`) phải giữ ngưỡng **< 20s/giai đoạn**; nếu thêm test mới làm nhóm vượt quá 20s phải tách nhóm hoặc tối ưu lại ngay.
