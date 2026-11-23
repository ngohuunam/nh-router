# ATOM: L0_foundation/ssrf_net_guard

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_ssrf_net_guard.py
Verified At: 2026-11-22 12:43

## 1. Trách Nhiệm Nguyên Tử
Bảo vệ mọi kết nối HTTP outbound chống SSRF bằng cách chuẩn hóa URL, chặn scheme nguy hiểm, userinfo, và metadata host, rồi ủy quyền kiểm tra IP/allowlist/DNS cho `L0_foundation/ssrf_ip_policy`. Được gọi bởi `L3/upstream_http_executor`, `L4a_cli/cli_catalog`, `L4b_http/http_catalog`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `SAFE_HTTP_FOLLOW_REDIRECTS: bool = False`
  - `OutboundTarget(url, scheme, hostname, port, resolved_ips, is_loopback)`
  - `SsrfBlockedError(ValueError)` với `.reason`, `.code`, `.url`, `.hostname`
  - `is_loopback_host(host: str) -> bool`
  - `inspect_outbound_url(url: str, *, resolve_dns: bool = True, allow_loopback: bool | None = None, allowed_hosts: Iterable[str] | None = None) -> OutboundTarget`
  - `validate_outbound_url(...) -> str`
  - `validate_provider_base_url(..., resolve_dns: bool = False, ...) -> str`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ cho phép scheme `http` / `https`; cấm userinfo (`@`), fragment (`#`), backslash (`\`), control chars, khoảng trắng, `%` trong hostname, cổng ngoài `1..65535`; chuẩn hóa IDNA trước khi bỏ dấu chấm cuối, bắt lỗi `urlsplit`/`hostname`/`port` (`ValueError`) thành `SsrfBlockedError(code="invalid_url")`, chuẩn hóa literal IPv4/IPv6 và fail-closed mọi entry sai định dạng hoặc cổng ngoài `1..65535` trong allowlist.
- Luôn đọc `get_settings()` động khi `allow_loopback is None` hoặc `allowed_hosts is None`.
- Luôn chặn `0.0.0.0/8` (`is_unspecified`), `169.254.0.0/16` / `fe80::/10` (`is_link_local`), `224.0.0.0/4` / `ff00::/8` (`is_multicast`), `is_reserved` (trừ `::1`), và metadata hostnames kể cả khi bật loopback hoặc allowlist.
- Loopback (`127.0.0.0/8`, `::1`, `localhost`, `*.localhost`) chỉ được phép khi `NH_ALLOW_LOOPBACK_UPSTREAM=1` (hoặc aliases) hoặc host/port nằm trong `ALLOWED_LOCAL_UPSTREAM_HOSTS`.
- Private / CGNAT (`100.64.0.0/10`) / non-global IPs chỉ được phép khi host/port nằm trong `allowed_hosts` tường minh.
- `resolve_dns=True` thất bại (`OSError` / kết quả rỗng) hoặc có bất kỳ IP nào vi phạm policy -> ném `SsrfBlockedError` (fail-closed, mã `dns_resolution_failed` / `blocked_ip` / `loopback_disabled`).

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -v tests/atoms/test_L0_ssrf_net_guard.py tests/atoms/test_arch_guard.py`
- Passed: 10/10 (`test_L0_ssrf_net_guard.py`) + 10/10 (`test_arch_guard.py`) = 20/20 PASS (`atom.py` 149` lines)
- Chưa verify: Tích hợp runtime với `L3/upstream_http_executor`, `L4a_cli`, `L4b_http` và `mock_lab` (sẽ kiểm chứng ở các pha sau).
