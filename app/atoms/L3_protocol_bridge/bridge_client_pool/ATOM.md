# ATOM: L3_protocol_bridge/bridge_client_pool

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_bridge_client_pool.py
Verified At: 2026-11-24 22:15

## 1. Trách Nhiệm Nguyên Tử
Quản lý `InMemoryLRUSidecar` singleton (`RC10`: 4096 entries, 64 MiB, TTL 3600s), pool `httpx.AsyncClient` dùng chung an toàn đa luồng & đa event-loop (`follow_redirects=False`, `trust_env=False`, mặc định `read_timeout_s=300.0` nhận cấu hình từ `Settings.upstream_read_timeout_sec`), chuẩn hóa tên giao thức provider (`"gemini" -> "gemini_v1beta"`, `"other" -> "openai"` hoặc theo `origin_protocol`), kiểm chứng chặt `protocol_capabilities_json` (`RC05` + kiểm tra luôn khóa `models` lồng nhau khi `model_id=""`), và phân giải N-tầng `resolve_capabilities()` tách biệt hoàn toàn khỏi `legs.capabilities_json` (Routing Gate UI). Được gọi bởi `app/main.py` lifespan, `L4b_http/http_catalog`, `L3/outbound_translator`, `L3/upstream_http_executor`, và `L3/stream_and_response_bridge`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`):
  - `VALID_BRIDGE_PROTOCOLS: tuple[ProtocolName, ...]` (`("openai", "anthropic", "openai_responses", "gemini_v1beta")`)
  - `PROVIDER_PROTOCOL_ALIASES: Mapping[str, ProtocolName]` (`{"gemini": "gemini_v1beta", "other": "openai"}`)
  - `UI_GATE_CAPABILITY_KEYS: frozenset[str]` (`frozenset({"TEXT", "TOOL", "VISION", "IMAGE", "VIDEO"})`)
  - `SIDECAR_MAX_ENTRIES: int = 4096`
  - `SIDECAR_MAX_TOTAL_BYTES: int = 67_108_864`
  - `SIDECAR_DEFAULT_TTL_S: float = 3600.0`
  - `@dataclass(frozen=True, slots=True) class BridgePoolConfig`
  - `@dataclass(frozen=True, slots=True) class ResolvedLegBridge(up_proto, model_id, capabilities, provider_layer, leg_layer)`
  - `class BridgeClientPool`: `get_sidecar()`, `get_http_client()`, `warmup()`, `aclose()`, `reset()`
  - `normalize_provider_protocol(protocol: str, provider_caps: Mapping[str, Any] | str | None = None) -> ProtocolName`
  - `parse_protocol_capabilities_layer(raw: Mapping[str, Any] | str | None, *, strict: bool = True) -> dict[str, Any]`
  - `validate_protocol_capabilities(*layers_or_raw, model_id: str = "", base_protocol: str | None = None, strict_config: bool = True) -> list[DiagnosticWarning]`
  - `make_catalog_caps_validator(model_id: str = "") -> Callable[[Mapping[str, Any], str], None]`
  - `resolve_leg_capabilities(provider: Any, leg: Any, *, model_id: str | None = None, strict_config: bool = False) -> ResolvedLegBridge`
  - `resolve_client_capabilities(src_proto: str) -> ProtocolCapabilities`
  - `get_default_bridge_pool()`, `init_bridge_pool(...)`, `warmup_bridge_pool()`, `close_bridge_pool(...)`, `reset_bridge_pool(...)`, `get_protocol_sidecar()`, `get_async_http_client()`

## 3. Bất Biến & Các Trường Hợp Lỗi
- `httpx.AsyncClient` luôn tạo với `verify=_get_shared_ssl_context()`, `follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS` (`False`), và `trust_env=False`. Client được cache theo từng event loop (`_http_clients`); lock sidecar (`_sidecar_lock`) tách rời khỏi lock HTTP (`_http_lock`); `close_bridge_pool(reset_sidecar=True)` giữ nguyên `self._transport`.
- `warmup()` / `warmup_bridge_pool()` pre-warm `_get_shared_ssl_context()` qua `asyncio.to_thread` (không block event loop), khởi tạo sẵn `InMemoryLRUSidecar` và `httpx.AsyncClient` cho event loop hiện tại ngay trong `app/main.py` lifespan startup.
- `resolve_leg_capabilities` chỉ đọc `protocol_capabilities` / `protocol_capabilities_json` từ `provider` và `leg`, tuyệt đối không đọc `legs.capabilities` / `legs.catalog_capabilities` (`UI_GATE_CAPABILITY_KEYS`).
- JSON lỗi, root không phải object, `"models"` không phải object, khóa `models` rỗng/không phải string, hoặc trường tuple (`supported_protocols`, `supported_efforts`, `reserved_tool_names`) không phải list/tuple string đều ném `CapabilityViolationError(code="invalid_capability_layer", http_status=400)`.
- Khóa lạ hoặc khóa UI Gate (`TEXT/TOOL/VISION/IMAGE/VIDEO`) ở tầng `protocol_capabilities` với `strict_config=True` ném `CapabilityViolationError(code="unknown_capability_key", http_status=400)`, kể cả khi nằm trong `models[sub_id]`; cảnh báo khi `strict_config=False` được khử trùng lặp qua nhiều tầng.
- Protocol không hợp lệ (`bedrock`, `""`, hoặc `other` có `origin_protocol` sai) ném `CapabilityViolationError(code="unsupported_protocol", http_status=400)`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_bridge_client_pool.py tests/atoms/test_arch_guard.py`
- Passed: 14/14 (`test_L3_bridge_client_pool.py`) PASS (`2026-11-24`, `atom.py` = 222 lines)
- Đã verify thêm: Tích hợp lifespan startup warmup trong `tests/integration/test_app_main.py` và live daemon proxy `tests/e2e/test_tier3_pairwise_combinations.py`.
