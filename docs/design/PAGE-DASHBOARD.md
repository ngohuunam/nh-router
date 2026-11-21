# PAGE — Dashboard (Tổng quan): bóc tách component

Tài liệu bóc tay trang Dashboard để agent code đúng như mockup + demo. Nguồn đối chiếu:
mockup `01-dashboard/dashboard-v5-light-current.svg` (bản tối cùng cấu trúc), `dashboard-v5-mobile-current.svg`,
`dashboard-live-activity-light-current.svg`; UI-SPEC §9 (responsive), §17 (panel trực tiếp); DESIGN §5; COMPONENTS.md.
Màu/字号 qua `tokens.css` — không hardcode mã màu trong component.

## Khung chung

- Canvas desktop 1200px, lề trang 24px, bề rộng nội dung 1152px, khe giữa các khối 12px.
- Thứ tự DOM từ trên xuống (code đúng thứ tự này): **TopBar → PageHeader → KpiRow → LiveActivityPanel → hàng ChartTile + AttentionTile → hàng 4 BottomTile → BottomNav (chỉ mobile)**.
- Mọi khối dữ liệu chịu cùng một state: khoảng thời gian ở PageHeader + luồng LIVE (SSE).

## 1. TopBar (khung dùng chung mọi trang, cao ~56px)

- Trái: logo tròn màu accent + chữ "NH Router".
- Giữa: nav 5 mục — Dashboard (đang active, nền tint accent) · Routing Studio · Clients · Providers & Keys · Logs. (Mockup v5 đã vẽ đủ 5 mục.)
- Phải: ô "Tìm hoặc ra lệnh… ⌘K" (mở palette lệnh, UI-SPEC §16 + COMPONENTS §AB) · segmented theme Sáng/Tối/Auto · chỉ báo LIVE (chấm xanh + chữ "LIVE").
- Mobile: rút còn logo + LIVE + nút 🔍 (mở ⌘K); nav chuyển xuống BottomNav (mục 7).

## 2. PageHeader

- Trái: tiêu đề "Tổng quan" (20px/700) + dòng phụ "Cập nhật trực tiếp · <ngày hiện tại, có thứ>".
- Phải: **TimeRangeSegmented** [1H | 24H | 7D | 30D], mặc định 24H. Đổi khoảng → toàn bộ KPI, panel, biểu đồ, tile dưới tải lại theo khoảng đó.

## 3. KpiRow — 4 thẻ, thứ tự cố định (mỗi thẻ 279×104, radius 14, gap 12)

Anatomy một thẻ: nhãn 11px in hoa màu muted · số lớn 24px/700 · hai dòng phụ 11px.
**Request và Tokens KHÔNG có thẻ riêng** (chốt 2026-11-20) — số của chúng nằm dạng số nhỏ trong thẻ Cache hit.

1. **CacheHitCard** (thẻ riêng, nền teal tint, chữ teal — luôn đứng đầu):
   nhãn "💾 CACHE HIT 24H" · số lớn: % hit · phụ 1: "cache đọc {tokens} · tiết kiệm {tiền}" · phụ 2: "{số} req · tokens {tổng} · live {TPM} TPM".
2. **CostCard**: nhãn "CHI PHÍ HÔM NAY (THỰC TRẢ)" · số: tiền thực trả · phụ 1: "không cache: {tiền}" · phụ 2: "≈{tiền}/1M tokens · ≈{tiền}/req".
3. **ErrorCard** (nền đỏ tint, chữ đỏ): nhãn "LỖI 24H" · số: tổng lỗi · phụ 1: "5xx {n} · 4xx {n} · timeout {n}" · phụ 2: "cổng chặn {n} (không tính lỗi)".
4. **TurnCostCard**: nhãn "CHI PHÍ / LƯỢT PROMPT" · số: tiền TB mỗi lượt · phụ 1: "{n} lượt · TB {n} req/lượt" · phụ 2: "lượt đắt nhất {tiền}".

Mobile: lưới 2×2 (Cache+Chi phí hàng 1, Lỗi+Lượt hàng 2), mỗi thẻ rút còn 1 dòng phụ.

## 4. LiveActivityPanel (UI-SPEC §17) — ngay dưới KpiRow, toàn bề rộng

- Header: "Hoạt động trực tiếp" + badge LIVE · bên phải: nút "❚❚ Dừng" và link "Mở Logs →".
- **Cột trái (~2/3) "REQUEST MỚI NHẤT"** — tối đa 8 dòng, mỗi dòng gồm:
  giờ HH:MM:SS · badge loại request (màu §4 UI-SPEC, luôn có chữ) · tên client · đường đi rút gọn (leg đầu, dấu ✕ kèm lớp lỗi / ⛔ khi bị cổng chặn, leg cuối) · badge kết quả · độ trễ · đoạn token "vào · cache · ra · Cache%" · thẻ "⚡ cache" khi có cache hit · chi phí.
  Quy tắc màu lỗi giống hệt Logs: chỉ request lỗi cuối mới tô đỏ + badge lỗi; failover cứu được = badge 200, dấu ✕ chỉ nằm trong đường đi; 4xx = badge xám + ghi chú "lỗi phía client", không tính lỗi router.
- **Cột phải (~1/3) "LƯỢT PROMPT MỚI NHẤT"** — tối đa 5 dòng, mỗi dòng 2 hàng:
  hàng 1: "{client} · Lượt {n}" + trạng thái (đang chạy = chấm LIVE / "Xong"); hàng 2: "{n} request · {tokens} tokens ·" + **chi phí lượt in đậm**.
- Hành vi: SSE đẩy mục mới lên đầu (tắt hiệu ứng khi `prefers-reduced-motion`); nút Dừng đóng băng danh sách và đếm số mục đang chờ; mất SSE quá 15 giây → badge cảnh báo kèm mốc thời gian của dữ liệu cuối; bấm một dòng → mở Logs ở view tương ứng (request/lượt).
- Lưu ý triển khai: mockup v5 (21/11/2026) đã vẽ đúng panel §17 ở vị trí này và bỏ khối tĩnh "Hoạt động gần đây" ở cuối trang — khối đó là của v4 (đã superseded), **không code theo v4**.

## 5. Hàng biểu đồ + cảnh báo (cùng hàng, cao 330)

### 5a. ChartTile (700×330, bên trái)

- TabBar: [Tổng hợp | Chi phí & Cache | Request & Lỗi | Tokens] + ghi chú mờ bên phải "2 panel chung trục thời gian".
- Thân: 2 panel xếp dọc, **chung trục thời gian** (mốc 00:00 · 12:00 · 24:00 ở đáy):
  - Panel trên "REQUEST & LỖI": chú giải — đường liền accent = req/phút; đường đứt đỏ = lỗi % (kèm p95). Dòng tóm tắt bên phải: "5xx {n} · 4xx {n} · timeout {n} · cổng chặn {n} (không tính lỗi)". Tooltip tại điểm: "{giờ} · {n} req/phút" / "lỗi {x}% · trong đó 5xx {n} req".
  - Panel dưới "CHI PHÍ & CACHE": chú giải — liền = thực trả; đứt xám = không cache; chấm teal = cache hit %. Dòng bên phải: "Tokens: In {n} · Out {n} · Cache read {n} · write {n}".
- Tab "Tổng hợp" = cả hai panel như trên; các tab còn lại phóng to phần tương ứng.

### 5b. AttentionTile "Cần chú ý" (436×330, bên phải)

Danh sách **AlertItem** (400×62, radius 12, nền tint theo mức độ): icon · tiêu đề đậm · dòng mô tả · hành động tuỳ loại. Bốn loại cảnh báo:

1. Đỏ — lỗi 5xx tăng vọt ở một leg: mô tả hướng failover đã gánh + link xem log của leg.
2. Teal — cache hit của một leg tụt bất thường: kèm ước lượng chi phí tăng + nghi vấn nguyên nhân (vd client đổi system prompt).
3. Vàng — ví provider / key sắp cạn: số dư còn lại + ước tính thời gian tới khi hết.
4. Xanh dương — agent vừa commit cấu hình: kèm hai hành động "Xem diff · Hoàn tác nếu cần".

## 6. Hàng BottomTile (4 tile, mỗi tile 279×176)

1. **ClientTile "Theo client"**: 4 hàng thanh tỉ trọng — tên client · thanh % · số % (mẫu: Claude Code 62% · Cline 21% · Hermes 9% · Khác 8%).
2. **TypeTile "Theo dây"**: 4 hàng theo loại request — badge loại (§4 UI-SPEC) + % lưu lượng · "✓ {tỉ lệ thành công}" · "💾 {cache %}" (loại không có cache thì "—").
3. **ProviderTile "Theo provider · số dư ví"**: mỗi provider một khối — tên + "● active" · thanh số dư · dòng "chi phí {tiền} · ví còn {tiền}"; provider sắp cạn hiện thành dòng cảnh báo vàng riêng ở cuối tile.
4. **TopLegTile "Top leg"**: bảng mini cột LEG | REQ | LỖI | CACHE, 3 hàng leg (cache tụt có mũi tên ↓ đỏ); chân tile là link "Mở trong Routing Studio →".

## 7. Mobile (<640px)

- Thứ tự: TopBar rút gọn → PageHeader (tiêu đề + chọn khoảng cùng hàng) → KpiRow 2×2 → LiveActivityPanel (chồng dọc: Request mới nhất trên, Lượt prompt dưới — UI-SPEC §17) → ChartTile (tab hiện 3 mục đầu, hai panel giữ nguyên) → AttentionTile (mockup chỉ hiện 2 cảnh báo đầu) → **chỉ ProviderTile** trong hàng tile dưới (ba tile còn lại bỏ ở mobile) → **BottomNav** 4 mục: Dashboard · Studio · Providers · Logs.
- Trên ChartTile ở mobile có thêm dòng ghi chú: Routing Studio trên mobile là chế độ xem (xem dây, tạm dừng leg, duyệt commit) — kéo thả sắp xếp làm trên máy tính.
- Tablet (640–1023px): KPI 2–3 thẻ/hàng, lưới nội dung 2 cột (UI-SPEC §9).

## Quy ước dữ liệu (agent code phải giữ)

- Định dạng số: tiền kiểu vi-VN có chấm ngăn nghìn + "đ" (412.600đ); tokens rút gọn (19,7M · 48,2k); phần trăm dùng phẩy thập phân (43,6%).
- Mọi con số trên trang (KPI, tile, panel) phải **khớp với Logs và Clients** ở cùng khoảng thời gian — một nguồn dữ liệu duy nhất.
- Trạng thái không bao giờ chỉ bằng màu: badge luôn có chữ, lỗi luôn có icon/chữ đi kèm (quy tắc UI-SPEC).
