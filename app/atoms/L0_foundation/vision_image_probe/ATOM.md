# ATOM: L0_foundation/vision_image_probe

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_vision_image_probe.py
Verified At: 2026-12-11 14:38 Asia/Saigon

## 1. Trách nhiệm nguyên tử

Đọc metadata kích thước từ header ảnh trong chuỗi có sẵn, thuần bộ nhớ, chi phí bị chặn. Không IO, networking, file opens, PIL hoặc import atom sibling metrics. Không thay payload, ghi log hay trả nội dung/tham chiếu/hash/thông báo exception.

## 2. Hợp đồng đầu vào / đầu ra

`inspect_image_source(source: Any, *, encoding: str = '', mime_type: str = '') -> dict[str, Any]`

Chỉ trả đúng 7 keys:
- `source_kind`: `data_url|base64|url|file_id|unknown`.
- `mime_type`: `image/png|image/jpeg|image/gif|image/webp|other|unknown`.
- `encoded_chars: int`: số ký tự payload base64, gồm padding; nguồn URL/file ID/unknown luôn 0.
- `decoded_bytes_estimate: int|None`: ước lượng từ chiều dài/padding; không phải xác nhận toàn bộ ảnh hợp lệ.
- `width: int|None`, `height: int|None`.
- `dimensions_status`: `known|unavailable|invalid|header_limit|unsupported`.

`encoding='base64'` nhận raw base64 Anthropic/Gemini; `encoding='file_id'` nhận ID. Mặc định nhận data URL hoặc URL `http://`, `https://`, `gs://`; prefix `file-`/`file_` nhận file ID. Input khác kiểu/encoding lạ trả unknown/invalid. Chỉ chuẩn hóa MIME trên chuỗi ngắn có giới hạn, không sao chép metadata tùy ý.

## 3. Bất biến và lỗi

- Chỉ slice/decode tối đa 65,536 ký tự base64 header (~49,152 bytes), cùng tối đa 4 ký tự tail để ước lượng padding; header data URL tối đa 256 ký tự. Không strip, split hoặc copy toàn bộ chuỗi lớn.
- Strict standard base64: whitespace, alphabet sai, độ dài/padding sai trong phần kiểm tra => invalid, estimate None. Payload ngắn được kiểm tra toàn bộ; payload dài chỉ xác thực prefix/tail. Nội dung ở giữa ngoài giới hạn chưa được xác thực; estimate luôn là ước lượng.
- Magic bytes quyết định MIME. MIME khai báo hỗ trợ nhưng khác magic => invalid, không trả kích thước. MIME khai báo lạ được chuẩn hóa `other`; không đưa raw MIME vào kết quả.
- PNG IHDR (uint31 theo PNG), JPEG SOF (uint16), GIF logical screen (uint16), WebP VP8/VP8L/VP8X đúng bit ranges. Chỉ kích thước dương và đúng format, không clamp số dương hợp lệ.
- Header ngắn/hỏng => invalid; định dạng ngoài tập hỗ trợ => unsupported; hết budget trước SOF/chunk => header_limit. URL/file ID => unavailable và không truy cập nguồn.
- Không validate CRC, entropy/pixel data, toàn bộ file, EXIF orientation hay chi tiết animation. Kích thước là kích thước encoded/canvas header.
- Mọi lỗi dữ liệu trả kích thước null và enum cố định, không ném exception.

## 4. Kiểm chứng

- RED: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L0_vision_image_probe.py` => exit 2 / ImportError API chưa tồn tại, trước implementation.
- GREEN: cùng lệnh => 58 passed (1.33s); `git diff --check` đúng scope => exit 0.
- Passed: 58/58
- `atom.py`: 180 dòng, không import sibling/higher layer; header 4 dòng và export tường minh.
- Combined atom + `tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'`: 66 passed, 1 failed, 1 deselected (11.48s). Failure duy nhất ngoài scope là `L3_protocol_bridge/upstream_attempt_io/atom.py:76` dài 142 > 140 cols, trong lúc parent tích hợp. Probe không có violation; parent nhận trách nhiệm chạy guard cuối.
- Test phủ PNG/JPEG SOF/GIF/WebP VP8/VP8L/VP8X; MIME spoof; raw và data URL mô phỏng payload 100 MiB bằng string subclass kiểm tra slice/decode budget; malformed base64, padding, whitespace; header truncated/invalid; JPEG SOF ngoài limit; canary; URL/file ID cấm open/socket.
- Chưa verify: decode pixel/full-file, CRC, EXIF orientation/animation, live upstream; không thuộc trách nhiệm atom. Kiểm tra prefix/tail trên payload lớn không xác thực phần giữa ngoài budget. Không sửa global docs/version/DB hoặc tạo commit.
