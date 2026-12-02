"""Unit tests for L2_domain/antigravity_jsonc_merge."""
from __future__ import annotations

import json
from pathlib import Path

from app.atoms.L2_domain.antigravity_jsonc_merge import (
    merge_cli_settings_doc,
    merge_ide_settings_doc,
    parse_jsonc_settings,
    strip_jsonc,
    unmerge_cli_settings_doc,
    unmerge_ide_settings_doc,
    write_file_with_backup_if_changed,
)


def test_strip_jsonc_and_parse_preserves_urls_inside_strings() -> None:
    raw = """
    {
      // comment line
      "endpoint": "https://api.example.com//v1/*not-comment*/", /* block */
      "arr": [1, 2, ],
    }
    """
    stripped = strip_jsonc(raw)
    assert "comment line" not in stripped
    parsed = parse_jsonc_settings(raw)
    assert parsed["endpoint"] == "https://api.example.com//v1/*not-comment*/"
    assert parsed["arr"] == [1, 2]
    assert parse_jsonc_settings("   ") == {}


def test_ide_merge_and_unmerge_preserves_user_gemini_key_and_non_loopback_base() -> None:
    orig = {
        "editor.fontSize": 14,
        "codeiumDev.languageServerEnv": {
            "GEMINI_API_KEY": "AIzaRealUserKey",
            "GOOGLE_GEMINI_BASE_URL": "https://custom.googleapis.com",
            "CUSTOM_VAR": "keep",
        },
    }
    merged, warnings = merge_ide_settings_doc(orig, router_base_url="http://127.0.0.1:8080/", client_token="sk-client-abc")
    assert merged["jetski.cloudCodeUrl"] == "http://127.0.0.1:8080"
    assert merged["codeiumDev.disableOneLS"] is True
    assert merged["codeiumDev.languageServerEnv"]["GEMINI_API_KEY"] == "AIzaRealUserKey"
    assert merged["codeiumDev.languageServerEnv"]["GOOGLE_GEMINI_BASE_URL"] == "https://custom.googleapis.com"
    assert merged["codeiumDev.languageServerEnv"]["GOOGLE_CLOUD_CODE_URL"] == "http://127.0.0.1:8080"
    assert len(warnings) == 2

    # Unmerge removes managed keys while preserving user's real key & base
    unmerged = unmerge_ide_settings_doc(merged)
    assert "jetski.cloudCodeUrl" not in unmerged
    assert "codeiumDev.disableOneLS" not in unmerged
    assert unmerged["codeiumDev.languageServerEnv"] == {
        "GEMINI_API_KEY": "AIzaRealUserKey",
        "GOOGLE_GEMINI_BASE_URL": "https://custom.googleapis.com",
        "CUSTOM_VAR": "keep",
    }

    # With empty env, managed sk-client-* key and loopback base are set and cleaned on unmerge
    merged2, warns2 = merge_ide_settings_doc({}, router_base_url="http://127.0.0.1:8080", client_token="sk-client-xyz")
    assert not warns2
    assert merged2["codeiumDev.languageServerEnv"]["GEMINI_API_KEY"] == "sk-client-xyz"
    assert unmerge_ide_settings_doc(merged2) == {}


def test_cli_merge_and_unmerge_keeps_non_managed_models_and_no_secret_in_url() -> None:
    orig = {
        "theme": "dark",
        "customModelsConfig": {
            "customModels": [
                {"displayName": "Corp Custom", "modelName": "openai://https://corp.internal/v1/models/foo"},
                {"displayName": "Stale Local", "modelName": "gemini-api://http://127.0.0.1:8080/models/old"},
            ],
        },
    }
    merged = merge_cli_settings_doc(
        orig,
        router_base_url="http://127.0.0.1:8080",
        models=[{"alias": "qwen4", "displayName": "Qwen 4", "contextWindowTokens": 128000, "maxOutputTokens": 16384}],
    )
    models = merged["customModelsConfig"]["customModels"]
    assert [m["displayName"] for m in models] == ["Corp Custom", "Qwen 4"]
    assert models[1]["modelName"] == "gemini-api://http://127.0.0.1:8080/models/qwen4"
    assert "sk-client-" not in json.dumps(merged)

    unmerged = unmerge_cli_settings_doc(merged, router_base_url="http://127.0.0.1:8080")
    assert [m["displayName"] for m in unmerged["customModelsConfig"]["customModels"]] == ["Corp Custom"]


def test_write_file_with_backup_if_changed_byte_diff_and_single_bak(tmp_path: Path) -> None:
    target = tmp_path / "settings.json"
    target.write_bytes(b'{"a":1}\n')

    # First change creates .nh-router.bak from original
    assert write_file_with_backup_if_changed(target, b'{"a":2}\n') is True
    bak = tmp_path / "settings.json.nh-router.bak"
    assert bak.read_bytes() == b'{"a":1}\n'

    # Writing identical bytes returns False and skips rewrite
    assert write_file_with_backup_if_changed(target, b'{"a":2}\n') is False

    # Subsequent change updates target without overwriting original .nh-router.bak
    assert write_file_with_backup_if_changed(target, b'{"a":3}\n') is True
    assert bak.read_bytes() == b'{"a":1}\n'
    assert target.read_bytes() == b'{"a":3}\n'


def test_cli_ownership_requires_exact_router_endpoint_and_is_idempotent() -> None:
    base = "http://127.0.0.1:8080"
    urls = [
        "http://127.0.0.1:9000/models/personal", "http://localhost:8080/models/personal",
        "http://[::1]:8080/models/personal", "http://127.0.0.1:8080/other/models/personal",
        "https://remote.example/models/personal", "http://127.0.0.1:80800/models/personal",
    ]
    kept = [{"modelName": "gemini-api://" + url} for url in urls]
    doc = {"customModelsConfig": {"customModels": kept + [{"modelName": f"gemini-api://{base}/models/old"}]}}
    merged = merge_cli_settings_doc(doc, router_base_url=base, models=[{"alias": "new"}])
    assert merged["customModelsConfig"]["customModels"][:-1] == kept
    assert merge_cli_settings_doc(merged, router_base_url=base, models=[{"alias": "new"}]) == merged
    expected = {"customModelsConfig": {"customModels": kept}}
    assert unmerge_cli_settings_doc(merged, router_base_url=base) == expected
    assert unmerge_cli_settings_doc(expected, router_base_url=base) == expected
    assert unmerge_cli_settings_doc(doc) == doc
