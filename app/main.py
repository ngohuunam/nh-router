"""FastAPI Application Entrypoint (<= 100 lines): lifespan, B92 shutdown, routers & static UI."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.adapters.upstream import close_shared_client
from app.api import (
    api_catalog_providers_legs,
    api_clients,
    api_dashboard_and_logs,
    api_health_and_sse,
    api_proxy,
    api_studio_and_agent,
)
from app.config import Settings, get_settings
from app.core.auth_atoms.csrf_and_ticket_guard import SseTicketStore
from app.db.db_atoms.schema_ddl import seed_default_state
from app.db.db_atoms.snapshot_store import SnapshotStore
from app.db.storage import StorageManager


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        st = StorageManager(cfg.db_path)
        with st.transaction() as conn:
            seed_default_state(conn)
        ss = SnapshotStore()
        ss.rebuild_from_storage(st)
        app.state.settings = cfg
        app.state.storage = st
        app.state.snapshot_store = ss
        app.state.sse_tickets = SseTicketStore()
        app.state.sse_subscribers = set()
        app.state.version = __version__
        try:
            yield
        finally:
            await close_shared_client()
            st.close()

    app = FastAPI(title="nh-router", version=__version__, lifespan=lifespan)
    app.include_router(api_health_and_sse.router)
    app.include_router(api_proxy.router)
    app.include_router(api_studio_and_agent.router)
    app.include_router(api_catalog_providers_legs.router)
    app.include_router(api_clients.router)
    app.include_router(api_dashboard_and_logs.router)

    ui_dist = Path(__file__).resolve().parent.parent / "ui" / "dist"
    if ui_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(ui_dist), html=True), name="ui")
    return app


app = create_app()
