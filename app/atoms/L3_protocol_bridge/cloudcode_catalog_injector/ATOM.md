# ATOM: L3_protocol_bridge/cloudcode_catalog_injector

Status: APPROVED
Layer: L3_protocol_bridge
Tx: none
CLI: none
Tool: none
Test File: tests/atoms/test_L3_cloudcode_catalog_injector.py
Verified At: 2026-12-02 15:22

## 1. Trách Nhiệm Nguyên Tử
Tiêm model BYOM (kèm `thinkingLevel`, `groupedModels`, `maxTokens + 40K reserve`, và `gemini-pro-orchestrator` opt-in) vào catalog CloudCode/AICode, chuẩn hóa `orchestrator-model-roles`, ước lượng `:countTokens` cục bộ và dựng `/v1beta/models`.

## 2. Hợp Đồng Đầu Vào / Đầu Ra
- Export trong `__init__.py` (`__all__`): `leg_antigravity_alias`, `enabled_byom_keys_for_role`, `find_orchestrator_leg`, `inject_byom_models_into_catalog`, `inject_orchestrator_roles_into_experiments`, `inject_orchestrator_roles_into_aicode_config`, `estimate_gemini_count_tokens`, `build_gemini_models_list`.

## 3. Bất Biến & Các Trường Hợp Lỗi
- Chỉ inject các Leg có `antigravity_config.enabled == True` và provider `active`.

## 4. Kết Quả Kiểm Chứng
- Command: `C:\Python314\python.exe -m pytest -v tests/atoms/test_L3_cloudcode_catalog_injector.py tests/atoms/test_arch_guard.py`
- Passed: `2/2` (`test_L3_cloudcode_catalog_injector.py`)
