"""[ATOM] L4b_http/http_logs_tags_export — HTTP endpoints for log tags and streaming CSV/JSONL/JSON export
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, query/JSON params -> Outputs: dict, StreamingResponse
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_logs_metrics as _repo
from app.atoms.L1_persistence.logs_filter_spec import build_order_by, build_turn_having
from app.atoms.L1_persistence.sqlite_tx import read_transaction
from app.atoms.L4b_http.http_health_sse import get_db_path, require_control_ctx, run_ro, run_rw, to_http_error
from app.atoms.L4b_http.http_logs_filter_params import (
    build_log_filters, parse_opt_int_param, parse_request_log_filters, parse_sev_param,
)
from app.atoms.L4b_http.http_logs_sessions import parse_session_extras
from app.atoms.L4b_http.http_proxy_auth import ClosingStreamingResponse

router = APIRouter()
_EXPORT_VIEWS = frozenset(("requests", "turns", "sessions", "diagnostics", "system"))
_EXPORT_MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "jsonl": "application/x-ndjson; charset=utf-8",
    "json": "application/json; charset=utf-8",
}


@router.get("/api/logs/tags")
def api_get_log_tags(request: Request, target_type: str | None = Query(default=None)) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_READ)
    if target_type not in (None, "request", "turn"):
        raise to_http_error(ValueError(f"Invalid target_type: {target_type!r}"))
    return run_ro(request, lambda rx: {"tags": _repo.list_tags(rx, target_type=target_type)})


@router.post("/api/logs/requests/{request_id}/tags")
def api_post_log_tag(request: Request, request_id: str, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_TAG)
    tag = str(body.get("tag") or "").strip() if isinstance(body.get("tag"), str) else ""
    if not tag or len(tag) > 64 or any(ord(c) < 0x20 or ord(c) == 0x7F for c in tag):
        raise to_http_error(ValueError("tag must be a non-empty printable string (<= 64 chars)"))

    def _add(tx: Any) -> dict[str, Any]:
        if _repo.get_request_detail(tx, request_id) is None:
            raise LookupError(f"Request not found: {request_id}")
        rec = _repo.add_log_tag(tx, request_id, tag, target_type="request")
        return {"ok": True, "tag": rec["tag"], "color_index": rec["color_index"]}

    return run_rw(request, _add, refresh=False)


@router.delete("/api/logs/requests/{request_id}/tags/{tag}")
def api_delete_log_tag(request: Request, request_id: str, tag: str) -> dict[str, Any]:
    require_control_ctx(request, Permission.LOGS_TAG)
    if not (clean := tag.strip()):
        raise to_http_error(ValueError("tag must be a non-empty string"))

    def _rem(tx: Any) -> dict[str, Any]:
        if _repo.get_request_detail(tx, request_id) is None:
            raise LookupError(f"Request not found: {request_id}")
        removed = _repo.remove_log_tag(tx, request_id, clean, target_type="request")
        return {"ok": True, "tag": clean, "removed": removed}

    return run_rw(request, _rem, refresh=False)


@router.get("/api/logs/export")
def api_get_logs_export(
    request: Request, fmt: str = Query(default="jsonl", alias="format"), view: str = Query(default="requests"),
    max_rows: int = Query(default=10000, ge=1, le=50000), sort_by: str = "timestamp", sort_dir: str = "desc",
    turn_scope: str = "requests", min_turn_requests: str | None = None, min_turn_cost_vnd: str | None = None,
    session_scope: str = "requests", min_session_requests: str | None = None, min_session_cost_vnd: str | None = None,
    severity: str = "", min_severity: str = "", category: str = "", event_code: str = "",
    source: str = "", component: str = "", request_id: str = "",
    flt: dict[str, Any] = Depends(parse_request_log_filters),
) -> ClosingStreamingResponse:
    require_control_ctx(request, Permission.LOGS_EXPORT)
    if fmt not in _EXPORT_MEDIA or view not in _EXPORT_VIEWS:
        raise to_http_error(ValueError(f"Invalid export format/view: {fmt!r}/{view!r}"))
    if view in ("requests", "turns"):
        if turn_scope not in ("requests", "turns"):
            raise to_http_error(ValueError(f"Invalid turn_scope: {turn_scope!r}"))
        min_req = parse_opt_int_param(min_turn_requests, "min_turn_requests", min_val=1)
        try:
            build_order_by(sort_by, sort_dir, turn_view=(view == "turns"))
            build_turn_having(min_req, min_turn_cost_vnd)
        except (TypeError, ValueError) as exc:
            raise to_http_error(exc) from exc
        exp_kwargs: dict[str, Any] = {
            **flt, "sort_by": sort_by, "sort_dir": sort_dir, "turn_scope": turn_scope,
            "min_turn_requests": min_req,
            "min_turn_cost_vnd": None if min_turn_cost_vnd in (None, "") else float(min_turn_cost_vnd),
        }
    elif view == "sessions":
        s_ext = parse_session_extras(sort_by, sort_dir, "false", session_scope, min_session_requests, min_session_cost_vnd)
        s_ext.pop("include_summary", None)
        exp_kwargs = {**flt, **s_ext}
    else:
        exp_kwargs = {
            **flt, "severity": parse_sev_param(severity, "severity"),
            "min_severity": parse_sev_param(min_severity, "min_severity"), "category": category,
            "event_code": event_code, "source": source, "component": component, "request_id": request_id,
        }
    db_path = get_db_path(request)

    def _stream() -> Iterator[str]:
        with read_transaction(db_path) as rx:
            yield from _repo.iter_export_logs(rx, fmt=fmt, view=view, max_rows=max_rows, **exp_kwargs)

    disp = f'attachment; filename="nh-router-logs-{view}.{fmt}"'
    return ClosingStreamingResponse(
        _stream(), media_type=_EXPORT_MEDIA[fmt],
        headers={"Content-Disposition": disp, "Cache-Control": "no-store"},
    )
