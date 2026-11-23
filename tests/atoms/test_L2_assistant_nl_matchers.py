"""Unit tests for L2_domain/assistant_nl_matchers."""
from __future__ import annotations

from types import SimpleNamespace

from app.atoms.L2_domain.assistant_nl_matchers import (
    _FORBIDDEN_RE,
    _extract_limit_num,
    _extract_pos,
    _extract_rt,
    _match_items,
    _parse_num_token,
    _safe_opts,
)


def test_num_limit_pos_and_rt_extractors() -> None:
    assert _parse_num_token("200k") == 200_000
    assert _parse_num_token("2m") == 2_000_000
    assert _extract_limit_num("giới hạn context của P-1 dưới 128k", {"id": "P-1", "name": "Fast"}) == 128_000
    assert _extract_pos("đưa P-1 tới vị trí 2", {"id": "P-1", "name": "Fast"}) == 2
    assert _extract_rt("gán mọi loại") == "ALL"
    assert _extract_rt("chỉ loại vision") == "VISION"


def test_forbidden_matcher_and_safe_opts() -> None:
    assert _FORBIDDEN_RE.search("commit bản nháp ngay") is not None
    assert _FORBIDDEN_RE.search("tạo template mới tên Fast") is None
    live = SimpleNamespace(
        templates=[SimpleNamespace(id="tpl-1", name="Default")],
        clients=[{"id": "c1", "name": "Claude", "is_internal": False}],
    )
    opts = _safe_opts(live, {"legs": [{"id": "P-1"}]})
    assert len(opts) == 4
    assert len(_match_items("dùng template Default", [{"id": "tpl-1", "name": "Default"}])) == 1
