# Provider prompt deduplicate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use subagent-driven-development (recommended) or executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xóa câu cũ và giữ đúng một câu đích khi bật chống trùng trong Provider.

**Architecture:** L0 chuẩn hóa tùy chọn và xét toàn phạm vi theo thứ tự rule trước khi ghi lại payload. L1 và L3 dùng interface hiện có. Web chỉ mô tả JSON.

**Tech Stack:** Python 3.11+, pytest, Lit, Vitest, Vite.

**Spec:** [Thiết kế](../specs/2026-12-26-provider-prompt-deduplicate-design.md)

## Global Constraints

Root `D:\Code\nh-router`, PowerShell, một writer, tuần tự A → B → C. Tối đa 32 rule, L0 ≤250 dòng. Không tự commit, restart hoặc sửa DB. Dừng khi gate lỗi; tắt bằng cách bỏ `deduplicate`. Không kiểm live.

## Review Focus

- Đích có sẵn ở message sau phải giữ đúng vị trí.
- Chỉ có đích trùng vẫn cần trả hit để L3 nhận payload.
- Không xử lý nhầm user ngoài scope hoặc thought.
- Không mất cache_control khi xóa block.
- Không thay đổi cấu hình cũ hoặc nhận 1 thay boolean.

### Task 1: A. Bộ thay thế (không phụ thuộc)

- [ ] Cập nhật `app/atoms/L0_foundation/prompt_text_replace/ATOM.md`. Viết `test_deduplicate_*` trong `tests/atoms/test_L0_prompt_text_replace.py`: với số lần `(find,replace)` bằng `(1,0),(1,1),(3,0),(3,2),(0,2),(0,0)` kiểm `assert old not in text` và `assert text.count(new) == int(bool(n_old or n_new))`. Kiểm 5 ca Review Focus, scope all, chạy lại, thứ tự rule, đích rỗng, disabled và 4 protocol.
- [ ] Kiểm lưu trong `tests/atoms/test_L1_repo_catalog_policy.py` (`assert saved["deduplicate"] is True`) và `tests/atoms/test_L3_outbound_translator.py` (`assert wire.count(new) == 1`). Gate RED rồi GREEN: `python -m pytest -q tests/atoms/test_L0_prompt_text_replace.py tests/atoms/test_L1_repo_catalog_policy.py tests/atoms/test_L3_outbound_translator.py`.
- [ ] Trong `app/atoms/L0_foundation/prompt_text_replace/atom.py`, giữ chữ ký `normalize_prompt_replacements(raw: Any) -> list[dict[str, Any]]` và `apply_prompt_replacements(payload, dst_proto, rules) -> tuple[dict[str, Any], dict[str, int]]`. Kiểm boolean khi có, giữ schema cũ khi thiếu. Dùng lại duyệt block theo protocol; chọn vị trí giữ trên toàn scope trước khi thay, không chia sẻ state giữa request.

### Task 2: B. Hướng dẫn tại ô JSON (sau A)

- [ ] `ui/src/__tests__/screens.test.ts`: `expect(field.getAttribute('hint')).toContain('deduplicate')`, kiểm PATCH giữ cờ. Chạy tại `ui`: `npx vitest run src/__tests__/screens.test.ts -t prompt` thấy thiếu gợi ý.
- [ ] Sửa hint ở `ui/src/screens/screen-providers-dialogs.ts`, nêu rõ mặc định tắt. Chạy lại lệnh trên để thấy PASS.

### Task 3: C. Tích hợp (sau B)

- [ ] Đồng bộ `0.9.44` trong `app/__init__.py`, `pyproject.toml`, `ui/package.json`, `ui/package-lock.json`, `SPEC.md`, `README.md`, `CHANGELOG.md`, `AGENTS.md`, `app/AGENTS.md`, `ui/AGENTS.md`. Ngoại lệ ngân sách số file vì ràng buộc version đồng bộ.
- [ ] Tại `ui` chạy `npx vitest run`, `npm run build`; từ root `python -m pytest -q tests/test_design_spec.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`. Yêu cầu không lỗi, B10 loại vì sửa UI. Soát diff theo hunk, giữ thay đổi có trước.
