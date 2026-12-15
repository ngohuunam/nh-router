"""[ATOM] L3_protocol_bridge/replay_route — Request-local issuer planning and credential admission
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: inbound, candidate, sidecar -> Outputs: verified wire or skip reason
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256

from protocol_bridge import InvalidProtocolPayloadError, ProtocolBridgeError, translate_request
from protocol_bridge.sidecar import decode_sidecar_payload

from app.atoms.L2_domain.cache_pause import acquire_probe, pause_remaining, probe_success
from app.atoms.L2_domain.capability_and_gate import is_paused_gate_reason
from app.atoms.L2_domain.chain_hook_policy import evaluate_chain_leg_gate
from app.atoms.L2_domain.request_classifier import classify_request
from app.atoms.L3_protocol_bridge.bridge_client_pool import resolve_leg_capabilities
from app.atoms.L3_protocol_bridge.issuer_fence import IssuerFence
from app.atoms.L3_protocol_bridge.outbound_wire_headers import OutboundClientError, resolve_issuer_id
from app.atoms.L3_protocol_bridge.responses_replay import compatible_payload
from app.atoms.L3_protocol_bridge.stream_recovery_budget import StagedSidecar, prepare_bounded_wire
from app.atoms.L3_protocol_bridge.upstream_exec_types import _cid, _f
from app.config import get_settings


class ReplayBlocked(Exception):
    """Local admission failure. No network attempt or credential mutation."""


def _digest(value):
    return sha256(value.encode('utf-8', 'surrogatepass')).hexdigest()


class AttemptStore(StagedSidecar):
    """Stage response writes and isolate SDK invalidation for clients using compatible replay."""

    def __init__(self, store, client, session):
        super().__init__(store)
        self.isolated = client in get_settings().responses_replay_clients
        self.scope = 'nh-owner:' + _digest(client + '\0' + session) + ':'

    def delete(self, key):
        if self.isolated:
            super().delete(key)
        else:
            # Legacy RC11 callers expect rejected issuer records gone before the next send.
            self.pending.pop(key, None)
            self.store.delete(key)

    def owner(self, value):
        return self.get_bytes(self.scope + _digest(value))

    def commit_response(self):
        self.apply()

    def set_bytes(self, key, data, ttl_s=3600.0):
        super().set_bytes(key, data, ttl_s)
        # Ownership is independent of permission to replay on a different issuer.
        try:
            obj = decode_sidecar_payload(data)
        except InvalidProtocolPayloadError:
            return
        issuer = obj.get('issuer_id')
        if isinstance(issuer, str) and issuer and isinstance(obj.get('reasoning_details'), list):
            for item in obj['reasoning_details']:
                value = _f(item, 'data')
                if _f(item, 'format') == 'openai-responses-v1' and isinstance(value, str) and value:
                    super().set_bytes(self.scope + _digest(value), _digest(issuer).encode(), ttl_s)


def check_probe(opts, cid):
    """Run after awaited queue/DNS work, immediately before charging each send."""
    if (route := getattr(opts.continuity, 'replay_route', None)) is not None:
        key = (opts.continuity.provider, cid, route.generation)
        if not acquire_probe(*key, now=opts.now_ts):
            route.pause(key)
            route.paused.add(key[0])
            raise ReplayBlocked('credential_pause')


class ReplayRoute:
    def __init__(self, inbound, opts, budget):
        self.inbound, self.opts, self.budget = inbound, opts, budget
        self.fence = IssuerFence(_f(inbound, 'original_payload', {}))
        settings = get_settings()
        client = _f(inbound, 'client_id') if _f(inbound, 'src_proto') == 'openai_responses' else None
        self.enabled = client in settings.responses_replay_clients
        self.cold_resume = client in settings.responses_cold_resume_clients
        self.resume_issuer = None
        self.verified_issuer = None
        self.unverified = False
        self.owners = set()
        self.paused = set()
        self.quota_paused: set[str] = set()
        self.delay = 0
        self.plan = None
        self.previews = {}
        self.reason = ''
        self.blocked = ''
        self.generation = 1

    def bind(self, candidates, sc):
        if not self.fence.restricted:
            return
        items = self.inbound.original_payload.get('input')
        if isinstance(sc, AttemptStore) and self.inbound.src_proto == 'openai_responses' and isinstance(items, list):
            for item in items:
                value = _f(item, 'encrypted_content')
                if isinstance(value, str) and value:
                    self.owners.add(sc.owner(value))
        missing = None in self.owners
        self.owners.discard(None)
        # Only static disablement removes a route from the configured order. A cooling
        # credential, exhausted quota or temporary gate must not transfer ownership.
        skipped_disabled = False
        for cand in candidates:
            if not _f(cand, 'chain_enabled', True) or is_paused_gate_reason(_f(cand.gate, 'reason')):
                skipped_disabled = True
                continue
            creds = _f(cand.leg, 'credentials') or cand.credentials
            if cand.provider and creds:
                for cred in creds:
                    issuer = self.issuer(cand, cred)
                    if not self.owners or self.owners == {_digest(issuer).encode()}:
                        self.fence.allow(issuer)
                        self.unverified = missing if self.owners else skipped_disabled
                        if self.owners and not missing:
                            self.verified_issuer = issuer
                        if self.cold_resume and self.unverified and skipped_disabled:
                            self.resume_issuer = issuer
                        return

    def issuer(self, cand, cred):
        return resolve_issuer_id(cand.provider, _f(cand.leg, 'id'), _cid(cred), self.opts.inbound_headers,
                                 self.opts.passthrough_mock_headers)

    def pause(self, key):
        delay = pause_remaining(*key, now=self.opts.now_ts) or 1
        self.delay = min(self.delay or delay, delay)
        self.budget.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason='credential_pause',
                          skipped_provider_id=key[0], retry_after_s=delay, failure_scope='credential')

    def cooling(self, cand, cred, *, record=False):
        pid = _f(cand.provider, 'id', '')
        key = pid, _cid(cred), int(_f(cred, 'key_generation') or _f(cand.leg, 'key_generation') or 1)
        if pause_remaining(*key, now=self.opts.now_ts):
            if record:
                self.pause(key)
            return True
        return False

    def available_credentials(self, cand, creds, *, record=False):
        """Prefer the known issuer within the admitted keys, preserving fallback order."""
        available = tuple(c for c in creds if not self.cooling(cand, c, record=record))
        if self.verified_issuer and len(available) > 1:
            for index, cred in enumerate(available):
                if self.issuer(cand, cred) == self.verified_issuer:
                    return (cred,) + available[:index] + available[index + 1:]
        return available

    def can_backup(self, cand, cred):
        pid = _f(cand.provider, 'id')
        if self.cooling(cand, cred) or pid in self.paused or pid in self.quota_paused:
            return False
        if not self.fence.restricted:
            return True
        try:
            rb = resolve_leg_capabilities(cand.provider, cand.leg, strict_config=False)
            issuer = self.issuer(cand, cred)
            inbound = self.context(cand, rb, issuer)
            if inbound is not self.inbound:
                # Dry translation only. No credential refresh, sidecar hydration or HTTP in lookahead.
                key = (_f(cand.leg, 'id'), issuer)
                if key not in self.previews:
                    tx = translate_request(inbound.original_payload, inbound.src_proto, rb.up_proto, target_model=rb.model_id,
                        issuer_id=issuer, session_id=inbound.session_id, sidecar=None, capabilities=rb.capabilities,
                        stream=inbound.route_stream_flag, include_stream_usage=self.opts.include_stream_usage)
                    if tx.issuer_id != issuer or IssuerFence(tx.payload).restricted:
                        return False
                    self.previews[key] = classify_request(inbound.endpoint_path, tx.payload)
                self.validate(cand, self.previews[key])
        except (ProtocolBridgeError, ReplayBlocked, OutboundClientError):
            return False
        return self.budget.remaining() > 0

    def validate(self, cand, profile):
        gate = evaluate_chain_leg_gate(cand.leg, cand.provider, profile, at_utc=self.opts.now_ts,
            chain_enabled=_f(cand, 'chain_enabled', True), time_locks=_f(cand, 'hook_time_locks', ()),
            cache_guard=_f(cand, 'cache_guard'))
        if not gate.allowed:
            raise ReplayBlocked('replay_gate')

    def context(self, cand, rb, issuer):
        same = not self.unverified and self.fence.allow(issuer)
        if self.owners and self.owners != {_digest(issuer).encode()}:
            same = False
        if same:
            return self.inbound
        if not self.enabled and issuer != self.resume_issuer:
            raise ReplayBlocked('issuer_mismatch')
        if self.inbound.src_proto != 'openai_responses' or rb.up_proto != 'openai_responses':
            raise ReplayBlocked('issuer_mismatch')
        if not self.reason:
            payload, self.reason = compatible_payload(
                self.inbound.original_payload, resume_interrupted=self.enabled and self.inbound.client_id == 'cli-dsh',
            )
            if payload is not None:
                profile = classify_request(self.inbound.endpoint_path, payload)
                self.plan = replace(self.inbound, original_payload=payload, profile=profile)
        if self.plan is None:
            raise ReplayBlocked(self.reason)
        self.validate(cand, self.plan.profile)
        return self.plan

    def prepare(self, prepare, *, rb, cand, cred, sc, **kwargs):
        self.generation = int(_f(cred, 'key_generation') or _f(cand.leg, 'key_generation') or 1)
        if isinstance(sc, AttemptStore):
            sc.pending.clear()
        issuer = self.issuer(cand, cred) if self.fence.restricted else ''
        inbound = self.context(cand, rb, issuer) if issuer else self.inbound
        cross = inbound is not self.inbound
        try:
            result = prepare_bounded_wire(prepare, inbound=inbound, rb=rb, cand=cand, cred=cred, sc=None if cross else sc, **kwargs)
        except OutboundClientError as exc:
            if cross:
                raise ReplayBlocked('replay_translation') from exc
            raise
        if issuer:
            tx, _, _, wire, _, dst, _, effective = result
            if effective != issuer or tx.tx.issuer_id != issuer:
                raise ReplayBlocked('wire_issuer_mismatch')
            if cross:
                if dst != 'openai_responses' or IssuerFence(wire).restricted:
                    raise ReplayBlocked('opaque_wire')
                self.validate(cand, classify_request(inbound.endpoint_path, wire))
            self.budget.event('NH_ISSUER_REPLAY', replay_mode=self.reason if cross else 'same_issuer')
        return result

    def success(self, cid, sc):
        if isinstance(sc, AttemptStore):
            sc.apply()
        probe_success(self.budget.provider, cid, self.generation)

    def skip_reason(self, reason):
        self.blocked = reason
        self.budget.event('NH_REQUEST_DEADLINE_PRESSURE', skipped_candidate_reason=reason,
                          replay_blocked_reason=reason, skipped_leg_id=self.budget.leg)
