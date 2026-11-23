"""Unit tests for L2_domain/assistant_nl_ops_parser."""
from __future__ import annotations

from types import SimpleNamespace

from app.atoms.L2_domain.assistant_nl_ops_parser import _parse_ops


def _live_and_cat():
    live = SimpleNamespace(
        meta=SimpleNamespace(current_version=1),
        templates=[SimpleNamespace(id="tpl-1", name="Main", leg_ids=("P-1", "P-2"))],
        clients=[{"id": "c1", "name": "Claude", "is_internal": False}],
        client_assignments={"c1": {"TEXT_TOOL": "tpl-1"}},
    )
    cat = {
        "legs": [
            {"id": "P-1", "name": "Fast", "time_windows": []},
            {"id": "P-2", "name": "Slow", "time_windows": []},
        ]
    }
    return live, cat


def test_parse_ops_template_clone_and_leg_reorder() -> None:
    live, cat = _live_and_cat()
    ops, clar = _parse_ops("tạo template mới tên FastRoute từ Main", live, cat)
    assert clar is None
    assert ops == [("clone_template", {"from_template": "tpl-1", "name": "FastRoute"})]

    ops2, clar2 = _parse_ops("đưa P-2 lên đầu template Main", live, cat)
    assert clar2 is None
    assert ops2 == [("move_leg", {"template_id": "tpl-1", "leg_id": "P-2", "to_index": 0})]


def test_parse_ops_error_script_and_ambiguous_clarification() -> None:
    live, cat = _live_and_cat()
    ops, clar = _parse_ops("lỗi 5xx của P-1 thử lại 2 lần rồi nhảy", live, cat)
    assert clar is None
    assert ops[0][0] == "set_error_script"
    assert ops[0][1]["rules"][0]["times"] == 2

    ops_c, clar_c = _parse_ops("tắt client Claude", live, cat)
    assert ops_c == []
    assert clar_c is not None and clar_c.kind == "clarification"
