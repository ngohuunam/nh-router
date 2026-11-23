"""[ATOM] L3_protocol_bridge/bridge_client_pool — Singleton LRU sidecar and shared AsyncClient pool
Layer: L3_protocol_bridge
CLI: none | Tool: none
Tx: none | Inputs: BridgePoolConfig -> Outputs: InMemoryLRUSidecar, httpx.AsyncClient
"""
from __future__ import annotations

import asyncio
import ssl
import threading
from contextlib import suppress
from dataclasses import dataclass
from typing import Any

import httpx
from protocol_bridge import InMemoryLRUSidecar

from app.atoms.L0_foundation.ssrf_net_guard import SAFE_HTTP_FOLLOW_REDIRECTS
from app.atoms.L3_protocol_bridge.bridge_capability_resolver import (
    PROVIDER_PROTOCOL_ALIASES,
    UI_GATE_CAPABILITY_KEYS,
    VALID_BRIDGE_PROTOCOLS,
    ResolvedLegBridge,
    audit_snapshot_capabilities,
    make_catalog_caps_validator,
    normalize_provider_protocol,
    parse_protocol_capabilities_layer,
    resolve_client_capabilities,
    resolve_leg_capabilities,
    validate_protocol_capabilities,
)
from app.atoms.L3_protocol_bridge.sse_event_hub import (
    ALLOWED_SSE_EVENTS,
    SSE_KEEPALIVE_SEC,
    SseHub,
    _running_loop,
)

SIDECAR_MAX_ENTRIES = 4096
SIDECAR_MAX_TOTAL_BYTES = 64 * 1024 * 1024
SIDECAR_DEFAULT_TTL_S = 3600.0
_UNSET = object()
_SSL_LOCK = threading.Lock()
_SHARED_SSL_CTX: ssl.SSLContext | None = None


def _get_shared_ssl_context() -> ssl.SSLContext:
    global _SHARED_SSL_CTX
    with _SSL_LOCK:
        if _SHARED_SSL_CTX is None:
            _SHARED_SSL_CTX = httpx.create_ssl_context(trust_env=False)
        return _SHARED_SSL_CTX


@dataclass(frozen=True, slots=True)
class BridgePoolConfig:
    max_entries: int = SIDECAR_MAX_ENTRIES
    max_total_bytes: int = SIDECAR_MAX_TOTAL_BYTES
    default_ttl_s: float = SIDECAR_DEFAULT_TTL_S
    connect_timeout_s: float = 10.0
    read_timeout_s: float = 120.0
    write_timeout_s: float = 30.0
    pool_timeout_s: float = 10.0
    max_connections: int = 200
    max_keepalive_connections: int = 50
    keepalive_expiry_s: float = 30.0


class BridgeClientPool:
    def __init__(
        self,
        config: BridgePoolConfig | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._config = config or BridgePoolConfig()
        self._transport = transport
        self._sidecar_lock = threading.RLock()
        self._http_lock = threading.RLock()
        self._sidecar: InMemoryLRUSidecar | None = None
        self._http_clients: dict[int, tuple[asyncio.AbstractEventLoop | None, httpx.AsyncClient]] = {}

    def get_sidecar(self) -> InMemoryLRUSidecar:
        with self._sidecar_lock:
            if self._sidecar is None:
                self._sidecar = InMemoryLRUSidecar(
                    max_entries=self._config.max_entries,
                    max_total_bytes=self._config.max_total_bytes,
                    default_ttl_s=self._config.default_ttl_s,
                )
            return self._sidecar

    def get_http_client(self) -> httpx.AsyncClient:
        loop = _running_loop()
        key = id(loop) if loop is not None else 0
        ssl_ctx = _get_shared_ssl_context()
        with self._http_lock:
            stale = [
                k
                for k, (el, cl) in self._http_clients.items()
                if cl.is_closed or (el is not None and el.is_closed())
            ]
            for sk in stale:
                self._http_clients.pop(sk, None)
            entry = self._http_clients.get(key)
            if entry is not None and entry[0] is loop and not entry[1].is_closed:
                return entry[1]
            cfg = self._config
            client = httpx.AsyncClient(
                verify=ssl_ctx,
                follow_redirects=SAFE_HTTP_FOLLOW_REDIRECTS,
                trust_env=False,
                timeout=httpx.Timeout(
                    connect=cfg.connect_timeout_s,
                    read=cfg.read_timeout_s,
                    write=cfg.write_timeout_s,
                    pool=cfg.pool_timeout_s,
                ),
                limits=httpx.Limits(
                    max_connections=cfg.max_connections,
                    max_keepalive_connections=cfg.max_keepalive_connections,
                    keepalive_expiry=cfg.keepalive_expiry_s,
                ),
                transport=self._transport,
            )
            self._http_clients[key] = (loop, client)
            return client

    async def warmup(self) -> BridgeClientPool:
        await asyncio.to_thread(_get_shared_ssl_context)
        self.get_sidecar()
        self.get_http_client()
        return self

    def _drain_clients(
        self,
        *,
        config: BridgePoolConfig | None = None,
        transport: Any = _UNSET,
    ) -> list[tuple[asyncio.AbstractEventLoop | None, httpx.AsyncClient]]:
        with self._http_lock:
            if config is not None:
                self._config = config
            if transport is not _UNSET:
                self._transport = transport
            entries = list(self._http_clients.values())
            self._http_clients.clear()
            return entries

    async def aclose(self) -> None:
        cur_loop = _running_loop()
        for el, cl in self._drain_clients():
            if cl.is_closed:
                continue
            if el is not None and el is not cur_loop and not el.is_closed() and el.is_running():
                with suppress(Exception):
                    asyncio.run_coroutine_threadsafe(cl.aclose(), el).result(timeout=1.0)
            else:
                with suppress(RuntimeError):
                    await cl.aclose()

    def reset(
        self,
        *,
        reset_sidecar: bool = True,
        config: BridgePoolConfig | None = None,
        transport: Any = _UNSET,
    ) -> None:
        running = _running_loop()
        for el, cl in self._drain_clients(config=config, transport=transport):
            if cl.is_closed:
                continue
            if el is not None and el is not running and el.is_running():
                with suppress(Exception):
                    asyncio.run_coroutine_threadsafe(cl.aclose(), el).result(timeout=1.0)
            elif running is not None:
                running.create_task(cl.aclose())
            else:
                with suppress(RuntimeError):
                    asyncio.run(cl.aclose())
        if reset_sidecar:
            with self._sidecar_lock:
                self._sidecar = None


_DEFAULT_POOL = BridgeClientPool()


def get_default_bridge_pool() -> BridgeClientPool:
    return _DEFAULT_POOL


def init_bridge_pool(
    config: BridgePoolConfig | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    reset_sidecar: bool = False,
) -> BridgeClientPool:
    _DEFAULT_POOL.reset(reset_sidecar=reset_sidecar, config=config, transport=transport)
    return _DEFAULT_POOL


async def warmup_bridge_pool() -> BridgeClientPool:
    return await _DEFAULT_POOL.warmup()


async def close_bridge_pool(*, reset_sidecar: bool = False) -> None:
    await _DEFAULT_POOL.aclose()
    if reset_sidecar:
        _DEFAULT_POOL.reset(reset_sidecar=True)


def reset_bridge_pool(*, reset_sidecar: bool = True) -> None:
    _DEFAULT_POOL.reset(reset_sidecar=reset_sidecar, transport=None)


def get_protocol_sidecar() -> InMemoryLRUSidecar:
    return _DEFAULT_POOL.get_sidecar()


def get_async_http_client() -> httpx.AsyncClient:
    return _DEFAULT_POOL.get_http_client()
