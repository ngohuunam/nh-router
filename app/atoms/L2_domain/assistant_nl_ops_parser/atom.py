"""[ATOM] L2_domain/assistant_nl_ops_parser — VI/EN natural-language intent parser into draft ops
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: prompt, live state, catalog -> Outputs: (ops list, AskResult | None)
"""
from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.repo_routing_drafts import REQUEST_TYPES
from app.atoms.L2_domain.assistant_nl_matchers import (
    _CAP_SYN,
    AskResult,
    _clarify,
    _extract_limit_num,
    _extract_pos,
    _extract_rt,
    _match_items,
    _parse_num_token,
)


def _parse_template_ops(
    clean_p: str,
    low: str,
    live: Any,
    cat: Mapping[str, Any],
    tpl_dicts: list[dict[str, Any]],
    tpls_hit: list[dict[str, Any]],
    clis_hit: list[dict[str, Any]],
) -> tuple[list[tuple[str, dict[str, Any]]], AskResult | None] | None:
    if m := re.match(r"^(?:tạo|nhân bản)\s+template\s+riêng\s+cho\s+(.+?)\s+(?:từ|from)\s+(.+)$", clean_p, re.IGNORECASE):
        if not clis_hit or not tpls_hit:
            return [], _clarify("Chưa xác định được client hoặc template nguồn.", live, cat)
        nm = f"{clis_hit[0]['name']} riêng"
        rt_raw = _extract_rt(clean_p)
        rt = "TEXT_TOOL" if rt_raw in (None, "ALL") else rt_raw
        ops = [
            ("clone_template", {"from_template": tpls_hit[0]["id"], "name": nm}),
            ("assign_template", {"client_id": clis_hit[0]["id"], "request_type": rt, "template": nm}),
        ]
        return ops, None
    if m := re.match(r"^(?:clone|nhân bản)\s+template\s+(.+?)\s+(?:to|as|thành)\s+(.+)$", clean_p, re.IGNORECASE):
        src, nm = m.group(1).strip(), m.group(2).strip().strip("'\"")
        if not (sh := _match_items(src, tpl_dicts)):
            return [], _clarify(f"Không tìm thấy template nguồn '{src}'.", live, cat)
        return [("clone_template", {"from_template": sh[0]["id"], "name": nm})], None
    pat_create = r"^(?:tạo|nhân bản|create|clone)\s+template(?:\s+mới)?(?:\s+tên)?\s+(.+?)(?:\s+(?:từ|from)\s+(.+))?$"
    if m := re.match(pat_create, clean_p, re.IGNORECASE):
        nm, src = m.group(1).strip().strip("'\""), (m.group(2) or "").strip()
        if src:
            if not (sh := _match_items(src, tpl_dicts)):
                return [], _clarify(f"Không tìm thấy template nguồn '{src}'.", live, cat)
            return [("clone_template", {"from_template": sh[0]["id"], "name": nm})], None
        return [("create_template", {"name": nm})], None
    if m := re.match(r"^(?:đổi tên|rename)\s+template\s+(.+?)\s+(?:thành|to)\s+(.+)$", clean_p, re.IGNORECASE):
        src, nm = m.group(1).strip(), m.group(2).strip().strip("'\"")
        if not (sh := _match_items(src, tpl_dicts)):
            return [], _clarify(f"Không tìm thấy template nguồn '{src}'.", live, cat)
        if any(t["name"].lower() == nm.lower() for t in tpl_dicts):
            return [], _clarify(f"Tên template '{nm}' đã tồn tại. Vui lòng chọn tên mới khác.", live, cat)
        return [("rename_template", {"template_id": sh[0]["id"], "name": nm})], None
    if re.match(r"^(?:xóa|delete)\s+template\b", low):
        if not tpls_hit:
            assigned = {tid for sl in live.client_assignments.values() for tid in sl.values() if tid}
            cands_del = [t for t in live.templates if t.id not in assigned] or list(live.templates)
            return [], _clarify("Chọn template cần xóa:", live, cat, [f"xóa template {t.name}" for t in cands_del[:3]])
        return [("delete_template", {"template_id": tpls_hit[0]["id"]})], None
    return None


def _strip_entities(text: str, items: list[dict[str, Any]]) -> str:
    parts = sorted({re.escape(str(x)) for it in items for x in (it.get("id"), it.get("name")) if x}, key=len, reverse=True)
    return re.sub(rf"(?<![\w-])(?:{'|'.join(parts)})(?![\w-])", " ", text, flags=re.IGNORECASE) if parts else text


def _parse_leg_assign_ops(
    clean_p: str,
    low: str,
    live: Any,
    cat: Mapping[str, Any],
    tpl_dicts: list[dict[str, Any]],
    tpls_hit: list[dict[str, Any]],
    legs_hit: list[dict[str, Any]],
    clis_hit: list[dict[str, Any]],
) -> tuple[list[tuple[str, dict[str, Any]]], AskResult | None]:
    low_no_leg = _strip_entities(low, legs_hit)
    low_no_ent = _strip_entities(low_no_leg, tpls_hit)
    if any(w in low_no_ent for w in ("thêm leg", "add leg")) and legs_hit:
        if not tpls_hit:
            opts = [f"thêm leg {legs_hit[0]['id']} vào template {t.name}" for t in live.templates[:3]]
            return [], _clarify(f"Bạn muốn thêm {legs_hit[0]['id']} vào template nào?", live, cat, opts)
        pos = 0 if any(w in low_no_ent for w in ("vào đầu", "lên đầu", "at start")) else _extract_pos(clean_p, legs_hit[0])
        args = {"template_id": tpls_hit[0]["id"], "leg_id": legs_hit[0]["id"], **({"position": pos} if pos is not None else {})}
        return [("add_leg", args)], None
    if any(w in low_no_ent for w in ("bỏ ", "gỡ ", "remove ")) and legs_hit:
        cands = tpls_hit or [t for t in tpl_dicts if legs_hit[0]["id"] in t["leg_ids"]]
        if len(cands) != 1:
            opts = [f"bỏ {legs_hit[0]['id']} khỏi template {t['name']}" for t in (cands or tpl_dicts)[:3]]
            return [], _clarify(f"Bỏ {legs_hit[0]['id']} khỏi template nào?", live, cat, opts)
        return [("remove_leg", {"template_id": cands[0]["id"], "leg_id": legs_hit[0]["id"]})], None
    if any(w in low_no_ent for w in ("lên đầu", "xuống cuối", "tới vị trí", "move ", "to top", "to end", "to position")):
        if not legs_hit:
            return [], _clarify("Bạn muốn đổi thứ tự leg nào?", live, cat)
        lid = legs_hit[0]["id"]
        cands = tpls_hit or [t for t in tpl_dicts if lid in t["leg_ids"]]
        if len(cands) != 1:
            opts = [f"đưa {lid} lên đầu template {t['name']}" for t in (cands or tpl_dicts)[:3]]
            return [], _clarify(f"Leg {lid} nằm ở nhiều template. Chọn template:", live, cat, opts)
        if re.search(r"\b(?:đầu|top)\b", low_no_ent):
            idx = 0
        elif re.search(r"\b(?:cuối|end)\b", low_no_ent):
            idx = len(cands[0]["leg_ids"]) - 1
        elif (p := _extract_pos(clean_p, legs_hit[0])) is not None:
            idx = p
        else:
            opts = [f"đưa {lid} lên đầu template {cands[0]['name']}", f"đưa {lid} xuống cuối template {cands[0]['name']}"]
            return [], _clarify(f"Chọn vị trí mới cho {lid} trong {cands[0]['name']}:", live, cat, opts)
        return [("move_leg", {"template_id": cands[0]["id"], "leg_id": lid, "to_index": max(0, idx)})], None
    if any(w in low_no_ent for w in ("5xx", "429", "timeout", "stream_error", "error script", "thử lại", "retry", "đổi key")):
        if not legs_hit:
            opts = [f"lỗi 5xx của {lg['id']} thử lại 1 lần rồi nhảy" for lg in cat["legs"][:3]]
            return [], _clarify("Áp dụng kịch bản lỗi cho leg nào?", live, cat, opts)
        lid = legs_hit[0]["id"]
        sub_base = re.sub(r"\b(?:5xx|4xx|429)\b", " ", low_no_leg)
        sub = sub_base.split("thử lại")[-1] if "thử lại" in sub_base else (sub_base.split("retry")[-1] if "retry" in sub_base else "")
        times = _parse_num_token(sub) or 1
        if "429" in low_no_leg:
            rules: list[dict[str, Any]] = [{"on": "429", "action": "next_key", "then": "next_leg"}]
        elif "timeout" in low_no_leg:
            rules = [{"on": "timeout", "action": "next_leg"}]
        elif "stream_error" in low_no_leg or "stream error" in low_no_leg:
            rules = [{"on": "stream_error", "action": "retry", "times": max(1, times), "then": "next_leg"}]
        else:
            rules = [{"on": "5xx", "action": "retry", "times": max(1, times), "then": "next_leg"}]
        return [("set_error_script", {"leg_id": lid, "preset": "custom", "rules": rules})], None
    if any(w in low_no_ent for w in ("peak", "cao điểm")):
        if not legs_hit:
            return [], _clarify("Chỉnh giờ peak cho leg nào?", live, cat)
        lg = legs_hit[0]
        mode = "block" if any(w in low_no_ent for w in ("chặn", "cấm", "đừng", "không", "block")) else (
            "allow" if any(w in low_no_ent for w in ("mở", "allow", "cho phép")) else "block"
        )
        tws = copy.deepcopy(lg.get("time_windows") or [])
        peak_wins = [w for w in tws if w.get("id") == "peak" or float(w.get("modifier", 1.0) or 1.0) >= 1.0]
        if peak_wins:
            for w in peak_wins:
                w["mode"] = mode
        else:
            tws.append({"id": "peak", "label": "Giờ peak", "start_hour": 19, "end_hour": 23, "tz_offset": 7, "mode": mode, "modifier": 1.5})
        return [("set_attribute", {"leg_id": lg["id"], "attr": "time_windows", "value": tws})], None
    if legs_hit and any(w in low_no_leg for w in ("context", "output")):
        if (val := _extract_limit_num(clean_p, legs_hit[0])) is None:
            return [], _clarify("Nhập giới hạn số token cụ thể (ví dụ 200k).", live, cat)
        attr = "max_output" if "output" in low_no_leg else "max_context"
        return [("set_attribute", {"leg_id": legs_hit[0]["id"], "attr": attr, "value": val})], None
    has_cap_verb = any(w in low_no_leg for w in ("chặn", "cấm", "đừng cho", "không cho", "disallow", "block", "cho phép", "allow"))
    has_toggle_verb = bool(re.search(r"\b(?:tắt|bật|disable|enable)\s+leg\b", low_no_leg))
    if legs_hit and (has_cap_verb or has_toggle_verb):
        if has_toggle_verb:
            en_val = bool(re.search(r"\b(?:bật|enable)\b", low_no_leg)) and not bool(re.search(r"\b(?:tắt|disable)\b", low_no_leg))
            return [("set_attribute", {"leg_id": legs_hit[0]["id"], "attr": "enabled", "value": en_val})], None
        cap = next((c for c, kws in _CAP_SYN.items() if any(re.search(rf"\b{k}\b", low_no_leg) for k in kws)), None)
        if not cap:
            return [], _clarify(f"Chọn capability muốn chỉnh trên {legs_hit[0]['id']}:", live, cat)
        neg = any(w in low_no_leg for w in ("đừng cho", "không cho", "disallow", "chặn", "cấm", "block"))
        mode_val = "block" if neg else ("allow" if any(w in low_no_leg for w in ("cho phép", "allow", "mở")) else "block")
        return [("set_attribute", {"leg_id": legs_hit[0]["id"], "attr": cap, "value": mode_val})], None
    if clis_hit and tpls_hit:
        rt = _extract_rt(clean_p)
        if rt is None:
            opts = [
                f"cho {clis_hit[0]['name']} dùng template {tpls_hit[0]['name']} loại TEXT_TOOL",
                f"cho {clis_hit[0]['name']} dùng template {tpls_hit[0]['name']} mọi loại",
            ]
            return [], _clarify("Chọn loại request cho thao tác gán:", live, cat, opts)
        rts = list(REQUEST_TYPES) if rt == "ALL" else [rt]
        ops = [("assign_template", {"client_id": clis_hit[0]["id"], "request_type": r, "template_id": tpls_hit[0]["id"]}) for r in rts]
        return ops, None
    return [], _clarify("Tôi chưa rõ bạn muốn sửa gì. Hãy chọn một gợi ý cụ thể:", live, cat)


def _parse_ops(prompt: str, live: Any, cat: Mapping[str, Any]) -> tuple[list[tuple[str, dict[str, Any]]], AskResult | None]:
    clean_p = prompt.strip().rstrip("?").strip()
    low = re.sub(r"\s+", " ", clean_p.lower())
    tpl_dicts = [{"id": t.id, "name": t.name, "leg_ids": list(t.leg_ids)} for t in live.templates]
    tpls_hit = _match_items(clean_p, tpl_dicts)
    legs_hit = _match_items(clean_p, cat["legs"])
    clis_hit = _match_items(clean_p, live.clients, skip_internal=True)
    if clis_hit and re.search(r"^(?:tắt|bật|disable|enable)\s+", low) and not legs_hit:
        return [], _clarify("Trợ lý nháp không thể bật/tắt hoặc xóa client trực tiếp.", live, cat)
    tpl_res = _parse_template_ops(clean_p, low, live, cat, tpl_dicts, tpls_hit, clis_hit)
    if tpl_res is not None:
        return tpl_res
    return _parse_leg_assign_ops(clean_p, low, live, cat, tpl_dicts, tpls_hit, legs_hit, clis_hit)
