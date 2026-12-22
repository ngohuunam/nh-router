"""[ATOM] L0_foundation/prompt_text_replace — Literal find/replace of prompt text in upstream wire payloads
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: raw rules, wire payload Mapping, dst protocol -> Outputs: normalized rules, (payload, hit counts)
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

MAX_RULES = 32
MAX_FIND_CHARS = 8192
MAX_REPLACE_CHARS = 32768
SCOPES = ("system", "all")
_RULE_KEYS = frozenset({"id", "find", "replace", "scope", "enabled"})
_SYSTEM_ROLES = frozenset({"system", "developer"})
_ALL_ROLES = frozenset({"system", "developer", "user"})
_TEXT_PART_TYPES = frozenset({"text", "input_text"})


def normalize_prompt_replacements(raw: Any) -> list[dict[str, Any]]:
    """Validate a rule list; raise ValueError with a field-specific message."""
    if raw is None:
        return []
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        raise ValueError("prompt_replacements must be a list")
    if len(raw) > MAX_RULES:
        raise ValueError(f"prompt_replacements allows at most {MAX_RULES} rules")
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(raw):
        label = f"prompt_replacements[{idx}]"
        if not isinstance(item, Mapping):
            raise ValueError(f"{label} must be an object")
        if unknown := sorted(str(k) for k in item if k not in _RULE_KEYS):
            raise ValueError(f"{label} has unknown fields: {', '.join(unknown)}")
        find = item.get("find")
        if not isinstance(find, str) or not find.strip() or len(find) > MAX_FIND_CHARS:
            raise ValueError(f"{label}.find must be a non-blank string of at most {MAX_FIND_CHARS} chars")
        repl = item.get("replace", "")
        if not isinstance(repl, str) or len(repl) > MAX_REPLACE_CHARS:
            raise ValueError(f"{label}.replace must be a string of at most {MAX_REPLACE_CHARS} chars")
        scope = item.get("scope", "system")
        if scope not in SCOPES:
            raise ValueError(f"{label}.scope must be one of {', '.join(SCOPES)}")
        enabled = item.get("enabled", True)
        if type(enabled) is not bool:
            raise ValueError(f"{label}.enabled must be a bool")
        rid = item.get("id", f"r{idx + 1}")
        if not isinstance(rid, str) or not rid.strip() or len(rid.strip()) > 64:
            raise ValueError(f"{label}.id must be a non-blank string of at most 64 chars")
        if (rid := rid.strip()) in seen:
            raise ValueError(f"{label}.id {rid!r} is duplicated")
        seen.add(rid)
        out.append({"id": rid, "find": find, "replace": repl, "scope": scope, "enabled": enabled})
    return out


class _Rewriter:
    def __init__(self, rules: Sequence[Mapping[str, Any]]) -> None:
        self.rules = [r for r in rules if r.get("enabled", True)]
        self.hits: dict[str, int] = {}

    def text(self, value: str, *, system: bool) -> str:
        for rule in self.rules:
            if not system and rule["scope"] != "all":
                continue
            if (n := value.count(rule["find"])) > 0:
                value = value.replace(rule["find"], rule["replace"])
                self.hits[rule["id"]] = self.hits.get(rule["id"], 0) + n
        return value

    def content(self, value: Any, *, system: bool, part_key: str = "text") -> Any:
        if isinstance(value, str):
            return self.text(value, system=system)
        if not isinstance(value, list):
            return value
        parts: list[Any] = []
        changed = False
        for part in value:
            if not (isinstance(part, Mapping) and isinstance(part.get(part_key), str)):
                parts.append(part)
                continue
            if part_key == "text" and str(part.get("type") or "text") not in _TEXT_PART_TYPES:
                parts.append(part)
                continue
            if part.get("thought") is True:
                parts.append(part)
                continue
            new = self.text(part[part_key], system=system)
            if new == part[part_key]:
                parts.append(part)
                continue
            changed = True
            # Drop parts emptied by a rule unless they carry a cache breakpoint.
            if not new.strip() and "cache_control" not in part:
                continue
            parts.append({**part, part_key: new})
        if not changed:
            return value
        # shortcut: a fully emptied list keeps one blank part; upstreams may reject it, narrow the rule instead.
        return parts or [{**value[-1], part_key: ""}]

    def messages(self, items: Any, roles: frozenset[str], *, gemini: bool = False) -> Any:
        if not isinstance(items, list):
            return items
        out: list[Any] = []
        for msg in items:
            role = str(msg.get("role") or ("user" if gemini else "")) if isinstance(msg, Mapping) else ""
            mtype = str(msg.get("type") or "message") if isinstance(msg, Mapping) else ""
            if role not in roles or mtype != "message":
                out.append(msg)
                continue
            key = "parts" if gemini else "content"
            new = self.content(msg.get(key), system=role in _SYSTEM_ROLES)
            out.append(msg if new is msg.get(key) else {**msg, key: new})
        return items if all(a is b for a, b in zip(out, items)) else out


def apply_prompt_replacements(
    payload: Mapping[str, Any], dst_proto: str, rules: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, int]]:
    """Return a rewritten shallow copy and per-rule hit counts; the input is never mutated."""
    out = dict(payload)
    rw = _Rewriter(rules)
    if not rw.rules:
        return out, {}
    use_all = any(r["scope"] == "all" for r in rw.rules)
    roles = _ALL_ROLES if use_all else _SYSTEM_ROLES
    user = frozenset({"user"})

    def _msgs(key: str, msg_roles: frozenset[str], gemini: bool = False) -> None:
        if key in out:
            out[key] = rw.messages(out[key], msg_roles, gemini=gemini)

    if dst_proto == "anthropic":
        if "system" in out:
            out["system"] = rw.content(out["system"], system=True)
        if use_all:
            _msgs("messages", user)
    elif dst_proto == "gemini_v1beta":
        for key in ("systemInstruction", "system_instruction"):
            if isinstance(si := out.get(key), Mapping) and "parts" in si:
                out[key] = {**si, "parts": rw.content(si["parts"], system=True)}
        if use_all:
            _msgs("contents", user, gemini=True)
    elif dst_proto == "openai_responses":
        if isinstance(out.get("instructions"), str):
            out["instructions"] = rw.text(out["instructions"], system=True)
        if isinstance(out.get("input"), str):
            out["input"] = rw.text(out["input"], system=False)
        else:
            _msgs("input", roles)
    else:
        _msgs("messages", roles)
    return out, rw.hits
