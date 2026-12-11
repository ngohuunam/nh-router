"""Contract tests for bounded, zero-content multimodal payload metrics."""
from __future__ import annotations

import base64
import copy
import json
import struct
from collections.abc import Mapping

import pytest

from app.atoms.L0_foundation.vision_payload_metrics import summarize_vision_payload


def _png(width: int = 1024, height: int = 1024) -> str:
    header = b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sIIBBBBB", 13, b"IHDR", width, height, 8, 2, 0, 0, 0)
    return base64.b64encode(header + b"\x00" * 4).decode("ascii")


def _image(width: int = 1024, height: int = 1024, detail: str = "high") -> dict:
    return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + _png(width, height), "detail": detail}}


def _protocols() -> list[dict]:
    data = _png()
    return [
        {"messages": [{"role": "user", "content": [_image()]}, {"role": "assistant", "content": "old"},
                      {"role": "tool", "content": [_image()]}, {"role": "user", "content": "now"}]},
        {"input": [{"role": "user", "content": [{"type": "input_image", "image_url": "data:image/png;base64," + data}]},
                   {"type": "function_call_output", "call_id": "CANARY_CALL", "output": [
                       {"type": "input_image", "image_url": "data:image/png;base64," + data}]},
                   {"role": "user", "content": "now"}]},
        {"messages": [{"role": "user", "content": [{"type": "image", "source": {
            "type": "base64", "media_type": "image/png", "data": data}}]},
            {"role": "user", "content": [{"type": "tool_result", "content": [{"type": "image", "source": {
                "type": "base64", "media_type": "image/png", "data": data}}]}]}, {"role": "user", "content": "now"}]},
        {"contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/png", "data": data}}]},
                      {"role": "model", "parts": [{"functionResponse": {"name": "CANARY_NAME", "response": {
                          "output": [{"inline_data": {"mime_type": "image/png", "data": data}}]}}}]},
                      {"role": "user", "parts": [{"text": "now"}]}]},
    ]


@pytest.mark.parametrize("payload", _protocols())
def test_all_protocols_include_history_and_tool_images_without_mutating(payload: dict) -> None:
    before = copy.deepcopy(payload)
    out = summarize_vision_payload(payload)
    assert payload == before
    assert out["image_count"] == out["dimensions_known"] == 2
    assert out["location_counts"]["tool_result"] == out["location_counts"]["user"] == 1
    assert out["total_pixels"] == 2 * 1024 * 1024
    assert out["image_tiles_512"] == 8
    assert out["inline_encoded_chars"] == 2 * len(_png())
    assert out["inline_decoded_bytes_estimate"] > 0
    assert out["unknown_byte_images"] == 0
    assert out["scan_truncated"] is False
    assert out["text_chars_observed"] >= 3


def test_shared_reference_is_two_occurrences_and_cycles_mark_partial() -> None:
    block = _image()
    content = [block, block]
    out = summarize_vision_payload({"messages": [{"role": "user", "content": content}]})
    assert out["image_count"] == 2
    assert out["scan_truncated"] is False
    content.append(content)
    cyclic = summarize_vision_payload({"messages": [{"role": "user", "content": content}]})
    assert cyclic["image_count"] == 2
    assert cyclic["scan_truncated"] is True


def test_text_and_tool_arguments_are_not_images_and_json_stays_text() -> None:
    fake = _image()
    text = json.dumps(fake)
    payload = {"tools": [{"content": [fake]}], "metadata": {"content": [fake]},
               "messages": [{"role": "assistant", "content": [
                   {"type": "tool_use", "input": {"content": [fake]}},
                   {"type": "function_call", "arguments": {"content": [fake]}},
                   {"functionCall": {"args": {"content": [fake]}}},
                   {"function_call": {"arguments": {"content": [fake]}}},
                   {"type": "text", "text": text}]}], "instructions": "guide"}
    out = summarize_vision_payload(payload)
    assert out["image_count"] == 0
    assert out["text_chars_observed"] == len(text) + 5
    assert out["scan_truncated"] is False


@pytest.mark.parametrize("block", [
    {"type": "image_url", "image_url": None}, {"type": "image", "source": None},
    {"type": "input_image", "file_id": "CANARY_FILE"},
    {"type": "image_url", "image_url": {"url": "https://CANARY_URL/a.png"}},
    {"fileData": {"mimeType": "image/png", "fileUri": "gs://CANARY_PATH/a.png"}},
    {"file_data": {"mime_type": "image/png", "file_uri": "gs://CANARY_PATH/a.png"}},
])
def test_unknown_byte_images_remain_unknown(block: dict) -> None:
    out = summarize_vision_payload({"input": [{"role": "user", "content": [block]}]})
    assert out["image_count"] == out["unknown_byte_images"] == out["image_tokens_reference_unknown"] == 1
    assert out["dimensions_known"] == out["total_pixels"] == 0
    assert out["max_width"] is out["max_height"] is None
    assert out["images_sample"][0]["decoded_bytes_estimate"] is None
    assert "CANARY" not in json.dumps(out)


def test_nonimage_gemini_mime_and_unhashable_metadata_are_ignored_or_bucketed() -> None:
    out = summarize_vision_payload({"contents": [{"role": [], "parts": [
        {"inlineData": {"mimeType": "audio/wav", "data": "CANARY_AUDIO"}},
        {"fileData": {"mimeType": "application/pdf", "fileUri": "CANARY_PDF"}},
        {"type": [], "content": [_image(detail=[])]}]}]})
    assert out["image_count"] == 1
    assert out["detail_counts"]["other"] == 1
    assert out["location_counts"]["other"] == 1
    assert "CANARY" not in json.dumps(out)


def test_all_root_instruction_shapes_and_details_fixed_enum() -> None:
    payload = {"system": [_image(detail="low")], "systemInstruction": {"parts": [_image(detail="auto")]},
               "system_instruction": {"parts": [_image(detail="original")]},
               "instructions": "abc", "messages": [{"role": "developer", "content": [
                   _image(detail="CANARY_DETAIL"), {"type": "input_image", "file_id": "CANARY_ID"}]}]}
    out = summarize_vision_payload(payload)
    assert out["image_count"] == out["location_counts"]["system"] == 5
    assert out["text_chars_observed"] == 3
    assert out["detail_counts"] == {"low": 1, "high": 0, "auto": 1, "original": 1, "unspecified": 1, "other": 1}
    assert set(out["location_counts"]) == {"user", "assistant", "system", "tool_result", "other"}
    assert "CANARY" not in json.dumps(out)


@pytest.mark.parametrize("width,height,raw_tiles,reference", [(1024, 1024, 4, 765), (4096, 2048, 32, 1105), (32, 32, 1, 255)])
def test_raw_tiles_and_hypothetical_legacy_reference(width: int, height: int, raw_tiles: int, reference: int) -> None:
    out = summarize_vision_payload({"messages": [{"role": "user", "content": [_image(width, height, "low")]}]})
    assert out["image_tiles_512"] == raw_tiles
    assert out["image_tokens_reference_low"] == 85
    assert out["image_tokens_reference_high"] == reference
    assert out["image_tokens_reference_unknown"] == 0


def test_probe_budget_and_output_bound_even_at_uint31_dimensions() -> None:
    block = _image(0x7FFFFFFF, 0x7FFFFFFF, "CANARY_DETAIL")
    payload = {"messages": [{"role": "user", "content": [block] * 50000}]}
    out = summarize_vision_payload(payload)
    encoded = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode()
    assert out["image_count"] == 128
    assert out["scan_truncated"] is True
    assert len(out["images_sample"]) == 3
    assert len(encoded) <= 2800
    assert b"CANARY" not in encoded
    assert out["max_width"] == 0x7FFFFFFF
    assert [sample["index"] for sample in out["images_sample"]] == [0, 1, 2]
    assert set(out) == {"image_count", "source_counts", "location_counts", "detail_counts", "inline_encoded_chars",
                        "inline_decoded_bytes_estimate", "unknown_byte_images", "dimensions_known", "max_width", "max_height",
                        "total_pixels", "image_tiles_512", "text_chars_observed", "scan_truncated", "images_sample",
                        "image_tokens_reference_low", "image_tokens_reference_high", "image_tokens_reference_unknown",
                        "max_image_decoded_bytes_estimate", "max_image_pixels"}
    assert set(out["images_sample"][0]) == {"index", "location", "detail", "source_kind", "mime_type", "encoded_chars",
                                           "decoded_bytes_estimate", "width", "height", "dimensions_status"}


def test_node_and_depth_bounds_are_partial_and_do_not_materialize_lists() -> None:
    class LazyOnlyList(list):
        def __iter__(self):
            for index in range(1000000):
                assert index < 20001, "eager traversal exceeded budget"
                yield "x"

    out = summarize_vision_payload({"input": LazyOnlyList()})
    assert out["scan_truncated"] is True
    assert 0 < out["text_chars_observed"] <= 20000
    content = [_image()]
    for _ in range(80):
        content = [content]
    deep = summarize_vision_payload({"messages": [{"role": "user", "content": content}]})
    assert deep["scan_truncated"] is True
    assert deep["image_count"] == 0


def test_mapping_accepted_without_copying_arbitrary_keys() -> None:
    class KnownFieldsOnly(Mapping):
        def __getitem__(self, key):
            if key == "messages":
                return [{"role": "user", "content": [_image()]}]
            raise KeyError(key)

        def __iter__(self):
            raise AssertionError("must not enumerate root keys")

        def __len__(self):
            raise AssertionError("must not copy root mapping")

    out = summarize_vision_payload(KnownFieldsOnly())
    assert out["image_count"] == 1
    assert out["scan_truncated"] is False


def test_exact_probe_budget_is_complete_until_another_image_occurs() -> None:
    block = _image()
    exact = summarize_vision_payload({"input": [block] * 128})
    assert exact["image_count"] == 128
    assert exact["scan_truncated"] is False
    extra = summarize_vision_payload({"input": [block] * 129})
    assert extra["image_count"] == 128
    assert extra["scan_truncated"] is True
    assert set(extra["source_counts"]) == {"data_url", "base64", "url", "file_id", "unknown"}


def test_assistant_unknown_role_and_url_file_ids_have_fixed_buckets() -> None:
    out = summarize_vision_payload({"messages": [
        {"role": "assistant", "content": [_image()]},
        {"role": "CANARY_ROLE", "content": [{"type": "input_image", "file_id": "CANARY_ID"}]},
        {"role": "user", "content": [{"type": "image", "source": {"type": "url", "url": "https://CANARY_URL"}}]},
    ]})
    assert out["source_counts"] == {"data_url": 1, "base64": 0, "url": 1, "file_id": 1, "unknown": 0}
    assert out["location_counts"] == {"user": 1, "assistant": 1, "system": 0, "tool_result": 0, "other": 1}
    assert out["unknown_byte_images"] == out["image_tokens_reference_unknown"] == 2
    assert "CANARY" not in json.dumps(out)


def test_malformed_inline_is_observed_and_unsupported_mime_stays_enumerated() -> None:
    out = summarize_vision_payload({"messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "CANARY_MIME", "data": "!CANARY_DATA!"}},
        {"inlineData": {"mimeType": "image/avif", "data": base64.b64encode(b"CANARY_AVIF").decode()}},
    ]}]})
    assert out["image_count"] == out["image_tokens_reference_unknown"] == 2
    assert out["unknown_byte_images"] == 1
    assert out["source_counts"]["base64"] == 2
    assert out["dimensions_known"] == 0
    assert out["text_chars_observed"] == 0
    assert out["images_sample"][0]["dimensions_status"] == "invalid"
    assert out["images_sample"][1]["mime_type"] == "other"
    assert "CANARY" not in json.dumps(out)


def test_nested_tool_output_content_is_seen_but_arbitrary_tool_keys_are_not() -> None:
    out = summarize_vision_payload({"input": [{"type": "function_call_output", "output": [
        {"content": [_image()], "arguments": {"content": [_image()]}, "text": "plain"},
        json.dumps(_image()),
    ]}]})
    assert out["image_count"] == 1
    assert out["location_counts"]["tool_result"] == 1
    assert out["text_chars_observed"] == 5 + len(json.dumps(_image()))
    assert out["scan_truncated"] is False


def test_reference_uses_exact_integer_resize_at_extreme_aspect_ratio() -> None:
    out = summarize_vision_payload({"input": [_image(0x7FFFFFFF, 1)]})
    assert out["image_tiles_512"] == 4194304
    assert out["image_tokens_reference_high"] == 765
    assert out["image_tokens_reference_unknown"] == 0


@pytest.mark.parametrize("block", [
    {"image_url": "data:image/png;base64," + _png()},
    {"image_url": {"url": "data:image/png;base64," + _png(), "detail": "original"}},
    {"type": "image", "source": {"type": "file", "file_id": "CANARY_ANTHROPIC_ID"}},
    {"inlineData": {"mimeType": " IMAGE/PNG ", "data": _png()}},
    {"inline_data": {"data": _png()}},
    {"fileData": {"fileUri": "gs://CANARY_URI/image.png"}},
    {"file_data": {"mime_type": " image/x-canary ", "file_uri": "gs://CANARY_URI/custom"}},
])
def test_classifier_compatible_image_shapes(block: dict) -> None:
    out = summarize_vision_payload({"messages": [{"role": "user", "content": [block]}]})
    assert out["image_count"] == 1
    assert out["text_chars_observed"] == 0
    if "source" in block:
        assert out["source_counts"]["file_id"] == 1
        assert out["unknown_byte_images"] == 1
    assert "CANARY" not in json.dumps(out)


def test_gemini_arbitrary_function_response_tree_is_bounded_and_readonly() -> None:
    result = {"result": {"images": [_image(), _image()]}, "CANARY_KEY": "CANARY_VALUE",
              "functionCall": {"content": [_image()]}, "function_call": {"content": [_image()]},
              "arguments": {"content": [_image()]}, "input": {"content": [_image()]},
              "source": {"content": [_image()]}, "document": {"content": [_image()]},
              "opaque": {"content": [_image()]}, "tools": {"content": [_image()]}}
    payload = {"contents": [{"role": "model", "parts": [{"functionResponse": {"response": result}}]}]}
    before = copy.deepcopy(payload)
    out = summarize_vision_payload(payload)
    assert out["image_count"] == out["location_counts"]["tool_result"] == 2
    assert out["text_chars_observed"] == 0
    assert payload == before
    assert "CANARY" not in json.dumps(out)
    result["cycle"] = result
    assert summarize_vision_payload(payload)["scan_truncated"] is True


def test_max_single_image_aggregates_include_images_after_three_samples() -> None:
    big_source = "data:image/png;base64," + base64.b64encode(
        base64.b64decode(_png(4096, 2048)) + b"\x00" * 1024).decode()
    payload = {"input": [_image(32, 32)] * 3 + [{"type": "input_image", "image_url": big_source}]}
    out = summarize_vision_payload(payload)
    assert len(out["images_sample"]) == 3
    assert all(sample["width"] == 32 for sample in out["images_sample"])
    assert out["max_image_decoded_bytes_estimate"] == 33 + 1024
    assert out["max_image_pixels"] == 4096 * 2048
    unknown = summarize_vision_payload({"input": [{"type": "input_image", "file_id": "CANARY_ID"}]})
    assert unknown["max_image_decoded_bytes_estimate"] is unknown["max_image_pixels"] is None
