"""[ATOM] L2_domain/assistant_nl_matchers — NL assistant types, token/entity matchers, and read query responder
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: prompt text, live state, catalog -> Outputs: AskResult | matched tokens/items
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from app.atoms.L1_persistence.repo_logs_metrics import get_leg_stats, query_dashboard_metrics
from app.atoms.L1_persistence.repo_routing_drafts import REQUEST_TYPES


class AssistantAskError(ValueError):
    http_status = 400
    cli_exit_code = 2
    code = "ASSISTANT_ERROR"


class AssistantValidationError(AssistantAskError):
    http_status = 400
    cli_exit_code = 2
    code = "ASSISTANT_VALIDATION_ERROR"


@dataclass(frozen=True, slots=True)
class AskResult:
    kind: Literal["query_answer", "clarification", "draft_proposal"]
    message: str
    options: list[str] | None = None
    state_summary: dict[str, int] | None = None
    draft_id: str | None = None
    base_version: int | None = None
    draft_revision: int | None = None
    validation: dict[str, Any] | None = None
    diff: dict[str, Any] | None = None
    ops: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "message": self.message}
        fields = ("options", "state_summary", "draft_id", "base_version", "draft_revision", "validation", "diff", "ops")
        for k in fields:
            if (v := getattr(self, k)) is not None:
                out[k] = v
        return out


_FORBIDDEN_RE = re.compile(
    r"\b(?:commit|chốt|áp dụng vĩnh viễn|apply permanently|publish live|undo|hoàn tác|rollback|"
    r"revert version|reveal|xem key|hiện key|xem secret|show secret|show key|decrypt|giải mã|"
    r"rotate token|đổi token)\b|"
    r"(?:xóa|delete|tạo|add)\s+(?:provider|key|client)\b|"
    r"(?:tắt|bật|disable|enable)\s+client\b",
    re.IGNORECASE,
)
_CAP_SYN = {
    "IMAGE": ("tạo ảnh", "sinh ảnh", "image", "vẽ"),
    "VISION": ("nhận diện ảnh", "xem ảnh", "image_input", "vision", "ảnh"),
    "TEXT": ("text", "chat"),
    "TOOL": ("tool", "function"),
    "VIDEO": ("video",),
}
_EDIT_HINT_RE = re.compile(
    r"\b(?:tạo|nhân bản|đổi tên|xóa|thêm|bỏ|gỡ|đưa|chuyển|gắn|gán|chặn|cấm|cho phép|"
    r"create|clone|rename|delete|add|remove|move|assign|block|allow|limit)\b",
    re.IGNORECASE,
)
_QUESTION_HINT_RE = re.compile(
    r"\b(?:làm sao|cách nào|thế nào|tại sao|có nên|bao nhiêu|gì|nào|how to|how do|why|what|which)\b",
    re.IGNORECASE,
)


def _summary(live: Any, cat: Mapping[str, Any]) -> dict[str, int]:
    return {
        "current_version": live.meta.current_version,
        "template_count": len(live.templates),
        "leg_count": len(cat["legs"]),
        "client_count": len(live.clients),
    }


def _safe_opts(live: Any, cat: Mapping[str, Any]) -> list[str]:
    opts = ["trạng thái hiện tại có bao nhiêu template?"]
    if live.templates:
        opts.append(f"tạo template mới tên FastRoute từ {live.templates[0].name}")
    if cat["legs"]:
        opts.append(f"lỗi 5xx của {cat['legs'][0]['id']} thử lại 1 lần rồi nhảy")
    if (ext := [c for c in live.clients if not c["is_internal"]]) and live.templates:
        opts.append(f"cho {ext[0]['name']} dùng template {live.templates[0].name} loại TEXT_TOOL")
    return opts[:4]


def _clarify(msg: str, live: Any, cat: Mapping[str, Any], opts: list[str] | None = None) -> AskResult:
    return AskResult("clarification", msg, options=(opts or _safe_opts(live, cat)), state_summary=_summary(live, cat))


def _match_items(text: str, items: Sequence[Mapping[str, Any]], *, skip_internal: bool = False) -> list[dict[str, Any]]:
    low, hits = f" {text.lower()} ", []
    filtered = [dict(x) for x in items if not (skip_internal and x.get("is_internal"))]
    ordered = sorted(filtered, key=lambda x: max(len(str(x["id"])), len(str(x["name"]))), reverse=True)
    for it in ordered:
        for key in (str(it["id"]), str(it["name"])):
            if key and re.search(rf"(?<![\w-]){re.escape(key.lower())}(?![\w-])", low):
                if it["id"] not in {h["id"] for h in hits}:
                    hits.append(it)
                break
    return hits


def _parse_num_token(text: str) -> int | None:
    if not (m := re.search(r"(\d+)\s*([km])?\b", text.lower())):
        return None
    mult = {"k": 1000, "m": 1_000_000}.get(m.group(2) or "", 1)
    return int(m.group(1)) * mult


def _strip_leg(text: str, leg: Mapping[str, Any]) -> str:
    parts = sorted({re.escape(str(x)) for x in (leg.get("id"), leg.get("name")) if x}, key=len, reverse=True)
    return re.sub(rf"(?<![\w-])(?:{'|'.join(parts)})(?![\w-])", " ", text, flags=re.IGNORECASE) if parts else text


def _extract_limit_num(text: str, leg: Mapping[str, Any]) -> int | None:
    cleaned = _strip_leg(text, leg)
    pat = r"(?:context|output|dưới|under|to|<=|<|=|tối đa|giới hạn)\D{0,20}?(\d+\s*[km]?)\b"
    if m := re.search(pat, cleaned, re.IGNORECASE):
        if (n := _parse_num_token(m.group(1))) is not None:
            return n
    return _parse_num_token(cleaned)


def _extract_pos(text: str, leg: Mapping[str, Any]) -> int | None:
    cleaned = _strip_leg(text, leg)
    if m := re.search(r"(?:vị trí|position|pos|index)\s*#?(\d+)\b", cleaned, re.IGNORECASE):
        return int(m.group(1))
    return None


def _extract_rt(text: str) -> str | None:
    low = text.lower()
    if any(w in low for w in ("mọi loại", "tất cả loại", "all types")):
        return "ALL"
    for rt in REQUEST_TYPES:
        if rt.lower() in low:
            return rt
    rt_kws = (("TEXT_TOOL", ("text_tool", "chat", "text")), ("VISION", ("vision",)), ("IMAGE", ("image", "vẽ")), ("VIDEO", ("video",)))
    for rt, kws in rt_kws:
        if any(re.search(rf"\b{k}\b", low) for k in kws):
            return rt
    return None


def _answer_query(
    tx: sqlite3.Connection,
    low: str,
    live: Any,
    cat: Mapping[str, Any],
    legs_hit: list[dict[str, Any]],
    clis_hit: list[dict[str, Any]],
    now: float | None,
) -> AskResult | None:
    summ = _summary(live, cat)
    if _EDIT_HINT_RE.search(low) and ("?" not in low or not _QUESTION_HINT_RE.search(low)):
        return None
    if any(w in low for w in ("lỗi nhiều", "hay lỗi", "most error", "error rate", "thống kê leg", "leg stats")):
        if legs_hit:
            st = get_leg_stats(tx, legs_hit[0]["id"], window_seconds=86400, now=now) or {}
            msg = (
                f"Leg {legs_hit[0]['id']}: {st.get('requests', 0)} requests, "
                f"error_rate {st.get('error_rate', 0)}%, p95 {st.get('p95_latency_ms', 0)}ms."
            )
            return AskResult("query_answer", msg, state_summary=summ)
        m = query_dashboard_metrics(tx, 86400, now=now)
        top = sorted(
            m.get("top_legs") or [],
            key=lambda x: (x.get("error_rate_pct", 0), x.get("requests", 0)),
            reverse=True,
        )
        if top:
            msg = (
                f"Leg lỗi nhiều nhất hôm nay: {top[0]['leg_id']} "
                f"({top[0]['error_rate_pct']}% lỗi / {top[0]['requests']} requests)."
            )
            return AskResult("query_answer", msg, state_summary=summ)
        return AskResult("query_answer", "Chưa ghi nhận lỗi upstream nào trong 24h qua.", state_summary=summ)
    cost_kws = (
        "tốn bao nhiêu", "chi phí", "tiền", "tiết kiệm được", "tiết kiệm cache",
        "tiết kiệm bao nhiêu", "cache hit", "cost", "spend", "saving",
    )
    if any(w in low for w in cost_kws):
        k = query_dashboard_metrics(tx, 30 * 86400, now=now)["kpis"]
        msg = (
            f"Chi phí: {k['cost_today']['actual_cost_vnd']} VND "
            f"(TB {k['cost_per_turn']['avg_cost_per_turn_vnd']} VND/lượt), "
            f"tiết kiệm cache {k['cache_hit']['saved_vnd']} VND (cache hit {k['cache_hit']['hit_rate_pct']}%)."
        )
        return AskResult("query_answer", msg, state_summary=summ)
    if clis_hit and any(w in low for w in ("đang dùng", "dùng template gì", "dùng template nào", "what template", "which template")):
        c = clis_hit[0]
        tnames = {t.id: t.name for t in live.templates}
        asg = live.client_assignments.get(c["id"], {})
        desc = ", ".join(f"{rt}: {tnames.get(tid, tid)}" for rt, tid in asg.items() if tid) or "chưa gán"
        return AskResult("query_answer", f"Client {c['name']} đang dùng: {desc}.", state_summary=summ)
    if any(w in low for w in ("trạng thái", "bao nhiêu", "version", "danh sách", "current state", "status", "how many", "list ")):
        tpl_s = ", ".join(f"{t.name} ({t.id})" for t in live.templates) or "chưa có"
        leg_s = ", ".join(lg["id"] for lg in cat["legs"]) or "chưa có"
        msg = (
            f"Hiện tại v{summ['current_version']}: {summ['template_count']} template [{tpl_s}], "
            f"{summ['leg_count']} leg [{leg_s}], {summ['client_count']} client."
        )
        return AskResult("query_answer", msg, state_summary=summ)
    return None
