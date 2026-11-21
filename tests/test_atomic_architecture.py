"""Guard kiểm chứng tự động 8 quy tắc Micro-Atom & CLI Agent-First (A1-A8)."""
from __future__ import annotations

import ast
import re
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
SKILL_MD = ROOT / "skills" / "routing-studio-agent" / "SKILL.md"

MAX_ATOM_LINES = 250
MAX_API_LINES = 120

FORBIDDEN_FILENAMES = {
    "utils.py", "helpers.py", "common.py", "misc.py",
    "base.py", "service.py", "manager.py", "handlers.py",
    "models.py", "schemas.py", "tools.py", "core.py",
}

FACADE_FILES = {
    APP_DIR / "config.py": 100,
    APP_DIR / "main.py": 100,
    APP_DIR / "cli" / "__main__.py": 60,
    APP_DIR / "cli" / "main.py": 100,
    APP_DIR / "db" / "storage.py": 100,
    APP_DIR / "core" / "control_plane.py": 100,
    APP_DIR / "core" / "routing_engine.py": 100,
    APP_DIR / "adapters" / "normalizer.py": 70,
    APP_DIR / "adapters" / "upstream.py": 100,
}

FORBIDDEN_IMPORTS = {
    "db_atoms": ("app.core", "app.adapters", "app.cli", "app.api"),
    "adapters": ("app.cli", "app.api"),
    "core": ("app.cli", "app.api"),
}


def test_micro_atom_limits_headers_dag_and_tx() -> None:
    if not APP_DIR.exists():
        pytest.skip("app/ chưa được khởi tạo")

    declared_cli_tools: set[str] = set()
    for py_file in APP_DIR.rglob("*.py"):
        if py_file.name == "__init__.py":
            continue
        rel = py_file.relative_to(APP_DIR)
        assert len(rel.parts) <= 3, f"Vượt quá độ sâu 2 cấp dưới app/ (Rule A5): {rel}"
        assert py_file.name not in FORBIDDEN_FILENAMES, f"Tên file bị cấm (Rule A4): {py_file}"

        source = py_file.read_text(encoding="utf-8")
        lines = source.splitlines()

        if py_file in FACADE_FILES:
            limit = FACADE_FILES[py_file]
            assert len(lines) <= limit, f"Facade {py_file} có {len(lines)} dòng (> {limit}, Rule A2)"
        elif py_file.parent.name == "api":
            assert len(lines) <= MAX_API_LINES, f"API Adapter {py_file} có {len(lines)} dòng (> {MAX_API_LINES}, Rule A2)"
        elif py_file.parent.name.endswith("_atoms"):
            assert len(lines) <= MAX_ATOM_LINES, f"Atom {py_file} có {len(lines)} dòng (> {MAX_ATOM_LINES}, Rule A1)"
            head = "\n".join(lines[:4])
            assert "[ATOM]" in head and "CLI:" in head and "Tool:" in head and "Tx:" in head, (
                f"Thiếu header 3 dòng [ATOM]/CLI:/Tool:/Tx: ở {py_file} (Rule A6)"
            )
            tx_match = re.search(r"Tx:\s*(owner|participant|none)", head)
            assert tx_match is not None, f"Header Tx: không hợp lệ ở {py_file}"
            tx_role = tx_match.group(1)
            tree = ast.parse(source)
            if tx_role != "owner":
                for node in ast.walk(tree):
                    if (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("commit", "rollback")
                    ):
                        raise AssertionError(f"Atom {py_file} (Tx: {tx_role}) cấm gọi .{node.func.attr}() (Rule A3)")

            if py_file.parent.name == "cli_atoms":
                tool_match = re.search(r"Tool:\s*([^\n|]+)", head)
                if tool_match:
                    for item in tool_match.group(1).split(","):
                        name = item.strip()
                        if name and name != "none":
                            declared_cli_tools.add(name)

        layer_key = py_file.parent.name if py_file.parent.name == "db_atoms" else rel.parts[0]
        banned_prefixes = FORBIDDEN_IMPORTS.get(layer_key, ())
        if banned_prefixes:
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods = [node.module]
                else:
                    mods = []
                for mod in mods:
                    assert not mod.startswith(banned_prefixes), (
                        f"Import ngược tầng DAG (Rule A5) ở {py_file}: {mod}"
                    )

    cli_atoms_dir = APP_DIR / "cli" / "cli_atoms"
    if cli_atoms_dir.exists():
        skill_tools = set(re.findall(r"^\|\s*`([a-z_]+)`\s*\|", SKILL_MD.read_text(encoding="utf-8"), re.M))
        missing_cli = sorted(skill_tools - declared_cli_tools)
        assert not missing_cli, f"Tool trong SKILL.md thiếu lệnh CLI trong cli_atoms (Rule A7): {missing_cli}"
