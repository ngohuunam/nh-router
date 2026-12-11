# ATOM: L0_foundation/vision_payload_metrics

Status: APPROVED
Layer: L0_foundation
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L0_vision_payload_metrics.py
Verified At: 2026-12-11 14:44 +07:00

## 1. Trách nhiệm nguyên tử

Tổng hợp metadata ảnh zero-content từ payload bốn giao thức bằng traversal readonly có giới hạn; gọi sibling `vision_image_probe.inspect_image_source`. Không IO, parse JSON text, sửa payload hoặc ghi log/DB.

## 2. Hợp đồng

`summarize_vision_payload(payload: Mapping[str, Any]) -> dict[str, Any]`.

- Chỉ vào root `messages`, `input`, `contents`, `system`, `systemInstruction`, `system_instruction`, `instructions`; duyệt toàn lịch sử trong giới hạn.
- Chat `image_url` typed hoặc untyped; Responses `input_image` URL/file_id; Anthropic `image.source` base64/URL/file_id; Gemini `inlineData`/`inline_data`, `fileData`/`file_data` với MIME strip/lower `image/*` hoặc thiếu MIME nhưng có data/fileUri. Output MIME vẫn enum cố định của probe.
- Trong tool result và Gemini functionResponse.response, duyệt lười các mapping/list tùy ý để tìm ảnh lồng; bỏ tool arguments/input/definitions/functionCall/function_call và các nhánh source/document/opaque. Các scalar tùy ý không tính text; chỉ content/output string và text block.
- Không vào tool definitions, function_call arguments, tool_use input, Gemini functionCall/function_call; chuỗi JSON vẫn là text.
- Output cố định: `image_count`, `source_counts`, `location_counts`, `detail_counts`, `inline_encoded_chars`, `inline_decoded_bytes_estimate`, `unknown_byte_images`, `dimensions_known`, `max_width`, `max_height`, `total_pixels`, `image_tiles_512`, `text_chars_observed`, `scan_truncated`, `images_sample`, `image_tokens_reference_low`, `image_tokens_reference_high`, `image_tokens_reference_unknown`, `max_image_decoded_bytes_estimate`, `max_image_pixels`.
- Hai aggregate max là int|None, lấy trên mọi ảnh đã quan sát kể cả ảnh sau 3 samples; None nếu chưa có byte/dimensions biết. `unknown_byte_images` và `image_tokens_reference_unknown` giữ rõ phần unknown.
- Location enum: user/assistant/system/tool_result/other. Detail enum: low/high/auto/original/unspecified/other. Source enum cố định: data_url/base64/url/file_id/unknown. MIME sample: image/png/image/jpeg/image/gif/image/webp/other/unknown; dimensions_status sample: known/unavailable/invalid/header_limit/unsupported. Sample tối đa 3, chỉ index/location/detail và 7 probe fields; không raw key/path/text/URL/file_id/call_id/hash. JSON tổng <=2800 bytes trong cận probe.
- `image_tiles_512 = ceil(width/512) * ceil(height/512)` dùng kích thước RAW, chỉ diagnostic.
- Theo steer lead: reference low `85 * image_count`; reference high cộng `85 + 170 * tiles` sau fit trong 2048x2048 rồi chỉ downscale cạnh ngắn về 768 khi >768, không upscale ảnh nhỏ. Tính ceil tile bằng tỷ lệ số nguyên chính xác để tránh dư tile do float. Là 2 scenario legacy giả định độc lập detail, không phải actual model tokens hoặc bound, không ảnh hưởng gate. Thiếu dimensions tăng `image_tokens_reference_unknown`, high là tổng phần biết.

## 3. Bất biến và giới hạn

- MAX_NODES=20000, MAX_DEPTH=64, MAX_PROBED_IMAGES=128; iterator lười O(depth) stack, không push toàn danh sách hoặc copy mapping.
- Khi hết node/depth/probe budget hoặc gặp cycle trên đường hiện hành: scan_truncated=true, toàn aggregate là phần đã quan sát. Không global dedup; cùng object xuất hiện 2 lần được đếm 2.
- Thiếu/ảnh malformed vẫn là observed image, byte unknown không biến thành measured zero; dimensions unknown để null sample và không góp pixel/tile/high reference.
- Input giữ nguyên; không fetch URL/file hoặc decode ngoài giới hạn sibling.

## 4. Kiểm chứng

- RED thật trước implementation: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L0_vision_payload_metrics.py` -> exit 2, `ImportError: cannot import name 'summarize_vision_payload' from 'app.atoms.L0_foundation.vision_payload_metrics' (unknown location)`, 1 collection error, 1.51s.
- GREEN ban đầu: `25 passed in 3.56s`. Regression mở rộng sau root review: RED `10 failed, 24 passed in 7.03s` (untyped/file_id/MIME/nested tool response/max aggregate) trước sửa.
- GREEN cuối: `C:/Python314/python.exe -m pytest -q tests/atoms/test_L0_vision_payload_metrics.py tests/atoms/test_arch_guard.py -k 'not test_b10_ui_untouched'` -> `43 passed, 1 deselected in 10.77s`: 34 metrics cases + 9 B1–B9 architecture cases.
- Passed: 34/34.
- B10 loại vì ui dirty có sẵn, không làm yếu guard. Lỗi guard concurrent ngoài scope ở lần chạy đầu đã được lead sửa trước lần GREEN cuối.
- AST parse PASS; atom 203 dòng, chiều rộng tối đa 132; stress 128 ảnh PNG uint31 dimensions tối đa có JSON compact 1370 bytes, dưới 2800.
- Fixtures phủ 4 protocols/history/tool outputs, immutable input, repeated reference/cycles, unknown byte/dimension, MIME/detail/location enums, false positives tool input/JSON text, 20k nodes/64 depth/128 probes, canaries, exact reference resize, nested arbitrary functionResponse và maxima sau 3 samples.
- Chưa verify: upstream/model thật, DB live; tích hợp parent events do lead kiểm chứng riêng.
