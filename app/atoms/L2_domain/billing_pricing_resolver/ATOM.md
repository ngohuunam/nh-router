# ATOM: L2_domain/billing_pricing_resolver

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_billing_pricing_resolver.py
Verified At: 2026-11-24 11:12

## 1. Trách Nhiệm Nguyên Tử
Định nghĩa kiểu dữ liệu chi phí (`BillableTokens`, `ResolvedPricing`, `AttemptCost`, `RequestCostSummary`), trích xuất token inclusive `RC12` (`extract_billable_tokens`), quy đổi tỷ giá ngoại tệ/VND (`resolve_leg_pricing`), và chọn hệ số nhân khung giờ (`_resolve_multiplier`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `CNY_TO_USD_RATE`, `VALID_CURRENCIES`, `BILLING_CERTAINTIES`, `BillingCertainty`, `BillableTokens`, `ResolvedPricing`, `AttemptCost`, `RequestCostSummary`, `_nn_int`, `_fin_float`, `_resolve_multiplier`, `extract_billable_tokens`, `resolve_leg_pricing`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- `RC12`: `total_tokens = input_tokens + output_tokens`; `uncached_input_tokens = max(0, inp - cached - cache_write)`.
- Hỗ trợ `USD`, `VND`, `CNY`, `CREDIT`, fallback tỷ giá động từ `get_settings().default_usd_to_vnd`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L2_billing_pricing_resolver.py`
- Passed: `3/3` (`test_L2_billing_pricing_resolver.py`) (`atom.py` `229` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
