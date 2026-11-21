"""Facade mỏng (<= 100 dòng) điều phối Data Plane: xác thực client token, phân loại & lập kế hoạch leg."""

from __future__ import annotations

from typing import Any

from app.core.classify_atoms.classify_request_type import RequestProfile, classify_request
from app.db.db_atoms.crypto_aead import hash_token
from app.db.db_atoms.snapshot_store import RoutingSnapshot, SnapshotStore
from app.db.storage import StorageManager


def authenticate_client_token(
    snapshot: RoutingSnapshot,
    raw_token: str | None,
) -> dict[str, Any] | None:
    """Xác thực client Bearer/x-api-key token từ RAM snapshot (zero DB read)."""
    if not raw_token:
        return None
    token_str = raw_token.strip()
    if token_str.lower().startswith("bearer "):
        token_str = token_str[7:].strip()
    if not token_str:
        return None
    th = hash_token(token_str)
    cid = snapshot.token_hash_to_client_id.get(th)
    if not cid:
        return None
    client = snapshot.clients_by_id.get(cid)
    if client and client.get("enabled", True):
        return client
    return None


def resolve_client_protocol(endpoint_path: str) -> str:
    """Xác định giao thức client theo endpoint."""
    ep = endpoint_path.lower()
    if "/messages" in ep:
        return "anthropic"
    return "openai"


def build_request_profile(endpoint_path: str, payload: dict[str, Any]) -> RequestProfile:
    """Phân loại request (TEXT_PLAIN, TEXT_TOOL, IMAGE, MEDIA) mà không cắt context."""
    return classify_request(endpoint_path, payload)


def ensure_snapshot(snapshot_store: SnapshotStore, storage: StorageManager) -> RoutingSnapshot:
    """Lấy snapshot hiện tại hoặc rebuild từ SQLite nếu chưa nạp."""
    snap = snapshot_store.get()
    if snap is None:
        snap = snapshot_store.rebuild_from_storage(storage)
    return snap
