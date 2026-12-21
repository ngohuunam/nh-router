# INV-20261220-001 — WB-1 trả 400 model cooldown, Error Script dừng đúng cấu hình

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261220-001` |
| **Ngày xảy ra / điều tra** | `2026-12-20 04:02:25Z` (`2026-12-20 11:02:25 +07:00`) |
| **Request chính** | `req-1f58d5a7d1c049839ffddb4d29c554af` (`request_logs.id = 113624`, `request_attempts.id = 170836`) |
| **Chuỗi liên quan** | 18 request 400 trên `WB-1`, `2026-12-20 11:02:25.805–11:03:05.015 +07:00`; ví dụ thêm `req-d7c050c1b86941ffab5713e0ee4c9530` (`113625`/`170837`) và `req-3261ed1991dc43bc90075d7e23e3cf30` (`113632`/`170844`) |
| **Session / Turn** | `session-afa42c8b-0154-4055-b56d-8bcd15771302` / `turn_3_07328b6d`; hai session khác cũng có lỗi trong burst |
| **Client / Template / Leg / Provider** | `cli-dsh` / `tpl-dsh` / `WB-1` (`prov-workbuddy-core`, `global:deepseek-v4.1-flash`) |
| **Mã lỗi / Cảnh báo** | HTTP `400` · attempt `error_class=4xx` · `error.code=model_unavailable` · `gateway_hint` nêu `model_blocked` / upstream `6004 model rate limit` · không ghi cảnh báo Wire |
| **Phiên bản Router lúc xảy ra** | Request ghi `config_version=246`; phiên bản ứng dụng runtime không nằm trong request log. Source hiện tại ở checkout ghi `0.9.3`; không suy ra runtime từ đó. |
| **Phán quyết** | `UPSTREAM_CAPACITY_OR_POLICY_LIMIT` + `EXPECTED_ROUTING_BEHAVIOR` (`4xx=stop`) |

## 1. Tóm tắt kết luận (Đọc 30 giây)

Trong 40 giây có 18 request mới đều gửi tới `WB-1`; mỗi request chỉ có một upstream attempt và Error Script ghi `script_action=stop`. Upstream WorkBuddy trả HTTP 400 với `model_unavailable`, thông báo model đang cooldown/không nhận model và gợi ý thử model khác; một số body còn chứa mã vendor `6004` (frequency limit). Router phân loại đây là 4xx thông thường, không phải HTTP 429, lỗi key, quota subscription hay lỗi hạ tầng. Cấu hình `WB-1` dùng preset `standard`, trong đó `4xx=[stop]`, nên không có attempt chuyển sang leg tiếp theo.

Đây không phải guard hoặc giới hạn request chặn một bước failover đã được chọn, cũng không phải lỗi sau commit SSE. Các lần lỗi là các request HTTP độc lập do client tiếp tục gửi; trong từng request, stop là hành động được ghi nhận. Nhiều request thành công cùng session/leg ngay trước burst vẫn dùng cùng prefix và key, cache thường khoảng 98–99%.

## 2. Lệnh tái hiện & Truy vấn kiểm chứng (Copy-Paste)

Các truy vấn dưới đây chỉ đọc `data/nh_router.db` qua URI `mode=ro`; chúng không gửi request tới upstream và không giải mã credential.

```powershell
@'
import sqlite3
from pathlib import Path
p = Path("data/nh_router.db").resolve()
c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
c.row_factory = sqlite3.Row
for r in c.execute("""
select l.request_id,l.timestamp,l.session_id,l.turn_id,l.config_version,
       l.leg_id,l.status_code,l.path_full,a.id attempt_id,a.script_action,
       a.error_class,a.error_code,a.error_message
from request_logs l join request_attempts a on a.request_log_id=l.id
where l.timestamp between 1797739345 and 1797739390
  and l.leg_id='WB-1' and a.status_code=400
order by l.timestamp
"""):
    print(dict(r))
for r in c.execute("select id,error_script_preset,error_script_json from legs where id='WB-1'"):
    print("WB-1 script:", dict(r))
'@ | python -
```

## 3. Số liệu thực đo & Diễn biến chuỗi lân cận

- 18/18 request trong khoảng 11:02:25.805–11:03:05.015 +07:00 là `400`, `error_class=4xx`, `leg_id=WB-1`, `attempt_no=1`, `attempt_kind=upstream_call`, `script_action=stop`, `gate_reason` rỗng, `recovered=0`; mỗi request có đúng một attempt và `path_full=WB-1 (4xx)`.
- Burst trải trên 3 session, gồm request `TEXT_TOOL` và `VISION`; cùng model `global:deepseek-v4.1-flash`, cùng `config_version=246`, client `cli-dsh`. Không có 429, 5xx, timeout, gate-blocked hoặc attempt sang leg dự phòng trong cụm này.
- Body upstream nhất quán: `error.code=model_unavailable`; `gateway_hint` báo “1 account(s) cooling down or not taking this model”, unblock lúc `2026-12-20T13:02:25+07:00`, `upstream: 6004 model rate limit`; message nói model không khả dụng trên mọi account và “try another model”. Một số response lồng body vendor `code=6004`, `usage exceeds frequency limit` và reset time. `request_attempts.error_code` rỗng vì `6004` nằm trong body lồng/chuỗi thông báo, không phải mã HTTP có cấu trúc mà classifier dùng để đổi nhóm lỗi.
- Trong `session-4b641b36-ab47-4021-bee2-b2dea4736257`, có nhiều request `WB-1` thành công ngay trước nhóm lỗi, cùng `prefix_hash=b9fc43b882daacba9498e31caf56337b` và key hiển thị `sk-••••••••kmFi`; cache ở các request sát trước đạt khoảng 98.31–99.84%, latency khoảng 2.5–8.1 giây. Sau đó sáu request liên tiếp trong session ghi 400/stop.
- Trong `session-afa42c8b-0154-4055-b56d-8bcd15771302`, 10 request thành công trước burst giữ `prefix_hash=4654ea63f9086cb9027228c442560c0b` và cùng key mask; cache các request thành công sát lỗi là 97.88–99.79% (một request trước đó là 71.23%). Sáu request sau 11:02:25 đều 400/stop. Session thứ ba cũng có request thành công trước và năm request 400/stop.
- Request lỗi có `input_tokens=0`, `cached_tokens=0` ở final log vì upstream không cấp usage cho HTTP 400; đây không phải bằng chứng cache bị mất. Không thấy bằng chứng cho thấy router đã thử đổi leg rồi bị gate chặn.

## 4. Truy vết mã nguồn Liên-Repo & Phân tích cơ chế

- `app/atoms/L2_domain/error_script_classifier/atom.py::classify_upstream_failure()` xử lý các tín hiệu xác thực/quota/turn-limit/429 và relay cụ thể trước. Khi status vẫn là 400–499, nhánh cuối trả `error_class="4xx"` và `is_client_4xx=True`. Không có classifier cho `model_unavailable`, `model_blocked` hoặc vendor code 6004.
- SQLite ghi cấu hình hiện hành của leg `WB-1` là preset `standard`, với `4xx: [{"action":"stop"}]`. Quan trọng hơn, ngay trên chính các request lịch sử này, attempt log ghi `script_action=stop`, xác nhận hành động đã chạy trong runtime lúc đó.
- `tpl-dsh` mở rộng qua `tpl-cn-relay-gpt` và `tpl-free-good`; `WB-1` nằm trong nhánh relay. Error Script của leg kết thúc request ngay tại `WB-1`, nên các leg sau trong chuỗi không được xét. Bằng chứng request ghi `config_version=246`; metadata hiện đã sang version 247 sau thời điểm burst, vì vậy cấu hình DB hiện tại chỉ dùng để đối chiếu, còn `script_action` trên attempt là bằng chứng lịch sử trực tiếp.
- Mẫu lỗi là HTTP JSON trước nội dung SSE: không có post-commit, `tap_mode` hay byte boundary liên quan. Đây không phải tình huống cần failover cùng key sau lỗi 5xx; upstream nói rõ model/account đang bị giới hạn nhưng biểu diễn thành status 400.

## 5. Nhận định SAI ban đầu → Sự thật ĐÚNG (Anti-Regression Lesson)

- **SAI:** Router bỏ qua `next_leg` dù 4xx đáng lẽ phải chuyển tuyến, hoặc một gate âm thầm chặn leg kế.
- **ĐÚNG:** Error Script không chọn `next_leg`: response được phân loại là generic 4xx và preset `standard` của `WB-1` chọn `stop`. Log một attempt, `path_full=WB-1 (4xx)` và `gate_reason` rỗng khớp chính xác hành vi đó.
- **SAI:** 400 này là bằng chứng payload client sai hoặc cache bị hỏng.
- **ĐÚNG:** Body upstream nêu model cooldown/frequency limit; request lỗi không có usage. Các request cùng prefix/key trước đó vẫn thành công với cache cao. Nguyên nhân 400 thuộc hạn mức/chính sách upstream; việc lặp lại mỗi request không làm router tự bỏ qua `4xx=stop`.

## 6. Phán quyết, Đề xuất hướng xử lý / Giải pháp & Hành động đã thực hiện

- **Khuyến nghị làm ngay:** Nếu cần tiếp tục dùng cùng model khi `WB-1` báo `model_unavailable`, đặt custom rule hẹp trên riêng leg `WB-1`: `status_codes=[400]`, `body_pattern="model_unavailable"`, `steps=[{"action":"next_leg"}]`. `custom_rules` được xét theo thứ tự first-match trước rule lớp 4xx; matcher cắt cửa sổ 4096 ký tự. Xác nhận bằng mô phỏng/offline trước khi commit. Không đổi `4xx` mặc định của toàn bộ leg/provider.
- **Tùy chọn tối ưu:** Nếu WorkBuddy có thể chuẩn hóa lỗi này thành HTTP 429 có cấu trúc ở adapter/provider, router sẽ dùng chính sách `429` đang có; chỉ làm khi hợp đồng upstream được xác nhận. Không suy diễn mọi HTTP 400 có nhắc “limit” thành quota hoặc tự động cooldown key.
- **Giữ nguyên theo thiết kế:** `standard 4xx=stop` phù hợp với lỗi schema/validation phổ thông và ngăn gửi payload sai sang hàng loạt leg. Khi failover, yêu cầu sẽ đổi leg và có thể làm cache prefix trên provider đích lạnh; cache hiện tại trước lỗi vẫn bám cùng `(WB-1, credential)` với cache lân cận cao. Vì lỗi xảy ra trước SSE, không có khác biệt `tap_mode=False/True` cần xử lý.
- Phiên này chỉ truy vấn SQLite read-only, đọc source/docs và đối chiếu request lân cận. Không sửa Error Script live, không gửi probe tốn hạn mức, không giải mã secret và không restart process.

## 7. Điều kiện dừng / Dấu hiệu hỏng (Khi nào phải mở lại thành Bug Fix)

- Mở lại thành `ROUTER_OR_BRIDGE_BUG` nếu một request mới có cùng class 4xx và cùng cấu hình tường minh `next_leg` nhưng attempt vẫn ghi `stop`, hoặc nếu có log cho thấy `next_leg` đã được chọn rồi bị guard/budget chặn mà path không ghi lý do đó.
- Mở lại phân tích upstream nếu WorkBuddy tiếp tục trả 400 sau thời điểm unblock nêu trong body, hoặc cùng model/model ID có response 200 đồng thời response `model_unavailable` mà không có thay đổi account/config có thể giải thích.
- Dừng điều tra nếu muốn xác minh bằng live probe mà probe sẽ tiêu quota/chi phí upstream; cần người dùng cho phép probe có mục tiêu cụ thể.

## 8. Chưa làm / Chưa verify

- Chưa kiểm chứng bằng request thật sau thời điểm unblock; chưa kiểm tra trạng thái account nội bộ của WorkBuddy.
- Chưa xác nhận `WB-1` custom rule đã được commit hay tác động lên fallback/cache của một request thực; đây là đề xuất, không phải thay đổi đã thực hiện.
- Request log không lưu phiên bản ứng dụng runtime; chỉ xác nhận request dùng `config_version=246`. Không suy ra runtime version từ source checkout.
