---
name: request-investigation
description: "Quy trình điều tra chuyên sâu request_id (req-...), cảnh báo protocol-bridge (stream_drift/wire_trace), sụt Prompt Cache, hoặc lỗi 4xx/5xx/499 trong nh-router và lưu trữ hồ sơ tra cứu ngược."
---

# `request-investigation` — Skill Tác Chiến Điều Tra Request & Lưu Trữ Tiền Lệ

> **Nguồn sự thật đầy đủ (Quy tắc, Quy trình 7 bước, Bản đồ Liên-Repo, Ma trận Phán quyết & Khuôn mẫu Hồ sơ):**
> - Chỉ mục tra cứu ngược: [`d:\Code\nh-router\docs\investigations\INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md)
> - Cẩm nang & Quy trình chuẩn: [`d:\Code\nh-router\docs\investigations\INVESTIGATION-GUIDE.md`](file:///d:/Code/nh-router/docs/investigations/INVESTIGATION-GUIDE.md)
> *(Theo `GLOBAL-RULES.md` §2.3, skill này chỉ giữ playbook tác chiến nhanh và trỏ về `docs/investigations/` để tránh trùng lặp lệch bản.)*

> **Bản đầy đủ tự chứa (khuyến nghị cho AI Agent trong DSH):** [`d:\Code\nh-router\.dsh\skills\nh-router-investigate\SKILL.md`](file:///d:/Code/nh-router/.dsh/skills/nh-router-investigate/SKILL.md) — toàn bộ `P1`–`P7`, `IR-01`..`IR-05`, ma trận 5 nhánh, lệnh `nhctl`/SQLite copy-paste, khuôn mẫu hồ sơ 9 mục, cộng phần `0.8.x` về session continuity & buffered stream recovery và script read-only `scripts/inv_query.py`.

---

## 1. Khi nào BẮT BUỘC kích hoạt Skill này

Kích hoạt ngay từ lượt đầu tiên khi người dùng gửi:
- Mã `req-...` (bao gồm cả chuỗi dính badge khi copy từ Web UI như `TXTreq-...`, `VISreq-...`, `IMGreq-...`, `VIDreq-...`), `RL <id>`, hoặc `trc-...`.
- Câu hỏi về cảnh báo `⚠ Wire`, `sse_unknown_event_type`, `stream_drift`, `NH_WIRE_ANOMALY`, sụt tỷ lệ Prompt Cache, `499 client_disconnected`, `400`/`403`/`405`/`429`/`5xx`, hoặc sự cố bất thường trên log live.

---

## 2. 5 Điều Cấm & Quy Tắc Cốt Lõi (`IR-01`..`IR-05`)

1. **`IR-01` — Cấm Ignore Mù Quáng:** Không bao giờ đề xuất thêm event/warning vào danh sách bỏ qua chỉ vì thấy `200 OK` + `NH_WIRE_TRACE ok = true` trên 1 request đơn lẻ.
2. **`IR-02` — Bắt Buộc So Chuỗi Lân Cận:** Phải đối chiếu tối thiểu `±5..10` requests cùng `session_id` và `leg_id` (đo `cached_tokens / input_tokens`, `prefix_hash`, `latency_ms`, `provider_request_id`, timeline SSE).
3. **`IR-03` — Kiểm Tra Cả `tap_mode = False` Lẫn `tap_mode = True`:** Luôn kiểm tra xem frame lạ đang bị `StreamEmitter` lọc sạch hay sẽ đi thẳng xuống Coding Client qua `tap_passthrough` (`BaseStreamTranslator.feed_sse_line`), có chạm `PreCommitSseShield` hoặc chuỗi `sequence_number` không.
   - **Ranh giới quan sát:** Wire trace `client_res` là output tại translator; router có thể giữ/thay terminal hoặc bỏ buffered attempt trước khi gửi client. Cần capture downstream/receipt SDK và xác nhận mode/alias map thực tế; xem [ghi chú translator tại `P4`](../../docs/investigations/INVESTIGATION-GUIDE.md#p4-truy-vết-mã-nguồn-liên-repo-nh-router--protocol-bridge) và [STREAM-RECOVERY](../../docs/backend/STREAM-RECOVERY.md), không suy khả năng client retry từ trace.
4. **`IR-04` — Chỉ Đọc & Zero-Secret:** Mở SQLite qua `file:<db_path>?mode=ro` (`uri=True`) hoặc `nhctl --json logs ...`; cấm ghi DB live; cấm giải mã secret.
5. **`IR-05` — Tra Ngược Trước, Lưu Hồ Sơ Sau:** Luôn tìm tiền lệ trong `INDEX.md` trước và lưu hồ sơ mới vào `docs/investigations/cases/INV-YYYYMMDD-NNN-<slug>.md` khi kết thúc phiên có kết luận mới.

---

## 3. Cụm 3 Lệnh Đầu Tiên Bắt Buộc Chạy Song Song (Lượt 1)

Thay `<req-id>` bằng `req-[0-9a-f]{32}` đã tách sạch tiền tố badge UI (`TXT`/`VIS`/`IMG`/`VID`):

```powershell
cd d:\Code\nh-router
# 1. Tra ngược tiền lệ trong kho hồ sơ & SPEC.md
Select-String -Path "d:\Code\nh-router\docs\investigations\**\*.md","d:\Code\nh-router\SPEC.md" -Pattern "<req-id>"

# 2. Lấy trace đầy đủ + diagnostic_events của request
C:\Python314\python.exe -m app.cli --json logs trace <req-id>
C:\Python314\python.exe -m app.cli --json logs diagnostics --request-id <req-id>
```

Ngay sau khi lấy được `session_id` và `event_code` từ kết quả trên, chạy tiếp truy vấn chuỗi session & tần suất toàn DB trong [`INVESTIGATION-GUIDE.md` §2 (`P3`)](file:///d:/Code/nh-router/docs/investigations/INVESTIGATION-GUIDE.md).

---

## 4. Nghĩa Vụ Khi Kết Thúc Phiên Điều Tra

1. **Bắt buộc đề xuất hướng xử lý / giải pháp cụ thể ngay sau khi phân tích** (trong cả Mục `## 6` của hồ sơ `INV-*` lẫn câu trả lời cho người dùng):
   - Phân nhóm rõ: **Khuyến nghị làm ngay** / **Tùy chọn tối ưu** / **Giữ nguyên theo thiết kế (kèm lý do)**.
   - Chỉ rõ file mã nguồn hoặc cấu hình (`nhctl` / `protocol_capabilities` / `protocol-bridge`) cần chạm tới.
   - Đánh giá tác động lên **Cache-Safe Priority #1** (`AGENTS.md` §0.1) và cả **`tap_mode = False/True`** (`IR-03`), nêu rõ **phương án khuyến nghị** để người dùng duyệt triển khai ngay.
2. Nếu phiên tạo ra phân tích nguyên nhân/kết luận mới:
   - Lưu hồ sơ đủ 9 mục chuẩn tại `d:\Code\nh-router\docs\investigations\cases\INV-YYYYMMDD-NNN-<slug>.md` (bắt buộc có `Nhận định SAI`, `Điều kiện dừng`, và `Chưa làm / Chưa verify`).
   - Cập nhật bảng tra cứu trong [`INDEX.md`](file:///d:/Code/nh-router/docs/investigations/INDEX.md) (và [`SPEC.md`](file:///d:/Code/nh-router/SPEC.md) §4 nếu có tác động kiến trúc/bug).
3. Chạy kiểm chứng đặc tả trước khi báo cáo:

```powershell
C:\Python314\python.exe -m pytest -v tests/test_design_spec.py
```
