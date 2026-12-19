# INV-20261217-002 — TKROUTER-1 trả 200 nhưng mọi request ghi cached_tokens = 0

| Trường | Giá trị |
|---|---|
| **Mã hồ sơ / ngày điều tra** | `INV-20261217-002` / `2026-12-17`, múi giờ `Asia/Saigon` |
| **Hiện tượng** | Các request gần đây qua `TKROUTER-1` có `cached_tokens = 0` và hit `0%`, dù input rất lớn |
| **Mốc chốt số liệu** | `2026-12-17T18:33:13.969+07:00`, `request_logs.timestamp` lớn nhất của `TKROUTER-1` tại lần truy vấn |
| **Phạm vi** | Toàn bộ `TKROUTER-1` trong DB đến mốc chốt; đối chiếu các leg khác trong ngày 17; một session DSH gần nhất |
| **Tuyến / model** | `prov-tokenrouter` → `TKROUTER-1` → `deepseek/deepseek-v4.1-flash-1214-free`, protocol `openai`, stream OpenAI Chat, nhiều client |
| **Runtime** | Startup gần nhất `2026-12-17T10:52:07.315Z`: `NH Router 0.9.0`, routing version `217`; `protocol-bridge 1.0.0` cài từ `D:\Code\protocol-bridge` |
| **Phán quyết** | **CHƯA ĐỦ BẰNG CHỨNG để quy lỗi cho một phía.** Đã khoanh vùng hiện tượng vào biên nhận `usage` của riêng `TKROUTER-1`; có khoảng trống tương thích thật ở parser Python, nhưng mã công khai TokenRouter HEAD lại chuẩn hóa đúng alias DeepSeek. Thiếu raw usage frame của production để phân biệt “upstream báo 0/không báo” với “bridge bỏ alias”. Chưa sửa source/live. |

## 1. Tóm tắt kết luận

Không phải cache bị bỏ khỏi toàn bộ hệ thống. Trong ngày 17, `OPENMINHDS-1`, `CFLAI-1`, `PIROUTER-2`, `OMNI-1`, `XING-8` và nhiều leg khác vẫn ghi `cached_tokens > 0`; request tích cực cuối cùng là `req-8da4e93436a345ff8ed89c06cd3498ab` trên `OPENMINHDS-1` lúc `15:52:33`, input `104984`, cached `82944`. Từ `16:00` đến mốc chốt chỉ còn `TKROUTER-1` và 11 hàng lỗi trước khi có leg; **1852 request `TKROUTER-1`, 1850 HTTP 200, mọi hàng cached = 0**. Toàn bộ lịch sử của leg này cũng vậy: **8890 request, 0 hàng có cached dương, tổng input 579.522.765 token, output 8.092.218, cache-write 0, cost 0**. Vì vậy đây không phải một request đơn lẻ bị mất cache.

“0%” trong DB hiện là **tỷ lệ trường `cached_tokens` được ghi nhận**, không phải bằng chứng độc lập rằng phía cung cấp không tạo cache. `TKROUTER-1` ngày càng chiếm toàn bộ lưu lượng sau 15:52, nhiều client và nhiều session cùng đi qua một leg/model này. Chuỗi 12 request DSH liên tiếp cùng `prefix_hash`, input tăng từ 61331 lên 86606, đều 200, đều cached 0, và mỗi request có `provider_request_id` khác nhau. Dữ liệu đủ để bác giả thuyết “chỉ một client hoặc một prefix đặc biệt”, nhưng chưa đủ để nói upstream không cache hay parser của router bỏ mất cache.

Có một khoảng trống mã nguồn xác định: `protocol-bridge 1.0.0` trong môi trường chỉ đọc cache từ nested `prompt_tokens_details.cached_tokens` (Chat) hoặc `input_tokens_details.cached_tokens` (Responses), không đọc các alias cấp `usage` như `prompt_cache_hit_tokens` của DeepSeek. Tái hiện trong bộ nhớ cho frame chỉ có alias hit 40 cho kết quả `cached=None`; frame nested cho `40`. Tuy nhiên mã công khai TokenRouter HEAD có `cacheReadAliasPaths` gồm chính các alias đó và test DeepSeek, rồi chuẩn hóa sang nested trước khi trả typed Chat. Nếu production chạy mã này thì bridge Python sẽ đọc được; nếu production cũ hơn/khác đi hoặc trả alias thô thì bridge sẽ ghi 0. Chưa xác định production trả field nào vì log chẩn đoán chỉ lưu shape/top-key, không lưu raw frame.

## 2. Lệnh tái hiện & truy vấn kiểm chứng

Chỉ đọc DB `D:\Code\nh-router\data\nh_router.db` bằng `sqlite3.connect(p.as_uri() + '?mode=ro', uri=True)`; không gọi inference mới, không mở khóa, không giải mã credential.

Các truy vấn chính:

```sql
SELECT count(*), sum(cached_tokens > 0), sum(cached_tokens), sum(cache_write_tokens),
       sum(input_tokens), sum(output_tokens), sum(status_code = 200), sum(status_code != 200)
FROM request_logs
WHERE leg_id = 'TKROUTER-1' AND timestamp >= :start AND timestamp <= :cutoff;

SELECT id, timestamp, request_id, request_type, status_code, input_tokens, cached_tokens,
       latency_ms, provider_request_id, prefix_hash
FROM request_logs
WHERE session_id = 'session-01ec4bcf-d80e-4fd9-9a3d-6c5f8bd2a29c'
  AND leg_id = 'TKROUTER-1'
ORDER BY timestamp DESC LIMIT 12;
```

Đối chiếu các leg khác trong ngày 17 bằng cùng cửa sổ thời gian; đối chiếu trạng thái bằng `request_attempts`, join qua `request_attempts.request_log_id = request_logs.id`. Không dùng `request_attempts.request_id` vì bảng attempt không có cột đó. `system_events` cho mốc startup; `diagnostic_events` cho thấy `NH_WIRE_TRACE upstream_res.has_usage = true` nhưng chỉ có shape/top key, không có giá trị usage thô. `data/logs/nh-router.log` không có dòng `cached_tokens`, `prompt_cache_hit_tokens` hoặc `prompt_tokens_details`.

## 3. Số liệu thực đo & chuỗi lân cận

### 3.1 Toàn bộ TKROUTER-1 đến mốc chốt

| Cửa sổ | Request | Có cached > 0 | Input token | Output token | HTTP 200 | Không 200 |
|---|---:|---:|---:|---:|---:|---:|
| Đến `18:33:13.969` toàn lịch sử | 8890 | 0 | 579522765 | 8092182 | 8838 | 52 |
| Từ `00:00` ngày 17 | 8270 | 0 | 549657831 | 7633869 | 8252 | 18 |
| Từ `16:00` | 1852 | 0 | 137992018 | 1652171 | 1850 | 2 |
| 1 giờ cuối (`17:33:13.969–18:33:13.969`) | 869 | 0 | 61718237 | 715560 | 869 | 0 |

Tất cả các cửa sổ trên có `sum(cache_write_tokens) = 0` và `sum(cached_tokens) = 0`. Từ `16:00` chỉ có `TKROUTER-1` và 11 hàng `leg_id = ''`; không có leg khác ghi nhận dương. Trong giờ cuối có 9 client (`cli-hermes-isb`, `-1`, `-2`, `-3`, `cli-dsh`, `cli-t3-muse`, `cli-t3-isb-1`, `-2`, `-3`), nên hiện tượng không giới hạn ở một client. Một số hàng có input nhỏ đến 175 token và nhiều hàng input rất lớn; tất cả đều 0 cache.

Bảng theo giờ, để thấy cache 0 liên tục trước thời điểm các client bị dồn về tuyến:

| Giờ +07 ngày 17 | Request TKROUTER-1 | Có cached > 0 |
|---|---:|---:|
| 00–11 | 4796 | 0 |
| 12 | 762 | 0 |
| 13 | 640 | 0 |
| 14 | 657 | 0 |
| 15 | 769 | 0 |
| 16 | 637 | 0 |
| 17 | 626 | 0 |
| 18, đến `18:33:13.969` | 589 | 0 |

Đối chứng trong ngày 17 trước khi chỉ còn TKROUTER-1: `OPENMINHDS-1` 502/502 hàng có cached dương, tổng cached 51.238.260; `CFLAI-1` 268/268, 29.052.667; `PIROUTER-2` 89/89, 9.291.854; `OMNI-1` 53/53, 7.955.362; `XING-8` 39/39, 5.880.346. Vì vậy parser/log đang ghi được cache trên các leg khác cùng ngày; lỗi không phải “DB luôn để cached 0”.

### 3.2 Chuỗi 12 request liên tiếp cùng session DSH và cùng leg

Session `session-01ec4bcf-d80e-4fd9-9a3d-6c5f8bd2a29c` có 101 hàng, tất cả trên `TKROUTER-1`, tất cả cached 0, tổng input 9.181.811. Bảng dưới là 12 hàng cuối theo thứ tự thời gian tăng; tất cả HTTP 200, `request_type = VISION`, `prefix_hash = 68cfa945c427daf63fe6af910943e45a`, `cached_tokens = 0`. Latency là tổng độ trễ request trong DB, không phải phép đo phía vendor.

| Kết thúc +07 | Request ID | Input | Latency (s) | provider_request_id |
|---|---|---:|---:|---|
| 18:25:46 | `req-019844784bf24b5a85afd70bc35b148f` | 61331 | 14.715 | `cc3fe10870fdb988ca660e2ffc10c0dd` |
| 18:26:05 | `req-2691a7e4bc3c4b09aaf6265211045fb8` | 62261 | 9.578 | `8ab74283ecb1231c35e7e3aed2b0ec29` |
| 18:26:30 | `req-09b777fac8fd431e8cb90fc7c550df49` | 65815 | 21.463 | `0e109121fad81c86799c26bf669d6d27` |
| 18:26:43 | `req-7300299f13fb44a4ac0941a53957b2b7` | 67181 | 8.291 | `cb03c46c11c037ff737fd8a944ecc303` |
| 18:27:32 | `req-5bb31270a50a42fab8a9a23c2fef8108` | 69293 | 33.374 | `d83b14c6a89ed6c40aaeb43d686b32cd` |
| 18:27:59 | `req-3e9a37757bd9496c8b0653e657a11360` | 71266 | 23.456 | `08b18621d662b79a5781ea0c9d3d504a` |
| 18:28:50 | `req-7231e3e72e6d4121ba12124d8f4601fc` | 74631 | 36.358 | `204613e4ddf031c7fcde6878db176325` |
| 18:29:46 | `req-73fb3c3c83fd4188886412d89e3dc88e` | 77591 | 51.445 | `2c0814e90de195be6eca6e4a5035d7cc` |
| 18:30:11 | `req-cfe6759fbef841e18702580435e07d4a` | 79964 | 13.527 | `49960693dbacd0415a2ae95c45179f02` |
| 18:30:48 | `req-ae7ca9545da5486ea1a47a88867df760` | 82281 | 26.965 | `4f02ae55f10835489d207bbee75b181d` |
| 18:31:08 | `req-97d3ec3aea164dee8b4fe89232022545` | 84463 | 13.046 | `9a2c9f5deba5a1d1b26e211f812eb588` |
| 18:31:33 | `req-567a44e19d0e41a4bc6fe6fc0629d0b9` | 86606 | 13.278 | `ea4037244399bf703892fbd5bd0d9c9d` |

Input tăng liên tục và prefix hash bất biến là bằng chứng lịch sử được gửi nối tiếp; provider request ID đổi ở từng lượt nên không phải cùng một response bị đếm lặp. Không có cached dương ở bất kỳ lượt nào. Dữ liệu DB không chứa nội dung prompt hay raw usage nên không thể tự tính lại cache từ prompt.

## 4. Truy vết mã nguồn & cơ chế

### 4.1 Phía nh-router / protocol-bridge đang cài

`protocol-bridge` cài editable tại `D:\Code\protocol-bridge\src\protocol_bridge`, metadata `1.0.0`, checkout nhánh `feat/chat-response-envelope`; `pyproject.toml` của nh-router yêu cầu `protocol-bridge>=1.0.0`. Trong `usage.py`:

- `extract_canonical_usage(body_or_event, proto)` ở dòng 37 gọi `_extract_openai_chat_usage` ở dòng 194 cho Chat.
- Nhánh Chat chỉ đọc `prompt_tokens_details.cached_tokens` khi tạo canonical cached (khoảng dòng 199–201).
- Nhánh Responses chỉ đọc `input_tokens_details.cached_tokens` (khoảng dòng 220–223).
- Không có nhánh đọc alias cấp `usage`: `prompt_cache_hit_tokens`, `prompt_cache_miss_tokens`, `cache_read_tokens`, `cache_read_input_tokens`, `cached_tokens`.

Tái hiện thuần Python, không gửi mạng, không sửa file:

```text
extract_canonical_usage({"usage":{"prompt_tokens":100,"completion_tokens":10,
  "total_tokens":110,"prompt_cache_hit_tokens":40,"prompt_cache_miss_tokens":60}}, "openai")
→ input=100, cached=None, cache_write=0, output=10

extract_canonical_usage({"usage":{"prompt_tokens":100,"completion_tokens":10,
  "prompt_tokens_details":{"cached_tokens":40}}}, "openai")
→ input=100, cached=40, cache_write=0, output=10
```

Frame chỉ có alias hit 40 bị mất cached; frame nested cùng giá trị vẫn giữ. Kết quả `None` không thể trở thành cache hit khi ghi log; đây là lỗ hổng tương thích thật của bản bridge đang cài. Nó chưa chứng minh production TokenRouter gửi frame dạng nào.

Luồng live cũng đi qua extractor này: `app/atoms/L3_protocol_bridge/stream_live_sse/atom.py:86-91` tạo stream translator với `include_usage=True`, nạp frame bằng `tr.feed_sse_bytes(seg)`, và dòng 221 lấy `usage = tr.get_usage()`. Phía `stream_openai.py:289-291`, khi chunk có usage, gọi `extract_canonical_usage({'usage': obj['usage']}, 'openai')`. Đường non-stream `app/atoms/L3_protocol_bridge/stream_sse_consumer/atom.py:101-118` dùng cùng extractor cho usage body. Vì cả 8890 hàng TKROUTER-1 đều protocol `openai`/`src_proto=openai`, khoảng trống này áp dụng cho cả stream và non-stream.

### 4.2 Đối chiếu mã công khai TokenRouter — chỉ là tham chiếu, không phải production

Đã clone nông/sparse mã công khai vào `C:\Users\ngohu\AppData\Local\Temp\tr_src_ro_20261217`, commit duy nhất `aa8a00afdfbd6992621bc682fe07c9b68fca2d52` ngày `2026-12-17T14:50:07+08:00`. Shallow clone không cho biết production chạy commit nào hay ngày thêm code. Không sửa clone.

Trong checkout công khai:

- `backend/internal/protocol/openai/usage.go:37` có `cacheReadAliasPaths = []string{"cache_read_input_tokens", "cache_read_tokens", "cached_tokens", "prompt_cache_hit_tokens"}`. Parser dùng alias này cho accounting và chuẩn hóavề nested detail.
- `usage_test.go` có ca `{"deepseek", {"prompt_cache_hit_tokens":60,"prompt_cache_miss_tokens":40,"completion_tokens":10}, input 100, cache read 60}` và các ca ưu tiên nested/alias. Đây là test công khai của HEAD, không phải test chạy trên instance TokenRouter thật.
- `types.go`/`usage.go` chuẩn hóa Chat usage qua `ResponsesUsage`: `ChatUsage.UnmarshalJSON` gọi `ChatUsageFromResponses`, và `ChatUsageFromResponses` gắn `PromptTokensDetails.CachedTokens = details.CachedTokens` (khoảng `usage.go:73–113`). `CachedTokens` có `omitempty`, nên giá trị dương sẽ đi ra trong nested `prompt_tokens_details.cached_tokens`, là field bridge Python đọc được.
- Model trong DB là `deepseek/deepseek-v4.1-flash-1214-free`; pricing công khai có đúng model ID này, ratio 0. Tài liệu công khai nói DeepSeek V4.1 Flash hỗ trợ context caching nhưng cache hit không được bảo đảm. Không có câu nào trong hai đoạn tài liệu kiểm tra khẳng định model free này luôn trả một field cụ thể hoặc không bao giờ cache.

Do đó hai kịch bản đều còn sống:

1. **Phía nhận usage/upstream hoặc bản production TokenRouter** thực sự trả cached 0/không trả trường này cho model free, ví dụ do chính sách cache của upstream. Khi đó log 0 là đúng dữ liệu nhận được, không có bug router đã chứng minh.
2. **Phía bridge đang cài** nhận alias thô kiểu DeepSeek (hoặc production chưa chuẩn hóa) rồi bỏ trường đó. Khi đó `cached_tokens` hiển thị 0 dù upstream có hit; đây là bug tương thích ở nh-router/protocol-bridge.

Không thể chọn 1 hay 2 bằng log hiện có. Chỉ cần lấy một raw `usage` JSON/SSE terminal frame của cùng leg và model là phân biệt được ngay: nếu alias `prompt_cache_hit_tokens > 0` hoặc `cache_read... > 0` thì là khoảng trống parser; nếu nested `cached_tokens = 0`, không có trường cache, hoặc provider xác nhận không cache cho model này thì là hành vi upstream.

## 5. Nhận định SAI → Sự thật ĐÚNG

| Nhận định SAI dễ suy ra | Sự thật ĐÚNG theo dữ liệu |
|---|---|
| “Cache 0% toàn hệ thống.” | Chỉ riêng `TKROUTER-1` là 0; các leg khác cùng ngày vẫn có cached dương. Từ 16:00 lưu lượng bị dồn vào TK nên biểu đồ tổng mới nhìn giống 0 toàn cục. |
| “DB đang bỏ cached_tokens vì lỗi ghi log.” | Các leg khác ghi cached dương và hit cao; riêng TKROUTER-1 mới là 8890/8890 hàng bằng 0. Đây là vấn đề theo leg/model/boundary usage, không phải cột DB luôn mất. |
| “Request ngắn hoặc prefix đổi nên không cache.” | 12 lượt DSH có cùng prefix hash, input tăng dần 61k–86k, nhiều client khác cũng vậy, tất cả 0. Chưa có raw prompt để định lượng cacheability, nhưng không thể giải thích chỉ bằng request đơn lẻ. |
| “Chỉ cần thêm đọc alias DeepSeek vào protocol-bridge là chắc chắn sửa xong.” | Đó là khoảng trống tương thích có thật nhưng chưa chứng minh đây là nguyên nhân live. TokenRouter HEAD công khai đã chuẩn hóa alias sang nested; production có thể khác HEAD hoặc phía vendor thực sự không trả hit. Cần raw frame trước khi sửa và tuyên bố nhân quả. |
| “Giá model bằng 0 nên chắc chắn không có cache hit.” | Không suy được. Giá 0 và caching là hai chính sách khác nhau; tài liệu nói caching available nhưng không bảo đảm hit. Cần usage thật hoặc xác nhận provider. |
| “cached_tokens = 0 trong DB nghĩa là upstream chắc chắn gửi cached = 0.” | DB chỉ phản ánh canonical usage mà bridge hiểu được. Frame alias DeepSeek hit 40 bị extractor trả `cached=None`; chưa có raw frame nên không được đồng nhất log 0 với upstream 0. |

## 6. Phán quyết, khuyến nghị & hành động

**Phán quyết tạm:** `CHƯA ĐỦ BẰNG CHỨNG — hiện tượng khu trú ở TKROUTER-1, nguyên nhân cuối cùng nằm ở dữ liệu usage thô của production vendor/route HAY khoảng trống tương thích của protocol-bridge đang cài; chưa chọn được một bên.` Không có bằng chứng để gọi đây là lỗi logic routing thông thường, cũng không thể nói “cache 0 là bình thường của model” khi chưa có raw usage hoặc phản hồi provider.

Khuyến nghị kế tiếp, chỉ thực hiện khi người dùng muốn mở rộng:

1. **Thu một bằng chứng raw tối thiểu**: một request thử cùng `TKROUTER-1`/model, giữ nguyên điều kiện bình thường, chụp đúng terminal `usage` SSE hoặc JSON non-stream (chỉ token counters, không lưu nội dung prompt/secret). So sánh trực tiếp: top-level alias hit, nested `prompt_tokens_details.cached_tokens`, hoặc hoàn toàn không có trường. Đây là điều kiện cần để chốt phán quyết.
2. Nếu raw cho thấy alias hit > 0 bị bridge bỏ qua, sửa **protocol-bridge** để chuẩn hóa alias DeepSeek (và thêm test hồi quy stream/non-stream), sau đó mới xét bump version/rebuild theo quy trình. Không cần sửa routing nếu canonical usage đã đúng sau sửa parser.
3. Nếu raw cho thấy nested cached = 0 hoặc không có field, gắn bằng chứng và gửi TokenRouter/vendor hỏi chính sách cache/báo usage cho model free; không che hiện tượng bằng cách ép cached giả hay sửa log. Theo dõi riêng hit rate của leg TK; nếu các leg khác còn hit, không kết luận cache hệ thống hỏng.

Không đề xuất đổi leg/key chỉ để “né cache 0”: chưa có bằng chứng qualifier khác hay cache chắc chắn hit, và luân chuyển tùy tiện có thể làm giảm cache. Chưa có hành động source nào được thực hiện trong hồ sơ này.

## 7. Điều kiện dừng / khi nào mở lại

- **Dừng điều tra bản này khi** đã xác định phạm vi DB (chỉ TKROUTER-1), kiểm tra chuỗi cùng session/prefix, kiểm tra code Python và đối chiếu công khai TokenRouter; không đủ raw frame nên giữ phán quyết chưa đủ bằng chứng.
- **Mở lại ngay** khi có raw `usage` frame của một request 200 trên `TKROUTER-1` cho model `deepseek/deepseek-v4.1-flash-1214-free`, hoặc khi TokenRouter xác nhận chính sách cache/báo usage cho model này, hoặc khi xuất hiện cached > 0 trên leg này (chứng minh bridge đọc được ít nhất một dạng response và làm hẹp kịch bản).
- Nếu thu được raw frame top-level alias hit dương, mở điều tra bug tương thích parser; nếu nested/không có trường trong nhiều mẫu, mở ticket phía vendor thay vì coi là bug routing đã biết.

## 8. Chưa làm / Chưa verify

- Chưa gửi request inference mới tới TokenRouter; chưa dùng credential thật và chưa giải mã/mở khóa bí mật. Raw usage production vì vậy vẫn chưa có.
- Chưa bật debug làm lộ nội dung prompt/response, chưa chụp raw SSE thật; chỉ đọc DB read-only, tài liệu/code công khai và log siêu dữ liệu sẵn có.
- Chưa xác định bản production TokenRouter chạy commit nào; chỉ đọc HEAD tại thời điểm clone nông. Không suy từ test/source HEAD rằng production đã chạy đúng logic đó.
- Chưa sửa `protocol-bridge`, chưa sửa routing/source nh-router, chưa restart server, chưa thay đổi `data/tokenrouter_llms_ro.txt`, pricing hay cấu hình nào. Chỉ tạo hồ sơ và cập nhật INDEX.
- Chưa chứng minh cache thực sự hit 0 hay hit dương; chưa định lượng cacheability của prompt và chưa loại trừ hoàn toàn việc upstream free tier không trả cache. DB không giữ raw prompt/SSE/usage frame nên không thể tự verify từ log hiện tại.
- Chưa chạy full test suite; thay đổi chỉ là tài liệu nên không có test source mới hay build UI.

## 9. Kiểm chứng ngoại tuyến

- Mở SQLite bằng URI `mode=ro`, truy vấn trực tiếp `request_logs`; không dùng ghi DB. Các số ở §3 lấy đúng mốc chốt `2026-12-17T18:33:13.969+07:00`; hàng mới hơn do lưu lượng live tiếp tục tăng bị loại khỏi mốc này.
- Đối chiếu `system_events`: startup gần nhất `NH Router 0.9.0 started` lúc `10:52:07.315Z`, routing version 217; không dùng mốc startup 00:10:48 của hồ sơ khác.
- Đối chiếu `diagnostic_events`/`NH_WIRE_TRACE`: có `upstream_res.has_usage = true` cho request mẫu, nhưng payload chỉ lưu shape/top-key và timeline, không có giá trị `cached_tokens`/alias; xác nhận giới hạn bằng chứng của log, không suy ra raw frame từ log này.
- Chạy hàm Python của `protocol-bridge` trong bộ nhớ với hai frame giả (alias DeepSeek và nested canonical), không sửa package: alias hit 40 → cached `None`; nested hit 40 → cached `40`. Đây là tái hiện lỗ hổng parser, không phải tái hiện production input.
- Đọc source công khai TokenRouter đã clone nông; xác nhận `cacheReadAliasPaths`, test DeepSeek và đường chuẩn hóa `ChatUsageFromResponses` → nested `PromptTokensDetails.CachedTokens`. Không chạy test Go hay kết nối API bằng key.
- Không có source code nào bị thay đổi; không chạy `npm run build` vì docs-only. Sau khi cập nhật hồ sơ, chạy `python.exe -m pytest -v tests/test_design_spec.py` để kiểm tra guard tài liệu nếu môi trường cho phép.
