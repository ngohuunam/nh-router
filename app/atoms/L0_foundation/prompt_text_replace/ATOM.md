# ATOM: L0_foundation/prompt_text_replace

Status: IMPLEMENTED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_prompt_text_replace.py
Verified At: 2026-12-26

## 1. Trách Nhiệm Nguyên Tử
Tìm và thay chuỗi literal trong phần prompt của payload upstream (sau khi dịch protocol), dùng cho `providers.extra.prompt_replacements`. Chỉ dùng standard library.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- `normalize_prompt_replacements(raw) -> list[dict]`: trả rule chuẩn `{id, find, replace, scope, enabled}` và chỉ giữ thêm `deduplicate` khi khai báo (bắt buộc boolean). Lỗi ném `ValueError` có tên field (`prompt_replacements[i].scope ...`). `None` trả `[]`.
- `apply_prompt_replacements(payload, dst_proto, rules) -> (payload_moi, {rule_id: so_lan_thay_hoac_xoa})`: không sửa input; nhánh không khớp giữ nguyên object con (so sánh `is`).

## 3. Bất Biến & Các Trường Hợp Lỗi
- Rule: `find` chuỗi không rỗng ≤ 8192 ký tự, `replace` chuỗi ≤ 32768 (mặc định `""` = xóa), `scope` ∈ `system|all` (mặc định `system`), `enabled` bool (mặc định `true`), `id` ≤ 64 ký tự, không trùng (mặc định `r<n>`). Tối đa 32 rule. Field lạ bị từ chối (không có regex).
- Rule áp dụng tuần tự theo thứ tự khai báo; rule sau thấy kết quả rule trước. So literal phân biệt hoa thường, không nối các block. Khi thiếu `deduplicate` hoặc bằng `false`, thay mọi lần xuất hiện như cũ.
- Với `deduplicate: true`, xét toàn scope của một request theo thứ tự duyệt bên dưới. Giữ nguyên vị trí `replace` đầu tiên đã có, nếu chưa có thì thay `find` đầu tiên. Xóa các lần còn lại của cả hai. Không tự chèn nếu không khớp. Đích rỗng chỉ xóa `find`. Khớp từ trái sang phải, không chồng lấn, ưu tiên chuỗi dài hơn nếu cùng vị trí. Không tính hit cho đích giữ nguyên, có tính cho mỗi bản trùng bị xóa kể cả khi không có `find`.
- `scope=system` sửa: `openai` `messages[role=system|developer]`; `openai_responses` `instructions` + item `type=message` role `system|developer` trong `input`; `anthropic` `system` (chuỗi hoặc block text); `gemini_v1beta` `systemInstruction`/`system_instruction.parts`.
- `scope=all` thêm text của user turn (`role=user`; Gemini `contents` role `user`; Responses `input` dạng chuỗi).
- Không bao giờ sửa: assistant/model turn, tool call/tool result, `function_call_output`, item `reasoning` (`encrypted_content`, summary), part Gemini `thought: true`, part không phải `text`/`input_text` (ảnh, file).
- Part text bị xóa thành rỗng sẽ bị bỏ khỏi list, trừ khi có `cache_control` (giữ breakpoint cache Anthropic). Nếu list rỗng hết thì giữ lại một part text rỗng.

## 4. Kết Quả Kiểm Chứng
- RED: 30 ca thất bại trước khi hỗ trợ `deduplicate` (field lạ, bản sao còn trên wire).
- Command: `python -m pytest -q tests/atoms/test_L0_prompt_text_replace.py tests/atoms/test_L1_repo_catalog_policy.py tests/atoms/test_L3_outbound_translator.py`
- Passed: `100/100` (riêng L0 `41/41`), 2026-12-26; `atom.py` 210 dòng. Guard B1–B9 đạt 9/9; chờ kiểm lại B10 trên cây không có thay đổi UI.
- Chưa verify: upstream thật nhận part text rỗng (`[{"type":"text","text":""}]`) khi một rule xóa sạch system prompt; Anthropic có thể từ chối block text rỗng.
