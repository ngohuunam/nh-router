"""Unit tests for L2_domain/assistant_ask_nl (5-step Atom Workflow)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.atoms.L0_foundation.principal_auth import ControlPlanePermissionError, InvocationContext
from app.atoms.L1_persistence.repo_catalog_clients import (
    add_leg_credential,
    create_client,
    create_leg,
    create_provider,
)
from app.atoms.L1_persistence.repo_logs_metrics import record_request_log
from app.atoms.L1_persistence.repo_routing_drafts import get_routing_state_meta
from app.atoms.L1_persistence.schema_ddl import init_database
from app.atoms.L1_persistence.sqlite_tx import read_connection, transaction
from app.atoms.L2_domain.assistant_ask_nl import (
    AskResult,
    AssistantAskError,
    AssistantValidationError,
    ask_assistant,
    ask_natural_language,
)
from app.atoms.L2_domain.draft_ops_engine import add_leg, create_draft, create_template
from app.atoms.L2_domain.draft_verify_commit import commit_draft


def _setup_ask_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "ask_nl.db"
    monkeypatch.setenv("NH_ROUTER_SECRET_KEY", "test-ask-nl-secret")
    monkeypatch.setenv("NH_ALLOW_LOOPBACK_UPSTREAM", "0")
    init_database(db_file)
    admin = InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)
    with transaction(db_file) as conn:
        create_provider(
            conn,
            {
                "id": "prov-a",
                "name": "OpenAI",
                "prefix": "A",
                "base_url": "https://api.openai.com/v1",
                "protocol": "openai",
                "auth_mode": "api_key",
                "billing_mode": "topup",
            },
            now=100.0,
        )
        create_leg(
            conn,
            {
                "id": "A-1",
                "provider_id": "prov-a",
                "name": "GPT Primary",
                "model_id": "gpt-5",
                "max_context": 200000,
                "allow_context_up_to": 200000,
                "max_output": 16384,
                "allow_output_up_to": 8192,
                "time_windows": [{"id": "peak", "label": "Giờ peak", "start_hour": 19, "end_hour": 23, "tz_offset": 7, "mode": "allow", "modifier": 1.5}],
            },
            now=100.0,
        )
        create_leg(
            conn,
            {
                "id": "A-2",
                "provider_id": "prov-a",
                "name": "GPT Backup",
                "model_id": "gpt-5-mini",
                "max_context": 128000,
                "allow_context_up_to": 128000,
                "max_output": 8192,
                "allow_output_up_to": 8192,
            },
            now=100.0,
        )
        add_leg_credential(conn, "A-1", {"id": "k1", "label": "K1", "secret": "sk-test-one-1111"}, now=100.0)
        add_leg_credential(conn, "A-2", {"id": "k2", "label": "K2", "secret": "sk-test-two-2222"}, now=100.0)

    d0 = create_draft(db_file, admin, base_version=1)["draft_id"]
    create_template(db_file, admin, d0, id="tpl-chuan", name="Chuẩn")
    add_leg(db_file, admin, d0, template_id="tpl-chuan", leg_id="A-1")
    add_leg(db_file, admin, d0, template_id="tpl-chuan", leg_id="A-2")
    create_template(db_file, admin, d0, id="tpl-eco", name="Tiết kiệm")
    add_leg(db_file, admin, d0, template_id="tpl-eco", leg_id="A-2")
    add_leg(db_file, admin, d0, template_id="tpl-eco", leg_id="A-1")
    commit_draft(db_file, admin, d0, base_version=1, db_path=db_file, now=120.0)

    with transaction(db_file) as conn:
        create_client(conn, {"id": "cli-cline", "name": "Cline", "template_id": "tpl-chuan"}, now=130.0)
        record_request_log(
            conn,
            {
                "request_id": "r1",
                "session_id": "s1",
                "turn_id": "t1",
                "timestamp": 1000.0,
                "client_id": "cli-cline",
                "leg_id": "A-2",
                "provider_id": "prov-a",
                "outcome_category": "final_error",
                "status_code": 502,
                "input_tokens": 500,
                "cached_tokens": 200,
                "output_tokens": 100,
                "cost_vnd": 250.0,
                "saved_vnd": 100.0,
            },
        )
    return db_file


def _admin() -> InvocationContext:
    return InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=True)


def test_permissions_empty_prompt_and_forbidden_verbs_blocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    proxy = InvocationContext(principal="proxy_client", actor_id="cli-cline")
    no_csrf = InvocationContext(principal="ui_admin", actor_id="ui:local", csrf_verified=False)

    with pytest.raises(ControlPlanePermissionError):
        ask_natural_language(db_file, "trạng thái hiện tại", ctx=proxy)
    with pytest.raises(ControlPlanePermissionError):
        ask_natural_language(db_file, "trạng thái hiện tại", ctx=no_csrf)
    with pytest.raises(AssistantValidationError):
        ask_natural_language(db_file, "   ", ctx=_admin())

    forbidden = [
        "commit bản nháp ngay",
        "chốt cấu hình luôn",
        "hoàn tác về version 1",
        "undo last version",
        "xem key của A-1",
        "reveal api key k1",
        "xóa provider prov-a",
        "rotate token Cline",
        "tắt Cline đi",
    ]
    for prompt in forbidden:
        res = ask_natural_language(db_file, prompt, ctx=_admin(), now=1100.0)
        assert isinstance(res, AskResult)
        assert res.kind == "clarification"
        assert isinstance(res.options, list) and len(res.options) >= 1
        assert res.draft_id is None
        with read_connection(db_file) as conn:
            assert get_routing_state_meta(conn).current_version == 2


def test_read_queries_vi_and_en(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ctx = _admin()

    r_state = ask_natural_language(db_file, "trạng thái hiện tại có bao nhiêu template?", ctx=ctx, now=1200.0)
    assert r_state.kind == "query_answer"
    assert r_state.state_summary == {"current_version": 2, "template_count": 2, "leg_count": 2, "client_count": 2}
    assert "2" in r_state.message

    r_err = ask_assistant(db_file, "hôm nay leg nào lỗi nhiều nhất?", ctx=ctx, now=1200.0)
    assert r_err.kind == "query_answer"
    assert "A-2" in r_err.message

    r_cost = ask_natural_language(db_file, "tháng này tốn bao nhiêu tiền 1 lượt prompt?", ctx=ctx, now=1200.0)
    assert r_cost.kind == "query_answer"
    assert "250" in r_cost.message or "VND" in r_cost.message

    r_cli = ask_natural_language(db_file, "Cline đang dùng template gì?", ctx=ctx, now=1200.0)
    assert r_cli.kind == "query_answer"
    assert "Chuẩn" in r_cli.message


def test_clarifications_never_fabricate_and_chips_are_resubmittable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ctx = _admin()

    c1 = ask_natural_language(db_file, "đổi route", ctx=ctx, now=1200.0)
    assert c1.kind == "clarification"
    assert c1.options and len(c1.options) >= 1

    # A-1 is in BOTH tpl-chuan and tpl-eco -> must ask which template, with complete chip prompts!
    c2 = ask_natural_language(db_file, "đưa A-1 lên đầu dây", ctx=ctx, now=1200.0)
    assert c2.kind == "clarification"
    assert c2.options and len(c2.options) >= 2
    re_res = ask_natural_language(db_file, c2.options[0], ctx=ctx, now=1200.0)
    assert re_res.kind == "draft_proposal"
    assert re_res.draft_id

    # Missing leg in error script prompt -> clarification
    c3 = ask_natural_language(db_file, "5xx thử lại 1 lần rồi nhảy", ctx=ctx, now=1200.0)
    assert c3.kind == "clarification"
    assert c3.options

    # Non-existent template -> never fabricate, return clarification
    c4 = ask_natural_language(db_file, "tạo template mới tên FastRoute từ KhongTonTai", ctx=ctx, now=1200.0)
    assert c4.kind == "clarification"


def test_all_10_routing_edit_intents_produce_valid_draft_proposals(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ctx = _admin()

    prompts = [
        "tạo template mới tên FastRoute từ Chuẩn",
        "tạo template riêng cho Cline từ Chuẩn",
        "bỏ A-2 khỏi template Chuẩn",
        "đưa A-2 lên đầu dây Chuẩn",
        "đổi tên template Tiết kiệm thành Siêu Rẻ",
        "xóa template Tiết kiệm",
        "A-2 chặn text",
        "A-1 chỉ nhận context dưới 150k",
        "giờ peak đừng chạy A-1",
        "lỗi 5xx của A-2 thử lại 1 lần rồi nhảy",
        "cho Cline dùng template Tiết kiệm loại VISION",
        "clone template Chuẩn to FastEN",
        "block tool on A-2",
        "limit A-1 context to 100k",
        "assign Tiết kiệm to Cline for TEXT_TOOL",
    ]
    for p in prompts:
        res = ask_natural_language(db_file, p, ctx=ctx, now=1300.0)
        assert res.kind == "draft_proposal", f"Prompt failed to produce draft_proposal: {p!r} -> {res}"
        d = res.to_dict()
        assert d["draft_id"]
        assert d["base_version"] == 2
        assert isinstance(d["draft_revision"], int)
        assert "valid" in d["validation"] and "ok" in d["validation"]
        assert isinstance(d["diff"]["summary_lines"], list) and len(d["diff"]["summary_lines"]) >= 1, f"Empty diff for {p!r}: {d}"
        assert isinstance(d["diff"]["affected_templates"], list)
        assert isinstance(d["diff"]["affected_clients"], list)
        # Live version MUST remain 2 (never auto-commit!)
        with read_connection(db_file) as conn:
            assert get_routing_state_meta(conn).current_version == 2


def test_regression_nl_parsing_edge_cases_and_contracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ctx = _admin()

    # Add leg A-3 and give A-1 a name with digits ("GPT-5 Primary")
    with transaction(db_file) as conn:
        from app.atoms.L1_persistence.repo_catalog_clients import update_leg

        update_leg(conn, "A-1", {"name": "GPT-5 Primary"}, now=150.0)
        create_leg(
            conn,
            {
                "id": "A-3",
                "provider_id": "prov-a",
                "name": "GPT Unused",
                "model_id": "gpt-5-nano",
                "max_context": 128000,
                "allow_context_up_to": 128000,
                "max_output": 8192,
                "allow_output_up_to": 8192,
            },
            now=150.0,
        )

    # 3A: Case-insensitive leg ID & leg name with digits in context limit
    r_low = ask_natural_language(db_file, "a-1 chỉ nhận context dưới 150k", ctx=ctx, now=1400.0)
    assert r_low.kind == "draft_proposal"
    assert r_low.ops == [{"tool": "set_attribute", "args": {"leg_id": "A-1", "attr": "max_context", "value": 150000}}]
    assert isinstance(r_low.diff["summary"], str) and isinstance(r_low.diff["summary_lines"], list)

    r_name = ask_natural_language(db_file, "GPT-5 Primary chỉ nhận context dưới 150k", ctx=ctx, now=1400.0)
    assert r_name.kind == "draft_proposal"
    assert r_name.ops == [{"tool": "set_attribute", "args": {"leg_id": "A-1", "attr": "max_context", "value": 150000}}]

    # 3B: English move_leg & add_leg with position 0
    r_mv = ask_natural_language(db_file, "move A-2 to position 0 Chuẩn", ctx=ctx, now=1400.0)
    assert r_mv.kind == "draft_proposal"
    assert r_mv.ops == [{"tool": "move_leg", "args": {"template_id": "tpl-chuan", "leg_id": "A-2", "to_index": 0}}]

    r_add = ask_natural_language(db_file, "add leg A-3 to Chuẩn at position 0", ctx=ctx, now=1400.0)
    assert r_add.kind == "draft_proposal"
    assert r_add.ops == [{"tool": "add_leg", "args": {"template_id": "tpl-chuan", "leg_id": "A-3", "position": 0}}]

    # 3C: rename_template rejects duplicate target name and missing source template
    r_dup = ask_natural_language(db_file, "đổi tên template Chuẩn thành Tiết kiệm", ctx=ctx, now=1400.0)
    assert r_dup.kind == "clarification" and r_dup.draft_id is None

    r_miss = ask_natural_language(db_file, "đổi tên template KhongTonTai thành Chuẩn", ctx=ctx, now=1400.0)
    assert r_miss.kind == "clarification" and r_miss.draft_id is None

    # 3D: "tạo ảnh" maps to IMAGE before VISION
    r_img = ask_natural_language(db_file, "chặn tạo ảnh trên A-2", ctx=ctx, now=1400.0)
    assert r_img.kind == "draft_proposal"
    assert r_img.ops == [{"tool": "set_attribute", "args": {"leg_id": "A-2", "attr": "IMAGE", "value": "block"}}]

    # 3E: stream_error maps to on="stream_error"
    r_se = ask_natural_language(db_file, "stream_error của A-2 thử lại 1 lần", ctx=ctx, now=1400.0)
    assert r_se.kind == "draft_proposal"
    assert r_se.ops and r_se.ops[0]["args"]["rules"][0]["on"] == "stream_error"

    # 3F: Edit prompt containing "Chi phí" and trailing "?" is NOT hijacked by cost query
    r_qmark = ask_natural_language(db_file, "tạo template mới tên Chi phí từ Chuẩn?", ctx=ctx, now=1400.0)
    assert r_qmark.kind == "draft_proposal"
    assert r_qmark.ops == [{"tool": "clone_template", "args": {"from_template": "tpl-chuan", "name": "Chi phí"}}]

    # 3F: delete_template clarification prefers unassigned template and is resubmittable
    r_del = ask_natural_language(db_file, "xóa template KhongTonTai", ctx=ctx, now=1400.0)
    assert r_del.kind == "clarification" and r_del.options
    assert r_del.options[0] == "xóa template Tiết kiệm"
    r_del_sub = ask_natural_language(db_file, r_del.options[0], ctx=ctx, now=1400.0)
    assert r_del_sub.kind == "draft_proposal"


def test_m7_r2_imp11_ask_rejects_non_string_and_oversize_prompt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ctx = _admin()
    for bad_prompt in (True, 123, ["hi"], "x" * 8193):
        with pytest.raises(AssistantValidationError):
            ask_natural_language(db_file, bad_prompt, ctx=ctx)  # type: ignore[arg-type]


def test_rem06_ask_natural_language_inherits_actor_id_for_external_and_internal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.atoms.L1_persistence.repo_routing_drafts import get_draft
    from app.atoms.L2_domain.draft_verify_commit import diff_draft, validate_draft

    db_file = _setup_ask_db(tmp_path, monkeypatch)
    ext_ctx = InvocationContext(principal="external_agent", actor_id="agent:cursor")
    res = ask_natural_language(db_file, "tạo template mới tên FastOne từ Chuẩn", ctx=ext_ctx, now=1400.0)
    assert res.kind == "draft_proposal" and res.draft_id
    assert validate_draft(db_file, res.draft_id, ctx=ext_ctx).valid is True
    assert diff_draft(db_file, res.draft_id, ctx=ext_ctx).changes_count >= 1
    other_ext = InvocationContext(principal="external_agent", actor_id="agent:other")
    with pytest.raises(ControlPlanePermissionError):
        validate_draft(db_file, res.draft_id, ctx=other_ext)

    int_ctx = InvocationContext(principal="internal_assistant", actor_id="assistant:worker")
    res2 = ask_natural_language(db_file, "tạo template mới tên FastTwo từ Chuẩn", ctx=int_ctx, now=1410.0)
    assert res2.kind == "draft_proposal" and res2.draft_id
    assert validate_draft(db_file, res2.draft_id, ctx=int_ctx).valid is True

    res_ui = ask_natural_language(db_file, "tạo template mới tên FastUi từ Chuẩn", ctx=_admin(), now=1420.0)
    res_ovr = ask_natural_language(
        db_file, "tạo template mới tên FastOvr từ Chuẩn", actor_id="assistant:custom", ctx=ext_ctx, now=1430.0,
    )
    assert res_ui.draft_id and res_ovr.draft_id
    with read_connection(db_file) as conn:
        assert get_draft(conn, res_ui.draft_id).owner_principal == "assistant:cmdk"
        assert get_draft(conn, res_ovr.draft_id).owner_principal == "assistant:custom"
