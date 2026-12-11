"""[ATOM] L0_foundation/vision_image_probe — Bounded zero-content image header metadata
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: Any, encoding, mime_type -> Outputs: dict[str, Any]
"""
from __future__ import annotations

import base64
from typing import Any

_LIMIT = 65536
_MIMES = {'image/png', 'image/jpeg', 'image/gif', 'image/webp'}
_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _mime(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return 'unknown'
    if len(value) > 128:
        return 'other'
    value = value.strip().lower()
    return value if value in _MIMES else 'other'


def _decode(source: str, start: int) -> tuple[bytes, int, bool]:
    count = len(source) - start
    if count <= 0 or count % 4:
        raise ValueError
    end = min(len(source), start + _LIMIT)
    prefix = source[start:end]
    clipped = count > _LIMIT
    tail = source[len(source) - 4:len(source)] if clipped else prefix[-4:]
    padding = len(tail) - len(tail.rstrip('='))
    if padding > 2 or any(c not in _ALPHABET for c in tail[:4 - padding]):
        raise ValueError
    if padding and _ALPHABET.index(tail[3 - padding]) & ((1 << (padding * 2)) - 1):
        raise ValueError
    if clipped and '=' in prefix:
        raise ValueError
    data = base64.b64decode(prefix, validate=True)
    if not clipped and base64.b64encode(data).decode('ascii') != prefix:
        raise ValueError
    return data, count // 4 * 3 - padding, clipped


def _jpeg(data: bytes, clipped: bool) -> tuple[int | None, int | None, str]:
    pos = 2
    while pos < len(data):
        if data[pos] != 0xFF:
            return None, None, 'invalid'
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker in {0xD9, 0xDA, 0x00}:
            return None, None, 'invalid'
        if marker in {0x01, 0xD8, *range(0xD0, 0xD8)}:
            continue
        if pos + 2 > len(data):
            break
        size = int.from_bytes(data[pos:pos + 2], 'big')
        if size < 2:
            return None, None, 'invalid'
        if pos + size > len(data):
            break
        if marker in _SOF:
            if size < 8 or not data[pos + 7] or size != 8 + 3 * data[pos + 7] or data[pos + 2] not in {8, 12, 16}:
                return None, None, 'invalid'
            return int.from_bytes(data[pos + 5:pos + 7], 'big'), int.from_bytes(data[pos + 3:pos + 5], 'big'), 'known'
        pos += size
    return None, None, 'header_limit' if clipped else 'invalid'


def _webp(data: bytes, clipped: bool) -> tuple[int | None, int | None, str]:
    if len(data) < 20 or data[8:12] != b'WEBP':
        return None, None, 'invalid'
    total = int.from_bytes(data[4:8], 'little') + 8
    if total < 20:
        return None, None, 'invalid'
    pos = 12
    while pos + 8 <= len(data):
        kind = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], 'little')
        begin = pos + 8
        if begin + size > total or (not clipped and total > len(data)):
            return None, None, 'invalid'
        needed = {b'VP8 ': 10, b'VP8L': 5, b'VP8X': 10}.get(kind)
        if needed is not None:
            if size < needed:
                return None, None, 'invalid'
            if begin + needed > len(data):
                break
            part = data[begin:begin + needed]
            if kind == b'VP8 ' and part[3:6] == b'\x9d\x01\x2a' and not part[0] & 1:
                return int.from_bytes(part[6:8], 'little') & 0x3FFF, int.from_bytes(part[8:10], 'little') & 0x3FFF, 'known'
            if kind == b'VP8L' and part[0] == 0x2F and not part[4] & 0xE0:
                bits = int.from_bytes(part[1:5], 'little')
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1, 'known'
            if kind == b'VP8X' and not part[0] & 0xC1 and part[1:4] == b'\0' * 3:
                return int.from_bytes(part[4:7], 'little') + 1, int.from_bytes(part[7:10], 'little') + 1, 'known'
            return None, None, 'invalid'
        pos = begin + size + (size & 1)
    return None, None, 'header_limit' if clipped and pos < total else 'invalid'


def _dimensions(data: bytes, clipped: bool) -> tuple[str, int | None, int | None, str]:
    if data.startswith(b'\x89PNG'):
        if (len(data) < 33 or data[:8] != b'\x89PNG\r\n\x1a\n' or data[8:16] != b'\0\0\0\rIHDR'
                or data[26] != 0 or data[27] != 0 or data[28] not in {0, 1}):
            return 'image/png', None, None, 'invalid'
        depths = {0: {1, 2, 4, 8, 16}, 2: {8, 16}, 3: {1, 2, 4, 8}, 4: {8, 16}, 6: {8, 16}}
        if data[24] not in depths.get(data[25], set()):
            return 'image/png', None, None, 'invalid'
        w, h = int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
        if w > 0x7FFFFFFF or h > 0x7FFFFFFF:
            return 'image/png', None, None, 'invalid'
        return 'image/png', w, h, 'known'
    if data.startswith(b'\xff\xd8'):
        return 'image/jpeg', *_jpeg(data, clipped)
    if data.startswith(b'GIF'):
        if len(data) < 13 or data[:6] not in {b'GIF87a', b'GIF89a'}:
            return 'image/gif', None, None, 'invalid'
        return 'image/gif', int.from_bytes(data[6:8], 'little'), int.from_bytes(data[8:10], 'little'), 'known'
    if data.startswith(b'RIFF') and (len(data) < 12 or data[8:12] == b'WEBP'):
        return 'image/webp', *_webp(data, clipped)
    return 'unknown', None, None, 'unsupported'


def inspect_image_source(source: Any, *, encoding: str = '', mime_type: str = '') -> dict[str, Any]:
    """Return only numeric/enumerated metadata; byte sizes are estimates, never full validation."""
    result: dict[str, Any] = dict(source_kind='unknown', mime_type='unknown', encoded_chars=0,
                                  decoded_bytes_estimate=None, width=None, height=None, dimensions_status='invalid')
    try:
        declared = _mime(mime_type)
        result['mime_type'] = declared
        if not isinstance(source, str) or not source:
            return result
        start = 0
        if encoding == 'file_id':
            kind = 'file_id'
        elif encoding == 'base64':
            kind = 'base64'
        elif encoding != '':
            return result
        elif source.startswith('data:'):
            result['source_kind'] = 'data_url'
            comma = source.find(',', 5, 256)
            if comma < 0:
                return result
            header = source[5:comma]
            if not header.lower().endswith(';base64'):
                return result
            declared = _mime(header[:-7])
            result['mime_type'] = declared
            start, kind = comma + 1, 'data_url'
        elif source.startswith(('https://', 'http://', 'gs://')):
            kind = 'url'
        elif source.startswith(('file-', 'file_')):
            kind = 'file_id'
        else:
            return result
        result['source_kind'] = kind
        if kind in {'url', 'file_id'}:
            result['dimensions_status'] = 'unavailable'
            return result
        result['encoded_chars'] = len(source) - start
        data, estimate, clipped = _decode(source, start)
        result['decoded_bytes_estimate'] = estimate
        actual, w, h, status = _dimensions(data, clipped)
        if actual != 'unknown':
            result['mime_type'] = actual
        if (declared in _MIMES and actual != declared) or (status == 'known' and (not w or not h)):
            w, h, status = None, None, 'invalid'
        result.update(width=w, height=h, dimensions_status=status)
    except Exception:
        result.update(width=None, height=None, dimensions_status='invalid', decoded_bytes_estimate=None)
    return result
