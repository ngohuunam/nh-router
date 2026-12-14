# ATOM: L3_protocol_bridge/inbound_adapter

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_inbound_adapter.py
Verified At: 2026-12-14 21:05 Asia/Saigon
Passed: `19/19` ngoại tuyến, gồm chẩn đoán khi RC06 từ chối.

## 1. Trách Nhiệm Nguyên Tử
Chuẩn hóa HTTP proxy request đầu vào từ 4 giao thức (`/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1beta/models/{m}:generateContent|:streamGenerateContent`) thành `InboundContext` bất biến chứa `src_proto`, `route_stream_flag`, `original_payload` chỉ đọc (`RC03` — giữ nguyên thứ tự `tools[]` và tách biệt khỏi đột biến từ caller), `session_id` + `prefix_hash` + `turn_id` (`RC01`), `history_model_turns` (từ `L3_protocol_bridge/inbound_history_turns`), kiểm soát `RC06` stateless Responses sớm (đủ 5 điều kiện gồm `store: True`), và `RequestProfile` từ `L2_domain/request_classifier`. Được gọi bởi `L4b_http/http_proxy` (và kiểm thử đầu vào `L3`).

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `SESSION_HEADER_PRIORITY: tuple[str, ...] = ("x-session-id", "x-conversation-id", "x-claude-session-id")`
  - `TURN_HEADER_PRIORITY: tuple[str, ...] = ("x-turn-id", "x-claude-turn-id")`
  - `@dataclass(frozen=True, slots=True) class InboundRouteSpec(src_proto, route_kind, route_model, client_stream, route_stream_flag)`
  - `@dataclass(frozen=True, slots=True) class InboundContext(request_id, client_id, endpoint_path, src_proto, route_kind, model, client_stream, route_stream_flag, original_payload, session_id, session_source, prefix_hash, turn_id, turn_source, user_prompt, profile, history_model_turns=0)`
  - `parse_inbound_route(endpoint_path: str, payload: Mapping[str, Any] | None = None) -> InboundRouteSpec`
  - `freeze_payload(payload: Mapping[str, Any]) -> Mapping[str, Any]`
  - `resolve_session_id(headers: Mapping[str, str] | None, payload: Mapping[str, Any], *, client_id: str) -> tuple[str, str, str]`
  - `resolve_turn_id(headers: Mapping[str, str] | None, payload: Mapping[str, Any], *, request_id: str) -> tuple[str, str]`
  - `enforce_stateless_responses_guard(payload: Mapping[str, Any]) -> None`
  - `extract_user_prompt_preview(payload: Mapping[str, Any], *, max_chars: int = 500) -> str`
  - `adapt_inbound_request(*, endpoint_path: str, headers: Mapping[str, str] | None, payload: Mapping[str, Any], client_id: str, request_id: str) -> InboundContext`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `0.8.13` ghi `NH_HISTORY_TURNS` cho Responses, giữ `responses_history` bất biến để đối chiếu lúc gửi. RC06 vẫn từ chối trạng thái ngoài và ghi nhận `unknown`.
- `freeze_payload`: clone đệ quy bằng `_ReadOnlyDict(dict)` và `_ReadOnlyList(list)` chặn mọi đột biến sâu (`TypeError`) nhưng giữ nguyên `isinstance(..., dict|list)` và triển khai `__deepcopy__` trả về `dict`/`list` thuần để tương thích 100% `protocol-bridge` `zero_copy=True`. Ném `InvalidProtocolPayloadError` (`400`) nếu payload không phải `Mapping`.
- `parse_inbound_route`: `/v1/chat/completions` (`openai`), `/v1/messages` (`anthropic`), `/v1/responses` (`openai_responses`), `/v1beta/models/{m}:generateContent` (`gemini_v1beta`, `route_stream_flag=False` nếu body có `stream=True` nhầm, ngược lại `None`), `/v1beta/models/{m}:streamGenerateContent` (`gemini_v1beta`, `route_stream_flag=True`); hỗ trợ tên model chứa `:` hoặc tiền tố `models/` sau khi URL-decode (`%3A`, `%2F`). Route lạ hoặc `stream` không phải `bool` (kể cả trên route Gemini) ném `InvalidProtocolPayloadError` (`400`).
- `RC01` Session Priority: `X-Session-Id` > `X-Conversation-Id` > `X-Claude-Session-Id` > `prompt_cache_key` > `safety_identifier` > `metadata.session_id` > `metadata.user_id` > `compute_prefix_fingerprint(client_id, _fp_payload(payload))` (`_fp_payload` làm phẳng danh sách content block chỉ chứa text trên bản sao nông riêng biệt, giữ nguyên `original_payload` bất biến `RC03` và giữ nguyên block đa phương thức). `prefix_hash` luôn được tính.
- `RC06` Stateless Responses Guard: chặn đủ 5 trường (`previous_response_id`, `conversation`, `background=True`, `store=True`, `input[].type == "item_reference"`) bằng `StatelessGuardError` (`400`).

- `0.7.14`: sau phân loại, trong `bind_log_context`, ghi telemetry zero-content `stage=inbound` trước gate/chọn leg, nên request VISION bị chặn vẫn có metadata. Budget có estimate profile/output nhưng các giới hạn leg chưa biết là `null`; không sửa payload hoặc gate. [Hợp đồng](../../../../docs/backend/VISION-REQUEST-TELEMETRY.md).

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_inbound_adapter.py tests/atoms/test_arch_guard.py`
- Passed: `18/18` (`test_L3_inbound_adapter.py`) PASS (`2026-12-02`, `atom.py` `200` dòng)
- Chưa verify: Tích hợp runtime với `L4b_http/http_proxy` và `L3/upstream_http_executor`.
