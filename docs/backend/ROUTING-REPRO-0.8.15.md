# Bộ tái hiện 10 lỗi điều phối nh-router 0.8.15

[Báo cáo audit](../BUG-AUDIT-0.8.15.md) · [Kế hoạch từng phiên](ROUTING-FIX-PLAN-0.8.15.md)

Đây là bản lưu của bộ pytest đã chạy trên `7668ac0`. Các assertion mô tả hành vi mong đợi sau khi sửa. Bản gốc có 10 lỗi assertion ở cuối 10 ca. Mỗi ca dùng `tmp_path` và dữ liệu tổng hợp. Lời gọi upstream đi qua `httpx.MockTransport`. Không cần máy chủ đang chạy.

## Chạy từ thư mục gốc repo trong PowerShell

Dùng Python có các dependency của dự án, `pytest` và `protocol-bridge`. Đoạn lệnh tạo một tệp `.py` riêng trong thư mục tạm của hệ điều hành, dùng được trong suốt phiên PowerShell. Đổi `02` thành hai chữ số cuối của mã bug cần kiểm tra. Chạy lại đoạn này trong phiên mới. Kiểm tra mã trước khi chạy.

```powershell
$py = 'C:\Python314\python.exe'
$case = '02'
$repro = @'
from pathlib import Path
from tempfile import NamedTemporaryFile
text = Path('docs/backend/ROUTING-REPRO-0.8.15.md').read_text(encoding='utf-8')
fence = chr(96) * 3
source = text.split(fence + 'python\n', 1)[1].split(fence, 1)[0]
assert source.count('\ndef test_') == 10
with NamedTemporaryFile('w', prefix='nh_router_audit_', suffix='.py', encoding='utf-8', newline='\n', delete=False) as out:
    out.write(source)
    print(out.name)
'@ | & $py -B -X utf8 -
if ($LASTEXITCODE -ne 0) { throw 'Không trích xuất được bộ kiểm thử' }
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro -k "test_${case}_"
```

Chạy cả 10 ca trong cùng cửa sổ PowerShell bằng lệnh dưới đây.

```powershell
& $py -B -m pytest -p no:cacheprovider -q --tb=short $repro
```

- Một ca được chọn phải có đúng một kết quả, chín ca còn lại có thể hiện `deselected`. Exit 5, lỗi import, lỗi fixture hoặc assertion chuẩn bị dữ liệu đều cần điều tra riêng.
- Ở mỗi phiên sửa, đưa tình huống tương ứng vào test chính thức có thể chạy trong CI. Giữ nguyên phụ lục này làm mốc so sánh. Nếu API fixture thay đổi, ghi mapping và bằng chứng tương đương vào kế hoạch.
- Ca 07 mô phỏng thời gian qua `executor.time` và kiểm tra `key_generation`. Nếu chuyển nơi đọc đồng hồ, cần tiêm đồng hồ giả đúng vị trí mới trong test chính thức và giữ nguyên độ trễ 50 giây cùng `Retry-After` 45 giây.

## Mã kiểm thử tại thời điểm audit

SHA-256 của mã Python với UTF-8 và xuống dòng LF là `8097b557990bdd60be174d8d071c6cf46ce13e3ecde53d3faef942260e0fe63d`.

```python
"""10 kiểm thử hồi quy cho nh-router 0.8.15, commit 7668ac0.

Chạy từ thư mục gốc nh-router với môi trường Python của dự án.
    python -B -m pytest -p no:cacheprovider -q --tb=short <đường-dẫn-tệp-này>

Các assertion mô tả hành vi mong đợi sau khi sửa. Trên 7668ac0 cả 10 ca
đều đỏ ở phép so sánh cuối. Chỉ dùng MockTransport, SQLite tạm và dữ liệu giả.
"""
import asyncio
import json
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest

from app.atoms.L1_persistence.repo_catalog_clients import add_leg_credential, create_leg, create_provider
from app.atoms.L1_persistence.snapshot_ram_cache import reset_snapshot_store
from app.atoms.L1_persistence.sqlite_tx import transaction
from app.atoms.L1_persistence.turn_usage_tracker import get_turn_usage
from app.atoms.L2_domain.cache_pause import clear_pause_state, record_pause
from app.atoms.L2_domain.error_script_rules import normalize_error_script, validate_error_script
from app.atoms.L2_domain.request_classifier import profile_for_request_type
from app.atoms.L2_domain.routing_selector import select_candidate_legs, simulate
from app.atoms.L3_protocol_bridge.replay_route import AttemptStore
from app.atoms.L3_protocol_bridge.stream_and_response_bridge import bridge_proxy_request
from app.atoms.L3_protocol_bridge.upstream_http_executor import atom as executor
from tests.integration.test_continuity_incident import Incident, PROFILE
from tests.integration.test_stream_recovery_contract import OfflineExchange, isolated_ram
from tests.sdk.stream_recovery_fixture import TrackedStream, response_frames


@pytest.fixture(autouse=True)
def isolate(monkeypatch, isolated_ram):
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{}')
    monkeypatch.setenv('NH_RESPONSES_REPLAY_CLIENTS', 'off')
    clear_pause_state()
    reset_snapshot_store()
    yield
    clear_pause_state()
    reset_snapshot_store()


def leg(lid, pid, **options):
    ip = 34 if pid == 'P' else 35
    return dict(leg_id=lid, provider_id=pid, protocol='openai_responses',
                base_url=f'https://93.184.216.{ip}', **options)


def exchange(path, failure, *, legs=None):
    return OfflineExchange(path, scripts=[failure, response_frames(marker='OK', success=True)],
                           legs=legs or [leg('A', 'P'), leg('B', 'Q')])


def set_provider(ex, **options):
    providers = dict(ex.snap.providers_by_id)
    providers['P'] = replace(providers['P'], **options)
    ex.snap = replace(ex.snap, providers_by_id=providers)


def calls(res):
    return [a.leg_id for a in res.attempts if a.attempt_kind == 'upstream_call']


def usage(ex):
    return get_turn_usage(ex.db, 'session-acceptance', 'turn-acceptance')


async def other_request(ex, handler, request_id, *, options=None):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        res = await bridge_proxy_request(
            endpoint_path='/v1/responses',
            headers={'x-session-id': 'session-acceptance', 'x-turn-id': 'turn-acceptance'},
            payload=ex.payload, client=ex.cli, snapshot=ex.snap, request_id=request_id,
            http_client=http, sidecar=ex.sidecar, options=options or ex.options,
        )
        if res.stream_iter:
            _ = [chunk async for chunk in res.stream_iter]
        return res


def test_01_retry_rechecks_provider_turn_limit(tmp_path, monkeypatch):
    """Một request khác đã dùng hết lượt trước thời điểm gửi lại."""
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"stream":{"mode":"direct"}}}')
    ex = exchange(tmp_path, httpx.Response(503, text='busy'))
    set_provider(ex, max_requests_per_turn=1, allow_requests_per_turn=1)
    handler = ex.handler

    def answer(_):
        return httpx.Response(200, stream=TrackedStream(response_frames(marker='OTHER', success=True)),
                              headers={'content-type': 'text/event-stream'})

    async def overlap(req):
        if not ex.requests:
            other = await other_request(ex, answer, 'req-other')
            assert other.ok and usage(ex).provider_used('P') == 1
        return await handler(req)

    ex.handler = overlap
    res, _ = asyncio.run(ex.run())
    assert (calls(res), usage(ex).provider_used('P')) == (['A', 'B'], 1)


def test_02_select_known_issuer_among_usable_keys(tmp_path):
    """Khi key đầu quay lại, key thứ hai vẫn là nguồn đã biết của lịch sử."""
    ex = exchange(tmp_path, response_frames(marker='B', success=True),
                  legs=[leg('A', 'P', secrets=['synthetic-one', 'synthetic-two'])])
    now = time.time()
    record_pause('P', 'A-c0', 1, {'retry-after': '30'}, now=now)
    ex.options = replace(ex.options, now_ts=now)
    first, _ = asyncio.run(ex.run())
    assert first.ok and first.attempts[-1].cred_id == 'A-c1'
    assert AttemptStore(ex.sidecar, ex.cli.id, 'session-acceptance').owner('ENC_B')
    ex.payload['input'] += [
        {'type': 'reasoning', 'id': 'rs_B', 'summary': [], 'encrypted_content': 'ENC_B'},
        {'role': 'assistant', 'content': 'prior'}, {'role': 'user', 'content': 'next'},
    ]
    res = asyncio.run(other_request(ex, ex.handler, 'req-owner', options=replace(ex.options, now_ts=now + 31)))
    assert (res.status_code, [a.cred_id for a in res.attempts], len(ex.requests)) == (200, ['A-c1'], 2)


def test_03_reserve_only_for_reachable_backup(tmp_path, monkeypatch):
    """Hai leg dự phòng cùng provider. Leg đầu bị pause khiến cả provider bị bỏ qua."""
    ex = Incident(tmp_path, monkeypatch, scripts={'td-2': [(1, None)], 'XING-8': [], 'XING-1': [(1, None)]},
                  profile=dict(PROFILE, providers={'td-2': 50}), key_count=1)
    record_pause('relay', 'XING-8-c0', 1, {'retry-after': '120'})
    res, _ = asyncio.run(ex.run())
    assert (res.status_code, ex.dispatches) == (200, [('td-2', 0)])


def test_04_skip_siblings_after_subscription_quota(tmp_path, monkeypatch):
    """Cùng provider P không dùng được nữa sau khi A1 báo hết quota."""
    ex = exchange(tmp_path, httpx.Response(402, text='quota exceeded'), legs=[
        leg('A1', 'P', billing_mode='subscription'), leg('A2', 'P', billing_mode='subscription'), leg('B', 'Q')])
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    with transaction(ex.db) as conn:
        create_provider(conn, dict(id='P', name='Provider', prefix='PX', base_url='https://93.184.216.34',
                                   protocol='openai_responses', auth_mode='api_key', billing_mode='subscription'))
    predicted = simulate(ex.snap, client_id=ex.cli.id, simulated_failures=[
        dict(leg_id='A1', status_code=402, body_text='quota exceeded')])
    assert predicted.leg_id == 'B'
    res, _ = asyncio.run(ex.run())
    with closing(sqlite3.connect(ex.db)) as conn:
        assert conn.execute("SELECT quota_exhausted_until FROM providers WHERE id='P'").fetchone()[0] > time.time()
    assert calls(res) == ['A1', 'B']


def test_05_quota_403_keeps_provider_classification(tmp_path, monkeypatch):
    """Hồ sơ mới phải tôn trọng bằng chứng hết quota subscription đã phân loại."""
    monkeypatch.setenv('NH_SESSION_CONTINUITY', '{"default":{"stream":{"mode":"buffered"}}}')
    error = dict(code='insufficient_quota', type='permission_error', message='Monthly subscription quota exhausted')
    ex = exchange(tmp_path, httpx.Response(403, json={'error': error}))
    set_provider(ex, billing_mode='subscription')
    res, _ = asyncio.run(ex.run())
    assert (res.status_code, calls(res)) == (200, ['A', 'B'])


def test_06_sse_turn_limit_accepts_structured_code(tmp_path):
    """Mã hạn mức trong event SSE trước commit có cùng ý nghĩa như trên HTTP."""
    terminal = dict(type='error', code='session_turn_limit_exceeded', status_code=400,
                    message='Reached 105 turns', sequence_number=0)
    ex = exchange(tmp_path, [('event: error\ndata: ' + json.dumps(terminal) + '\n\n').encode()])
    set_provider(ex, turn_limit_scope='session', max_requests_per_turn=105, allow_requests_per_turn=105)
    res, _ = asyncio.run(ex.run())
    exhausted = usage(ex).is_provider_exhausted('P', scope='session')
    assert (res.status_code, calls(res), exhausted) == (200, ['A', 'B'], True)


def test_07_cooldown_starts_when_429_arrives(tmp_path, monkeypatch):
    """Đồng hồ tường tiến 50 giây trước khi nhận Retry-After dạng số giây."""
    script = normalize_error_script({'429': [dict(action='cooldown_key', seconds=15, respect_retry_after=True), 'stop']})
    assert not validate_error_script(script)[0]
    ex = exchange(tmp_path, httpx.Response(429, text='busy', headers={'Retry-After': '45'}),
                  legs=[leg('A', 'P', error_script=script, secrets=[dict(secret='synthetic-offline-a', key_generation=2)])])
    monkeypatch.setenv('NH_ROUTER_SECRET_KEY', ex.key.decode())
    with transaction(ex.db) as conn:
        create_provider(conn, dict(id='P', name='Provider', prefix='PX', base_url='https://93.184.216.34',
                                   protocol='openai_responses', auth_mode='api_key', billing_mode='topup'))
        create_leg(conn, dict(id='A', provider_id='P', name='A', model_id='gpt-4o'))
        add_leg_credential(conn, 'A', dict(id='A-c0', cred_type='api_key', label='A', secret='synthetic-offline-a'))
        gen = conn.execute("SELECT key_generation FROM leg_credentials WHERE id='A-c0'").fetchone()[0]
        assert gen == ex.snap.legs_by_id['A'].credentials[0].key_generation
    clock = [time.time()]
    handler = ex.handler

    async def delayed(req):
        clock[0] += 50
        return await handler(req)

    ex.handler = delayed
    monkeypatch.setattr(executor, 'time', SimpleNamespace(time=lambda: clock[0]))
    res, _ = asyncio.run(ex.run())
    assert res.status_code == 429 and res.headers['retry-after'] == '45'
    with closing(sqlite3.connect(ex.db)) as conn:
        state, until = conn.execute("SELECT status,cooldown_until FROM leg_credentials WHERE id='A-c0'").fetchone()
    assert (state, until - clock[0]) == ('cooldown', 45)


def test_08_match_pattern_within_4096_characters(tmp_path):
    """Giới hạn 2.000 ký tự của log không được làm đổi quyết định định tuyến."""
    msg = '.' * 2200 + 'queue is full'
    rule = dict(id='busy', body_pattern='queue is full', status_codes=[503], steps=['next_leg'])
    script = normalize_error_script({'custom_rules': [rule]})
    assert not validate_error_script(script)[0]
    ex = exchange(tmp_path, httpx.Response(503, text=msg), legs=[leg('A', 'P', error_script=script), leg('B', 'Q')])
    predicted = simulate(ex.snap, client_id=ex.cli.id, simulated_failures=[dict(leg_id='A', status_code=503, body_text=msg)])
    assert predicted.leg_id == 'B'
    res, _ = asyncio.run(ex.run())
    assert calls(res) == ['A', 'B']


def test_09_exact_model_precedes_generic_fallback_after_alias(tmp_path):
    """Thứ tự đúng là alias, model_id khớp, cuối cùng đến fallback."""
    ex = exchange(tmp_path, [], legs=[leg('A', 'P'), leg('B', 'P'), leg('C', 'Q', model_id='planner')])
    legs = dict(ex.snap.legs_by_id)
    legs['B'] = replace(legs['B'], antigravity_config=dict(enabled=True, alias='planner', roles=['orchestrator']))
    items = tuple(dict(type='leg', leg_id=lid, enabled=lid != 'B') for lid in ('A', 'B', 'C'))
    template = replace(ex.snap.templates[0], items=items)
    snap = replace(ex.snap, legs_by_id=legs, templates=(template,), templates_by_id={template.id: template})
    sel = select_candidate_legs(snap, profile_for_request_type('TEXT_TOOL'), client_id=ex.cli.id, requested_model='planner')
    assert [c.leg.id for c in sel.usable_legs] == ['C', 'A']


def test_10_blocked_tail_preserves_last_timeout(tmp_path, monkeypatch):
    """Một leg sau bị chặn không đổi lỗi timeout của lần gửi cuối thành 503."""
    ex = Incident(tmp_path, monkeypatch, scripts={'XING-8': [(11, None)], 'td-2': []}, blocked=('td-2',),
                  profile={'default': {}, 'legs': {'XING-8': 10}}, key_count=1)
    res, _ = asyncio.run(ex.run())
    assert ex.dispatches == [('XING-8', 0)] and res.attempts[0].status_code == 504
    assert (res.status_code, res.outcome_category) == (504, 'final_error')
```
