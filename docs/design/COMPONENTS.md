# COMPONENTS — Component dùng chung NH Router

Đặc tả số đo cho các component dùng ở mọi trang. Màu/font lấy từ `UI-SPEC.md` + `tokens.css` —
file này chỉ quy định kích thước, trạng thái và hành vi của từng component.

## A. Nút bấm (Button)
- Chiều cao: **32px** (bản nhỏ 28px), bo góc **8px**, padding ngang 14px, chữ **13/600** (nhỏ: 12/600).
- Icon Lucide 16px đi trước chữ, cách chữ 6px. **Không dùng emoji làm icon trong bản thật** (mockup chỉ là placeholder).
- Biến thể: Primary (nền `--accent`, chữ trắng) · Secondary (nền surface, viền `#cbd5e1`) · Ghost (không nền, chữ accent) · Danger (nền `--error`, chữ trắng) · Secondary-danger (viền xám, chữ `--error-strong`) cho hành động như Hoàn tác.
- Trạng thái: hover = accent đậm hơn 1 nấc (`#1d4ed8`); focus = vòng accent 3px opacity 25% + viền accent; disabled = nền `#e2e8f0`, chữ `--faint`, không nhận click.
- Mỗi màn hình chỉ có **một** nút Primary. Hành động phá hủy phải qua dialog xác nhận (mục H).

## B. Badge & trạng thái
- Pill cao **22px**, bo 11px, chữ **11/600**, chấm trạng thái 6px (r=3) hoặc icon 11px đi trước chữ.
- Họ màu theo ngữ nghĩa của UI-SPEC: success / error / warning / cache / info / neutral (nền tint nhạt, chữ đậm cùng họ).
- Badge loại dây dùng bảng màu chain riêng (UI-SPEC §4).
- Trạng thái luôn là **chấm/icon + chữ**, không bao giờ chỉ màu.
- Badge đếm ngược (cooldown 42s) tự cập nhật theo giây, hết giờ tự chuyển về Active.
- **Pill "bắt buộc"**: biến thể nhỏ của badge (cao 18px, họ error, chữ "bắt buộc") đặt cạnh nhãn trường/slot bắt buộc — ví dụ nhãn Template cho TEXT_TOOL trong dialog Thêm client và đầu cột TEXT_TOOL ở trang Clients. Luôn đi kèm hint giải thích vì sao bắt buộc.

## C. Form
- Nhãn: **12/600**, nằm trên ô, cách ô 8px. Ô nhập: cao **36px**, bo **8px**, viền `#cbd5e1`, chữ 13.
- Gợi ý (hint): 11px `--faint`, dưới ô 6px. Lỗi: hiện **ngay dưới ô** (không dùng toast cho lỗi form), viền `--error` + chữ lỗi 11px `--error`; dùng `:user-invalid` để chỉ báo sau khi người dùng đã chạm vào ô.
- Focus: viền `--accent` + vòng mờ 3px (accent, opacity 20%).
- Select dùng cùng chiều cao/viền với input, chevron ▾ bên phải màu `--muted`.
- Switch: dùng `accent-color` gốc; kích thước hiển thị 40×22, núm 16–18px.
- Checkbox/radio: `accent-color: var(--accent)`.

## D. Điều khiển đặc thù của router
- **Segmented Allow/Block** (cổng thuộc tính): khung cao **28px** nền `--surface-muted` bo 8; mỗi nửa ~63px bo 6. Mục đang chọn phải **nhìn phát biết ngay, không dựa vào màu đơn thuần**: Allow = nền `--success` đặc, chữ trắng **đậm**, thêm dấu **✓** trước chữ; Block = nền `--error` đặc, chữ trắng đậm, thêm dấu **✕** trước chữ. Mục không chọn = nền surface, viền, chữ `--muted` mảnh. Tuyệt đối không dùng nền tint nhạt cho trạng thái chọn (khó phân biệt — lỗi đã gặp ở bản demo). Kèm nhãn phụ bên phải: "đang chặn (khác mặc định)" / "mặc định từ catalog" để phân biệt giá trị kế thừa và giá trị ghi đè.
- **Tab pill**: cao 24px bo 12; chọn = nền accent chữ trắng 600; chưa chọn = nền `--surface-muted` chữ `--muted`.
- **Segmented khoảng thời gian** (1H/24H/7D/30D): khung cao 30px bo 8 viền `--border`; mục chọn là ô con 22px nền accent.
- Segmented luôn có đúng 1 mục được chọn.

## E. Bảng dữ liệu
- Header: 11px viết hoa `--faint`, đường kẻ dưới `--border`. Hàng cao **40px** (bản gọn 34px), kẻ dưới `#f1f5f9` (dark: `--border`).
- Cột số căn phải; cột tên 12/600; badge trong bảng dùng bản gọn cao 20px chữ 10.
- Hover hàng: nền `#f8fafc` (dark: `--surface-muted`). Hàng bấm được: cursor pointer, bấm mở chi tiết.

## F. Toast
- Góc phải dưới, rộng ~260–320px, bo 10, nền surface, viền theo họ ngữ nghĩa (cache/success = `--cache-border`, error = `--error-border`).
- Tiêu đề 11/600 + dòng phụ 10px `--muted`. **Mọi toast đều có nút ✕ đóng** (vùng bấm 28px) để người dùng tắt chủ động bất cứ lúc nào.
- Thời gian hiện (chốt 2026-11-19): toast thành công/thông tin tự tắt sau **8 giây** (kéo dài hơn mức 5 giây cũ để kịp đọc). **Toast lỗi KHÔNG BAO GIỜ tự tắt** — chỉ mất khi người dùng bấm ✕ hoặc "Tắt hết", vì lỗi xảy ra lúc người dùng không nhìn trang mà tự ẩn thì coi như mất thông tin lỗi.
- Tối đa 3 toast chồng. Khi đang hiện **từ 2 toast trở lên**, phía trên chồng toast có nút nhỏ **"Tắt hết"** — một bấm dọn sạch cả chồng (kể cả toast lỗi), tránh cảnh toast che hết tầm nhìn mà tắt từng cái không kịp.

## G. Trạng thái rỗng (Empty state)
- Giữa ô: icon Lucide 32px viền `--faint` (hoặc vòng tròn minh họa), tiêu đề 13/600, mô tả 11 `--muted`, nút hành động Primary bản nhỏ ở dưới. Văn案 phải nói rõ "chưa có gì + cách tạo".

## H. Dialog
- Dùng thẻ `<dialog>` gốc (showModal), Popover cho menu/tooltip — không tự chế modal div.
- Rộng **560px** (form) / **720px** (nội dung rộng), bo **14px**, padding 20px, backdrop `rgba(15,23,42,.5)`.
- Tiêu đề 14–16/700; chân dialog: nút Hủy (Secondary) bên trái cụm nút phải, nút xác nhận bên phải; xác nhận phá hủy dùng nút Danger và câu chữ nói đúng hậu quả ("Xóa khỏi bản nháp", không viết chung chung "OK").
- **Khóa cuộn nền khi dialog mở**: mở dialog là trang nền đứng yên hoàn toàn — lăn chuột trên backdrop hay trên dialog không làm nền trượt (body `overflow: hidden` + `overscroll-behavior: none` trong lúc có dialog mở; dialog lồng nhau vẫn giữ khóa tới khi dialog cuối cùng đóng). Nội dung dài bên trong dialog thì cuộn trong dialog, không cuộn trang.

## I. Khác
- **LIVE indicator**: chấm 10px `--success` + chữ "LIVE" 12px cùng màu, ở topbar.
- **Tooltip biểu đồ**: nền `#0f172a` chữ `#e2e8f0` (dark: nền `#1e293b` viền `#334155`), bo 8, chữ 10–11, luôn có nhãn chữ đi kèm màu.
- **Skeleton**: khối nền `--surface-muted` nhấp nháy nhẹ (tôn trọng prefers-reduced-motion thì đứng yên).
- **Icon**: bộ **Lucide**, lưới 24, stroke 2, kích thước 16px (trong nút/chữ) và 20px (độc lập), màu `currentColor`.

## J. Popover
- Dùng **Popover API** gốc (`popover` + anchor positioning) cho mọi lớp nổi nhỏ — không tự chế div nổi, không dùng dialog cho việc này.
- Ba loại:
  - **Menu hành động**: rộng 220px (200–240), bo 10, viền `--border`, đổ bóng nhẹ; mục cao 32px bo 6, icon Lucide 16 + chữ 13; mục nguy hiểm chữ `--error-strong` và tách nhóm bằng đường kẻ; mục đang trỏ nền `--surface-muted`.
  - **Tooltip**: nền `#0f172a` chữ `#e2e8f0` (dark: nền `#1e293b` viền `#334155`), bo 8, chữ 11, rộng tối đa 240px; hiện sau 300ms hover/focus, ẩn ngay khi rời; chỉ chứa giải thích — không chứa nút bấm; gắn `aria-describedby`.
  - **Dropdown chọn nhanh**: như menu nhưng mục cao 34–44px 2 dòng (tên 12/600 + mô tả 10 `--muted`); có ô tìm lọc ở đầu khi danh sách > 8 mục; mục không chọn được thì xám kèm lý do.
- Hành vi chung: tự lật hướng khi sát mép màn hình (anchor positioning); đóng bằng Esc hoặc bấm ra ngoài (light dismiss); **chỉ 1 popover mở tại một thời điểm** (trừ tooltip); mở/đóng có animation 150ms bằng `@starting-style`, tắt khi reduced-motion.
- Bàn phím trong menu/dropdown: ↑ ↓ di chuyển, Enter chọn, Esc đóng và focus trả về phần tử mở.

## K. Collapsible (thu gọn / mở rộng)
- Đầu mục là `<button>` cao **40px** với `aria-expanded`, chevron ›/⌄ xoay trong **200ms**; nội dung mở bằng animation `grid-template-rows: 0fr → 1fr` (không đo chiều cao bằng JS).
- Khi THU GỌN vẫn phải hiện **tóm tắt quan trọng** ở đầu mục: số lượng (3 leg), tỉ lệ thành công, và **badge lỗi nếu có** — cấm thu gọn mà giấu mất lỗi.
- Trạng thái thu/mở của từng mục được nhớ cho lần mở sau. Mặc định: mục có lỗi hoặc đang sửa thì MỞ; mục ổn định, ít dùng thì THU GỌN.
- Nơi dùng: lane dây trong Routing Studio · nhóm trong ô Cần chú ý · hàng chi tiết trong Logs · mục nâng cao trong form khai báo leg (khung giờ giá, kịch bản lỗi chi tiết — cả hai thu gọn mặc định, đầu mục ghi tóm tắt "2 khung giờ" / "preset: Chuẩn").
- Riêng lane Studio: đầu lane có thêm **tay kéo ⋮⋮** ở mép trái để kéo sắp xếp thứ tự lane trong chồng (kéo dọc; thay thế bằng mục "Đưa lên / Đưa xuống" trong menu ⋮ của lane) — thứ tự lane qua bản nháp, xem UI-SPEC §10.

## L. Loading state (trạng thái tải)
- Chỉ hiện loading khi chờ **quá 300ms** (tránh chớp). Ba trạng thái phải phân biệt rõ: ĐANG TẢI (skeleton) · RỖNG (mục G) · LỖI TẢI (khối lỗi + nút Thử lại).
- **Skeleton giữ đúng khung thật** (ô KPI đúng 96px, hàng bảng đúng chiều cao hàng) để layout không nhảy (CLS = 0). Biến thể: ô KPI, biểu đồ (khối + trục), hàng bảng, dòng chữ. Hiệu ứng nhấp nháy opacity chu kỳ 1.2s; `prefers-reduced-motion` thì đứng yên. (Mục I chỉ còn là ghi chú ngắn trỏ về mục này.)
- **Nút đang xử lý**: spinner 14px thay icon, chữ đổi sang dạng "Đang lưu… / Đang mô phỏng…", nút bị khóa nhưng **giữ nguyên chiều rộng**.
- **Thanh tiến trình** mảnh 2–3px màu accent ở đỉnh trang cho commit/tải trang khi không xác định được %.
- **Mất kết nối LIVE**: badge LIVE đổi thành badge warning "Đang kết nối lại… (lần n)"; dữ liệu cũ hiển thị mờ 60% kèm mốc giờ "dữ liệu lúc HH:MM". Số trực tiếp (RPM/TPM) giữ số cũ + mốc giờ, không nhảy về 0.
- Cấm spinner toàn màn hình che dữ liệu đã có: tải thêm vùng nào thì chỉ vùng đó loading.

## M. Scrollbar (thanh cuộn)
- Mọi vùng cuộn dùng thanh cuộn mảnh **10px** (dọc và ngang như nhau), con trượt bo tròn 5px, **rãnh trong suốt**.
- Màu có token riêng trong `tokens.css`: `--scrollbar-thumb` / `--scrollbar-thumb-hover` — sáng: `#cbd5e1` / `#94a3b8`; tối: `#334155` / `#475569`. Đang kéo = màu hover.
- Cách cài: thuộc tính chuẩn `scrollbar-width: thin` + `scrollbar-color: var(--scrollbar-thumb) transparent` (Baseline), kèm `::-webkit-scrollbar` cho Chromium để bo tròn đúng 10px.
- `scrollbar-gutter: stable` ở các vùng cuộn chính để nội dung không giật khi thanh cuộn xuất hiện/biến mất.
- Nơi áp dụng: canvas Studio (2 chiều), bảng Logs, danh sách trong dropdown/popover, ô xem log chi tiết, panel inspector.
- Cấm: ẩn hẳn thanh cuộn (người dùng phải nhận ra là cuộn được), và không style quá tay (không hình nền, không nút mũi tên riêng).

## N. Thanh trạng thái quy trình (Process bar)
- Thanh ngang cao **46px**, bo 10, nền/viền theo họ ngữ nghĩa, xuất hiện theo ngữ cảnh ở đầu hoặc cuối vùng làm việc. Hai biến thể đã dùng:
  - **Thanh bản nháp** (info): icon + "Bản nháp #n — k thay đổi chưa commit" + tóm tắt thay đổi dạng chữ + cụm hành động ở phải (Hủy / Xem diff / Mô phỏng / Commit). Luôn hiện khi có nháp.
  - **Thanh kết quả mô phỏng** (cache/success): "Mô phỏng lúc HH:MM:" + kết quả từng dây dạng chữ + trạng thái sẵn sàng commit ở phải.
- Nguyên tắc: thanh này là phần tử DOM dạng chữ đầy đủ (agent đọc được số thay đổi và kết quả), không phải banner trang trí.

## O. Thẻ leg & chip năng lực (trên canvas Studio) — component riêng của "node"
Trong mô hình này node = leg (Provider + Model); thẻ leg là component riêng, có hình đặc tả trực quan `mockups/05-components/components-leg-card-light-current.svg`.
- **Thẻ leg** 158×64, bo 10, viền `--border`. Cấu trúc: tay kéo ⋮⋮ ở mép trái (kéo đổi thứ tự, hoặc phím ↑ ↓) · hàng 1: chấm trạng thái + tên 12/700 + "Prov X · n keys" 10px mờ + menu ⋮ (mục J) ở phải · hàng 2: chip năng lực · hàng 3: số liệu 24h 10px (req · lỗi · cache). Bấm vào thẻ = chọn leg, inspector mở chi tiết.
- Thẻ leg chỉ có MỘT hình thức: thẻ 158×64 xếp NGANG trong lane của Studio (một biến thể "hàng dọc đầy cột" đã thử tối 19/11/2026 và bị loại cùng bố cục dây xếp dọc — không dùng).
- **Trạng thái của thẻ** (một component duy nhất, cấm fork theo trạng thái): Active (chấm xanh) · Đang chọn (viền accent 2px) · Cooldown key (nền `--warning-bg`, dòng "cooldown key i/n · Ns" đếm ngược) · Tạm dừng (mờ 75%, "đã tạm dừng — bị bỏ qua") · Mới trong nháp (viền accent nét đứt + nhãn "+ NHÁP") · Lỗi gần đây (nền `--error-bg`, dòng lỗi % theo cửa sổ 15 phút) · Bị cổng chặn — CHỈ hiện ở chế độ mô phỏng/xem trước (viền đứt xám + lý do), lúc chạy thật leg bị chặn chỉ đơn giản không được chọn · Dùng chung nhiều dây (nhãn "dùng chung") · Skeleton giữ đúng 158×64 (mục L).
- **Chip năng lực mini** 34×16, bo 4, chữ 9/600 viết hoa, nền `--surface-muted`: năng lực CÓ và được Allow. Năng lực bị cổng chặn: nền `--error-bg`, chữ `--error-strong`, dạng "✕ TOOL". Năng lực không có: không hiện chip (phân biệt rõ với bị chặn).
- **Biến thể catalog**: dạng hàng cao 56px trong ngăn catalog (cùng dữ liệu, hiển thị dạng danh sách + nút "+ Thêm"); leg đã có trong dây thì hàng mờ + ghi lý do, không cho thêm trùng.
- Quy tắc: tên leg là định danh hiển thị chính và chỉ đổi ở trang Providers & Keys; thẻ không chứa nút hành động ngoài menu ⋮; agent và người dùng luôn nhìn cùng một thẻ (agent sửa qua API, thẻ tự cập nhật theo sự kiện).
- **Đầu lane** là biến thể của collapsible (mục K): nền tint theo loại dây, bên phải luôn có badge tóm tắt (số leg · tỉ lệ thành công/lỗi · cache).

## P. Trình sửa chuỗi bước (Step chain editor) — trong dialog kịch bản lỗi
- Một chuỗi = hàng chip cao **28px** nối bằng mũi tên →, là **danh sách DOM có thứ tự** (kéo hoặc ↑ ↓ để xếp lại; agent đọc/sửa được từng bước).
- Chip bước: nền surface, viền `#cbd5e1`, chữ 12/600; tham số nằm trong chip và bấm vào sửa được (Thử lại ×**n**, Cooldown **Ns**). Bước kết thúc "Dừng" là chip nền `--text` chữ trắng. Bước đặc biệt (Đánh dấu key chết) là chip thường nhưng không thể đứng cuối chuỗi.
- Nút **"+ bước"** ở cuối chuỗi: viền đứt, mở popover (mục J) liệt kê các bước có thể thêm. Mỗi chip có ✕ để gỡ bước.
- Dòng trạng thái hợp lệ ở chân dialog (✓ xanh / ⚠ chỉ rõ hàng chưa hợp lệ) thuộc về editor này: chuỗi hợp lệ khi kết thúc bằng Leg kế hoặc Dừng.

## Q. Nút liên kết ngoài (External link button)
- Biến thể của Secondary (mục A) dành cho hành động **rời app**: nhãn + icon ↗ (Lucide `external-link`), chữ màu accent. Ví dụ duy nhất hiện tại: "Nạp ví ↗" trên thẻ provider.
- Hành vi: mở URL ở **tab mới** (`target=_blank rel=noopener`); đích đến phải do người dùng cấu hình trước (URL nạp ví trong form provider) — không hardcode. Chưa cấu hình đích thì **không hiện nút**, không hiện nút mờ.
- Không bao giờ dùng cho hành động nội bộ; hành động rời app phải nhìn khác hẳn hành động trong app.

## R. Trường & hàng bí mật che (Masked secret)
- Dùng cho API key ở mọi nơi xuất hiện (hàng key ở Providers & Keys, ô nhập key trong form leg): giá trị luôn hiển thị dạng `sk-••••••••x7f2` — chỉ 4 ký tự cuối, phần giữa là • cố định, không lộ độ dài thật.
- Hành động **Hiện key**: bắt buộc xác nhận, hiện tối đa 30 giây rồi tự che lại, và **ghi vào lịch sử xem** (ai xem, khi nào). Sao chép key đi qua nút riêng, không cần hiện key.
- Ô nhập key mới: nhập xong là che ngay; không có trạng thái "hiện sẵn" trong form. Agent không bao giờ nhận được giá trị key đầy đủ qua bề mặt dữ liệu — chỉ nhận dạng che + 4 ký tự cuối.
- **Ngoại lệ — token client KHÔNG thuộc component này**: token client chỉ là định danh xác thực client gọi tới, không phải bí mật. Nó dùng cùng kiểu hiển thị rút gọn cho gọn bảng, nhưng "Hiện token" mở ngay không xác nhận, không tự che, không ghi lịch sử; sao chép tự do. Đừng áp kỷ luật của mục R lên token client.

## S. Vùng nguy hiểm trong form sửa (Danger zone)
- Khối ở cuối form Sửa (provider, leg), nền `--error-bg` bo 10, tiêu đề + mô tả hậu quả bằng chữ cụ thể (không viết chung chung "hành động này nguy hiểm").
- Nút xóa nằm trong vùng này theo kiểu Danger (mục A) và mở dialog xác nhận (mục H) ghi rõ hậu quả.
- Trạng thái **bị khóa kèm lý do** là một phần của component: khi chưa đủ điều kiện xóa (provider còn leg, leg còn nằm trong dây), nút bị disabled và dòng chữ ngay dưới ghi rõ đang vướng ở đâu — không để người dùng bấm rồi mới biết.

## T. Thanh quota (Quota bar)
- Thanh tiến độ hạn mức cho provider subscription: track cao **8px** bo 4 nền `--surface-muted`; phần đã dùng bo 4, màu theo mức: < 85% `--success` · ≥ 85% `--warning` · 100% `--error`. **Luôn kèm chữ** ngay cạnh/dưới thanh: "17.600 / 20.000 req · còn 12 ngày tới reset" — không bao giờ chỉ nhìn màu.
- Dùng ở: đầu thẻ provider subscription (Providers & Keys), ô Theo provider ở Dashboard, và ô cần chú ý khi quota ≥ 85% hoặc cạn.
- Hết quota (100%): thanh đầy màu error + chữ "đã hết quota — leg bị bỏ qua tới ngày reset".
- **Biến thể không rõ số (mặc định với subscription)**: khi provider không báo mức dùng, KHÔNG vẽ thanh — hiện dòng chữ "quota do provider tự tính" và, nếu có, số router tự đếm ghi nhãn "tham khảo". Thanh chỉ xuất hiện khi có số do provider báo, luôn ghi nguồn + giờ lấy.

## U. Hàng tài khoản OAuth (OAuth account row)
- Hàng đăng nhập dạng tài khoản, dùng ở Providers & Keys và form leg — khác hàng key (mục R): hiện **định danh tài khoản** (email rút gọn) + badge trạng thái kết nối: "● Đã kết nối" (success) · "Cần đăng nhập lại" (warning, kèm nút Đăng nhập lại mở luồng OAuth) · "Đã ngắt kết nối" (muted).
- Không có giá trị bí mật nào để hiện/che ở hàng này: token OAuth không bao giờ hiển thị trong UI và agent không tiếp cận được token.
- Khi tài khoản mất kết nối, mọi leg dùng tài khoản đó hiện trạng thái suy giảm tương ứng ở Studio (bị bỏ qua, không tính lỗi).

## V. Ô đường đi (Path cell) — trong bảng Logs
- Ô bảng hiển thị hành trình của 1 request dạng chữ nén: các leg nối bằng "→", kết quả của từng leg nằm ngay sau tên leg — "A-1 ✕ 5xx → B-1" (failover kèm lớp lỗi), "A-2 ⛔ cổng: TEXT Block → B-1" (cổng chặn hiện chữ xám + ghi thuộc tính nào chặn, không tính lỗi), đi thẳng thì chỉ "A-1".
- Dài quá 3 leg thì rút gọn "… (+n leg)", toàn trình đầy đủ nằm ở hàng mở rộng. Mọi leg đều lỗi (hết dây) thì cả ô dùng họ màu error.
- Là chữ thuần có cấu trúc cố định để agent đọc được toàn bộ đường đi từ ô này.

## W. Hàng tổng hợp (Aggregate row) — lượt prompt trong Logs
- Hàng cha trong bảng Logs ở chế độ gom nhóm: hiển thị **tổng thật** của các request con (số request · tokens vào/cache/ra · chi phí · giá gốc · tiết kiệm %) — không phải số của một request lẻ.
- Kết quả của hàng cha suy từ con: chỉ lỗi khi MỌI request con đều lỗi; có failover/thử lại thì ghi chú kèm theo. Mở rộng hàng cha = danh sách request con (mục X áp dụng ở cấp request; ở cấp lượt, con là các request với ô đường đi của chúng).
- Khóa gom là `turn_id` trong một `session_id`; session chỉ là khóa lọc, không phải chế độ xem riêng (Logs chỉ có 2 chế độ: request và lượt). Xuất dữ liệu tôn trọng chế độ xem: đang ở chế độ lượt thì 1 dòng xuất = 1 hàng tổng hợp.
- **Lượt dài 20–30+ request**: danh sách con nạp theo đợt **10** — mở hàng cha chỉ dựng 10 con đầu, cuối danh sách có nút Secondary nhỏ **"Hiện thêm 10 (còn n)"**; đầu vùng mở rộng có dòng tổng của lượt để đối chiếu. Số thứ tự con dùng "#n" thường. Không dựng toàn bộ con một lúc (cùng nguyên tắc lazy với thanh phân trang mục AD). Vùng mở rộng **không** đặt max-height và **không** cuộn riêng (chốt 2026-11-19): cuộn bằng trang chính — tránh kẹt cuộn lồng và giữ DOM phẳng cho agent đọc; chính nút nạp theo đợt là cơ chế khống chế độ dài.

## X. Danh sách lần thử (Attempt list) — chi tiết 1 request trong Logs
- Trong hàng mở rộng của 1 request: mỗi lần thử là một dòng đánh số ①②③ — leg · key dạng che (mục R) · kết quả + thời gian chờ · **hành động mà kịch bản lỗi của leg đã thực hiện** ("timeout → Thử lại ×1", "→ chuyển Leg kế"). Dòng cuối là kết quả chung; quyết định cổng liên quan ghi thành dòng riêng ngay dưới danh sách.
- Đây là nơi kịch bản lỗi riêng từng leg (mục P) trở nên đối chiếu được với hành vi thật.
- Phụ thuộc dữ liệu attempt-level ở backend (xem UI-SPEC §14 — repo cũ chỉ ghi route cuối); khi chưa có dữ liệu lần thử, khu vực này hiển thị `route_reason` của route cuối thay thế.

## Y. Nhãn gắn (Tag) — cho request / lượt trong Logs
- Chip cao **20–22px** bo tròn: chấm màu (bảng 8 màu cố định) + chữ nhãn; màu chỉ để phân loại nhanh, nghĩa nằm ở chữ. Chip trong bảng (chế độ xem) không có ✕; chip trong khu vực sửa (chi tiết log) có ✕ để gỡ.
- Nút **"+ Tag"** viền đứt mở popover (mục J): ô tìm + danh sách tag sẵn có dạng tick chọn (gắn/gỡ có hiệu lực ngay) + dòng tạo tag mới từ chính chữ đang gõ.
- Tag tồn tại ở **hai cấp riêng**: tag của request và tag của lượt; bộ lọc Tag của Logs lọc được cả hai cấp. Agent đọc/gắn tag qua cùng bề mặt dữ liệu với người dùng.
- Backend phải lưu tag riêng theo request/lượt (dữ liệu mới — repo cũ chỉ có tag cho client, chưa có cho log).

## Z. Ô gán template (Assignment cell) — ma trận client × loại ở trang Clients
- Một `<select>` nằm trong ô bảng (cao 30px, bo 8, nền `--surface-muted`, chữ 12): giá trị là tên template (Chuẩn / Tiết kiệm / Vision mạnh…) hoặc trạng thái rỗng **"— chưa nối"** (chữ `--faint`, nghĩa là client không có dây cho loại đó).
- Ô thuộc cột bắt buộc (TEXT_TOOL): không cho chọn "— chưa nối" — chọn là select tự quay về giá trị cũ, kèm lỗi validate dưới bảng (xem UI-SPEC §15). Ba cột còn lại chọn rỗng tự do.
- Mọi thay đổi ở ô đi vào bản nháp chung (thanh nháp mục N) và chỉ có hiệu lực sau Commit — giống hệt sửa dây ở Studio.
- Là phần tử DOM có nhãn đầy đủ ("TEXT_TOOL của Claude Code: Chuẩn") để agent đọc và thao tác qua bề mặt dữ liệu, không phải ô vẽ.

## AA. Hộp ghi chú ngữ nghĩa (Note box) — trong form / dialog / trang
- Hộp tĩnh cao tối thiểu 30px, bo 8, nền tint + viền cùng họ ngữ nghĩa (info `--info-bg`/`--info-border`, warning `--warning-bg`/`--warning-border`), chữ 11–12, có icon/chữ dẫn ("Token tự sinh khi lưu — …").
- Dùng cho thông tin cố định người dùng cần thấy trước khi hành động (khác Toast mục F là thông báo sau hành động; khác thanh trạng thái mục N là theo tiến trình). Ví dụ: ghi chú token trong dialog Thêm client, ghi chú "request thuộc loại chưa nối trả lỗi ngay" dưới bảng Clients.
- Nội dung là chữ đầy đủ, không rút gọn, để agent đọc được nguyên văn.

## AB. Thẻ xác nhận lệnh AI (AI command card) — trong palette ⌘K
- Thẻ hiện kết quả phân tích một câu lệnh ngôn ngữ tự nhiên (UI-SPEC §16): tiêu đề "Đã hiểu thành N hành động", danh sách hành động **đánh số** viết bằng câu chữ đầy đủ (đối tượng + vị trí + giá trị), mỗi dòng có trạng thái riêng (sẵn sàng / bị validate chặn kèm lý do đỏ).
- Dòng kết quả mô phỏng nằm dưới danh sách (như thanh mô phỏng mục N, dạng thu gọn trong thẻ); chân thẻ: **Commit** (Primary; biến thể nguy hiểm khi có hành động phá hủy) / Xem diff / Hủy.
- Biến thể **hỏi lại**: thay danh sách bằng một câu hỏi + hàng chip chọn (chip 28px như mục P); chọn chip là tiếp tục phân tích, không phải commit.
- Biến thể **trả lời tra cứu**: thay danh sách bằng đoạn trả lời số liệu + nút mở trang liên quan; không có nút Commit.
- Mọi chữ trong thẻ là văn bản đầy đủ để người dùng đọc kỹ trước khi commit — không icon-only, không viết tắt tên đối tượng.

## AC. Dropdown chọn (Select) — ô chọn một giá trị và danh sách mở của nó
- Dùng thẻ `<select>` gốc. **Trạng thái đóng được style đầy đủ** theo hệ token (dưới đây); **danh sách mở giữ dạng native của hệ điều hành** — customizable select (`appearance: base-select`, `::picker(select)`) đã thử ở bản demo 2026-11-19 và **làm vỡ hiển thị option trên Chrome hiện hành** (option flex/::checkmark chưa ổn định) nên đã gỡ; chỉ áp dụng lại khi tính năng này ổn định và đã kiểm chứng trên bản dựng thật. Không tự chế listbox bằng div (mất ngữ nghĩa và thao tác bàn phím cho agent/người dùng).
- **Trạng thái đóng**: như ô nhập mục C — cao 36px (bản trong ô bảng của mục Z: 30px), viền `--border-strong`, bo 8, chữ 13, icon chevron 14px ở phải (vẽ bằng `::picker-icon` hoặc nền SVG), giá trị "— chưa nối" hiện chữ `--faint`.
- **Danh sách mở**: hiện tại là danh sách native (xem ghi chú trên). Thiết kế đích khi customizable select ổn định: nền `--surface`, viền `--border`, bo 10, đổ bóng `--shadow`, đệm 6px; mỗi option cao **32px** bo 6, chữ 13; hover = nền `--surface-muted`; **option đang chọn = nền accent tint + dấu ✓ trước nhãn + chữ 600**; option bị vô hiệu = chữ `--faint`.
- Danh sách dài hơn ~8 mục hoặc cần tìm kiếm: không dùng select — dùng dropdown chọn nhanh có ô tìm của mục J (ví dụ "Lấy từ API" ở form leg, chọn template khi danh sách template dài).
- Chiều cao picker tối đa ~280px, cuộn theo mục M; trên mobile picker giữ dạng native của hệ điều hành (đúng kỳ vọng người dùng cảm ứng).

## AD. Thanh phân trang (Pagination) — điều hướng trang cho bảng dài, nạp lazy
- Đặt **dưới bảng** (Logs cả hai chế độ xem; mọi bảng dài sau này dùng chung component này, không tự chế biến thể). Thành phần từ trái sang phải: nhãn **"Tổng n dòng"** (số theo bộ lọc hiện tại) · select **kích thước trang** 25 / 50 / 100 (mặc định 50; nhãn "dòng/trang" hoặc "lượt/trang" theo ngữ cảnh) · cụm nút trang: **‹** (trang trước) · số trang rút gọn · **›** (trang sau) · ô **"Đi tới"** (input số nhỏ, Enter để nhảy).
- Nút trang cao **32px** bo 8; **trang hiện tại = nền accent đặc, chữ trắng, đậm** và có `aria-current="page"`; số trang rút gọn tối đa ~7 mục, phần bị giấu thay bằng dấu **…** tĩnh (không bấm được); nút ‹ bị disabled ở trang 1, › bị disabled ở trang cuối (mờ 50%, không bấm được, vẫn đọc được nhãn).
- **Hành vi lazy là một phần của component**: chỉ dữ liệu của trang hiện tại được tải và dựng DOM; đổi bộ lọc, đổi kích thước trang hoặc đổi chế độ xem đều quay về trang 1. Khi LIVE đang chảy và người dùng không ở trang 1, thanh này kèm pill "Có n dòng mới — về trang 1" ở phía trên bảng (không tự đổi trang).
- Mọi nút có nhãn chữ/aria đầy đủ ("Trang trước", "Trang 2"…) để agent thao tác được; thanh tự xuống dòng ở khổ hẹp (<640px gom thành 2 hàng: tổng số + select ở hàng trên, cụm trang ở hàng dưới), không tràn ngang.

## AE. Thanh lọc nhanh (Quick filter) — lọc hiển thị tức thì cho danh sách/bảng vừa
- Một hàng gọn phía trên danh sách/bảng: **ô tìm kiếm** (cao 36px, icon ⌕, placeholder ghi rõ phạm vi tìm) + các **chip lọc** 28px (chọn = nền accent đặc, chữ trắng đậm; bỏ chọn quay về nền surface viền border) + dòng đếm **"Đang hiện n/m"** khi bộ lọc đang có tác dụng + nút **✕ xóa lọc** khi đang lọc.
- Áp dụng **ngay khi gõ/bấm** — không có nút "Áp dụng", không mở dialog. Đây là trạng thái HIỂN THỊ thuần túy: không thuộc bản nháp, không đổi dữ liệu, mất khi tải lại trang.
- Khác trang Logs (§14): Logs dùng bộ lọc đầy đủ hai hàng + phân trang lazy vì dữ liệu lớn; thanh lọc nhanh chỉ dành cho danh sách đã có sẵn trong trang (Clients, chồng lane Studio). Không khớp kết quả nào → trạng thái rỗng (mục G) kèm nút xóa lọc.
- Nơi dùng: trang Clients (tìm tên + chip trạng thái) · Routing Studio (tìm template/leg/provider + chip Có lỗi / Chưa gán; lane khớp theo leg thì tự mở và khoanh sáng leg).
