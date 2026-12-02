# ATOM: L3_protocol_bridge/local_llm_detector

Status: APPROVED
Layer: L3_protocol_bridge
Tx: participant
CLI: nhctl catalog detect-local
Tool: none
Test File: tests/atoms/test_L3_local_llm_detector.py
Verified At: 2026-12-02
Passed: 2/2

## Contract
- Probes local LLM servers in parallel (`ollama` :11434, `lmstudio` :1234, `vllm` :8000, `llamacpp` :8080) skipping self `nh-router`.
- `provision_detected_local_llms` creates `auth_optional: True` providers + model legs idempotently.
