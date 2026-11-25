# ATOM: L2_domain/assistant_ask_nl

Status: APPROVED
Layer: L2_domain
Tx: owner
CLI: nhctl ask
Tool: none
Test File: tests/atoms/test_L2_assistant_ask_nl.py
Verified At: 2026-11-25 09:24

## 1. Trách Nhiệm Nguyên Tử
Phân tích câu lệnh tự nhiên tiếng Việt / tiếng Anh cho hộp lệnh `⌘K` và `nhctl ask`, trả lời câu hỏi đọc trạng thái/chi phí/lỗi (`query_answer`), yêu cầu làm rõ khi thiếu/mơ hồ đối tượng hoặc gặp động từ cấm (`clarification` với `options: list[str]` tự đủ để bấm lại 1 lần), hoặc tạo đề xuất bản nháp nguyên tử (`draft_proposal` qua `draft_ops_engine` + `draft_verify_commit`) dưới quyền `internal_assistant` (`Tx: owner`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu tường minh trong `__init__.py` (`__all__`):
- **Exceptions:** `AssistantAskError(ValueError)` (`http_status=400`, `cli_exit_code=2`), `AssistantValidationError(AssistantAskError)`
- **Dataclass (`frozen=True, slots=True`):** `AskResult(kind, message, options=None, state_summary=None, draft_id=None, base_version=None, draft_revision=None, validation=None, diff=None, ops=None)` với `.to_dict()`.
- **Functions:** `ask_natural_language(conn, prompt: str, *, actor_id: str | None = None, ctx: InvocationContext | None = None, db_path: DbPath | None = None, now: float | None = None) -> AskResult` (và alias `ask_assistant`).

## 3. Bất Biến & Các Trường Hợp Lỗi
- **Bảo mật & RBAC:** Kiểm tra `require_permission(ctx, Permission.ASSISTANT_ASK)` nếu truyền `ctx` (chặn `proxy_client`). Khi `actor_id is None`, tự kế thừa `ctx.actor_id` nếu `ctx.principal in ("external_agent", "internal_assistant")`, mặc định `"assistant:cmdk"` cho `ui_admin`/`ctx=None` (và giữ nguyên `actor_id` truyền tường minh). Thực thi nội bộ bằng `InvocationContext("internal_assistant", eff_actor)`.
- **Chặn cứng thao tác nguy hiểm:** Từ khóa `commit`/`chốt`/`apply permanently`/`publish live`/`undo`/`hoàn tác`/`rollback`/`reveal`/`xem key`/`hiện key`/`decrypt`/`delete|xóa|add|tạo provider|key|client`/`rotate token`/`tắt|bật client` luôn trả `kind="clarification"` kèm `options` an toàn từ DB, không bao giờ gọi `commit_draft`, `undo_version`, hay `reveal_api_key`.
- **FE Contract (`nh-command-palette`):** `kind` chỉ thuộc `{"query_answer", "clarification", "draft_proposal"}`; `validation` chứa cả `valid` lẫn `ok`; `diff` chứa `summary_lines`, `summary`, `affected_templates`, `affected_clients`; `options` là `list[str]` câu lệnh hoàn chỉnh.
- **Không bịa ID:** Mọi tên template/leg/client phải khớp catalog/state thật trong DB; không tồn tại hoặc mơ hồ trả `clarification`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_assistant_ask_nl.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `7/7` (`test_L2_assistant_ask_nl.py`) (`atom.py` `93` lines)
