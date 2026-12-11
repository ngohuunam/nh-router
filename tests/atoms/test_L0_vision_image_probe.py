"""Contract tests for bounded, zero-content image header inspection."""
import base64
import builtins
import importlib
import json
import socket
import struct

import pytest

from app.atoms.L0_foundation.vision_image_probe import inspect_image_source


KEYS = {'source_kind', 'mime_type', 'encoded_chars', 'decoded_bytes_estimate', 'width', 'height', 'dimensions_status'}


def png(w=320, h=240):
    return b'\x89PNG\r\n\x1a\n' + struct.pack('>I', 13) + b'IHDR' + struct.pack('>II', w, h) + b'\x08\x02\0\0\0' + b'\0' * 4


def jpeg(w=800, h=600, marker=0xC0):
    return b'\xff\xd8\xff' + bytes([marker]) + b'\0\x0b\x08' + struct.pack('>HH', h, w) + b'\x01\x01\x11\0'


def webp(kind, payload):
    chunk = kind + struct.pack('<I', len(payload)) + payload
    return b'RIFF' + struct.pack('<I', len(chunk) + 4) + b'WEBP' + chunk


def raw(data, **kwargs):
    return inspect_image_source(base64.b64encode(data).decode(), encoding='base64', **kwargs)


@pytest.mark.parametrize('data,mime,w,h', [
    (png(), 'image/png', 320, 240),
    (jpeg(), 'image/jpeg', 800, 600),
    (jpeg(marker=0xC2), 'image/jpeg', 800, 600),
    (b'GIF89a' + struct.pack('<HH', 65535, 2) + b'\0' * 3, 'image/gif', 65535, 2),
    (b'GIF87a' + struct.pack('<HH', 3, 4) + b'\0' * 3, 'image/gif', 3, 4),
    (webp(b'VP8 ', b'\0\0\0\x9d\x01\x2a' + struct.pack('<HH', 16383, 7)), 'image/webp', 16383, 7),
    (webp(b'VP8L', b'\x2f' + struct.pack('<I', (17 - 1) | ((19 - 1) << 14))), 'image/webp', 17, 19),
    (webp(b'VP8X', b'\0' * 4 + (16777216 - 1).to_bytes(3, 'little') + (31 - 1).to_bytes(3, 'little')),
     'image/webp', 16777216, 31),
    (png(2147483647, 1), 'image/png', 2147483647, 1),
])
def test_supported_headers(data, mime, w, h):
    result = raw(data)
    assert set(result) == KEYS
    assert result == dict(source_kind='base64', mime_type=mime, encoded_chars=len(base64.b64encode(data)),
                          decoded_bytes_estimate=len(data), width=w, height=h, dimensions_status='known')


def test_data_url_payload_count_and_no_content_leak(capsys, caplog):
    encoded = base64.b64encode(png() + b'CANARY_PRIVATE_CONTENT').decode()
    result = inspect_image_source('data:image/png;base64,' + encoded)
    assert result['source_kind'] == 'data_url' and result['encoded_chars'] == len(encoded)
    assert result['dimensions_status'] == 'known'
    assert 'CANARY' not in json.dumps(result) + capsys.readouterr().out + caplog.text
    assert encoded not in json.dumps(result)


@pytest.mark.parametrize('source,encoding,kind', [
    ('https://private.example/CANARY?token=SECRET', '', 'url'),
    ('http://127.0.0.1:1/CANARY', '', 'url'),
    ('gs://bucket/CANARY', '', 'url'),
    ('file-CANARY', '', 'file_id'),
    ('arbitrary-CANARY', 'file_id', 'file_id'),
])
def test_references_do_not_io_or_copy(source, encoding, kind, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('IO attempted')
    monkeypatch.setattr(builtins, 'open', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    result = inspect_image_source(source, encoding=encoding)
    assert result == dict(source_kind=kind, mime_type='unknown', encoded_chars=0, decoded_bytes_estimate=None,
                          width=None, height=None, dimensions_status='unavailable')
    assert 'CANARY' not in json.dumps(result)


@pytest.mark.parametrize('source', [None, 42, {}, [], b'abc', object()])
def test_non_string_input_is_fixed(source):
    result = inspect_image_source(source)
    assert set(result) == KEYS and result['source_kind'] == 'unknown'
    assert result['width'] is None and result['height'] is None


@pytest.mark.parametrize('value', ['', 'A', 'AAA', '!!!!', 'AA=A', 'AAAA====', 'A===', 'AAAA\n', ' AAAA', 'AB==', 'AA==AAAA'])
def test_invalid_base64(value):
    result = inspect_image_source(value, encoding='base64')
    assert result['dimensions_status'] == 'invalid'
    assert result['decoded_bytes_estimate'] is None
    assert result['width'] is None and result['height'] is None


@pytest.mark.parametrize('source', ['data:image/png,AAAA', 'data:image/png;base64', 'data:' + 'A' * 300 + ',AAAA'])
def test_malformed_data_url(source):
    result = inspect_image_source(source)
    assert result['source_kind'] == 'data_url' and result['dimensions_status'] == 'invalid'


@pytest.mark.parametrize('data', [png()[:18], png(0, 5), png(2 ** 31, 1), jpeg()[:8], jpeg(0, 1),
                                  png()[:24] + b'\x03' + png()[25:], png()[:25] + b'\x01' + png()[26:],
                                  b'GIF89a\0\0\x01\0', b'GIF89a\x01\0\x01\0', b'RIFF\0\0\0\0WEBP',
                                  webp(b'VP8L', b'\x00' * 5), webp(b'VP8X', b'\0' * 5),
                                  webp(b'VP8L', b'\x2f\0\0\0\xe0'), webp(b'VP8X', b'\x01' + b'\0' * 9),
                                  b'\xff\xd8\xff\xe1\0\x01', b'\xff\xd8\xff\xda',
                                  jpeg()[:4] + b'\0\x08' + jpeg()[6:]])
def test_invalid_or_truncated_headers(data):
    result = raw(data)
    assert result['dimensions_status'] == 'invalid'
    assert result['width'] is None and result['height'] is None


def test_mime_spoof_is_invalid_with_sniffed_enum():
    result = raw(png(), mime_type='image/jpeg')
    assert result['mime_type'] == 'image/png' and result['dimensions_status'] == 'invalid'
    assert result['width'] is None
    assert inspect_image_source('data:image/jpeg;base64,' + base64.b64encode(png()).decode())['width'] is None


def test_unsupported_and_unknown_encoding():
    assert raw(b'BM' + b'\0' * 40)['dimensions_status'] == 'unsupported'
    result = inspect_image_source('CANARY', encoding='unknown', mime_type='CANARY_PRIVATE_MIME')
    assert result['source_kind'] == 'unknown' and result['mime_type'] == 'other'
    assert 'CANARY' not in json.dumps(result)


def test_jpeg_sof_beyond_header_budget():
    data = b'\xff\xd8\xff\xe1' + struct.pack('>H', 50002) + b'\0' * 50000 + jpeg()[2:]
    result = raw(data)
    assert result['mime_type'] == 'image/jpeg' and result['dimensions_status'] == 'header_limit'
    assert result['width'] is None and result['height'] is None


@pytest.mark.parametrize('header', ['', 'data:image/png;base64,'])
def test_large_virtual_payload_bounds_decode_and_slices(monkeypatch, header):
    module = importlib.import_module('app.atoms.L0_foundation.vision_image_probe.atom')
    encoded = base64.b64encode(png()).decode().rstrip('=')
    prefix = (encoded + 'A' * 65536)[:65536]
    payload_chars = 100 * 1024 * 1024
    total = payload_chars + len(header)
    slices = []
    class HugeSource(str):
        def __len__(self):
            return total
        def __getitem__(self, key):
            assert isinstance(key, slice) and key.start is not None and key.stop is not None
            assert 0 <= key.start <= key.stop <= total
            slices.append(key.stop - key.start)
            assert key.stop - key.start <= 65536
            if key.start >= 65536 + len(header):
                return 'A' * (key.stop - key.start)
            return str.__getitem__(self, key)
        def strip(self, *args):
            raise AssertionError('whole input strip')
        def split(self, *args):
            raise AssertionError('whole input split')
        def encode(self, *args):
            raise AssertionError('whole input encode')
    decoder = base64.b64decode
    lengths = []
    def bounded_decoder(value, *args, **kwargs):
        lengths.append(len(value))
        assert len(value) <= 65536
        return decoder(value, *args, **kwargs)
    monkeypatch.setattr(module.base64, 'b64decode', bounded_decoder)
    result = inspect_image_source(HugeSource(header + prefix), encoding='' if header else 'base64')
    assert result['width'] == 320 and result['height'] == 240
    assert result['encoded_chars'] == payload_chars and result['decoded_bytes_estimate'] == payload_chars * 3 // 4
    assert lengths and max(lengths) <= 65536 and sum(slices) <= 65800


def test_corrupt_inspected_large_prefix_has_no_estimate():
    result = inspect_image_source('!!!!' + 'A' * 70000, encoding='base64')
    assert result['dimensions_status'] == 'invalid' and result['decoded_bytes_estimate'] is None
