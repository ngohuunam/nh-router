"""[ATOM] L0_foundation/vision_payload_metrics — Bounded zero-content image aggregates
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: Mapping[str, Any] -> Outputs: dict[str, Any]
"""
from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

from app.atoms.L0_foundation.vision_image_probe import inspect_image_source

MAX_NODES = 20000
MAX_DEPTH = 64
MAX_PROBED_IMAGES = 128
_SOURCES = ("data_url", "base64", "url", "file_id", "unknown")
_LOCATIONS = ("user", "assistant", "system", "tool_result", "other")
_DETAILS = ("low", "high", "auto", "original", "unspecified", "other")
_SKIP_TYPES = ("tool_use", "function_call", "functionCall", "tool_call", "function", "document")
_SKIP_FIELDS = ("functionCall", "function_call", "arguments", "args", "input", "tools", "tool_calls", "tool_use",
                "source", "document", "opaque", "parameters", "input_schema", "text")


def _enum(value: Any, choices: tuple[str, ...], fallback: str) -> str:
    return value if isinstance(value, str) and value in choices else fallback


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _image(node: Mapping[str, Any]) -> tuple[Any, str, str, str] | None:
    kind = node.get("type")
    detail = node.get("detail", "unspecified")
    if kind == "image_url" or (kind is None and isinstance(node.get("image_url"), (str, Mapping))):
        source = node.get("image_url")
        if isinstance(source, Mapping):
            detail = source.get("detail", detail)
            source = source.get("url")
        return source, "", "", _enum(detail, _DETAILS, "other")
    if kind == "input_image":
        file_id = node.get("file_id")
        return (file_id if file_id is not None else node.get("image_url"),
                "file_id" if file_id is not None else "", "", _enum(detail, _DETAILS, "other"))
    if kind == "image":
        source = _mapping(node.get("source"))
        encoding = source.get("type")
        file_id = source.get("file_id")
        if file_id is not None:
            return file_id, "file_id", source.get("media_type", ""), _enum(detail, _DETAILS, "other")
        return (source.get("data") if encoding == "base64" else source.get("url"),
                "base64" if encoding == "base64" else "", source.get("media_type", ""),
                _enum(detail, _DETAILS, "other"))
    for field in ("inlineData", "inline_data", "fileData", "file_data"):
        source = _mapping(node.get(field))
        mime = source.get("mimeType", source.get("mime_type"))
        normalized = mime[:128].strip().lower() if isinstance(mime, str) else ""
        inline = field in ("inlineData", "inline_data")
        value = source.get("data") if inline else source.get("fileUri", source.get("file_uri"))
        if normalized.startswith("image/") or (not normalized and value is not None):
            return value, "base64" if inline else "", mime or "", _enum(detail, _DETAILS, "other")
    return None


def _children(node: Mapping[str, Any], location: str) -> Iterator[tuple[Any, str, bool]]:
    if location == "tool_result":
        for field, value in node.items():
            if field not in _SKIP_FIELDS:
                yield value, location, field in ("content", "parts", "output", "response")
        return
    for field in ("content", "parts"):
        if field in node:
            yield node.get(field), location, True
    for field in ("functionResponse", "function_response"):
        if field in node:
            yield node.get(field), "tool_result", False


def _roots(payload: Mapping[str, Any]) -> Iterator[tuple[Any, str]]:
    for field in ("messages", "input", "contents", "system", "systemInstruction", "system_instruction", "instructions"):
        if field in payload:
            location = "system" if field in ("system", "systemInstruction", "system_instruction", "instructions") else "other"
            yield payload.get(field), location


def _reference_tiles(width: int, height: int) -> int:
    numerator, denominator = 1, 1
    for bound, dimension in ((2048, max(width, height)), (768, min(width, height))):
        if bound * denominator < dimension * numerator:
            numerator, denominator = bound, dimension
    divisor = 512 * denominator
    return ((width * numerator + divisor - 1) // divisor) * ((height * numerator + divisor - 1) // divisor)


def _record(out: dict[str, Any], image: tuple[Any, str, str, str], location: str) -> None:
    source, encoding, mime, detail = image
    probe = inspect_image_source(source, encoding=encoding, mime_type=mime)
    index = out["image_count"]
    out["image_count"] += 1
    out["source_counts"][probe["source_kind"]] += 1
    out["location_counts"][location] += 1
    out["detail_counts"][detail] += 1
    if probe["source_kind"] in ("data_url", "base64"):
        out["inline_encoded_chars"] += probe["encoded_chars"]
        out["inline_decoded_bytes_estimate"] += probe["decoded_bytes_estimate"] or 0
    if probe["decoded_bytes_estimate"] is None:
        out["unknown_byte_images"] += 1
    else:
        out["max_image_decoded_bytes_estimate"] = max(out["max_image_decoded_bytes_estimate"] or 0, probe["decoded_bytes_estimate"])
    width, height = probe["width"], probe["height"]
    if width is not None and height is not None:
        out["dimensions_known"] += 1
        out["max_width"] = max(out["max_width"] or 0, width)
        out["max_height"] = max(out["max_height"] or 0, height)
        out["total_pixels"] += width * height
        out["max_image_pixels"] = max(out["max_image_pixels"] or 0, width * height)
        out["image_tiles_512"] += ((width + 511) // 512) * ((height + 511) // 512)
        out["image_tokens_reference_high"] += 85 + 170 * _reference_tiles(width, height)
    else:
        out["image_tokens_reference_unknown"] += 1
    out["image_tokens_reference_low"] += 85
    if index < 3:
        out["images_sample"].append({"index": index, "location": location, "detail": detail, **probe})


def summarize_vision_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return observed partial aggregates; reference scenarios are hypothetical, never model billing."""
    out: dict[str, Any] = {
        "image_count": 0, "source_counts": dict.fromkeys(_SOURCES, 0), "location_counts": dict.fromkeys(_LOCATIONS, 0),
        "detail_counts": dict.fromkeys(_DETAILS, 0), "inline_encoded_chars": 0, "inline_decoded_bytes_estimate": 0,
        "unknown_byte_images": 0, "dimensions_known": 0, "max_width": None, "max_height": None, "total_pixels": 0,
        "image_tiles_512": 0, "text_chars_observed": 0, "scan_truncated": False, "images_sample": [],
        "image_tokens_reference_low": 0, "image_tokens_reference_high": 0, "image_tokens_reference_unknown": 0,
        "max_image_decoded_bytes_estimate": None, "max_image_pixels": None,
    }
    active: set[int] = set()
    nodes = 0
    halted = False

    def walk(node: Any, location: str, depth: int, count_text: bool = True) -> None:
        nonlocal nodes, halted
        if halted:
            return
        if nodes >= MAX_NODES:
            out["scan_truncated"] = halted = True
            return
        nodes += 1
        if depth > MAX_DEPTH:
            out["scan_truncated"] = True
            return
        if isinstance(node, str):
            if count_text:
                out["text_chars_observed"] += len(node)
            return
        if not isinstance(node, (Mapping, list, tuple)):
            return
        identity = id(node)
        if identity in active:
            out["scan_truncated"] = True
            return
        active.add(identity)
        try:
            if isinstance(node, (list, tuple)):
                for child in node:
                    walk(child, location, depth + 1, count_text)
                    if halted:
                        break
                return
            kind = node.get("type")
            if isinstance(kind, str) and kind in _SKIP_TYPES:
                return
            role = node.get("role")
            if role in ("tool", "function") or kind in ("tool_result", "function_call_output"):
                location = "tool_result"
            elif location != "tool_result" and role is not None:
                if role in ("developer", "system"):
                    location = "system"
                elif role == "model":
                    location = "assistant"
                else:
                    location = _enum(role, _LOCATIONS, "other")
            image = _image(node)
            if image is not None:
                if out["image_count"] >= MAX_PROBED_IMAGES:
                    out["scan_truncated"] = halted = True
                else:
                    _record(out, image, location)
                return
            text = node.get("text")
            if isinstance(text, str) and (kind is None or kind in ("text", "input_text", "output_text")):
                walk(text, location, depth + 1)
            for child, child_location, child_text in _children(node, location):
                walk(child, child_location, depth + 1, child_text)
                if halted:
                    break
        finally:
            active.remove(identity)

    for value, location in _roots(payload):
        walk(value, location, 0)
        if halted:
            break
    return out
