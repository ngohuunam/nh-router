# Tái hiện thời gian chờ trước SSE và vòng lặp relay

Ngày 13/12/2026, [bộ kiểm thử ngoại tuyến](../../tests/integration/test_continuity_incident.py) tái hiện [INV-20261213-002](../investigations/cases/INV-20261213-002-xing-preheader-timeout-loop.md) trên cây làm việc 0.7.16. Với cùng chuỗi lỗi, bản tích hợp 0.8.0 dùng profile bên dưới chuyển sang `td-2` ở giây 160 và hoàn tất ở giây 233, sớm hơn 104 giây mô phỏng. Cả live và buffered đều còn 52 giây so với hạn nội dung đầu tiên.

## Cách chạy lại

Chạy từ thư mục gốc của repo. Test tự đặt `NH_SESSION_CONTINUITY` trong tiến trình pytest, dùng SQLite trong `tmp_path` và định tuyến `openai_responses` qua `bridge_proxy_request` với `httpx.MockTransport`.

```powershell
C:\Python314\python.exe -m pytest -q tests/integration/test_continuity_incident.py --tb=short
```

```json
{"default":{"client_idle_timeout_s":300,"first_content_deadline_s":285,"transport_margin_s":15,"independent_provider_reserve_s":75}}
```

Ba leg XING dùng chung provider. Sau hai HTTP 400 `upstream_error` trên XING-8 kéo dài 94 và 66 giây, còn 125 giây đến hạn. Trừ 75 giây dành cho provider độc lập, relay chỉ còn 50 giây. Cả hai lần gọi trước đều lâu hơn 50 giây. Router bỏ qua XING-1 và XING-2, ghi `NH_REQUEST_DEADLINE_PRESSURE` với `provider_reserve` cho từng leg và `NH_PROVIDER_FAILOVER_SELECTED` khi đổi provider. Mốc chuyển muộn nhất là giây 210.

## So sánh trước và sau

| Chỉ số | 0.7.16 trước tích hợp | 0.8.0 với profile kiểm thử |
|---|---|---|
| XING-8 | Gọi lúc 0 và 94 giây | Gọi lúc 0 và 94 giây, giữ nguyên leg, credential, URL, headers và body |
| XING-1 | Gọi lúc 160 và 213 giây, mất 53 và 52 giây | Bỏ qua |
| XING-2 | Gọi lúc 265 giây, mất 72 giây | Bỏ qua |
| `td-2` | Chưa tới lượt | Gọi lúc 160 giây, mất 73 giây |
| Lần đầu có nội dung và completion trong fixture | 337 giây, vượt mốc idle 300 giây | 233 giây, một `response.completed` |
| Số lần gọi upstream | 5 | 3 |

**RED.** Trước tích hợp, test chính thất bại khi đợi `td-2` tại giây 160 nhưng nhận XING-1, XING-1 rồi XING-2. Router giữ bốn cảnh báo `recovery_unmatched_400`. Lần chạy đầu có 7 ca lỗi và 2 ca đạt. Trong đó hai ca loop live dùng nhầm `type=upstream_error`, gây retry thêm. Đã sửa fixture sang `type=invalid_request_error` kèm `code=request_loop_detected` trước nghiệm thu. Cột trước tích hợp chỉ dùng số đo ca chính. Đối chứng `enabled=false` trên 0.8.0 tái hiện độc lập đủ năm lần gọi và mốc 337 giây.

**GREEN.** 16/16 ca đạt trong 15,45 giây. Chạy lại sau khi tích hợp ghi nhận hết hạn trước byte đầu tiên, 16/16 ca đạt trong 32,96 giây. SQLite ghi đúng một `request_logs` mỗi ca, có `prefix_hash` và loại `VISION`. Test kiểm tra ảnh trong lịch sử tool, `max_output_tokens` và `prompt_cache_key` trên từng lần gửi. Khi thành công, SQLite ghi 100 input token, gồm 80 cached token theo usage giả lập. Mỗi stream đóng một lần và không còn slot bị giữ.

## Tám probe và các trường hợp chặn

Mỗi dòng sau chạy hai lần. Một lần tap không alias và một lần replay với hàm `web_search` đổi thành `pb_alias_web_search` ở upstream. Test quan sát translator thật của lần thành công. HTTP 400 đến trước SSE. Buffered dùng `max_retries=2`, `max_duration_s=300` riêng cho test, đủ cho hai lần thử và một fallback.

| HTTP 400 | Mode | Kết quả cũ theo hồ sơ §6 | Kết quả kiểm chứng 0.8.0 |
|---|---|---|---|
| `upstream_error` | live | Hai lần sticky rồi fallback 200 | Hai lần sticky rồi fallback 200 |
| `upstream_error` | buffered | Dừng 400 lần đầu | Hai lần sticky rồi fallback 200 |
| `request_loop_detected` | live | Dừng 400 lần đầu | Bỏ relay sau một lần, fallback 200 |
| `request_loop_detected` | buffered | Dừng 400 lần đầu | Bỏ relay sau một lần, fallback 200 |

- Khi `td-2` bị chặn VISION, router ghi `gate_blocked`, chuyển sang `FAN-5` tại giây 160 và hoàn tất tại giây 225 trong cả hai mode.
- Khi không có provider độc lập hoặc cả hai đều bị chặn, router giữ toàn bộ 285 giây cho relay. Ca biên giả lập XING-2 nhận headers sau đúng 20 giây còn lại. Router trả 504 trước nội dung, ghi `NH_REQUEST_DEADLINE_EXHAUSTED` với `cancellation_source=router_deadline`, không ghi sidecar.
- Khi relay báo loop và tuyến độc lập bị chặn, router chỉ gọi XING-8 một lần, trả 502 có `request_loop_detected`, không gửi SSE và không ghi sidecar.

## Giới hạn bằng chứng

Đồng hồ `session_continuity.atom.monotonic` tiến theo kịch bản mỗi lần gọi. Sau headers thành công, mọi frame đến cùng thời điểm mô phỏng. Mốc 337 giây làm tròn thời lượng từng attempt của ca 337,663 giây. Fixture đọc đến completion và không mô phỏng khách ngắt kết nối 499. Ca biên 285 giây đo quyết định khi nhận headers đúng hạn, không đo độ trễ hủy socket thật. Các leg đều dùng cùng model giả lập và dữ liệu tổng hợp. Kết quả chưa xác nhận khả năng đổi model, độ trễ thật, tỷ lệ cache thực tế, hành vi retry của Harness hoặc rollout. Không gọi provider, mở DB live hay thay cấu hình tiến trình phục vụ.
