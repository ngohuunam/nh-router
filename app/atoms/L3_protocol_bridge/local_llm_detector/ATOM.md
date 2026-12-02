# ATOM: L3_protocol_bridge/local_llm_detector

Status: APPROVED
Layer: L3_protocol_bridge
Tx: participant
CLI: nhctl catalog detect-local
Tool: none
Test File: tests/atoms/test_L3_local_llm_detector.py
Verified At: 2026-12-02
Passed: 5/5

## Contract
- AGY-AUD-13 verified 2026-12-02: same-slug, long-prefix, and occupied-ID public provisioning regressions first failed with `UNIQUE constraint failed: legs.id`; all now pass, including rescan after reopening a temporary DB and preservation of existing leg IDs. Detection remains fake/MockTransport only in tests.
- Probes local LLM servers in parallel (`ollama` :11434, `lmstudio` :1234, `vllm` :8000, `llamacpp` :8080) skipping self `nh-router`.
- `provision_detected_local_llms` creates `auth_optional: True` providers + model legs idempotently.
- Model leg IDs stay at most 64 characters. Keep an existing `(provider_id, model_id)` identity and any unoccupied legacy slug ID; disambiguate occupied IDs using the full provider/model identity and a stable suffix, checking both stored and newly allocated IDs.
- Same-slug models, long shared prefixes, and IDs occupied by unrelated legs must provision without overwriting rows; rescans create no duplicates or change existing IDs. Provisioning participates in its caller's transaction and never probes the machine itself.
