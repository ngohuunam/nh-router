"""[ATOM] L4b_http/http_catalog_validation — Key status and leg error_script payload validators for HTTP catalog
Layer: L4b_http
CLI: none | Tool: none
Tx: none | Inputs: body Mapping, optional cur_leg Mapping -> Outputs: normalized dict
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.repo_row_codec import CatalogValidationError
from app.atoms.L2_domain.error_script_custom_rules import ERROR_SCRIPT_META_KEYS
from app.atoms.L2_domain.error_script_engine import (
    ERROR_CLASSES,
    PRESET_SCRIPTS,
    ErrorScriptValidationError,
    normalize_error_script,
)

_ALLOWED_KEY_PATCH_STATUSES = frozenset({"active", "disabled"})


def validate_key_patch_body(body: Mapping[str, Any]) -> dict[str, Any]:
    if not body:
        raise CatalogValidationError("Patch body cannot be empty")
    patch = dict(body)
    if "status" in patch:
        raw_st = patch["status"]
        if isinstance(raw_st, bool) or not isinstance(raw_st, str):
            raise CatalogValidationError(f"PATCH /api/keys status must be 'active' or 'disabled', got {raw_st!r}")
        st = raw_st.strip().lower()
        if st not in _ALLOWED_KEY_PATCH_STATUSES:
            raise CatalogValidationError(f"PATCH /api/keys status must be 'active' or 'disabled', got {raw_st!r}")
        patch["status"] = st
    return patch


def normalize_leg_error_script_body(
    body: Mapping[str, Any],
    cur_leg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    data = dict(body)
    if "error_script" in data:
        es_raw = data["error_script"]
    elif "error_script_json" in data and isinstance(data["error_script_json"], Mapping):
        es_raw = data["error_script_json"]
    else:
        return data

    if isinstance(es_raw, Mapping) and ("preset" in es_raw or "rules" in es_raw) and set(es_raw) <= {"preset", "rules"}:
        eff_preset = str(
            es_raw.get("preset")
            or data.get("error_script_preset")
            or (cur_leg.get("error_script_preset") if cur_leg else None)
            or "standard"
        ).strip() or "standard"
        raw_rules = es_raw.get("rules")
        fallback = PRESET_SCRIPTS["standard"] if (isinstance(raw_rules, Mapping) and raw_rules) else None
        base = (cur_leg.get("error_script") if cur_leg else fallback) if (eff_preset == "custom" and raw_rules) else None
        try:
            norm = normalize_error_script(raw_rules, preset=eff_preset, base_script=base)
        except ErrorScriptValidationError as exc:
            raise CatalogValidationError(str(exc)) from exc
        data["error_script"] = norm
        data["error_script_preset"] = eff_preset
        data.pop("error_script_json", None)
    elif (
        isinstance(es_raw, Mapping)
        and set(es_raw) <= (set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS)
        and (set(ERROR_CLASSES) - {"turn_limit"} <= set(es_raw))
    ):
        eff_preset = str(
            data.get("error_script_preset")
            or (cur_leg.get("error_script_preset") if cur_leg else None)
            or "custom"
        ).strip() or "custom"
        try:
            norm = normalize_error_script(es_raw, preset=eff_preset, base_script=None)
        except ErrorScriptValidationError as exc:
            raise CatalogValidationError(str(exc)) from exc
        data["error_script"] = norm
        data.pop("error_script_json", None)
    elif (
        "error_script_preset" in data
        and isinstance(es_raw, Mapping)
        and set(es_raw) <= (set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS)
        and not (set(ERROR_CLASSES) - {"turn_limit"} <= set(es_raw))
    ):
        eff_preset = str(data.get("error_script_preset") or "standard").strip() or "standard"
        base = (cur_leg.get("error_script") if cur_leg else PRESET_SCRIPTS["standard"]) if (eff_preset == "custom" and es_raw) else None
        try:
            norm = normalize_error_script(es_raw, preset=eff_preset, base_script=base)
        except ErrorScriptValidationError as exc:
            raise CatalogValidationError(str(exc)) from exc
        data["error_script"] = norm
        data.pop("error_script_json", None)
    return data
