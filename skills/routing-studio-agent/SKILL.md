# SKILL.md — Routing Studio Agent Skill (BẢN NHÁP 0.1)

> Skill cho agent thao tác cấu hình định tuyến của Smart AI Router thay mặt người dùng:
> thêm/bớt dây, đặt điều kiện cổng (Allow/Block theo thuộc tính), đặt kịch bản xử lý lỗi —
> qua bộ tool có cấu trúc, KHÔNG qua click giao diện.
> Trạng thái: nháp thiết kế, chưa triển khai. Mọi tên tool là đề xuất.

---

## 1. Mô hình miền — phải thuộc trước khi thao tác

- **Template dây**: một template có tên (Chuẩn, Tiết kiệm, Vision mạnh...) = đúng **MỘT dây**
  (danh sách leg CÓ THỨ TỰ). Template không gắn cứng với loại request nào.
- **Client**: một ứng dụng gọi router (Claude Code, Cline, Hermes...). Mỗi client có tối đa
  4 ô — một ô cho mỗi loại request; mỗi ô **gán (assign) đúng 1 template**. Ô TEXT_TOOL là
  **bắt buộc**; ba ô còn lại để trống (chưa nối) được — request thuộc loại chưa nối trả lỗi
  ngay. Một template dùng chung cho nhiều client và nhiều loại.
- **Loại request**: phân loại NGAY Ở ĐẦU VÀO theo endpoint + payload — `TEXT_TOOL` (chat
  không ảnh; tool là phụ kiện của chat), `VISION` (chat có ảnh; kép ảnh+tool vào loại này),
  `IMAGE`, `VIDEO`. Request chạy dây của template ở ô (client, loại) của nó.
- **Leg (node)**: một cặp Provider + Model, kèm các key của nó. Một leg là MỘT thực thể:
  nó có thể nằm trong dây của nhiều template, sửa một chỗ ăn mọi nơi.
- **Thuộc tính của leg** — mỗi thuộc tính khai kèm điều kiện **Allow/Block** của chính nó:
  - Capability: `TEXT`, `TOOL`, `VISION`, `IMAGE`, `VIDEO` — Có (Allow/Block) hoặc Không có (tự Block).
  - `max_context` (vật lý) + mốc Allow: Allow khi context ≤ N, Block khi > N (N mặc định = max).
  - `max_output`: Allow khi output yêu cầu ≤ giá trị khai.
  - Khung giờ giá: các khoảng giờ + hệ số giá (×2, −10%...) + Allow/Block từng khung
    (Block khung peak = node bị bỏ qua trong giờ đó).
- **Cổng (gate)** = phép AND của mọi điều kiện thuộc tính. Request trượt bất kỳ điều kiện nào
  → bỏ qua leg, nhảy leg kế. Bỏ qua ở cổng KHÔNG phải lỗi.
- **Kịch bản xử lý lỗi** — riêng từng leg, chỉ chạy khi đã vào leg và lần gọi thất bại.
  Mỗi loại lỗi → một hành động: `retry(n)` thử lại tại leg, `next_key` đổi key trong leg,
  `next_leg` nhảy leg kế, `stop` dừng và trả lỗi cho client.
  Loại lỗi: `5xx`, `429`, `4xx`, `timeout`, `stream_error`, `key_exhausted`.
- **Bất biến**: thứ tự trong dây = thứ tự duyệt; hết dây (hoặc kịch bản lỗi ra lệnh `stop`)
  → trả lỗi về client; chi phí KHÔNG tham gia sắp xếp thứ tự dây.

## 2. Danh sách tool (CLI `nhctl` & API trên backend router)

> **Ưu tiên Agent-First (`docs/ATOMIC-ARCHITECTURE-RULES.md`):** Khi chạy trên máy chủ có shell, Agent ưu tiên gọi trực tiếp qua **CLI `nhctl ... --json`** (bề mặt chính, ví dụ `nhctl state show --json`, `nhctl draft apply -f plan.json --json`) với cùng bộ tên tool & tham số dưới đây, hoặc gọi qua HTTP `/api/agent/tool` nếu chạy từ xa.

### 2.1 Đọc trạng thái
| Tool | Tham số chính | Trả về |
|---|---|---|
| `get_route_state` | `template?` | Toàn bộ sơ đồ (template → dây → leg → thuộc tính → kịch bản lỗi; ma trận gán client × loại → template) + `version` |
| `list_catalog` | — | Provider/Model đã khai và thuộc tính gốc (capability, max context...) để đối chiếu khi agent cần biết leg nào TỒN TẠI |
| `get_leg_stats` | `leg_id`, `window` | Tỉ lệ 200, latency, số lần được failover tới — chỉ đọc |

### 2.2 Sửa trên bản nháp (draft) — không tool nào chạm cấu hình thật trực tiếp
| Tool | Tham số chính | Ghi chú |
|---|---|---|
| `create_draft` | `base_version` | Mở draft từ một version cụ thể |
| `create_template` | `draft_id`, `name` | Template mới với dây rỗng |
| `clone_template` | `draft_id`, `from_template`, `name` | Nhân bản dây của template gốc |
| `rename_template` | `draft_id`, `template_id`, `name` | Đổi tên template trong nháp |
| `reorder_templates` | `draft_id`, `template_ids[]` | Đổi thứ tự dọc các lane template trên Studio |
| `delete_template` | `draft_id`, `template_id` | PHÁ HỦY — xem hàng rào §5; bị chặn khi còn ô nào gán template này |
| `assign_template` | `draft_id`, `client`, `type`, `template_id` | Gán template cho ô (client, loại request); `template_id=null` = ngắt nối ô — chỉ VISION/IMAGE/VIDEO, TEXT_TOOL không được ngắt |
| `stage_client_changes` | `draft_id`, `client_id`, `name?`, `delete?` | Stage đổi tên hoặc xóa client đã tắt trong bản nháp (chỉ hiệu lực sau Commit) |
| `add_leg` | `draft_id`, `template_id`, `leg_id`, `position?` | Leg phải có trong catalog; mặc định thêm cuối dây |
| `remove_leg` | `draft_id`, `template_id`, `leg_id` | Chỉ gỡ khỏi dây của template đó, không xóa leg |
| `move_leg` | `draft_id`, `template_id`, `leg_id`, `to_index` | Đổi thứ tự duyệt |
| `set_attribute` | `draft_id`, `leg_id`, `attribute`, `mode`, `expected_revision?` | mode cho capability: `allow`/`block`; cho context: `allow_up_to` (số); cho khung giờ: `{window, modifier, mode}`; `expected_revision` chống ghi đè |
| `set_error_script` | `draft_id`, `leg_id`, `rules[]`, `expected_revision?` | rules: `{on, action, times?}` — ghi đè toàn bộ kịch bản của leg |
| `discard_draft` | `draft_id` | Hủy draft |

### 2.3 Kiểm chứng & chốt
| Tool | Tham số chính | Trả về |
|---|---|---|
| `validate` | `draft_id` | Lỗi (client thiếu dây TEXT_TOOL bắt buộc, dây rỗng, leg không vào được dây vì thiếu capability, thuộc tính Block mâu thuẫn khai báo gốc...) + cảnh báo |
| `simulate` | `draft_id`, `request_profile` | Đường đi từng bước: vào leg nào, bị cổng chặn ở đâu, RESP nào. profile: `{type, has_tool, context_tokens...}` |
| `diff` | `draft_id` | Diff đọc được bằng chữ, để báo người dùng |
| `commit` | `draft_id`, `base_version`, `draft_revision?` | Version mới; nếu version hoặc revision đã bị đổi → trả `conflict`, KHÔNG ghi đè |
| `undo_version` | `target_version?` | Hoàn tác về phiên bản trước bằng cách tạo commit version mới (chỉ `ui_admin`, không khôi phục secret/token cũ) |

## 3. Quy trình bắt buộc (không nhảy bước)

1. `get_route_state` — đọc trạng thái hiện tại, ghi nhớ `version`.
2. Đối chiếu tên người dùng nói ("A-2", "template Tiết kiệm") với ID thật trong state/catalog.
   Tên không tồn tại → HỎI LẠI, không tự bịa.
3. `create_draft` từ version vừa đọc.
4. Áp các thao tác sửa lên draft.
5. `validate` — có lỗi thì sửa draft hoặc báo người dùng, không commit khi còn lỗi.
6. `simulate` cho MỌI loại request bị ảnh hưởng bởi thay đổi.
7. `diff` → trình người dùng nếu thao tác thuộc nhóm phá hủy (§5); còn lại commit luôn
   khi người dùng đã ra lệnh rõ.
8. `commit` — gặp `conflict` thì quay lại bước 1, lập kế hoạch lại trên state mới.
9. Báo cáo: version mới + tóm tắt diff + kết quả simulate.

## 4. Dịch ngôn ngữ tự nhiên → thao tác (mẫu)

Bảng này áp dụng cho cả agent ngoài lẫn **hộp lệnh ngôn ngữ tự nhiên ngay trong UI** (UI-SPEC §16): người dùng gõ câu lệnh thẳng vào ⌘K trên trình duyệt, một model chạy qua chính router (client nội bộ "Assistant") dịch câu lệnh thành đúng các tool dưới đây, luôn dừng ở bản nháp để người dùng tự bấm Commit. Không có tool riêng cho hộp lệnh.

| Người dùng nói | Thao tác |
|---|---|
| "cho Cline dùng template Tiết kiệm" | `assign_template(Cline, <mọi loại>, template_Tiết_kiệm)` — hỏi lại nếu chỉ một số loại |
| "vision của Claude Code dùng dây Vision mạnh" | `assign_template(Claude_Code, VISION, template_Vision_mạnh)` |
| "tạo template riêng cho Cursor từ Chuẩn" | `clone_template(Chuẩn, "Cursor riêng")` rồi `assign_template(Cursor, <loại liên quan>, template_mới)` |
| "A-2 chặn text" / "đừng cho text vào A-2" | `set_attribute(A-2, TEXT, block)` |
| "A-2 chỉ nhận context dưới 200k" | `set_attribute(A-2, max_context, allow_up_to=200000)` |
| "giờ peak đừng chạy B-1" | `set_attribute(B-1, time_window{khung peak đã khai}, block)` |
| "lỗi 5xx thử lại 1 lần rồi nhảy" | `set_error_script(leg, [{on:5xx, action:retry, times:1, then:next_leg}])` |
| "429 thì đổi key, hết key thì nhảy" | `set_error_script(leg, [{on:429, action:next_key, then:next_leg}])` |
| "đưa B-1 lên đầu dây" | `move_leg(template, B-1, to_index=0)` |
| "bỏ C-1 khỏi template Chuẩn" | `remove_leg(template_Chuẩn, C-1)` |

## 5. Hàng rào an toàn

- Không bao giờ bịa provider/model/key/leg chưa có trong catalog.
- Không `allow` một capability mà model không có (server cũng sẽ chặn ở `validate`).
- Thao tác phá hủy — `delete_template`, gỡ leg cuối cùng của một dây, đổi gán template của client
  đang chạy production khi người dùng chưa ra lệnh rõ — phải trình diff và chờ xác nhận.
- Một task = một draft. Không sửa song song hai draft trên cùng template.
- `conflict` version không bao giờ được giải quyết bằng ghi đè cưỡng bức.
- Thay đổi thuộc tính của leg ảnh hưởng MỌI template chứa leg đó — phải simulate các template liên quan,
  và nêu rõ điều này trong báo cáo.

## 6. Ví dụ trọn gói

Lệnh: *"tạo template Tiết kiệm từ Chuẩn, gán cho Cline ở TEXT_TOOL; trong template đó
bỏ C-1 ra, A-2 chặn text, lỗi 5xx của A-2 thì thử lại 1 lần rồi mới nhảy"*

```
get_route_state()                                → version 42 (template Chuẩn: A-1 → B-1 → C-1)
create_draft(base_version=42)                    → draft d7
clone_template(d7, Chuẩn, "Tiết kiệm")           → template t-tk
remove_leg(d7, t-tk, C-1)
set_attribute(d7, A-2, TEXT, block)
set_error_script(d7, A-2, [{on:"5xx", action:"retry", times:1, then:"next_leg"}])
assign_template(d7, Cline, TEXT_TOOL, t-tk)
validate(d7)                                     → ok
simulate(d7, {template:t-tk, type:TEXT_TOOL})    → A-1 → B-1 (A-2 bị cổng TEXT chặn, bỏ qua êm) → RESP 200
simulate(d7, {template:t-tk, type:VISION})       → A-1 → A-2 → B-1 → RESP 200
commit(d7, base_version=42)                      → version 43
Báo cáo: "Đã tạo template Tiết kiệm (A-1 → A-2 → B-1), gán cho ô Cline·TEXT_TOOL; A-2 chặn TEXT;
          kịch bản 5xx của A-2: thử lại ×1 → nhảy. Simulate: text và vision đều tới RESP 200."
```

## 7. Ghi chú triển khai (ngoài phạm vi skill)

- UI người dùng và tool của agent sửa CÙNG một state; UI nhận cập nhật trực tiếp (SSE)
  khi agent commit — người dùng nhìn thấy thay đổi trên canvas ngay.
- WebMCP (`document.modelContext.registerTool`) có thể bọc lại chính các tool này cho
  agent trong trình duyệt sau này; hiện còn experimental (origin trial Chrome/Edge),
  không lấy làm nền.
- Định danh leg/chain dùng ID ổn định, không dùng vị trí hiển thị — kéo thả trên UI
  không làm agent lạc tham chiếu.
