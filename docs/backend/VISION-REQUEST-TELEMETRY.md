# Telemetry Request VISION Zero-Content (`0.7.14`, 2026-12-11)

> **Trạng thái:** `APPROVED / IMPLEMENTED` (source `0.7.14`), **chưa rollout, chưa verify live/upstream thật**.
> **Mục tiêu:** trả lời được "request VISION này mang bao nhiêu ảnh, ở đâu, byte/kích thước bao nhiêu, có bị cắt khi scan không, catalog cho phép bao nhiêu context" **mà không lưu nội dung ảnh, prompt, URL, file ID hay text**.
> **Nguồn code:** `app/atoms/L0_foundation/vision_image_probe/`, `app/atoms/L0_foundation/vision_payload_metrics/`, `app/atoms/L3_protocol_bridge/vision_request_diagnostics/`.
> **Liên quan:** [LOGGING-SPEC](LOGGING-SPEC.md) §3.3 (taxonomy), §5 (Adaptive Zero-Content); [ATOM-DEV-GUIDE](ATOM-DEV-GUIDE.md); hồ sơ điều tra gốc [`INV-20261211-003`](../investigations/cases/INV-20261211-003-xing9-turn4-postcommit-timeout.md) §9.3.

---

## 1. Vì sao có telemetry này

Điều tra `INV-20261211-003` cho thấy metadata hiện có **không đủ** để trả lời câu hỏi "ảnh/context có phải nguyên nhân timeout 330s sau commit không":

- `NH_WIRE_TRACE` chỉ giữ **loại input ở mức đầu** (`input`/`messages`) kèm số lượng, không đếm ảnh lồng trong lịch sử tool output, cũng không có byte/kích thước.
- `request_classifier` chỉ ước lượng token bằng `chars/4 + 256*token mỗi ảnh`; không biết ảnh thật lớn hay nhỏ.
- Log client (ZCode) chỉ có `attachmentCount` của message mới nhất, không phản ánh ảnh nằm trong tool result cũ.

Telemetry này bổ sung **số liệu đo được, zero-content** ở ba thời điểm: ngay khi nhận request (`inbound`), trước translation (`client_req`), và sau translation (`upstream_req`). Nhờ vậy có thể phân biệt "ảnh có mặt trong payload router nhận" với "ảnh còn sống sau khi bridge dịch sang protocol đích".

---

## 2. Sự kiện phát ra

### 2.1. `NH_VISION_REQUEST_METADATA`

| Thuộc tính | Giá trị |
|---|---|
| Bảng | `diagnostic_events` |
| `severity` | `INFO` |
| `category` | `vision_request` |
| `source` | `vision_request_diagnostics` |
| Dedupe key | `(source, event_code, stage, attempt_no)` |
| Giới hạn | `context_json <= 4096` bytes (`cap_json_bytes`) |
| Retention | như `INFO` khác: `60` ngày (tham gia ngưỡng `NH_ROUTER_MAX_DB_MB`) |

Chỉ phát khi **profile phân loại là `VISION`** (có ít nhất một ảnh được classifier nhận ra). Request `TEXT`/`TOOL` không sinh sự kiện, không tốn scan.

`context_json`:

```json
{
  "schema_version": 1,
  "stage": "inbound | client_req | upstream_req",
  "protocol": "openai | openai_responses | anthropic | gemini_v1beta | unknown",
  "image_count": 3,
  "source_counts": {"data_url": 2, "file_id": 1},
  "location_counts": {"tool_result": 2, "user": 1},
  "detail_counts": {"high": 2, "unspecified": 1},
  "inline_encoded_chars": 18342,
  "inline_decoded_bytes_estimate": 13756,
  "unknown_byte_images": 1,
  "dimensions_known": 2,
  "max_width": 2048,
  "max_height": 1536,
  "total_pixels": 6291456,
  "image_tiles_512": 24,
  "text_chars_observed": 41820,
  "scan_truncated": false,
  "images_sample": [{"index": 0, "location": "user", "detail": "high", "source_kind": "data_url",
                     "mime_type": "image/png", "encoded_chars": 9102, "decoded_bytes_estimate": 6826,
                     "width": 2048, "height": 1536, "dimensions_status": "known"}],
  "image_tokens_reference_low": 255,
  "image_tokens_reference_high": 1275,
  "image_tokens_reference_unknown": 1,
  "max_image_decoded_bytes_estimate": 6826,
  "max_image_pixels": 3145728,
  "estimate_method": "legacy_openai_85_170_downscale_reference_only",
  "actual_usage_source": "request_attempt_upstream_usage_when_present",
  "budget": {
    "max_context": 512000,
    "allow_context_up_to": 256000,
    "allow_output_up_to": 8192,
    "requested_max_output": 4096,
    "routing_estimated_context_tokens": 123456,
    "routing_image_tokens_each": 256,
    "input_tokens": null,
    "limits_source": "catalog_not_vendor_verified"
  }
}
```

Ghi chú trường **bắt buộc hiểu đúng**:

- `image_count` / `*_counts` chỉ tính **ảnh đã được nhận diện**, không phải ảnh thực tế trong bài toán của người dùng.
- `inline_encoded_chars` / `inline_decoded_bytes_estimate` chỉ dành cho nguồn **inline** (data URL/base64). Nguồn `url`/`file_id` luôn `0` và được đếm vào `unknown_byte_images` — xem §5.
- `max_*` lấy trên **mọi ảnh đã quan sát kể cả ảnh sau ba mẫu**; `images_sample` chỉ giữ tối đa `3` mục để chặn phình log.
- `image_tiles_512 = ceil(width/512) * ceil(height/512)` trên kích thước **raw**, chỉ là chẩn đoán.
- `scan_truncated = true` nghĩa là chạm `MAX_NODES=20000` / `MAX_DEPTH=64` / `MAX_PROBED_IMAGES=128` / cycle; **mọi aggregate là "phần đã quan sát"**, không phải tổng thật.
- `budget` là **metadata catalog** (snapshot leg): `allow_context_up_to`/`max_context` … **không xác thực** context window thật của vendor. `limits_source="catalog_not_vendor_verified"` ghi đúng điều đó.
- `input_tokens: null` là chủ ý: usage thật chỉ có sau khi upstream trả, và đọc từ `request_logs`/`request_attempts`, **không suy từ heuristic**.

### 2.2. `NH_VISION_METADATA_UNAVAILABLE`

| Thuộc tính | Giá trị |
|---|---|
| `severity` | `WARNING` |
| `category` | `vision_request` |
| Nội dung | **thông điệp cố định**, không chứa exception text, payload hay đường dẫn |

Phát khi bước đo metadata lỗi bất ngờ. Request **không bị hỏng**: telemetry là best-effort, không raise ra ngoài `record_vision_request`.

---

## 3. Ba stage và vị trí gắn

| Stage | Vị trí code | Ý nghĩa | Giới hạn cần nhớ |
|---|---|---|---|
| `inbound` | `L3_protocol_bridge/inbound_adapter.adapt_inbound_request` (trong `bind_log_context`) | Payload **client gửi**, trước mọi gate/chọn leg | Vẫn ghi trước gate/unassigned; `budget` là object có giới hạn leg `null`, estimate classifier, `routing_image_tokens_each=256` và requested output nếu có. |
| `client_req` | `L3/upstream_attempt_io.prepare_attempt_wire` (trước `translate_for_attempt`) | Payload **ngay trước translation**, đã qua gate/leg | Là snapshot chuẩn bị, **không** xác nhận network dispatch |
| `upstream_req` | cùng hàm, **sau** `translate_for_attempt` | Payload **sau translation** sang protocol đích | Nếu bridge làm mất toàn bộ ảnh, stage này vẫn phát `image_count=0` — đó chính là tín hiệu cần thấy |

So sánh `client_req` với `upstream_req` là cách **duy nhất** hiện có để chứng minh ảnh/mất ảnh qua translation mà không đọc payload.
`RC11` recovery có thể **thay payload sau** snapshot này; telemetry không phản ánh lần build lại của RC11.

---

## 4. Cách tra log (copy-paste)

Từ repo root, chỉ đọc (`mode=ro`), không ghi DB:

```powershell
# 1) Mọi sự kiện telemetry VISION của một request
C:/Python314/python.exe -m app.cli --json logs trace req-<ID> --full |
  ConvertFrom-Json | Select-Object -ExpandProperty data | Select-Object -ExpandProperty diagnostics |
  Where-Object event_code -eq NH_VISION_REQUEST_METADATA

# 2) Lọc theo category nếu chỉ muốn telemetry VISION trong cửa sổ thời gian
C:/Python314/python.exe -m app.cli --json logs diagnostics --category vision_request --since 1h --limit 50

# 3) Đếm nhanh số ảnh lớn nhất đã quan sát (ví dụ ảnh > 1 MiB estimate)
C:/Python314/python.exe -m app.cli --json logs diagnostics --category vision_request --limit 200 |
  ConvertFrom-Json | ForEach-Object { $_.data.items } |
  Where-Object { $_.context.max_image_decoded_bytes_estimate -gt 1048576 }
```

**Nhận định SAI → Sự thật ĐÚNG:** `nhctl logs trace` mặc định trả bản **full**; `--full` chỉ tường minh ý định, `--compact` mới lược context. CLI trả envelope `.data`; diagnostics list ở `.data.items`, context đã decode ở `.context`. `logs diagnostics` không có flag `--full`. Với Web UI, telemetry nằm trong tab `Logs → diagnostics` (lọc `category = vision_request`); không có badge cảnh báo riêng vì đây là `INFO`.

### 4.1. Trình tự đọc khi debug "ảnh quá lớn / context overflow"

1. `stage=inbound` → `image_count`, `source_counts`, `max_image_decoded_bytes_estimate`, `max_image_pixels`. Ảnh `url`/`file_id` => byte **không đo được** (§5).
2. `stage=client_req` so `upstream_req`: nếu `image_count` tụt về `0` => mất ảnh ở translation, không phải lỗi vendor.
3. `budget.allow_context_up_to` vs `budget.routing_estimated_context_tokens`: đây là **so sánh catalog**, không phải kết luận vendor từ chối.
4. Đối chiếu `request_logs.latency_ms`, `outcome_category`, `status_code` và `usage` thật (nếu upstream có trả) để tách "ảnh lớn" khỏi "deadline relay".

---

## 5. Giới hạn đã biết (đọc trước khi kết luận)

- **Ảnh URL / `file_id`:** chỉ biết **có mặt** (`source_kind=url|file_id`, MIME nếu khai báo). **Không fetch, không mở file** => `width/height=null`, `dimensions_status=unavailable`, `decoded_bytes_estimate=null`, tăng `unknown_byte_images`/`image_tokens_reference_unknown`. Không có nghĩa "ảnh nhỏ".
- **Ước lượng byte:** base64 chỉ kiểm tra tối đa `65,536` ký tự đầu + tối đa `4` ký tự cuối; phần giữa ngoài budget **chưa xác thực**. `decoded_bytes_estimate` là **ước lượng từ độ dài/padding**, không phải xác nhận ảnh hợp lệ.
- **Kích thước:** đọc từ magic bytes + header (PNG IHDR, JPEG SOF, GIF logical screen, WebP VP8/VP8L/VP8X). Không validate CRC, EXIF orientation, animation, pixel data.
- **Token:** `image_tokens_reference_low = 85 * count`; `image_tokens_reference_high = Σ (85 + 170*tiles)` sau fit `2048x2048` rồi chỉ downscale cạnh ngắn về `768` khi `>768` (**không upscale** ảnh nhỏ). Đây là **hai scenario legacy OpenAI để tham chiếu**, `detail` không ảnh hưởng, **không phải** token thật của `gpt-6.1-sol`, không phải bound, không được đưa vào gate.
- **Classifier quyết định có ghi hay không:** `L2/request_classifier` coi ảnh ở bất kỳ đâu trong **toàn lịch sử** là `VISION` (kể cả `function_call_output.output`). Vì vậy request chỉ có text mới nhất vẫn có thể là `VISION` do ảnh cũ.
- **Không có trong sự kiện này:** nội dung ảnh, base64, URL, `file_id`, `call_id`, text prompt, tên tool, header, secret. Redaction vẫn chạy sau đó; các key đếm token mới được allowlist tường minh trong `L3/log_event_codec` để không bị `[REDACTED]`.
- **Không phải bằng chứng nhân quả:** log nhiều ảnh ≠ ảnh gây timeout. Với `INV-20261211-003`, telemetry này chỉ giúp **đo** giả thuyết; kết luận vẫn cần provider-side deadline/queue trace.

---

## 6. Bất biến an toàn

- Không IO, không network, không mở file, không PIL, không decode toàn ảnh trong mọi atom của cụm.
- Không sửa payload, header, thứ tự key hay cache identity; `prepare_attempt_wire` trả `tx` **giống hệt** khi không có telemetry.
- Không đổi gate, retry, key/leg, cooldown, sidecar hay `prompt_cache_key`.
- Không collector => no-op **trước** mọi scan (không tốn CPU ngoài request đang log).
- Mọi lỗi đo bị nuốt, chỉ phát `WARNING` với thông điệp cố định.

---

## 7. Hợp đồng API nội bộ

```python
# L0_foundation/vision_image_probe
inspect_image_source(source: Any, *, encoding: str = "", mime_type: str = "") -> dict[str, Any]
#   -> {source_kind, mime_type, encoded_chars, decoded_bytes_estimate, width, height, dimensions_status}

# L0_foundation/vision_payload_metrics
summarize_vision_payload(payload: Mapping[str, Any]) -> dict[str, Any]
#   -> aggregate §2.1 (không có schema_version/stage/protocol/budget)

# L3_protocol_bridge/vision_request_diagnostics
record_vision_request(payload: Mapping[str, Any], *, stage: str, protocol: str,
                      leg: Any = None, profile: Any = None) -> bool
#   -> True nếu đã ghi; False khi không có collector hoặc profile không VISION
```

`stage` chỉ nhận `inbound` / `client_req` / `upstream_req`; `protocol` ngoài tập `openai/openai_responses/anthropic/gemini_v1beta` được ghi là `unknown` (không echo nhãn tùy ý).

---

## 8. Kiểm chứng (2026-12-11)

| Tập | Kết quả |
|---|---|
| `tests/atoms/test_L0_vision_image_probe.py` | RED `ImportError` (exit 2) → GREEN **58 passed, 1.33s** |
| `tests/atoms/test_L0_vision_payload_metrics.py` + `test_arch_guard.py -k "not b10"` | RED **10 failed, 24 passed** → GREEN **43 passed, 1 deselected, 10.77s** |
| `tests/atoms/test_L3_vision_request_diagnostics.py` + probe + metrics + `test_L3_upstream_attempt_io.py` + `test_L3_inbound_adapter.py` + `test_L3_log_event_codec.py` | **121 passed, 4.98s**, exit 0 |
| `tests/integration/test_vision_metadata_contract.py` (+ ba file atom VISION) | **109 passed, 4.58s**, exit 0 |
| Caller + `test_arch_guard.py -k "not test_b10_ui_untouched"` | **127 passed, 1 deselected, 66.87s**, exit 0 |
| `tests/test_design_spec.py` | **15 passed** (guard version/investigation) |
| UI `npx vitest run --testTimeout=20000` | **217/217 PASS**, 46 files (không sửa `ui/src/`) |
| `npm run build` | PASS, Vite `7.3.8`, **216 modules**, bundle `0.7.14` |
| `cargo build --release --locked --offline` | PASS, `nh-flying-logs 0.7.14` |

`B10` được loại riêng vì `ui/` dirty có sẵn từ trước phiên và phiên này **buộc** đồng bộ `ui/package.json` + rebuild artifact theo Rule §0; không sửa/không làm yếu guard.

**Chưa verify:** upstream thật, tokenization thật của vendor, ảnh URL/`file_id` (không fetch), payload sau `RC11` recovery, runtime live/DB live, browser test Web UI (không đổi `ui/src/`), và chưa chứng minh nhân quả ảnh → timeout.

---

## 9. Điều kiện dừng

- Nếu cần **token thật** hoặc kích thước ảnh URL/`file_id` => phải thêm tầng fetch/measure riêng, có kiểm soát SSRF và cache; không mở rộng atom này.
- Nếu cần telemetry trước/sau `RC11` => phải gắn stage thứ tư ở `stream_live_sse`/recovery, kèm đánh giá cache identity trước.
- Nếu vendor trả `400 context_length_exceeded` cho payload mà telemetry báo nhỏ => nghi vấn tokenization vendor, không phải lỗi atom; mở hồ sơ điều tra mới thay vì nới heuristic.
