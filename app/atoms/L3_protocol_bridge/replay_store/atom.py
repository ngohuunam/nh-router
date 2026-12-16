"""[ATOM] L3_protocol_bridge/replay_store — Stage sidecar writes and record committed reasoning owners
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: sidecar store, client, session -> Outputs: staged owner records
"""
from hashlib import sha256

from protocol_bridge import InvalidProtocolPayloadError
from protocol_bridge.sidecar import decode_sidecar_payload

from app.atoms.L3_protocol_bridge.stream_recovery_budget import StagedSidecar
from app.atoms.L3_protocol_bridge.upstream_exec_types import _f
from app.config import get_settings


def digest_id(value):
    return sha256(value.encode('utf-8', 'surrogatepass')).hexdigest()


class AttemptStore(StagedSidecar):
    """Stage response writes and isolate SDK invalidation for clients using compatible replay."""

    def __init__(self, store, client, session):
        super().__init__(store)
        self.isolated = client in get_settings().responses_replay_clients
        self.scope = 'nh-owner:' + digest_id(client + '\0' + session) + ':'

    def delete(self, key):
        if self.isolated:
            super().delete(key)
        else:
            # Legacy RC11 callers expect rejected issuer records gone before the next send.
            self.pending.pop(key, None)
            self.store.delete(key)

    def owner(self, value):
        return self.get_bytes(self.scope + digest_id(value))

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
                    super().set_bytes(self.scope + digest_id(value), digest_id(issuer).encode(), ttl_s)


