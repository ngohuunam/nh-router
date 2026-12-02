"""[ATOM] L2_domain/antigravity_jsonc_merge — JSONC parser and atomic config merge/unmerge for Antigravity IDE/CLI
Layer: L2_domain
CLI: none | Tool: none
Tx: none | Inputs: str/dict JSONC docs, URLs, model specs -> Outputs: merged dict, warnings, bool changed
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse

_BACKUP_SUFFIX = ".nh-router.bak"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def strip_jsonc(raw: str) -> str:
    """Strip // comments, /* */ block comments, and trailing commas outside string literals."""
    no_comments: list[str] = []
    i, n = 0, len(raw)
    in_str, esc = False, False
    while i < n:
        ch = raw[i]
        nxt = raw[i + 1] if i + 1 < n else ""
        if in_str:
            no_comments.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            no_comments.append(ch)
            i += 1
        elif ch == "/" and nxt == "/":
            i += 2
            while i < n and raw[i] not in ("\n", "\r"):
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                i += 1
            i = i + 2 if i + 1 < n else n
        else:
            no_comments.append(ch)
            i += 1

    # Second pass: remove trailing commas immediately before } or ] (skipping whitespace)
    cleaned = "".join(no_comments)
    out: list[str] = []
    in_str, esc = False, False
    m = len(cleaned)
    for j, ch in enumerate(cleaned):
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            continue
        if ch == ",":
            k = j + 1
            while k < m and cleaned[k] in (" ", "\t", "\r", "\n"):
                k += 1
            if k < m and cleaned[k] in ("}", "]"):
                continue
        out.append(ch)
    return "".join(out)


def parse_jsonc_settings(raw: str) -> dict[str, Any]:
    if not raw.strip():
        return {}
    stripped = strip_jsonc(raw)
    if not stripped.strip():
        return {}
    parsed = json.loads(stripped)
    if not isinstance(parsed, dict):
        raise ValueError("Settings document must be a JSON object")
    return parsed


def is_loopback_url(url: str) -> bool:
    s = str(url or "").strip()
    if not s:
        return False
    parsed = urlparse(s)
    return (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


def is_managed_gemini_key(key: str) -> bool:
    s = str(key or "").strip()
    return not s or s == "agy-byom-local" or s.startswith("sk-client-")


def merge_ide_settings_doc(
    doc: Mapping[str, Any], *, router_base_url: str, client_token: str,
) -> tuple[dict[str, Any], list[str]]:
    base = router_base_url.rstrip("/")
    out = copy.deepcopy(dict(doc))
    warnings: list[str] = []
    out["jetski.cloudCodeUrl"] = base
    out["codeiumDev.disableOneLS"] = True

    raw_env = out.get("codeiumDev.languageServerEnv")
    env = dict(raw_env) if isinstance(raw_env, Mapping) else {}
    env["GOOGLE_CLOUD_CODE_URL"] = base

    cur_base = str(env.get("GOOGLE_GEMINI_BASE_URL") or "").strip()
    if not cur_base or is_loopback_url(cur_base):
        env["GOOGLE_GEMINI_BASE_URL"] = base
    else:
        warnings.append("Preserved existing non-loopback GOOGLE_GEMINI_BASE_URL in IDE settings")

    cur_key = str(env.get("GEMINI_API_KEY") or "").strip()
    if is_managed_gemini_key(cur_key):
        env["GEMINI_API_KEY"] = client_token
    else:
        warnings.append("Preserved existing user GEMINI_API_KEY in IDE settings")

    out["codeiumDev.languageServerEnv"] = env
    return out, warnings


def unmerge_ide_settings_doc(doc: Mapping[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(dict(doc))
    out.pop("jetski.cloudCodeUrl", None)
    out.pop("codeiumDev.disableOneLS", None)
    raw_env = out.get("codeiumDev.languageServerEnv")
    if isinstance(raw_env, Mapping):
        env = dict(raw_env)
        env.pop("GOOGLE_CLOUD_CODE_URL", None)
        if not str(env.get("GOOGLE_GEMINI_BASE_URL") or "").strip() or is_loopback_url(str(env.get("GOOGLE_GEMINI_BASE_URL") or "")):
            env.pop("GOOGLE_GEMINI_BASE_URL", None)
        if is_managed_gemini_key(str(env.get("GEMINI_API_KEY") or "")):
            env.pop("GEMINI_API_KEY", None)
        if env:
            out["codeiumDev.languageServerEnv"] = env
        else:
            out.pop("codeiumDev.languageServerEnv", None)
    return out


def _is_managed_cli_entry(entry: Any, router_base_url: str | None = None) -> bool:
    if not isinstance(entry, Mapping):
        return False
    murl = str(entry.get("modelName") or "").strip()
    if not murl.startswith("gemini-api://"):
        return False
    inner = murl[len("gemini-api://"):]
    if router_base_url and inner.startswith(router_base_url.rstrip("/") + "/models/"):
        return True
    parsed = urlparse(inner)
    return (parsed.hostname or "").lower() in _LOOPBACK_HOSTS and "/models/" in (parsed.path or "")


def merge_cli_settings_doc(
    doc: Mapping[str, Any], *, router_base_url: str, models: list[Mapping[str, Any]],
) -> dict[str, Any]:
    base = router_base_url.rstrip("/")
    out = copy.deepcopy(dict(doc))
    cfg = dict(out.get("customModelsConfig")) if isinstance(out.get("customModelsConfig"), Mapping) else {}
    existing = cfg.get("customModels")
    kept = [m for m in existing if not _is_managed_cli_entry(m, base)] if isinstance(existing, list) else []
    injected: list[dict[str, Any]] = []
    for item in models:
        alias = str(item.get("alias") or "").strip()
        if not alias:
            continue
        disp = str(item.get("displayName") or alias)
        entry: dict[str, Any] = {
            "displayName": disp,
            "modelName": f"gemini-api://{base}/models/{alias}",
            "contextWindowTokens": int(item.get("contextWindowTokens") or 200000),
            "maxOutputTokens": int(item.get("maxOutputTokens") or 65536),
        }
        injected.append(entry)
    cfg["customModels"] = kept + injected
    out["customModelsConfig"] = cfg
    return out


def unmerge_cli_settings_doc(doc: Mapping[str, Any], *, router_base_url: str | None = None) -> dict[str, Any]:
    out = copy.deepcopy(dict(doc))
    raw_cfg = out.get("customModelsConfig")
    if not isinstance(raw_cfg, Mapping):
        return out
    cfg = dict(raw_cfg)
    existing = cfg.get("customModels")
    if isinstance(existing, list):
        kept = [m for m in existing if not _is_managed_cli_entry(m, router_base_url)]
        if kept:
            cfg["customModels"] = kept
        else:
            cfg.pop("customModels", None)
    if cfg:
        out["customModelsConfig"] = cfg
    else:
        out.pop("customModelsConfig", None)
    return out


def write_file_with_backup_if_changed(
    path: Path, content: bytes, *, backup_suffix: str = _BACKUP_SUFFIX, mode: int = 0o600,
) -> bool:
    existing = path.read_bytes() if path.exists() else None
    if existing == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if existing is not None:
        bak = path.with_name(path.name + backup_suffix)
        if not bak.exists():
            bak.write_bytes(existing)
            if os.name == "posix":
                os.chmod(bak, 0o600)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fp:
            fp.write(content)
            fp.flush()
            os.fsync(fp.fileno())
        if os.name == "posix":
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
    return True
