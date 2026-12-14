# INV-20261214-011 — DSH bị chặn khi tiếp tục

## 1. Tóm tắt kết luận

Ngày 14/12/2026, 15:54:59–16:02:11 UTC (22:54:59–23:02:11 UTC+7), `cli-dsh` r107 gặp 10 lỗi 400 `replay_blocked` trước khi gửi. Router báo phiên bản 0.8.14 khi kiểm tra. RL 46186 thuộc `turn_16_6613c4a2`.

## 2. Lệnh kiểm chứng

```powershell
C:\Python314\python.exe -m app.cli --json logs trace req-cd30121fd6d6450db5af75ab66e283bf --full
```

```sql
SELECT id,leg_id,status_code,cached_tokens,input_tokens,substr(prefix_hash,1,8),latency_ms,substr(provider_request_id,1,8) FROM request_logs WHERE session_id=(SELECT session_id FROM request_logs WHERE id=46186) AND id<=46208 ORDER BY id DESC LIMIT 20;
```

## 3. Chuỗi lân cận

9 lượt XING-8 trước lỗi đạt 200, RL 46141 dùng cache 186624/232040, 31181 ms, mã nhà cung cấp bắt đầu `c9f9b7ec`. 10 lượt lỗi RL 46157–46208 giữ tiền tố `5981b83c`, 91–2690 ms, không có ID upstream, token 0/0. 10 lượt XING-8 khác RL 46165–46196 đạt 200. RL 46186 có 8 sự kiện INFO, 0 attempts, 16 reasoning, 101 call và 101 output.

## 4. Cơ chế

`ReplayRoute.context` gọi `compatible_payload`. `_history` đòi phản hồi assistant hoặc call sau summary dù người dùng đã gửi tiếp. Cả bốn tuyến XING-8, KEYRUO-1, td-2 và FAN-5 cùng bị chặn. SDK pi-ai có thể phát riêng reasoning. Log không lưu thứ tự chi tiết của summary.

## 5. Nhận định SAI → Sự thật ĐÚNG

Đổi tuyến sẽ hết lỗi → cùng lịch sử bị từ chối trước khi gửi ở mọi tuyến đã xét.

## 6. Phán quyết và hành động

`ROUTER_OR_BRIDGE_BUG` cho nhánh tái hiện được. Làm ngay trong `responses_replay` và `replay_route` cho phép DSH tiếp tục sau summary hợp lệ với user kế tiếp hoặc kết quả công cụ cuối đầy đủ. Tùy chọn thêm mã phân biệt vị trí lỗi nếu còn tái diễn. Giữ nguyên kiểm tra issuer, khóa cache và ghép cặp. Bản sao độc lập có thể mất cache. Cả hai chế độ tap đều chưa vào SSE, shield hay observer ở điểm lỗi.

## 7. Điều kiện dừng

Mở lại nếu 0.8.15 còn chặn phiên hoặc mất nội dung hiển thị. Không nới kiểm tra summary lạ.

## 8. Chưa làm / Chưa verify

Chưa gửi lại phiên thật. Chưa xác định chính xác dạng summary của ảnh từ metadata.

## 9. Kiểm chứng ngoại tuyến

`python -m pytest -q tests/atoms/test_L3_replay_route.py tests/atoms/test_L3_responses_replay.py tests/atoms/test_L3_issuer_fence.py` đạt 120 ca. Ba ca chuyển tuyến lỗi trước vá. Bộ mới kiểm tra cả khi khôi phục trước lần gửi đầu tiên.
