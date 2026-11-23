# ATOM: L0_foundation/ssrf_ip_policy

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_ssrf_ip_policy.py
Verified At: 2026-11-23 06:15

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa hostname/IDNA, phân tích IPv4/IPv6 literal (bao gồm IPv4-mapped IPv6 và `inet_aton`), kiểm tra allowlist host/port, áp đặt chính sách IP an toàn (chặn private, loopback, link-local, CGNAT `100.64.0.0/10`, multicast, reserved, unspecified), phân giải DNS qua `socket.getaddrinfo`, và cung cấp `is_loopback_host` + `SsrfBlockedError`. Được gọi bởi `L0_foundation/ssrf_net_guard`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `IPAddr`, `SsrfBlockedError(ValueError)`
  - `_unwrap_ip`, `_parse_ip_literal`, `_normalize_host`, `_parse_allowlist`, `_is_allowlisted`, `_check_ip_policy`, `_resolve_host_ips`
  - `is_loopback_host(host: str) -> bool`

## 3. Bất Biến & Các Trường Hợp Lỗi
- Luôn chặn `0.0.0.0/8` (`is_unspecified`), `169.254.0.0/16` / `fe80::/10` (`is_link_local`), `224.0.0.0/4` / `ff00::/8` (`is_multicast`), `is_reserved` kể cả khi có allowlist hoặc `allow_loopback=True`.
- Allowlist entry sai định dạng hoặc cổng ngoài `1..65535` bị bỏ qua (fail-closed).
- DNS rỗng hoặc lỗi `OSError` / IP không hợp lệ đều ném `SsrfBlockedError(code="dns_resolution_failed")`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L0_ssrf_ip_policy.py`
- Passed: `2/2` (`test_L0_ssrf_ip_policy.py`) + `10/10` (`test_arch_guard.py`) (`atom.py` 209` lines)
- Chưa verify: Chạy kèm `test_arch_guard.py` sau khi Worker 2B/2C hoàn tất.
