"""[ATOM] L4a_cli/cli_catalog_validation — CLI leg error_script normalization matching HTTP catalog parity
Layer: L4a_cli
CLI: none | Tool: none
Tx: none | Inputs: data Mapping, optional sqlite3.Connection, leg_id -> Outputs: normalized dict
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from typing import Any

from app.atoms.L1_persistence.repo_catalog_legs import get_leg
from app.atoms.L2_domain.error_script_custom_rules import ERROR_SCRIPT_META_KEYS
from app.atoms.L2_domain.error_script_engine import ERROR_CLASSES, PRESET_SCRIPTS, normalize_error_script


def normalize_cli_leg_error_script(
    data: Mapping[str, Any],
    conn: sqlite3.Connection | None = None,
    leg_id: str | None = None,
) -> dict[str, Any]:
    out = dict(data)
    if "error_script" in out:
        es_raw = out["error_script"]
    elif "error_script_json" in out and isinstance(out["error_script_json"], Mapping):
        es_raw = out["error_script_json"]
    else:
        return out

    cur_leg = get_leg(conn, leg_id, include_credentials=False) if (conn is not None and leg_id) else None
    if isinstance(es_raw, Mapping) and ("preset" in es_raw or "rules" in es_raw) and set(es_raw) <= {"preset", "rules"}:
        eff_preset = str(
            es_raw.get("preset")
            or out.get("error_script_preset")
            or (cur_leg.get("error_script_preset") if cur_leg else None)
            or "standard"
        ).strip() or "standard"
        raw_rules = es_raw.get("rules")
        fallback = PRESET_SCRIPTS["standard"] if (isinstance(raw_rules, Mapping) and raw_rules) else None
        base = (cur_leg.get("error_script") if cur_leg else fallback) if (eff_preset == "custom" and raw_rules) else None
        out["error_script"] = normalize_error_script(raw_rules, preset=eff_preset, base_script=base)
        out["error_script_preset"] = eff_preset
        out.pop("error_script_json", None)
    elif (
        isinstance(es_raw, Mapping)
        and set(es_raw) <= (set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS)
        and (set(ERROR_CLASSES) - {"turn_limit"} <= set(es_raw))
    ):
        eff_preset = str(
            out.get("error_script_preset")
            or (cur_leg.get("error_script_preset") if cur_leg else None)
            or "custom"
        ).strip() or "custom"
        out["error_script"] = normalize_error_script(es_raw, preset=eff_preset, base_script=None)
        out.pop("error_script_json", None)
    elif (
        "error_script_preset" in out
        and isinstance(es_raw, Mapping)
        and set(es_raw) <= (set(ERROR_CLASSES) | ERROR_SCRIPT_META_KEYS)
        and not (set(ERROR_CLASSES) - {"turn_limit"} <= set(es_raw))
    ):
        eff_preset = str(out.get("error_script_preset") or "standard").strip() or "standard"
        base = (cur_leg.get("error_script") if cur_leg else PRESET_SCRIPTS["standard"]) if (eff_preset == "custom" and es_raw) else None
        out["error_script"] = normalize_error_script(es_raw, preset=eff_preset, base_script=base)
        out.pop("error_script_json", None)
    return out
