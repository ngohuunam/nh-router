"""[ATOM] L0_foundation/prompt_text_replace — Literal find/replace of prompt text in upstream wire payloads
Layer: L0_foundation
CLI: none | Tool: none
Tx: none | Inputs: raw rules, wire payload Mapping, dst protocol -> Outputs: normalized rules, (payload, hit counts)
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

MAX_RULES = 32
MAX_FIND_CHARS = 8192
MAX_REPLACE_CHARS = 32768
SCOPES = ("system", "all")
_RULE_KEYS = frozenset({"id", "find", "replace", "scope", "enabled", "deduplicate"})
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
        rule = {"id": rid, "find": find, "replace": repl, "scope": scope, "enabled": enabled}
        if "deduplicate" in item:
            if type(item["deduplicate"]) is not bool:
                raise ValueError(f"{label}.deduplicate must be a bool")
            rule["deduplicate"] = item["deduplicate"]
        out.append(rule)
    return out


def _apply_rule(texts: list[str], scope: Sequence[int], rule: Mapping[str, Any]) -> int:
    """Rewrite the selected blocks in place, counting changes but not a retained target."""
    old, new = rule["find"], rule["replace"]
    hits = 0
    if not rule.get("deduplicate") or not new:
        for i in scope:
            if n := texts[i].count(old):
                texts[i] = texts[i].replace(old, new)
                hits += n
        return hits

    # Both passes must agree on non-overlapping matches, including nested literals.
    literals = sorted((old, new), key=len, reverse=True)
    pattern = re.compile("|".join(map(re.escape, literals)))
    has_target = any(m.group() == new for i in scope for m in pattern.finditer(texts[i]))
    keep = new if has_target else old

    def substitute(match: re.Match[str]) -> str:
        nonlocal hits, keep
        if match.group() == keep:
            keep = None
            if not has_target:
                hits += 1
            return new
        hits += 1
        return ""

    for i in scope:
        texts[i] = pattern.sub(substitute, texts[i])
    return hits


class _Rewriter:
    def __init__(self) -> None:
        self.texts: list[str] = []
        self.system_indices: list[int] = []
        self.results: Iterator[str] | None = None

    def text(self, value: str, *, system: bool) -> str:
        # First traversal collects in wire order. Replay over the original shape only after all rules.
        if self.results is not None:
            return next(self.results)
        if system:
            self.system_indices.append(len(self.texts))
        self.texts.append(value)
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


def _visit(out: dict[str, Any], dst_proto: str, rw: _Rewriter, use_all: bool) -> None:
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
                parts = rw.content(si["parts"], system=True)
                if parts is not si["parts"]:
                    out[key] = {**si, "parts": parts}
        if use_all:
            _msgs("contents", user, gemini=True)
    elif dst_proto == "openai_responses":
        if isinstance(out.get("instructions"), str):
            out["instructions"] = rw.text(out["instructions"], system=True)
        if use_all and isinstance(out.get("input"), str):
            out["input"] = rw.text(out["input"], system=False)
        else:
            _msgs("input", roles)
    else:
        _msgs("messages", roles)


def apply_prompt_replacements(
    payload: Mapping[str, Any], dst_proto: str, rules: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], dict[str, int]]:
    """Return a rewritten shallow copy and per-rule hit counts; the input is never mutated."""
    out = dict(payload)
    active = [r for r in rules if r.get("enabled", True)]
    if not active:
        return out, {}
    use_all = any(r["scope"] == "all" for r in active)
    rw = _Rewriter()
    _visit(out, dst_proto, rw, use_all)
    hits: dict[str, int] = {}
    for rule in active:
        scope = range(len(rw.texts)) if rule["scope"] == "all" else rw.system_indices
        if count := _apply_rule(rw.texts, scope, rule):
            hits[rule["id"]] = count
    if hits:
        rw.results = iter(rw.texts)
        _visit(out, dst_proto, rw, use_all)
    return out, hits
