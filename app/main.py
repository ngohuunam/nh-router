"""FastAPI application assembly and lifespan management for NH Router (v0.3.0)."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import BaseRoute, Match
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.atoms.L0_foundation.log_correlation import sanitize_trace_id
from app.atoms.L0_foundation.principal_auth import SseTicketStore
from app.atoms.L1_persistence.repo_catalog_clients import clean_expired_cooldowns
from app.atoms.L1_persistence.repo_logs_diagnostics import get_db_file_sizes, purge_diagnostic_and_system_logs
from app.atoms.L1_persistence.repo_logs_metrics import purge_expired_logs, purge_oldest_logs_for_size_cap
from app.atoms.L1_persistence.backup_journal import JournalError, read_journal
from app.atoms.L1_persistence.backup_restore import recover_managed_restore
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.snapshot_ram_cache import get_default_store
from app.atoms.L1_persistence.sqlite_log_writer import (
    AsyncSqliteLogWriter,
    register_loop_writer,
    run_wal_checkpoint_autocommit,
)
from app.atoms.L1_persistence.sqlite_lock_registry import get_db_lock
from app.atoms.L1_persistence.sqlite_tx import DbPath, resolve_db_path, transaction
from app.atoms.L2_domain.backup_coordination import CoordinationError, RestoreCoordinator
from app.atoms.L3_protocol_bridge.bridge_client_pool import (
    BridgePoolConfig,
    audit_snapshot_capabilities,
    close_bridge_pool,
    get_protocol_sidecar,
    init_bridge_pool,
    warmup_bridge_pool,
)
from app.atoms.L3_protocol_bridge.bridge_diagnostics import (
    configure_bridge_observability,
    poll_sidecar_diagnostics,
    teardown_bridge_observability,
)
from app.atoms.L3_protocol_bridge.log_event_pipeline import (
    attach_runtime_file_handlers,
    detach_runtime_file_handlers,
    emit_system_event,
    record_http_rejection,
)
from app.atoms.L4b_http.http_antigravity import router as antigravity_router
from app.atoms.L4b_http.http_catalog import router as catalog_router
from app.atoms.L4b_http.http_client_continuity import router as client_continuity_router
from app.atoms.L4b_http.http_clients import router as clients_router
from app.atoms.L4b_http.http_backup import router as backup_router
from app.atoms.L4b_http.http_backup_preflight import router as backup_preflight_router
from app.atoms.L4b_http.http_backup_apply import router as backup_apply_router
from app.atoms.L4b_http.http_cloudcode_proxy import router as cloudcode_proxy_router
from app.atoms.L4b_http.http_health_sse import SseHub, router as health_sse_router
from app.atoms.L4b_http.http_local_llm import router as local_llm_router
from app.atoms.L4b_http.http_model_checks import router as model_checks_router
from app.atoms.L4b_http.http_model_check_start.atom import cancel_tasks as cancel_model_check_tasks
from app.atoms.L4b_http.http_logs_dashboard import router as logs_dashboard_router
from app.atoms.L4b_http.http_oauth_chatgpt import router as oauth_chatgpt_router
from app.atoms.L4b_http.http_proxy import router as proxy_router
from app.atoms.L4b_http.http_proxy_path_adapter import AdaptiveProxyPathMiddleware
from app.atoms.L4b_http.http_routing import router as routing_router
from app.atoms.L4b_http.http_ui_users import router as ui_users_router
from app.config import get_settings

LOGGER = logging.getLogger(__name__)
DEFAULT_RETENTION_INTERVAL_SEC = 3600.0


class _SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def _send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                if scope.get("path", "").startswith("/api/backup/"):
                    headers = [(key, value) for key, value in headers if key.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                if not any(k.lower() == b"x-content-type-options" for k, _ in headers):
                    headers.append((b"x-content-type-options", b"nosniff"))
                    message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, _send)


class _BackupAdmissionMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        coordinator = getattr(getattr(scope.get("app"), "state", None), "backup_coordinator", None)
        if coordinator is None:
            await self.app(scope, receive, send)
            return
        with coordinator.admit() as allowed:
            if not allowed:
                response = JSONResponse({"detail": "Restore is quiescing requests"}, status_code=409)
                await response(scope, receive, send)
                return
            await self.app(scope, receive, send)


class _SpaStaticFiles(StaticFiles):
    def __init__(self, *args: object, api_routes: list[BaseRoute], **kwargs: object) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]
        self._api_routes = api_routes

    @staticmethod
    def _record_405(scope: Scope, method: str, path: str) -> None:
        app_obj = scope.get("app")
        db_path = getattr(getattr(app_obj, "state", None), "db_path", None)
        if db_path is None:
            return
        raw_trace = ""
        for hk, hv in scope.get("headers") or ():
            if hk.lower() == b"x-trace-id":
                raw_trace = hv.decode("latin-1", errors="ignore")
                break
        trace_id = sanitize_trace_id(raw_trace) if raw_trace else ""
        with suppress(Exception):
            record_http_rejection(
                db_path=db_path,
                status_code=405,
                event_code="NH_HTTP_METHOD_NOT_ALLOWED",
                source="http_spa_static",
                message=f"Method Not Allowed: {method} {path}",
                trace_id=trace_id,
                path=path,
                method=method,
            )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            path = scope.get("path", "")
            method = str(scope.get("method") or "")
            if path in ("/api", "/v1", "/v1beta") or path.startswith(("/api/", "/v1/", "/v1beta/", "/v1internal", "/v1alpha", "/v1main")):
                partial_methods: set[str] = set()
                for route in self._api_routes:
                    match, _ = route.matches(scope)
                    if match == Match.PARTIAL and getattr(route, "methods", None):
                        partial_methods.update(route.methods)  # type: ignore[arg-type]
                if partial_methods:
                    self._record_405(scope, method, path)
                    resp = JSONResponse({"detail": "Method Not Allowed"}, status_code=405, headers={"Allow": ", ".join(sorted(partial_methods))})
                else:
                    resp = JSONResponse({"detail": "Not Found"}, status_code=404)
                await resp(scope, receive, send)
                return
            if method not in ("GET", "HEAD"):
                self._record_405(scope, method, path)
                resp = JSONResponse({"detail": "Method Not Allowed"}, status_code=405)
                await resp(scope, receive, send)
                return
        await super().__call__(scope, receive, send)


def _startup_db_and_cooldowns(db_path: DbPath) -> None:
    resolved = resolve_db_path(db_path)
    if isinstance(resolved, Path):
        resolved.parent.mkdir(parents=True, exist_ok=True)
    init_database(resolved)
    with transaction(resolved) as conn:
        clean_expired_cooldowns(conn)


def _assert_backup_recovery_ready(journal_path: Path, db_path: DbPath, data_dir: Path) -> None:
    try:
        journal = read_journal(journal_path)
    except JournalError as exc:
        raise RuntimeError("Backup restore journal is invalid; traffic remains closed") from exc
    if journal is not None and journal["state"] in {"prepared", "applying", "recovery_required"}:
        recover_managed_restore(db_path, data_dir, journal_path)


def _db_space_metrics(conn: sqlite3.Connection, db_path: DbPath) -> tuple[int, int, int]:
    page_count = int(conn.execute("PRAGMA page_count").fetchone()[0])
    freelist_count = int(conn.execute("PRAGMA freelist_count").fetchone()[0])
    page_size = int(conn.execute("PRAGMA page_size").fetchone()[0])
    db_b, wal_b = get_db_file_sizes(db_path)
    freelist_b = max(0, freelist_count * page_size)
    live_pages_b = max(0, page_count - freelist_count) * page_size
    logical_b = max(live_pages_b, max(0, db_b - freelist_b)) + wal_b
    return logical_b, max(page_count * page_size, db_b) + wal_b, freelist_b


def _run_retention_pass(
    db_path: DbPath,
    log_days: int,
    audit_days: int,
    *,
    diag_debug_days: int = 7,
    max_db_mb: int = 512,
) -> dict[str, int]:
    out: dict[str, int] = {}
    max_bytes = max(1, int(max_db_mb)) * 1024 * 1024
    freelist_b = 0
    with transaction(db_path) as conn:
        out.update(purge_expired_logs(conn, log_retention_days=log_days, audit_retention_days=audit_days, max_batches=10))
        out.update(
            purge_diagnostic_and_system_logs(
                conn,
                debug_retention_days=diag_debug_days,
                log_retention_days=log_days,
                audit_retention_days=audit_days,
                max_batches=10,
            )
        )
        for _ in range(10):
            logical_b, _, freelist_b = _db_space_metrics(conn, db_path)
            if logical_b <= max_bytes:
                break
            cap_res = purge_oldest_logs_for_size_cap(conn, batch_size=1000)
            out["size_cap_deleted"] = out.get("size_cap_deleted", 0) + sum(cap_res.values())
            if not any(cap_res.values()):
                break
        _, _, freelist_b = _db_space_metrics(conn, db_path)
    phys_after = sum(get_db_file_sizes(db_path))
    if sum(out.values()) > 0 or phys_after > max_bytes:
        mode = "TRUNCATE" if phys_after > max_bytes else "PASSIVE"
        run_wal_checkpoint_autocommit(db_path, mode=mode)
        phys_after = sum(get_db_file_sizes(db_path))
    if not isinstance(db_path, sqlite3.Connection) and phys_after > max_bytes and freelist_b >= max(1 << 20, phys_after // 4):
        resolved = resolve_db_path(db_path)
        if str(resolved) != ":memory:":
            with get_db_lock(db_path):
                vconn = sqlite3.connect(str(resolved), isolation_level=None, timeout=30.0)
                try:
                    vconn.execute("VACUUM")
                finally:
                    vconn.close()
    return out


async def _retention_loop(
    db_path: DbPath,
    log_days: int,
    audit_days: int,
    interval_sec: float,
    *,
    diag_debug_days: int = 7,
    max_db_mb: int = 512,
) -> None:
    await asyncio.sleep(0.05)
    while True:
        try:
            await asyncio.to_thread(
                _run_retention_pass,
                db_path,
                log_days,
                audit_days,
                diag_debug_days=diag_debug_days,
                max_db_mb=max_db_mb,
            )
            poll_sidecar_diagnostics(LOGGER, get_protocol_sidecar(), db_path=db_path)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            LOGGER.warning("Periodic log retention pass failed: %s", exc)
        await asyncio.sleep(interval_sec)


def create_app(
    *,
    db_path: DbPath | None = None,
    ui_dist_dir: Path | None = None,
    retention_interval_sec: float = DEFAULT_RETENTION_INTERVAL_SEC,
) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI) -> AsyncIterator[None]:
        from app.atoms.L2_domain.continuity_policy import parse_policy
        live_settings = get_settings()
        parse_policy(live_settings.session_continuity_json)
        eff_db: DbPath = resolve_db_path(db_path if db_path is not None else live_settings.db_path)
        loop: asyncio.AbstractEventLoop | None = None
        log_writer: AsyncSqliteLogWriter | None = None
        sse_hub: SseHub | None = None
        retention_task: asyncio.Task[None] | None = None
        daemon_path = live_settings.daemon_state_path
        wrote_daemon = False
        handlers_attached = False
        obs_configured = False
        pool_inited = False
        coordinator = RestoreCoordinator(eff_db)
        process_lock_held = False
        journal_path = live_settings.data_dir / "backup_restore_journal.json"
        try:
            coordinator.acquire_process_lock()
            process_lock_held = True
            _assert_backup_recovery_ready(journal_path, eff_db, live_settings.data_dir)
            fastapi_app.state.backup_coordinator = coordinator
            fastapi_app.state.backup_journal_path = journal_path
            _startup_db_and_cooldowns(eff_db)
            store = get_default_store()
            store.refresh_snapshot_from_db(eff_db, force=True)
            attach_runtime_file_handlers(
                live_settings.data_dir,
                level=live_settings.bridge_log_level,
                max_bytes=live_settings.log_file_max_bytes,
                backup_count=live_settings.log_file_backups,
            )
            handlers_attached = True
            configure_bridge_observability(level=live_settings.bridge_log_level)
            obs_configured = True
            loop = asyncio.get_running_loop()
            log_writer = AsyncSqliteLogWriter(eff_db, maxsize=live_settings.log_queue_maxsize)
            await log_writer.start()
            register_loop_writer(loop, log_writer)
            snap0 = store.get_current_snapshot()
            emit_system_event(
                eff_db,
                severity="INFO",
                category="lifecycle",
                event_code="NH_SYS_STARTUP",
                component="app.main",
                message=f"NH Router {live_settings.version} started",
                details={
                    "host": live_settings.host,
                    "port": live_settings.port,
                    "routing_version": snap0.version,
                    "catalog_revision": snap0.catalog_rev,
                    "bridge_log_level": live_settings.bridge_log_level,
                },
            )
            cap_issues = audit_snapshot_capabilities(snap0)
            if cap_issues:
                emit_system_event(
                    eff_db,
                    severity="WARNING",
                    category="capability_audit",
                    event_code="NH_SYS_CAPABILITY_AUDIT",
                    component="app.main",
                    message=f"Detected {len(cap_issues)} capability mismatch(es) on startup",
                    details={"count": len(cap_issues), "issues": cap_issues[:50]},
                )
            await close_bridge_pool()
            init_bridge_pool(BridgePoolConfig(read_timeout_s=live_settings.upstream_read_timeout_sec))
            pool_inited = True
            await warmup_bridge_pool()
            sse_hub = SseHub()
            fastapi_app.state.db_path = eff_db
            env_ui_users = os.environ.get("NH_ROUTER_UI_USERS_FILE", "").strip()
            if env_ui_users:
                fastapi_app.state.ui_users_path = live_settings.ui_users_path
            elif db_path is not None and isinstance(eff_db, Path):
                fastapi_app.state.ui_users_path = eff_db.parent / "ui_users.json"
            else:
                fastapi_app.state.ui_users_path = live_settings.ui_users_path
            fastapi_app.state.snapshot_cache = store
            from app.atoms.L1_persistence.model_check_job_store import ModelCheckJobStore
            fastapi_app.state.model_check_store = ModelCheckJobStore()
            fastapi_app.state.model_check_tasks = {}
            fastapi_app.state.sse_hub = sse_hub
            fastapi_app.state.sse_tickets = SseTicketStore()
            fastapi_app.state.log_writer = log_writer
            try:
                daemon_path.parent.mkdir(parents=True, exist_ok=True)
                daemon_path.write_text(
                    json.dumps({"host": live_settings.host, "port": live_settings.port, "pid": os.getpid()}),
                    encoding="utf-8",
                )
                wrote_daemon = True
            except OSError as exc:
                LOGGER.warning("Could not write daemon state %s: %s", daemon_path, exc)
            retention_task = asyncio.create_task(
                _retention_loop(
                    eff_db,
                    live_settings.log_retention_days,
                    live_settings.audit_retention_days,
                    max(1.0, float(retention_interval_sec)),
                    diag_debug_days=live_settings.diag_debug_retention_days,
                    max_db_mb=live_settings.max_db_mb,
                )
            )
            fastapi_app.state.retention_task = retention_task
            yield
        finally:
            with suppress(Exception):
                await cancel_model_check_tasks(fastapi_app)
            if sse_hub is not None:
                with suppress(Exception):
                    sse_hub.close()
            if wrote_daemon:
                try:
                    raw = json.loads(daemon_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict) and raw.get("pid") == os.getpid():
                        daemon_path.unlink(missing_ok=True)
                except (OSError, ValueError, json.JSONDecodeError):
                    pass
            if retention_task is not None:
                retention_task.cancel()
                with suppress(asyncio.CancelledError):
                    await retention_task
            if log_writer is not None:
                with suppress(Exception):
                    emit_system_event(
                        eff_db,
                        severity="INFO",
                        category="lifecycle",
                        event_code="NH_SYS_SHUTDOWN",
                        component="app.main",
                        message=f"NH Router {live_settings.version} shutting down",
                        details={"dropped": log_writer.dropped_count},
                    )
                if loop is not None:
                    register_loop_writer(loop, None)
                with suppress(Exception):
                    await log_writer.flush_and_close(timeout_s=5.0)
            if pool_inited:
                with suppress(Exception):
                    await close_bridge_pool()
            if obs_configured:
                with suppress(Exception):
                    teardown_bridge_observability()
            if handlers_attached:
                with suppress(Exception):
                    detach_runtime_file_handlers()
            if process_lock_held:
                with suppress(Exception):
                    coordinator.release_process_lock()

    fastapi_app = FastAPI(title=settings.app_name, version=settings.version, lifespan=lifespan)
    fastapi_app.add_middleware(_SecurityHeadersMiddleware)
    fastapi_app.add_middleware(_BackupAdmissionMiddleware)
    fastapi_app.add_middleware(AdaptiveProxyPathMiddleware)

    for r in (
        health_sse_router,
        catalog_router,
        clients_router,
        backup_router,
        backup_preflight_router,
        backup_apply_router,
        client_continuity_router,
        ui_users_router,
        antigravity_router,
        oauth_chatgpt_router,
        local_llm_router,
        routing_router,
        logs_dashboard_router,
        model_checks_router,
        cloudcode_proxy_router,
        proxy_router,
    ):
        fastapi_app.include_router(r)
    eff_ui = ui_dist_dir if ui_dist_dir is not None else settings.ui_dist_dir
    if eff_ui.is_dir():
        api_routes = list(fastapi_app.routes)
        fastapi_app.mount("/", _SpaStaticFiles(directory=str(eff_ui), html=True, api_routes=api_routes), name="ui")
    return fastapi_app


app = create_app()
