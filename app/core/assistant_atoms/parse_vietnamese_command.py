"""[ATOM] Phân tích câu lệnh tự nhiên tiếng Việt/Anh cho hộp lệnh ⌘K và `nhctl ask`.
CLI: nhctl ask "<prompt>" --json | Tool: N/A | Spec: UI-SPEC.md §16, BACKEND-PLAN.md §9
Tx: none | Inputs: prompt, catalog/state summary -> Outputs: dict intent + params
"""

from __future__ import annotations

import re
from typing import Any


def parse_vietnamese_command(
    prompt: str,
    *,
    legs: list[dict[str, Any]],
    templates: list[dict[str, Any]],
    clients: list[dict[str, Any]],
) -> dict[str, Any]:
    """Phân loại ý định: query_answer | draft_proposal | clarification."""
    raw = (prompt or "").strip()
    low = raw.lower()
    if not raw:
        return {"kind": "clarification", "reason": "empty_prompt", "options": ["Xem trạng thái hệ thống", "Tạo bản nháp mới"]}

    # 1. Query intents
    if any(k in low for k in ("trạng thái", "status", "hiện tại", "đang chạy", "mấy leg", "bao nhiêu", "chi phí", "cost", "lỗi")):
        return {"kind": "query_answer", "query_type": "state_summary", "raw": raw}

    # Find mentioned leg, template, client
    matched_leg = next((l for l in legs if l["id"].lower() in low or l.get("model_id", "").lower() in low), None)
    matched_tpl = next((t for t in templates if t["id"].lower() in low or t["name"].lower() in low), None)
    if not matched_tpl and templates:
        matched_tpl = templates[0]
    matched_client = next((c for c in clients if c["id"].lower() in low or c["name"].lower() in low), None)

    # 2. Undo intent
    if "undo" in low or "hoàn tác" in low or "quay lại" in low:
        return {
            "kind": "clarification",
            "reason": "undo_requires_explicit_confirm",
            "message": "Hoàn tác phiên bản cần xác nhận trực tiếp từ người dùng (không tự chạy qua ⌘K).",
            "options": ["Mở lịch sử phiên bản để hoàn tác"],
        }

    # 3. Draft mutation intents
    if any(k in low for k in ("thêm", "add", "gắn")) and matched_leg and matched_tpl:
        return {
            "kind": "draft_proposal",
            "tool": "add_leg",
            "args": {"template_id": matched_tpl["id"], "leg_id": matched_leg["id"]},
            "summary": f"Thêm leg {matched_leg['id']} vào mẫu {matched_tpl['name']}",
        }

    if any(k in low for k in ("gỡ", "xóa", "xoá", "remove", "bỏ")) and matched_leg and matched_tpl:
        return {
            "kind": "draft_proposal",
            "tool": "remove_leg",
            "args": {"template_id": matched_tpl["id"], "leg_id": matched_leg["id"]},
            "summary": f"Gỡ leg {matched_leg['id']} khỏi mẫu {matched_tpl['name']}",
        }

    if any(k in low for k in ("ưu tiên", "đẩy lên", "lên đầu", "move", "chuyển lên")) and matched_leg and matched_tpl:
        pos_match = re.search(r"vị trí\s*(\d+)", low)
        to_idx = max(0, int(pos_match.group(1)) - 1) if pos_match else 0
        return {
            "kind": "draft_proposal",
            "tool": "move_leg",
            "args": {"template_id": matched_tpl["id"], "leg_id": matched_leg["id"], "to_index": to_idx},
            "summary": f"Di chuyển leg {matched_leg['id']} tới vị trí {to_idx + 1} trong {matched_tpl['name']}",
        }

    if any(k in low for k in ("tắt", "disable", "ngừng")) and matched_leg:
        return {
            "kind": "draft_proposal",
            "tool": "set_attribute",
            "args": {"leg_id": matched_leg["id"], "attribute": "enabled", "value": False},
            "summary": f"Tắt tạm thời leg {matched_leg['id']} trong bản nháp",
        }

    if any(k in low for k in ("bật", "enable", "kích hoạt")) and matched_leg:
        return {
            "kind": "draft_proposal",
            "tool": "set_attribute",
            "args": {"leg_id": matched_leg["id"], "attribute": "enabled", "value": True},
            "summary": f"Bật leg {matched_leg['id']} trong bản nháp",
        }

    if any(k in low for k in ("tạo mẫu", "create template", "mẫu mới")):
        m_name = re.search(r"(?:tên|là|named)\s+[\"']?([^\"']+)[\"']?", raw, re.IGNORECASE)
        name = m_name.group(1).strip() if m_name else "Mẫu mới ⌘K"
        return {
            "kind": "draft_proposal",
            "tool": "create_template",
            "args": {"name": name},
            "summary": f"Tạo mẫu định tuyến '{name}'",
        }

    if any(k in low for k in ("gán", "assign")) and matched_client and matched_tpl:
        return {
            "kind": "draft_proposal",
            "tool": "assign_template",
            "args": {"client_id": matched_client["id"], "request_type": "TEXT_TOOL", "template_id": matched_tpl["id"]},
            "summary": f"Gán mẫu {matched_tpl['name']} cho client {matched_client['name']}",
        }

    return {
        "kind": "clarification",
        "reason": "ambiguous_command",
        "message": "Chưa xác định rõ leg/mẫu đích từ câu lệnh.",
        "options": [f"Thêm leg vào {t['name']}" for t in templates[:3]],
    }
