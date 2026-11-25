"""[ATOM] L2_domain/assistant_ask_nl — VI/EN natural-language assistant for ⌘K and nhctl ask (draft-only)
Layer: L2_domain
CLI: nhctl ask | Tool: none
Tx: owner | Inputs: DbPath | Connection, prompt: str, InvocationContext -> Outputs: AskResult
"""
from __future__ import annotations

import sqlite3

from app.atoms.L0_foundation.principal_auth import InvocationContext, Permission, require_permission
from app.atoms.L1_persistence.repo_catalog_clients import list_catalog
from app.atoms.L1_persistence.repo_routing_drafts import RoutingRepoError, get_live_routing_state
from app.atoms.L1_persistence.sqlite_tx import DbPath, read_transaction, transaction
from app.atoms.L2_domain.assistant_nl_matchers import (
    _FORBIDDEN_RE,
    AskResult,
    AssistantValidationError,
    _answer_query,
    _clarify,
    _match_items,
    _summary,
)
from app.atoms.L2_domain.assistant_nl_ops_parser import _parse_ops
from app.atoms.L2_domain.draft_ops_engine import apply_draft_op, create_draft
from app.atoms.L2_domain.draft_verify_commit import diff_draft, validate_draft


def ask_natural_language(
    conn: DbPath | sqlite3.Connection | None,
    prompt: str,
    *,
    actor_id: str | None = None,
    ctx: InvocationContext | None = None,
    db_path: DbPath | None = None,
    now: float | None = None,
) -> AskResult:
    if ctx is not None:
        require_permission(ctx, Permission.ASSISTANT_ASK)
    if not isinstance(prompt, str):
        raise AssistantValidationError("Prompt must be a string")
    if not (clean := prompt.strip()):
        raise AssistantValidationError("Prompt cannot be empty")
    if len(clean) > 8192:
        raise AssistantValidationError("Prompt exceeds maximum length (8192 characters)")
    if (target := conn if conn is not None else db_path) is None:
        raise AssistantValidationError("conn or db_path is required")
    if actor_id is not None:
        eff_actor = actor_id
    elif ctx is not None and ctx.principal in ("external_agent", "internal_assistant"):
        eff_actor = ctx.actor_id
    else:
        eff_actor = "assistant:cmdk"
    asst_ctx = InvocationContext(principal="internal_assistant", actor_id=eff_actor)
    with read_transaction(target) as rx:
        live, cat = get_live_routing_state(rx), list_catalog(rx)
        if _FORBIDDEN_RE.search(clean):
            msg = "Trợ lý nháp chỉ hỗ trợ tra cứu và đề xuất bản nháp (không commit/undo/reveal/sửa catalog trực tiếp)."
            return _clarify(msg, live, cat)
        legs_hit = _match_items(clean, cat["legs"])
        clis_hit = _match_items(clean, live.clients)
        if (ans := _answer_query(rx, clean.lower(), live, cat, legs_hit, clis_hit, now)) is not None:
            return ans
        ops, clar = _parse_ops(clean, live, cat)
        if clar is not None:
            return clar
    try:
        with transaction(target) as tx:
            d = create_draft(tx, asst_ctx, base_version=live.meta.current_version, now=now)
            did, rev, recorded = d["draft_id"], d["draft_revision"], []
            for tool, args in ops:
                res = apply_draft_op(tx, asst_ctx, did, tool, args, now=now)
                rev = res["draft_revision"]
                recorded.append({"tool": tool, "args": args})
            val = validate_draft(tx, did, ctx=asst_ctx)
            diff = diff_draft(tx, did, ctx=asst_ctx)
    except RoutingRepoError as exc:
        return _clarify(f"Không thể tạo bản nháp: {exc}", live, cat)
    val_d = {**val.to_dict(), "ok": val.valid}
    diff_d = diff.to_dict()
    return AskResult(
        "draft_proposal",
        "; ".join(diff.summary_lines) or "Đã tạo đề xuất bản nháp.",
        state_summary=_summary(live, cat),
        draft_id=did,
        base_version=live.meta.current_version,
        draft_revision=rev,
        validation=val_d,
        diff=diff_d,
        ops=recorded,
    )


ask_assistant = ask_natural_language
