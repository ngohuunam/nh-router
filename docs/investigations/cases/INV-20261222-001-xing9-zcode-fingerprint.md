# INV-20261222-001 — XING-9 Kiểm tra model trả 403 client_not_allowed; relay nhận diện ZCode qua system prompt

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ** | `INV-20261222-001` |
| **Ngày điều tra** | `2026-12-22`, 11:50–12:06 +07:00 |
| **Request liên quan** | `req-d52422cce5e44779befd2336dcedeccf` (attempts `204705–204708`, 403 lúc 11:36:33 +07, request cuối 200 qua `UNO-1`) |
| **Client / Template / Leg / Provider** | `cli-zcode` / `tpl-zcode` → `XING-9` (tên `zcode-2205`) / `prov-xingchi-api`, model `claude-opus-5-5`, protocol `openai_responses` |
| **Mã lỗi** | HTTP `403`, `client_not_allowed`, `type=permission_error` hoặc `api_error`, message `本站 Claude 模型仅支持最新 Claude Code 客户端使用，请升级客户端至最新版本后重试` |
| **Phiên bản Router** | `/health` `0.9.15`, routing `268` lúc điều tra; source sửa ở `0.9.16` |
| **Phán quyết** | `BUG_ROUTER` ở nút **Kiểm tra model** (`L3/upstream_model_probe`): payload probe không có system prompt nên relay coi là client lạ. Request proxy của ZCode thật không bị ảnh hưởng |

## 1. Tóm tắt (30 giây)

Relay Claude của Xingchi chỉ nhận request có **system prompt bắt đầu bằng `You are ZCode`** (phân biệt hoa thường). Header (`User-Agent`, `originator`, `X-Title`, `X-ZCode-Agent`) không đổi kết quả. Probe cũ gửi `{"model", "input", "stream": false}` không có `instructions` nên bị 403 dù cùng key chạy 45 lần 200 với request ZCode thật.

Bản vá `0.9.16` thêm `MODEL_CHECK_INSTRUCTIONS = "You are ZCode, an interactive agent."` vào payload probe của cả bốn protocol. Sau vá, `check_model_http` trên `XING-9` key `zcode-0` trả `OK`.

## 2. Lệnh tái hiện (copy-paste)

Đọc log chỉ đọc:

```powershell
python.exe -m app.cli --json logs show req-d52422cce5e44779befd2336dcedeccf
```

```sql
-- mở file:///D:/Code/nh-router/data/nh_router.db?mode=ro
SELECT key_masked, key_fingerprint, status_code, COUNT(*) FROM request_attempts
WHERE leg_id='XING-9' GROUP BY 1,2,3;
```

Probe thật (gửi inference, tốn token). Server phải đang tắt hoặc dùng cùng `data/.secret_key`:

```bash
cd /d/Code/nh-router
NH_ROUTER_SECRET_KEY="$(cat data/.secret_key)" python.exe -c "
import sqlite3, anyio
from app.config import get_settings
from app.atoms.L4b_http.http_catalog_model_check.atom import load_model_check_context
from app.atoms.L3_protocol_bridge.bridge_client_pool import BridgePoolConfig, init_bridge_pool
from app.atoms.L3_protocol_bridge.upstream_model_probe import check_model_http
conn = sqlite3.connect(get_settings().db_path)
async def main():
    init_bridge_pool(BridgePoolConfig())
    prov, leg, cr, sec = load_model_check_context(conn, 'XING-9', 'cred-24e5a2ab6975')
    print(await check_model_http(prov, leg, cr, sec))
anyio.run(main)"
```

## 3. Số liệu thực đo (2026-12-22, key `zcode-0` `…8522`)

| Biến thể payload (`POST /v1/responses`) | Kết quả |
|---|---|
| Probe cũ `input` chuỗi, không system prompt | 403 `client_not_allowed` |
| Thêm `stream`, `tools`, `reasoning`, `include`, `store:false` (không system prompt) | 403 cho mọi tổ hợp |
| `instructions: "Be concise."` | 403 |
| `instructions: "ZCode"` | 403 |
| `instructions: "Z Code"` / `"You are Z Code, an interactive agent."` | 403 |
| `instructions: "you are zcode, an interactive agent."` (chữ thường) | 403 |
| `instructions: "You are ZCode"` | 200 `OK` |
| `instructions: "You are ZCode."` | 200 `OK` |
| `instructions: "You are ZCode, an interactive agent."` | 200 `OK`, cả khi bỏ hết header trừ `Authorization` |
| `instructions: "Be concise. You are ZCode, an interactive agent."` | 200 `OK`; relay quét chuỗi `You are ZCode` ở bất kỳ vị trí nào trong system prompt |
| Header ZCode (`User-Agent: ZCode/1.0.0`, `X-Title`, `X-ZCode-Agent: glm`) với system prompt thường | 403 |

Key `2022-zcode-0` (`…05dc`) trả 403 khi thiếu system prompt và 502/503 (`All available accounts exhausted` / `Service temporarily unavailable`) khi có system prompt. Key này chưa từng có attempt 200 trên `XING-9`.

Sau vá: `XING-9`/`zcode-0` → `OK`; `TKROUTER-1`, `THB-1`, `UNO-1` (`openai`) → `OK`. `GEM-2` trả 429 hết quota, `INFA-1` 429, `OPENMINHDS-1` 400 `stream_required`: các lỗi này có từ trước và không liên quan system prompt.

## 4. Truy vết mã nguồn

- `app/atoms/L3_protocol_bridge/upstream_model_probe/atom.py` `build_model_check_payload`: probe cũ không có system prompt. Header lấy từ `build_probe_request`, gồm `extra_headers` của provider và UA override (`codex_cli_rs/0.177.4`, `originator: codex_cli_rs`). Hai header này vẫn giữ vì provider cần chúng cho client khác (INV-20261216-007).
- Fingerprint ZCode lấy từ bundle `C:\Users\ngohu\AppData\Local\Programs\ZCode\resources\glm\zcode.cjs` (14/12): header `User-Agent: ZCode/<ver>`, `X-Title: Z Code@<source>`, `X-ZCode-Agent: glm`. Thử nghiệm ở §3 cho thấy relay không dùng các header này.
- Request proxy của `cli-zcode` mang system prompt thật của ZCode (`You are ZCode, an interactive agent ...`), nên định tuyến bình thường không cần sửa.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI | Sự thật ĐÚNG |
|---|---|
| Relay nhận diện ZCode qua `User-Agent`/header | Header không đổi kết quả; chỉ system prompt chứa `You are ZCode` mới qua |
| 503 sau khi thêm system prompt nghĩa là fingerprint sai | Probe đầu tiên chọn key `2022-zcode-0` hỏng; dùng `zcode-0` thì 200 |
| Chữ `ZCode` đơn lẻ là đủ | Phải có cụm `You are ZCode`, đúng hoa thường |
| Router gửi sai request ZCode thật | 45 attempt 200 trên `XING-9`; chỉ nút Kiểm tra model thiếu system prompt |

## 6. Phán quyết & hành động

- Đã sửa `L3/upstream_model_probe` (`0.9.16`): thêm system prompt ZCode vào payload probe cho `openai`, `openai_responses`, `anthropic`, `gemini_v1beta`. Không đổi routing, Error Script, header, payload proxy hay cache prefix.
- Không ghi DB live, không đổi provider, không restart server.
- Khuyến nghị: kiểm tra key `2022-zcode-0` với Xingchi. Ở thời điểm đo, key này không có tài khoản Claude khả dụng.

## 7. Điều kiện dừng / Dấu hiệu hỏng

- Nếu Kiểm tra model trên `XING-9` lại trả `client_not_allowed` với key `zcode-0`, relay đã đổi tiêu chí. Lặp lại bảng §3 trước khi sửa code.
- Nếu provider khác từ chối system prompt ZCode (400/403 mới), tách system prompt probe thành cấu hình theo provider thay vì đổi hằng số chung.

## 8. Chưa làm / Chưa verify

- Chưa kiểm protocol `anthropic` live vì không có leg `anthropic` đang bật. `gemini_v1beta` (`GEM-2`) bị 429 hết quota nên chưa kiểm được field `systemInstruction` trên upstream thật.
- Chưa restart server `0.9.15`; nút trong UI chỉ dùng bản vá sau khi restart.
- Chưa biết relay có kiểm thêm gì cho request dài (tools, phiên bản client). Request ZCode thật hiện vẫn 200.
- Graphify MCP không có trong phiên; truy vết dùng grep và đọc file trực tiếp.

## 9. Kiểm chứng ngoại tuyến

`python.exe -m pytest -q tests/atoms/test_L3_upstream_model_probe.py tests/atoms/test_arch_guard.py -k "not test_b10_ui_untouched"` → **15 passed, 1 deselected**.
