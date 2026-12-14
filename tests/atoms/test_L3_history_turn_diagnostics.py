"""Responses history diagnostics use only request-local structural data."""
import pytest

from app.atoms.L0_foundation.log_correlation import RequestEventCollector, bind_log_context
from app.atoms.L3_protocol_bridge.inbound_adapter import freeze_payload


@pytest.mark.parametrize('payload,turns,confidence', [
    ({'input': 'private'}, 0, 'observed'),
    ({'input': []}, 0, 'observed'),
    ({'input': [{'role': 'user'}, {'type': 'reasoning', 'encrypted_content': 'private'},
                {'type': 'function_call'}, {'type': 'function_call'}, {'type': 'function_call_output'},
                {'type': 'function_call_output'}, {'role': 'user', 'content': 'private'}]}, 1, 'observed'),
    ({'input': [{'role': 'assistant'}, {'role': 'assistant'}, {'role': 'user'}]}, 1, 'estimated'),
    ({'input': [{'role': 'assistant'}]}, 0, 'estimated'),
    ({'input': [{'type': 'compaction', 'encrypted_content': 'private'}]}, 0, 'estimated'),
    ({'input': [{'type': 'private'}]}, 0, 'estimated'),
    ({'input': [{'type': 'item_reference', 'id': 'private'}]}, None, 'unknown'),
    ({'input': 'private', 'previous_response_id': 'private'}, None, 'unknown'),
    ({'input': [], 'conversation': {'id': 'private'}}, None, 'unknown'),
    ({}, None, 'unknown'),
    ({'input': [None]}, None, 'unknown'),
])
def test_measure_only(payload, turns, confidence):
    from app.atoms.L3_protocol_bridge.history_turn_diagnostics import record_history_turns

    collector = RequestEventCollector()
    with bind_log_context(collector=collector, request_id='req-test'):
        measurement = record_history_turns(freeze_payload(payload), stage='inbound')
    event, = collector.snapshot()
    assert event['event_code'] == 'NH_HISTORY_TURNS'
    assert event['context']['history_model_turns'] == measurement.turns == turns
    assert event['context']['confidence'] == confidence
    assert 'private' not in str((event, measurement))


def test_compare_boundaries_and_reuse_count(monkeypatch):
    from app.atoms.L3_protocol_bridge.history_turn_diagnostics import atom

    counted = []
    count = atom.count_history_model_turns

    def observe(proto, payload):
        counted.append(proto)
        return count(proto, payload)

    monkeypatch.setattr(atom, 'count_history_model_turns', observe)
    a, b = {'role': 'assistant'}, {'role': 'user'}
    collector = RequestEventCollector()
    with bind_log_context(collector=collector):
        baseline = atom.record_history_turns({'input': [a, b, a, b]}, stage='inbound', known_turns=2)
        with bind_log_context(attempt_no=1):
            same = atom.record_history_turns({'input': [a, b, a, b]}, stage='upstream_req', baseline=baseline)
            assert same.turns == 2 and not counted
        with bind_log_context(attempt_no=2):
            changed = atom.record_history_turns({'input': [a, a, b, b]}, stage='upstream_req', baseline=baseline)
            assert changed.turns == 1 and counted == ['openai_responses']
    assert [e.get('attempt_no') for e in collector.snapshot()] == [None, 1, 2]


def test_optional_collector_and_measurement_failure():
    from app.atoms.L3_protocol_bridge.history_turn_diagnostics import record_history_turns

    class Broken(dict):
        def get(self, *args):
            raise RuntimeError('private')

    assert record_history_turns(Broken(), stage='inbound') is None
    collector = RequestEventCollector()
    with bind_log_context(collector=collector):
        assert record_history_turns(Broken(), stage='inbound') is None
    event, = collector.snapshot()
    assert event['context']['confidence'] == 'unknown' and 'private' not in str(event)
