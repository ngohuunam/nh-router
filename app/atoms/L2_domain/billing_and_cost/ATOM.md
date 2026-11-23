# ATOM: L2_domain/billing_and_cost

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_billing_and_cost.py
Verified At: 2026-11-23 05:42

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa bộ đếm token theo chuẩn **inclusive `RC12`** (duck-typing `CanonicalUsage` không import `protocol_bridge`), phân giải đơn giá đa tiền tệ (`USD`/`VND`/`CNY`/`CREDIT`, cả `*_per_1m` lẫn `*_per_1m_vnd`), áp dụng `price_modifier` từ `time_windows`/`GateResult`, tính `cost_vnd` / `official_cost_vnd` / `saved_vnd` / `billing_certainty` ở cấp attempt và tổng hợp cấp request tương thích 100% với `repo_logs_metrics.record_request_log()`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
Xuất khẩu tường minh trong `__init__.py` (`__all__`):
- **Constants / Types:** `CNY_TO_USD_RATE = 0.149925`, `VALID_CURRENCIES`, `BILLING_CERTAINTIES`, `BillingCertainty = Literal["exact", "estimated", "unbilled"]`
- **Dataclasses (`frozen=True, slots=True`):**
  - `BillableTokens(input_tokens, uncached_input_tokens, cached_tokens, cached_tokens_reported, cache_write_tokens, tool_use_prompt_tokens, output_tokens, text_output_tokens, reasoning_tokens, total_tokens)`
  - `ResolvedPricing(currency, vnd_per_usd, fx_to_vnd, billing_mode, input_per_1m_vnd, cached_per_1m_vnd, cache_write_per_1m_vnd, output_per_1m_vnd, official_input_per_1m_vnd, official_output_per_1m_vnd, per_request_vnd, has_per_request, has_explicit_cached_rate)`
  - `AttemptCost(tokens, cost_vnd, official_cost_vnd, saved_vnd, applied_pricing, applied_pricing_json, billing_certainty, is_off_peak, peak_multiplier, attempt_kind="upstream_call")` với `.to_attempt_fields()`
  - `RequestCostSummary(input_tokens, cached_tokens, cache_write_tokens, reasoning_tokens, output_tokens, total_tokens, cost_vnd, official_cost_vnd, saved_vnd, is_off_peak, peak_multiplier, billing_certainty)` với `.to_log_fields()`
- **Functions:**
  - `extract_billable_tokens(usage: Any) -> BillableTokens`
  - `resolve_leg_pricing(pricing=None, *, leg=None, provider=None, billing_mode=None, usd_to_vnd=None) -> ResolvedPricing`
  - `compute_attempt_cost(usage=None, *, pricing=None, leg=None, provider=None, billing_mode=None, price_modifier=None, gate_result=None, at_utc=None, attempt_kind="upstream_call", status_code=200, usage_estimated=False, usd_to_vnd=None) -> AttemptCost`
  - `aggregate_request_cost(attempts: Sequence[AttemptCost | Mapping[str, Any]]) -> RequestCostSummary`

## 3. Bất Biến & Đối Soát Thiết Kế (`Reconciliations`)
1. **RC12 Inclusive Token Math:** `total_tokens = input_tokens + output_tokens` (tuyệt đối không cộng chồng `cached_tokens` hay `cache_write_tokens`); `uncached_input_tokens = max(0, input_tokens - (cached_tokens if cached_tokens is not None else 0) - cache_write_tokens)`; bảo toàn `cached_tokens = 0` (`cached_tokens_reported=True`) khác `None` (`cached_tokens_reported=False`).
2. **Đối soát `official_cost_vnd` & `price_modifier`:** `official_cost_vnd` giữ nguyên đơn giá gốc `1.0x` không cache (`OPERATIONS.md:55` & `repo_logs_metrics.no_cache_cost_vnd = cost + saved`), còn `cost_vnd` nhân `peak_multiplier` (`(token_cost_vnd + per_request_vnd) * peak_multiplier`); `saved_vnd = max(0.0, official_cost_vnd - cost_vnd)`. Khớp đồng thời E2E peak `2.0x` (`1016.0`, `184.912`) và off-peak `0.5x`.
3. **Đối soát `billing_certainty` khi `pricing={}`:** `gate_blocked`, attempt lỗi không có token (`status_code >= 400` và `usage is None` hoặc `total_tokens == 0`), hoặc `pricing={}` (không có giá token và `per_request_vnd == 0`) → `"unbilled"` (`0.0`). Giá trị `0.0` tường minh (`{"input_per_1m": 0.0, "output_per_1m": 0.0}`) → `"exact"`. `usage_estimated=True` hoặc thiếu đơn giá cho chiều token `> 0` → `"estimated"`.
4. **Strict `B4` DAG:** Không import `protocol_bridge`, `L3`, `L4a_cli`, `L4b_http`, `app.main`; `atom.py <= 127` lines; `Tx: none`.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -v tests/atoms/test_L2_billing_and_cost.py tests/atoms/test_arch_guard.py`
- Passed: 8/8 (`test_L2_billing_and_cost.py`) + 10/10 (`test_arch_guard.py`) = 18/18 PASS (`atom.py` = 127 dòng)
- Chưa verify: Tích hợp runtime với `L3_protocol_bridge/stream_and_response_bridge` và `upstream_http_executor` (kiểm chứng ở Pha 4B/6).
