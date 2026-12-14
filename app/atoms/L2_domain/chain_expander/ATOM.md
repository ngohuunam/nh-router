# ATOM: L2_domain/chain_expander

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_chain_expander.py
Verified At: 2026-12-07

## 1. Trách Nhiệm Nguyên Tử
Mở rộng đệ quy chuỗi template có thứ tự (`leg`, `hook`, `template` lồng nhau), tích lũy ngữ cảnh hook (`ua_mode`, `user_agent`, `headers`) cho các chặng kế tiếp, phát hiện vòng lặp bằng stack đệ quy (`active_path` cho phép Diamond DAG), và cung cấp hàm kiểm tra hợp lệ chuỗi cho `draft_validator`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `ChainHookContext`, `ExpandedChainStep`, `ExpandedChain`, `template_items_of`, `extract_direct_leg_ids`, `extract_sub_template_ids`, `apply_hook_to_context`, `expand_template_chain`, `reorder_steps_for_requested_model`, `format_cand_hook_steps`, `find_template_cycles`, `validate_templates_chains`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `time_lock` and `cache_hit_guard` bind to the next expanded leg only and are consumed even for disabled legs. Pending locks cross subchain boundaries in either direction, accumulate with AND, and survive intervening cumulative UA/header hooks. Binding occurs before requested-model reordering.
- Expansion retains invalid time-lock drafts without raising; validation collects errors and runtime evaluation fails closed.
- Cho phép Diamond DAG (`DiaTop -> DiaA/DiaB -> DiaLeaf`) mở rộng đầy đủ cả hai nhánh.
- Chặn vòng lặp (`A -> A`, `A -> B -> A`, `X -> Y -> Z -> X`) bằng stack đệ quy `active_path` và `find_template_cycles`.
- `apply_hook_to_context` gộp header không phân biệt hoa thường, tước auth/hop-by-hop headers, hook sau ghi đè hook trước.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_chain_expander.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"`
- Passed: `11/11` (`tests/atoms/test_L2_chain_expander.py`), 2026-12-07.
- RED: 3 new expansion regressions raised missing `time_locks`; GREEN: 11/11 cases. Hook policy extracted to `chain_hook_policy`; existing public context/apply exports remain compatible.
