"""[ATOM] L4b_http/http_logs_tags_export — HTTP endpoints for log tags and CSV/JSONL/JSON export
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: FastAPI Request, query/JSON params -> Outputs: dict, Response
"""
from __future__ import annotations

import math
from typing import Any

from fastapi import APIRouter, Body, Query, Request, Response

from app.atoms.L0_foundation.principal_auth import Permission
from app.atoms.L1_persistence import repo_logs_metrics as _repo
from app.atoms.L4b_http.http_health_sse import require_control_ctx, run_ro, run_rw, to_http_error

router = APIRouter()
_EXPORT_MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "jsonl": "application/x-ndjson; charset=utf-8",
    "json": "application/json; charset=utf-8",
}


def _norm_since(since_ts: float | str | None) -> float | None:
    if since_ts is None or since_ts == "":
        return None
    if isinstance(since_ts, bool):
        raise to_http_error(ValueError("Invalid since_ts: bool not allowed"))
    try:
        val = float(since_ts)
    except (TypeError, ValueError) as exc:
        raise to_http_error(ValueError(f"Invalid since_ts: {since_ts!r}")) from exc
    if not math.isfinite(val) or val < 0:
        raise to_http_error(ValueError(f"Invalid since_ts: {since_ts!r}"))
    return val


def build_log_filters(
    q: str, outcome: str, leg_id: str, cache_status: str, request_type: str, client_id: str, tag: str,
    error_class: str = "", warning_code: str = "", trace_id: str = "", since_ts: float | str | None = None,
) -> dict[str, Any]:
    cs = cache_status.strip().lower()
    if cs not in {"", "hit", "miss"}:
        raise to_http_error(ValueError(f"Invalid cache_status: {cache_status!r}"))
    return {
        "q": q, "outcome": outcome, "leg_id": leg_id, "cache_status": cs, "request_type": request_type,
        "client_id": client_id, "tag": tag, "error_class": error_class, "warning_code": warning_code,
        "trace_id": trace_id, "since_ts": _norm_since(since_ts),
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
    request: Request,
    fmt: str = Query(default="jsonl", alias="format"),
    view: str = Query(default="requests"),
    max_rows: int = Query(default=10000, ge=1, le=50000),
    q: str = "",
    outcome: str = "",
    leg_id: str = "",
    cache_status: str = "",
    request_type: str = "",
    client_id: str = "",
    tag: str = "",
    error_class: str = "",
    warning_code: str = "",
    trace_id: str = "",
    since_ts: float | None = Query(default=None),
) -> Response:
    require_control_ctx(request, Permission.LOGS_EXPORT)
    flt = build_log_filters(
        q, outcome, leg_id, cache_status, request_type, client_id, tag,
        error_class=error_class, warning_code=warning_code, trace_id=trace_id, since_ts=since_ts,
    )
    text = run_ro(request, lambda rx: _repo.export_logs(rx, fmt=fmt, view=view, max_rows=max_rows, **flt))
    disp = f'attachment; filename="nh-router-logs-{view}.{fmt}"'
    return Response(content=text, media_type=_EXPORT_MEDIA[fmt], headers={"Content-Disposition": disp})
