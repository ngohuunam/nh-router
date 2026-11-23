# ATOM: L2_domain/request_classifier

Status: APPROVED
Layer: L2_domain
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L2_request_classifier.py
Verified At: 2026-11-22 14:52

## 1. Trách Nhiệm Nguyên Tử
Phân loại request đa phương thức từ 4 giao thức (`openai`, `anthropic`, `openai_responses`, `gemini_v1beta`) và 2 endpoint sinh media (`/images/generations`, `/videos/generations`) thành `RequestProfile` bất biến (`TEXT_TOOL`, `VISION`, `IMAGE`, `VIDEO`), trích xuất `requested_max_output` (`None` vs `0`), nhận diện tool declarations, và ước lượng `estimated_context_tokens` an toàn không đột biến payload. Được gọi bởi `L2/routing_selector`, `L3/inbound_adapter`, `L3/outbound_translator`, và `L4b_http/http_proxy`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `RequestType = Literal["TEXT_TOOL", "VISION", "IMAGE", "VIDEO"]`
  - `REQUEST_TYPES: tuple[RequestType, ...] = ("TEXT_TOOL", "VISION", "IMAGE", "VIDEO")`
  - `IMAGE_TOKEN_ESTIMATE: int = 256`
  - `@dataclass(frozen=True, slots=True) class RequestProfile(request_type: RequestType, required_capabilities: frozenset[str], estimated_context_tokens: int, requested_max_output: int | None, has_tool: bool)`
  - `payload_contains_image(payload: Mapping[str, Any] | None) -> bool`
  - `payload_has_tools(payload: Mapping[str, Any] | None) -> bool`
  - `extract_requested_max_output(payload: Mapping[str, Any] | None) -> int | None`
  - `estimate_tokens(payload: Mapping[str, Any] | None) -> int`
  - `classify_request(endpoint_path: str, payload: Mapping[str, Any] | None = None) -> RequestProfile`
  - `profile_for_request_type(request_type: str, *, has_tool: bool = False, estimated_context_tokens: int = 0, requested_max_output: int | None = None) -> RequestProfile`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `/images/generations` và `/videos/generations` (bỏ query string, không phân biệt hoa/thường) short-circuit trả về `IMAGE` / `VIDEO` với `estimated_context_tokens=0`, `requested_max_output=None`, `has_tool=False`, bất kể nội dung payload.
- Kiểm tra ảnh chỉ duyệt các container hội thoại/system (`messages`, `input`, `contents`, `system`, `systemInstruction`, `system_instruction`) bằng stack lặp an toàn chu trình — tuyệt đối không duyệt `tools` hay `functions` để tránh nhầm schema property `"image_url"` thành `VISION`.
- Anthropic `type == "document"` (PDF/text base64 hoặc url) không bị coi là `VISION`; `type == "image"` (kể cả lồng trong `tool_result.content`) là `VISION`.
- Gemini `inlineData` / `inline_data` / `fileData` / `file_data` kiểm tra `mimeType`/`mime_type`: chỉ `image/*` (hoặc thiếu mimeType nhưng có `data`/`fileUri`/`file_uri`) mới tính là ảnh; `audio/*` và `application/pdf` bị loại khỏi `VISION`.
- `payload_has_tools`: hỗ trợ OpenAI/Anthropic/Responses `tools`, legacy OpenAI `functions`, và Gemini `tools[*].functionDeclarations` / `function_declarations` (bỏ qua `[{"functionDeclarations": []}]`).
- `extract_requested_max_output`: thứ tự ưu tiên `max_output_tokens` > `max_completion_tokens` > `max_tokens` > `generationConfig.maxOutputTokens` (`generation_config.max_output_tokens`). Bảo toàn `0` khác biệt với `None`; bỏ qua `bool`, số âm, chuỗi/float không hợp lệ.
- `estimate_tokens`: không bao giờ đột biến `payload`; thay thế payload base64 media (`data:*;base64,*`, `image`/`input_image`/`image_url`, `inlineData`, `document` base64) bằng `IMAGE_TOKEN_ESTIMATE` (`256`) thay vì chia 4 độ dài chuỗi base64.
- `payload` không phải `None` và không phải `Mapping` -> ném `TypeError`; `profile_for_request_type` nhận `request_type` ngoài 4 giá trị chuẩn -> ném `ValueError`.

## 4. Kết Quả Kiểm Chứng
- Command: `python -m pytest -v tests/atoms/test_L2_request_classifier.py tests/atoms/test_arch_guard.py`
- Passed: 9/9 (`test_L2_request_classifier.py`) + 10/10 (`test_arch_guard.py`) = 19/19 PASS (`atom.py` = 230 dòng)
- Chưa verify: Tích hợp runtime với `L2/routing_selector`, `L3_protocol_bridge`, `L4b_http/http_proxy` (kiểm chứng ở các pha sau).
