"""Architecture Guard enforcing Greenfield rules B1-B10 for nh-router v0.3.0."""
from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
APP_DIR = ROOT_DIR / "app"
ATOMS_DIR = APP_DIR / "atoms"
TESTS_ATOMS_DIR = ROOT_DIR / "tests" / "atoms"
SKILL_MD = ROOT_DIR / "skills" / "routing-studio-agent" / "SKILL.md"

LAYERS = (
    "L0_foundation",
    "L1_persistence",
    "L2_domain",
    "L3_protocol_bridge",
    "L4a_cli",
    "L4b_http",
)
LAYER_INDEX = {
    "L0_foundation": 0,
    "L1_persistence": 1,
    "L2_domain": 2,
    "L3_protocol_bridge": 3,
    "L4a_cli": 4,
    "L4b_http": 5,
}
FORBIDDEN_FILENAMES = frozenset(
    {
        "utils.py",
        "helpers.py",
        "common.py",
        "misc.py",
        "base.py",
        "service.py",
        "manager.py",
        "handlers.py",
        "models.py",
        "schemas.py",
        "tools.py",
        "core.py",
    }
)
LEGACY_DIRS = ("adapters", "api", "core", "db")
ALLOWED_ATOM_FILES = frozenset({"ATOM.md", "__init__.py", "atom.py"})
ALLOWED_STATUSES = frozenset({"SPECIFIED", "TEST_RED", "IMPLEMENTED", "TEST_GREEN", "APPROVED"})
EXPECTED_22_TOOLS = frozenset(
    {
        "get_route_state",
        "list_catalog",
        "get_leg_stats",
        "create_draft",
        "create_template",
        "clone_template",
        "rename_template",
        "reorder_templates",
        "delete_template",
        "assign_template",
        "stage_client_changes",
        "add_leg",
        "remove_leg",
        "move_leg",
        "set_attribute",
        "set_error_script",
        "discard_draft",
        "validate",
        "simulate",
        "diff",
        "commit",
        "undo_version",
    }
)

_RE_LINE1 = re.compile(r'^"""\[ATOM\]\s+(?P<layer>L\d[a-z_]*)/(?P<atom>[a-z0-9_]+)\s+[—-]\s+\S+')
_RE_LINE2 = re.compile(
    r"^Layer:\s+(L0_foundation|L1_persistence|L2_domain|L3_protocol_bridge|L4a_cli|L4b_http)\s*$"
)
_RE_LINE3 = re.compile(r"^CLI:\s+.+\|\s*Tool:\s+.+$")
_RE_LINE4 = re.compile(r"^Tx:\s+(?P<tx>owner|participant|none)\s*\|\s*Inputs:\s+.+->\s+.+$")


def _iter_atom_folders() -> list[tuple[str, str, Path]]:
    found: list[tuple[str, str, Path]] = []
    for layer in LAYERS:
        layer_dir = ATOMS_DIR / layer
        if not layer_dir.is_dir():
            continue
        for child in sorted(layer_dir.iterdir()):
            if child.name == "__pycache__" or not child.is_dir():
                continue
            found.append((layer, child.name, child))
    return found


def _iter_app_py_files() -> list[Path]:
    return sorted(
        p for p in APP_DIR.rglob("*.py") if "__pycache__" not in p.parts
    )


def _file_to_module(py_file: Path) -> str:
    rel = py_file.relative_to(ROOT_DIR).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve_import_targets(py_file: Path, tree: ast.Module) -> set[str]:
    targets: set[str] = set()
    mod_name = _file_to_module(py_file)
    is_pkg = py_file.name == "__init__.py"
    pkg_parts = mod_name.split(".") if is_pkg else mod_name.split(".")[:-1]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level > 0:
                trim = node.level - 1
                anchor = pkg_parts if trim == 0 else pkg_parts[:-trim] if trim < len(pkg_parts) else []
                resolved_base = ".".join([*anchor, *(base.split(".") if base else [])])
            else:
                resolved_base = base
            if resolved_base:
                targets.add(resolved_base)
            for alias in node.names:
                if alias.name != "*" and resolved_base:
                    targets.add(f"{resolved_base}.{alias.name}")
        elif isinstance(node, ast.Call):
            fn = node.func
            is_dyn = (
                (isinstance(fn, ast.Name) and fn.id in {"__import__", "import_module"})
                or (isinstance(fn, ast.Attribute) and fn.attr in {"import_module", "__import__"})
            )
            if is_dyn:
                arg0 = node.args[0] if node.args else next((kw.value for kw in node.keywords if kw.arg == "name"), None)
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    targets.add(arg0.value)
    return targets


def _allowed_app_prefixes_for(py_file: Path) -> tuple[set[str], set[str]]:
    rel = py_file.relative_to(APP_DIR)
    parts = rel.parts
    if parts == ("__init__.py",):
        return (set(), {"app.atoms", "app.main", "app.cli", "app.config"})
    if parts == ("config.py",):
        return ({"app.config"}, {"app.atoms", "app.main", "app.cli"})
    if parts == ("main.py",):
        return (
            {
                "app.config",
                "app.main",
                "app.atoms.L0_foundation",
                "app.atoms.L1_persistence",
                "app.atoms.L2_domain",
                "app.atoms.L3_protocol_bridge",
                "app.atoms.L4b_http",
            },
            {"app.atoms.L4a_cli", "app.cli"},
        )
    if parts[0] == "cli":
        return (
            {"app.config", "app.cli", "app.atoms.L4a_cli"},
            {"app.atoms.L4b_http", "app.main"},
        )
    if parts[0] == "atoms":
        if len(parts) == 2 and parts[1] == "__init__.py":
            return ({"app.config"}, {"app.main", "app.cli"})
        layer = parts[1]
        if layer == "L0_foundation":
            return ({"app.config", "app.atoms.L0_foundation"}, {"app.main", "app.cli"})
        if layer == "L1_persistence":
            return (
                {"app.config", "app.atoms.L0_foundation", "app.atoms.L1_persistence"},
                {"app.main", "app.cli"},
            )
        if layer == "L2_domain":
            return (
                {
                    "app.config",
                    "app.atoms.L0_foundation",
                    "app.atoms.L1_persistence",
                    "app.atoms.L2_domain",
                },
                {"app.main", "app.cli"},
            )
        if layer == "L3_protocol_bridge":
            return (
                {
                    "app.config",
                    "app.atoms.L0_foundation",
                    "app.atoms.L1_persistence",
                    "app.atoms.L2_domain",
                    "app.atoms.L3_protocol_bridge",
                },
                {"app.main", "app.cli"},
            )
        if layer == "L4a_cli":
            return (
                {
                    "app.config",
                    "app.atoms.L0_foundation",
                    "app.atoms.L1_persistence",
                    "app.atoms.L2_domain",
                    "app.atoms.L3_protocol_bridge",
                    "app.atoms.L4a_cli",
                },
                {"app.atoms.L4b_http", "app.main"},
            )
        if layer == "L4b_http":
            return (
                {
                    "app.config",
                    "app.atoms.L0_foundation",
                    "app.atoms.L1_persistence",
                    "app.atoms.L2_domain",
                    "app.atoms.L3_protocol_bridge",
                    "app.atoms.L4b_http",
                },
                {"app.atoms.L4a_cli", "app.cli", "app.main"},
            )
    raise AssertionError(f"Unexpected Python file outside allowed greenfield layout: {py_file}")


def _matches_prefix(target: str, prefix: str) -> bool:
    return target == prefix or target.startswith(prefix + ".")


def _check_anti_packing(
    layer: str,
    atom_name: str,
    py_file: Path,
    src: str,
    tree: ast.Module,
    *,
    min_line_for_width: int,
    violations: list[str],
) -> None:
    rel_name = f"{layer}/{atom_name}/{py_file.name}"
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.OP and tok.string == ";":
            violations.append(f"{rel_name}:{tok.start[0]}: semicolon statement-packing ';' forbidden (B1)")

    compound_types = (
        ast.FunctionDef,
        ast.AsyncFunctionDef,
        ast.ClassDef,
        ast.If,
        ast.For,
        ast.AsyncFor,
        ast.While,
        ast.With,
        ast.AsyncWith,
        ast.Try,
        ast.ExceptHandler,
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Lambda):
            violations.append(f"{rel_name}:{node.lineno}: IIFE lambda call forbidden (B1)")
        if isinstance(node, compound_types) and node.body and node.body[0].lineno == node.lineno:
            violations.append(f"{rel_name}:{node.lineno}: single-line compound suite forbidden (B1)")

    for lineno, line in enumerate(src.splitlines(), start=1):
        if lineno >= min_line_for_width and len(line) > 140:
            violations.append(f"{rel_name}:{lineno}: line length {len(line)} > 140 cols (B1)")


def test_b1_b2_b3_atom_structure_limits_and_headers() -> None:
    """Enforce B1 line limits, B2 3-file folder structure, and B3 4-line [ATOM] headers."""
    assert (ATOMS_DIR / "__init__.py").is_file(), "Missing app/atoms/__init__.py"
    atom_top_entries = {p.name for p in ATOMS_DIR.iterdir() if p.name != "__pycache__"}
    assert atom_top_entries <= {"__init__.py", *LAYERS}, f"Unexpected entries in app/atoms: {atom_top_entries}"

    for layer in LAYERS:
        layer_dir = ATOMS_DIR / layer
        assert (layer_dir / "__init__.py").is_file(), f"Missing {layer}/__init__.py"
        for entry in layer_dir.iterdir():
            if entry.name in {"__init__.py", "__pycache__"}:
                continue
            assert entry.is_dir(), f"Stray file inside layer dir {layer}: {entry.name}"

    violations: list[str] = []
    for layer, atom_name, folder in _iter_atom_folders():
        entries = {p.name for p in folder.iterdir() if p.name != "__pycache__"}
        if entries != ALLOWED_ATOM_FILES:
            violations.append(f"{layer}/{atom_name}: expected {sorted(ALLOWED_ATOM_FILES)}, got {sorted(entries)}")
            continue

        init_file = folder / "__init__.py"
        init_src = init_file.read_text(encoding="utf-8")
        init_tree = ast.parse(init_src, filename=str(init_file))
        has_all = False
        for idx, stmt in enumerate(init_tree.body):
            if (
                idx == 0
                and isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            ):
                continue
            if isinstance(stmt, ast.Import):
                continue
            if isinstance(stmt, ast.ImportFrom):
                if any(a.name == "*" for a in stmt.names):
                    violations.append(f"{layer}/{atom_name}/__init__.py: wildcard import '*' forbidden (B2)")
                continue
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "__all__"
            ):
                if isinstance(stmt.value, (ast.List, ast.Tuple)) and all(
                    isinstance(elt, ast.Constant) and isinstance(elt.value, str) for elt in stmt.value.elts
                ):
                    has_all = True
                else:
                    violations.append(
                        f"{layer}/{atom_name}/__init__.py:{stmt.lineno}: __all__ must be a literal list/tuple of strings (B2)"
                    )
                continue
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.target.id == "__all__":
                if (
                    stmt.value is not None
                    and isinstance(stmt.value, (ast.List, ast.Tuple))
                    and all(isinstance(elt, ast.Constant) and isinstance(elt.value, str) for elt in stmt.value.elts)
                ):
                    has_all = True
                else:
                    violations.append(
                        f"{layer}/{atom_name}/__init__.py:{stmt.lineno}: __all__ must be a literal list/tuple of strings (B2)"
                    )
                continue
            violations.append(
                f"{layer}/{atom_name}/__init__.py:{stmt.lineno}: only optional docstring, imports, and __all__ allowed (B1/B2)"
            )
        if not has_all:
            violations.append(f"{layer}/{atom_name}/__init__.py: missing explicit __all__ (B2)")
        _check_anti_packing(
            layer,
            atom_name,
            init_file,
            init_src,
            init_tree,
            min_line_for_width=1,
            violations=violations,
        )

        atom_file = folder / "atom.py"
        atom_src = atom_file.read_text(encoding="utf-8")
        lines = atom_src.splitlines()
        max_lines = 120 if layer == "L4b_http" else 250
        if len(lines) > max_lines:
            violations.append(f"{layer}/{atom_name}/atom.py: {len(lines)} lines > {max_lines} (B1)")

        tree = ast.parse(atom_src, filename=str(atom_file))
        _check_anti_packing(
            layer,
            atom_name,
            atom_file,
            atom_src,
            tree,
            min_line_for_width=5,
            violations=violations,
        )
        if not ast.get_docstring(tree):
            violations.append(f"{layer}/{atom_name}/atom.py: missing module docstring (B3)")
        if len(lines) < 4:
            violations.append(f"{layer}/{atom_name}/atom.py: fewer than 4 header lines (B3)")
            continue

        m1 = _RE_LINE1.match(lines[0])
        m2 = _RE_LINE2.match(lines[1])
        m3 = _RE_LINE3.match(lines[2])
        m4 = _RE_LINE4.match(lines[3])
        if not (m1 and m1.group("layer") == layer and m1.group("atom") == atom_name):
            violations.append(f"{layer}/{atom_name}/atom.py line 1 invalid [ATOM] header: {lines[0]!r}")
        if not (m2 and m2.group(1) == layer):
            violations.append(f"{layer}/{atom_name}/atom.py line 2 invalid Layer header: {lines[1]!r}")
        if not m3:
            violations.append(f"{layer}/{atom_name}/atom.py line 3 invalid CLI|Tool header: {lines[2]!r}")
        if not m4:
            violations.append(f"{layer}/{atom_name}/atom.py line 4 invalid Tx|Inputs header: {lines[3]!r}")

    assert not violations, "B1/B2/B3 violations:\n" + "\n".join(violations)


def test_b4_one_way_dag_and_no_http_sql() -> None:
    """Enforce B4 one-way 6-layer DAG (plus intra-layer acyclicity) and ban sqlite3 in L4b_http."""
    violations: list[str] = []
    py_files = _iter_app_py_files()
    assert py_files, "Expected at least Phase 0 skeleton Python files under app/"
    intra_edges: dict[str, dict[str, set[str]]] = {layer: {} for layer in LAYERS}

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        targets = _resolve_import_targets(py_file, tree)
        allowed_prefixes, forbidden_prefixes = _allowed_app_prefixes_for(py_file)
        rel = py_file.relative_to(ROOT_DIR).as_posix()
        rel_parts = py_file.relative_to(APP_DIR).parts
        src_layer = rel_parts[1] if len(rel_parts) >= 4 and rel_parts[0] == "atoms" and rel_parts[1] in LAYERS else None
        src_atom = rel_parts[2] if src_layer is not None else None
        if src_layer is not None and src_atom is not None:
            intra_edges[src_layer].setdefault(src_atom, set())

        for target in sorted(targets):
            if "L4b_http" in py_file.parts and _matches_prefix(target, "sqlite3"):
                violations.append(f"{rel}: L4b_http must not import sqlite3 (B1/B4)")
            if not _matches_prefix(target, "app"):
                continue
            if any(_matches_prefix(target, fp) for fp in forbidden_prefixes):
                violations.append(f"{rel}: forbidden import '{target}' (B4)")
                continue
            if target == "app":
                continue
            if target == "app.atoms" and rel_parts in {
                ("atoms", "__init__.py"),
                ("cli", "__main__.py"),
                ("main.py",),
            }:
                continue
            if not any(_matches_prefix(target, ap) for ap in allowed_prefixes):
                violations.append(f"{rel}: upward/cross-layer import '{target}' not in {sorted(allowed_prefixes)} (B4)")
                continue
            if src_layer is not None and src_atom is not None:
                layer_prefix = f"app.atoms.{src_layer}."
                if target.startswith(layer_prefix):
                    dst_atom = target[len(layer_prefix) :].split(".", 1)[0]
                    if dst_atom and dst_atom != src_atom:
                        intra_edges[src_layer][src_atom].add(dst_atom)

    for layer in LAYERS:
        graph = intra_edges[layer]
        color: dict[str, int] = {}
        stack: list[str] = []

        def _dfs_cycle(node: str) -> None:
            color[node] = 1
            stack.append(node)
            for nxt in sorted(graph.get(node, ())):
                nxt_color = color.get(nxt, 0)
                if nxt_color == 1:
                    cycle_start = stack.index(nxt)
                    cycle_path = " -> ".join([*stack[cycle_start:], nxt])
                    violations.append(f"{layer}: intra-layer import cycle detected: {cycle_path} (B4)")
                elif nxt_color == 0:
                    _dfs_cycle(nxt)
            stack.pop()
            color[node] = 2

        for atom_node in sorted(graph):
            if color.get(atom_node, 0) == 0:
                _dfs_cycle(atom_node)

    assert not violations, "B4 DAG violations:\n" + "\n".join(violations)


def test_b5_no_forbidden_filenames() -> None:
    """Enforce B5 ban on ambiguous filenames and verify legacy backend dirs are gone."""
    for legacy in LEGACY_DIRS:
        assert not (APP_DIR / legacy).exists(), f"Legacy directory still exists: app/{legacy}"
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "data/nh_router.db"], cwd=ROOT_DIR, capture_output=True, check=False,
    ).returncode == 0
    assert not tracked, "Legacy data/nh_router.db must not be tracked by git"

    bad = [
        p.relative_to(ROOT_DIR).as_posix()
        for p in _iter_app_py_files()
        if p.name in FORBIDDEN_FILENAMES
    ]
    assert not bad, f"B5 forbidden filenames found: {bad}"


def test_b6_explicit_transaction_boundary() -> None:
    """Enforce B6: explicit transaction boundaries across atom.py and __init__.py."""
    violations: list[str] = []
    for layer, atom_name, folder in _iter_atom_folders():
        atom_file = folder / "atom.py"
        if not atom_file.is_file():
            continue
        lines = atom_file.read_text(encoding="utf-8").splitlines()
        if len(lines) < 4:
            continue
        m4 = _RE_LINE4.match(lines[3])
        if not m4:
            continue
        tx_role = m4.group("tx")

        is_repo = layer == "L1_persistence" and atom_name.startswith("repo_")
        no_db_write_layer = layer in {"L0_foundation", "L4b_http"}

        if is_repo and tx_role != "participant":
            violations.append(f"{layer}/{atom_name}: repo_* must declare Tx: participant, got {tx_role!r}")
        if no_db_write_layer and tx_role == "owner":
            violations.append(f"{layer}/{atom_name}: {layer} must not declare Tx: owner (B6)")

        for py_path in (atom_file, folder / "__init__.py"):
            if not py_path.is_file():
                continue
            tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
            sqlite_connect_imported = any(
                isinstance(n, ast.ImportFrom)
                and n.module == "sqlite3"
                and any(a.name == "connect" for a in n.names)
                for n in ast.walk(tree)
            )
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if isinstance(node.func, ast.Attribute):
                    if (tx_role != "owner" or no_db_write_layer) and node.func.attr in {"commit", "rollback"}:
                        violations.append(
                            f"{layer}/{atom_name}/{py_path.name}:{node.lineno}: Tx={tx_role} ({layer}) cannot call .{node.func.attr}() (B6)"
                        )
                    if (is_repo or no_db_write_layer) and node.func.attr == "executescript":
                        violations.append(
                            f"{layer}/{atom_name}/{py_path.name}:{node.lineno}: {layer}/{atom_name} must not call .executescript() (B6)"
                        )
                    if (
                        (is_repo or no_db_write_layer)
                        and node.func.attr == "connect"
                        and isinstance(node.func.value, ast.Name)
                        and node.func.value.id == "sqlite3"
                    ):
                        violations.append(
                            f"{layer}/{atom_name}/{py_path.name}:{node.lineno}: {layer}/{atom_name} must not call sqlite3.connect() (B6)"
                        )
                elif (
                    (is_repo or no_db_write_layer)
                    and sqlite_connect_imported
                    and isinstance(node.func, ast.Name)
                    and node.func.id == "connect"
                ):
                    violations.append(
                        f"{layer}/{atom_name}/{py_path.name}:{node.lineno}: {layer}/{atom_name} must not call sqlite3.connect() (B6)"
                    )

    assert not violations, "B6 transaction boundary violations:\n" + "\n".join(violations)


def test_b7_skill_tool_cli_parity() -> None:
    """Enforce B7: SKILL.md defines exact 22 tools, and cli_routing_draft maps all 22 once created."""
    skill_text = SKILL_MD.read_text(encoding="utf-8")
    parsed_tools = re.findall(r"^\|\s*`([a-z_]+)`\s*\|", skill_text, flags=re.MULTILINE)
    assert len(parsed_tools) == 22, f"Expected 22 tools in SKILL.md, got {len(parsed_tools)}: {parsed_tools}"
    assert set(parsed_tools) == EXPECTED_22_TOOLS

    cli_draft_dir = ATOMS_DIR / "L4a_cli" / "cli_routing_draft"
    cli_logs_dir = ATOMS_DIR / "L4a_cli" / "cli_logs_ask"
    l4b_atoms = [f for layer, _, f in _iter_atom_folders() if layer == "L4b_http"]
    phase_4a_parity_active = (
        cli_draft_dir.exists()
        or cli_logs_dir.exists()
        or bool(l4b_atoms)
        or (APP_DIR / "main.py").is_file()
    )
    if phase_4a_parity_active:
        atom_py = cli_draft_dir / "atom.py"
        assert atom_py.is_file(), "B7 parity active: missing app/atoms/L4a_cli/cli_routing_draft/atom.py"
        tree = ast.parse(atom_py.read_text(encoding="utf-8"), filename=str(atom_py))
        body_nodes = tree.body
        if (
            body_nodes
            and isinstance(body_nodes[0], ast.Expr)
            and isinstance(body_nodes[0].value, ast.Constant)
            and isinstance(body_nodes[0].value.value, str)
        ):
            body_nodes = body_nodes[1:]
        code_strings: set[str] = set()
        for stmt in body_nodes:
            for node in ast.walk(stmt):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    code_strings.add(node.value)
        missing = sorted(EXPECTED_22_TOOLS - code_strings)
        assert not missing, f"B7 cli_routing_draft/atom.py missing tool IDs in executable code: {missing}"


def test_b8_no_monkeypatch_empty_tests_or_skip_abuse() -> None:
    """Enforce B8: ban setattr class monkeypatching in app/atoms and empty/skipped tests in tests/atoms."""
    violations: list[str] = []

    for py_file in _iter_app_py_files():
        if "atoms" not in py_file.parts:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        rel = py_file.relative_to(ROOT_DIR).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and (
                (isinstance(node.func, ast.Name) and node.func.id == "setattr")
                or (isinstance(node.func, ast.Attribute) and node.func.attr == "setattr")
            ):
                violations.append(f"{rel}:{node.lineno}: setattr() forbidden in app/atoms (B8)")
        for stmt in ast.walk(tree):
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, (ast.Lambda, ast.Name, ast.Call, ast.Attribute)):
                for target in stmt.targets:
                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id[:1].isupper():
                        violations.append(
                            f"{rel}:{stmt.lineno}: class monkeypatch {target.value.id}.{target.attr} forbidden (B8)"
                        )

    test_files = sorted(TESTS_ATOMS_DIR.glob("test_*.py"))
    assert test_files, "Expected at least tests/atoms/test_arch_guard.py"

    for tf in test_files:
        tree = ast.parse(tf.read_text(encoding="utf-8"), filename=str(tf))
        rel = tf.relative_to(ROOT_DIR).as_posix()
        test_funcs = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
        ]
        if not test_funcs:
            violations.append(f"{rel}: contains 0 test_* functions (exit code 5 ban)")
            continue

        imported_pytest_skips: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "pytest":
                for alias in node.names:
                    if alias.name in {"skip", "xfail", "importorskip"}:
                        imported_pytest_skips.add(alias.asname or alias.name)
            if isinstance(node, ast.Call):
                if (
                    isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "pytest"
                    and node.func.attr in {"skip", "xfail", "importorskip"}
                ):
                    violations.append(f"{rel}:{node.lineno}: pytest.{node.func.attr}() forbidden (B8)")
                elif isinstance(node.func, ast.Name) and node.func.id in imported_pytest_skips:
                    violations.append(f"{rel}:{node.lineno}: {node.func.id}() from pytest forbidden (B8)")
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                fn = node.exc.func
                if (isinstance(fn, ast.Attribute) and fn.attr == "SkipTest") or (
                    isinstance(fn, ast.Name) and fn.id == "SkipTest"
                ):
                    violations.append(f"{rel}:{node.lineno}: SkipTest forbidden (B8)")

        for fn in test_funcs:
            for dec in fn.decorator_list:
                dec_src = ast.unparse(dec)
                if any(marker in dec_src for marker in ("mark.skip", "mark.xfail", "unittest.skip", "expectedFailure")):
                    violations.append(f"{rel}:{fn.lineno}: skip/xfail decorator on {fn.name} forbidden (B8)")
            stmts = list(fn.body)
            if (
                stmts
                and isinstance(stmts[0], ast.Expr)
                and isinstance(stmts[0].value, ast.Constant)
                and isinstance(stmts[0].value.value, str)
            ):
                stmts = stmts[1:]
            if not stmts or all(
                isinstance(s, ast.Pass)
                or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis)
                for s in stmts
            ):
                violations.append(f"{rel}:{fn.lineno}: empty stub test {fn.name} (B8)")
                continue

            has_assert = any(isinstance(n, ast.Assert) for n in ast.walk(fn))
            has_pytest_verify = any(
                isinstance(n, ast.Call)
                and (
                    (
                        isinstance(n.func, ast.Attribute)
                        and isinstance(n.func.value, ast.Name)
                        and n.func.value.id == "pytest"
                        and n.func.attr in {"raises", "warns", "fail"}
                    )
                    or (isinstance(n.func, ast.Name) and n.func.id.startswith(("assert", "_assert")))
                    or (isinstance(n.func, ast.Attribute) and n.func.attr.startswith("assert"))
                )
                for n in ast.walk(fn)
            )
            if not (has_assert or has_pytest_verify):
                violations.append(f"{rel}:{fn.lineno}: test {fn.name} has no assertion or pytest.raises (B8)")

    assert not violations, "B8 anti-cheat violations:\n" + "\n".join(violations)


def test_b9_atom_md_approved_contract() -> None:
    """Enforce B9: APPROVED ATOM.md must link to a real passing test file with verified date and counts."""
    violations: list[str] = []
    for layer, atom_name, folder in _iter_atom_folders():
        atom_md = folder / "ATOM.md"
        if not atom_md.is_file():
            continue
        text = atom_md.read_text(encoding="utf-8")
        m_status = re.search(r"^Status:\s*(\S+)", text, re.MULTILINE)
        if not m_status:
            violations.append(f"{layer}/{atom_name}/ATOM.md: missing Status:")
            continue
        status = m_status.group(1)
        if status not in ALLOWED_STATUSES:
            violations.append(f"{layer}/{atom_name}/ATOM.md: invalid Status {status!r}")
            continue
        if status != "APPROVED":
            continue

        layer_code = layer.split("_", 1)[0]
        expected_rel = f"tests/atoms/test_{layer_code}_{atom_name}.py"
        m_test = re.search(r"^Test File:\s*(\S+)", text, re.MULTILINE)
        if not m_test or m_test.group(1) != expected_rel:
            violations.append(f"{layer}/{atom_name}/ATOM.md: Test File must be {expected_rel!r}")
            continue
        test_path = ROOT_DIR / expected_rel
        if not test_path.is_file():
            violations.append(f"{layer}/{atom_name}/ATOM.md: missing test file {expected_rel}")
            continue

        m_ver = re.search(r"^Verified At:\s*(.+)$", text, re.MULTILINE)
        ver_val = m_ver.group(1).strip() if m_ver else ""
        if not re.search(r"\d{4}-\d{2}-\d{2}", ver_val) or "pending" in ver_val.lower() or "tbd" in ver_val.lower():
            violations.append(f"{layer}/{atom_name}/ATOM.md: invalid Verified At {ver_val!r}")

        m_passed = re.search(r"Passed:\s*`?(\d+)/(\d+)`?", text)
        if not m_passed:
            violations.append(f"{layer}/{atom_name}/ATOM.md: missing Passed: M/N")
            continue
        passed_n, total_n = int(m_passed.group(1)), int(m_passed.group(2))
        if passed_n <= 0 or passed_n != total_n:
            violations.append(f"{layer}/{atom_name}/ATOM.md: invalid Passed count {passed_n}/{total_n}")

        t_tree = ast.parse(test_path.read_text(encoding="utf-8"), filename=str(test_path))
        t_funcs = [
            n for n in ast.walk(t_tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
        ]
        if not t_funcs or passed_n < len(t_funcs):
            violations.append(
                f"{layer}/{atom_name}/ATOM.md: Passed={passed_n} < {len(t_funcs)} tests in {expected_rel}"
            )

    assert not violations, "B9 ATOM.md APPROVED violations:\n" + "\n".join(violations)


def test_b10_ui_untouched() -> None:
    """Enforce B10: ui/ must have zero tracked or untracked modifications."""
    diff_res = subprocess.run(
        ["git", "-C", str(ROOT_DIR), "diff", "--name-only", "ui/"],
        capture_output=True,
        text=True,
        check=False,
    )
    status_res = subprocess.run(
        ["git", "-C", str(ROOT_DIR), "status", "--porcelain", "ui/"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert diff_res.returncode == 0, f"git diff failed: {diff_res.stderr}"
    assert status_res.returncode == 0, f"git status failed: {status_res.stderr}"
    assert diff_res.stdout.strip() == "", f"B10 violation — modified tracked files in ui/:\n{diff_res.stdout}"
    assert status_res.stdout.strip() == "", f"B10 violation — dirty/untracked files in ui/:\n{status_res.stdout}"


def _build_synthetic_app_tree(tmp_path: Path) -> dict[str, Path]:
    app_dir = tmp_path / "app"
    atoms_dir = app_dir / "atoms"
    tests_atoms_dir = tmp_path / "tests" / "atoms"
    tests_atoms_dir.mkdir(parents=True)
    (app_dir / "__init__.py").parent.mkdir(parents=True, exist_ok=True)
    (app_dir / "__init__.py").write_text('__version__ = "0.3.0"\n', encoding="utf-8")
    (app_dir / "config.py").write_text("import app\nSETTINGS = {}\n", encoding="utf-8")
    (app_dir / "cli").mkdir()
    (app_dir / "cli" / "__init__.py").write_text("", encoding="utf-8")
    (app_dir / "cli" / "__main__.py").write_text(
        "from app.atoms import L4a_cli\nfrom app.atoms.L4a_cli.a_l4a import fn\n",
        encoding="utf-8",
    )
    (app_dir / "main.py").write_text(
        "from app.config import SETTINGS\nfrom app.atoms.L4b_http.a_l4b import fn\n",
        encoding="utf-8",
    )
    (atoms_dir).mkdir()
    (atoms_dir / "__init__.py").write_text("", encoding="utf-8")

    atom_specs = {
        "L0_foundation": (
            "a_l0",
            "none",
            "import app\nfrom app.config import SETTINGS\n\n\ndef fn():\n    return 1\n",
        ),
        "L1_persistence": (
            "a_l1",
            "participant",
            "from app.config import SETTINGS\nfrom app.atoms.L0_foundation.a_l0 import fn as l0\n\n\ndef fn():\n    return l0()\n",
        ),
        "L2_domain": (
            "a_l2",
            "none",
            "from app.atoms.L0_foundation.a_l0 import fn as l0\n"
            "from app.atoms.L1_persistence.a_l1 import fn as l1\n\n\n"
            "def fn():\n    return l0() + l1()\n",
        ),
        "L3_protocol_bridge": (
            "a_l3",
            "none",
            "from app.atoms.L2_domain.a_l2 import fn as l2\n\n\ndef fn():\n    return l2()\n",
        ),
        "L4a_cli": (
            "a_l4a",
            "none",
            'from app.atoms.L3_protocol_bridge.a_l3 import fn as l3\nimport uvicorn\n\n\ndef serve():\n    uvicorn.run("app.main:app")\n',
        ),
        "L4b_http": (
            "a_l4b",
            "none",
            "from app.atoms.L3_protocol_bridge.a_l3 import fn as l3\n\n\ndef fn():\n    return l3()\n",
        ),
    }
    atom_files: dict[str, Path] = {}
    for layer, (atom_name, tx, body) in atom_specs.items():
        layer_dir = atoms_dir / layer
        layer_dir.mkdir()
        (layer_dir / "__init__.py").write_text("", encoding="utf-8")
        folder = layer_dir / atom_name
        folder.mkdir()
        (folder / "ATOM.md").write_text("Status: SPECIFIED\n", encoding="utf-8")
        (folder / "__init__.py").write_text("from .atom import fn\n__all__ = ['fn']\n", encoding="utf-8")
        hdr = (
            f'"""[ATOM] {layer}/{atom_name} — synthetic probe\n'
            f"Layer: {layer}\n"
            f"CLI: none | Tool: none\n"
            f"Tx: {tx} | Inputs: None -> Outputs: int\n"
            '"""\n'
        )
        atom_py = folder / "atom.py"
        atom_py.write_text(hdr + body, encoding="utf-8")
        atom_files[layer] = atom_py

    (tests_atoms_dir / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
    return atom_files


def _patch_guard_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mod = sys.modules[__name__]
    monkeypatch.setattr(mod, "ROOT_DIR", tmp_path)
    monkeypatch.setattr(mod, "APP_DIR", tmp_path / "app")
    monkeypatch.setattr(mod, "ATOMS_DIR", tmp_path / "app" / "atoms")
    monkeypatch.setattr(mod, "TESTS_ATOMS_DIR", tmp_path / "tests" / "atoms")


def test_b4_rejects_all_upward_and_cross_layer_imports(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative-case guard test: B4 must reject all upward, cross-layer, dynamic, app.main, and L4b sqlite3 imports."""
    atom_files = _build_synthetic_app_tree(tmp_path)
    _patch_guard_paths(monkeypatch, tmp_path)

    # Baseline valid downward imports + app.config + bare import app must pass
    test_b4_one_way_dag_and_no_http_sql()

    allowed_l0, _ = _allowed_app_prefixes_for(atom_files["L0_foundation"])
    assert "app" not in allowed_l0
    assert not any(_matches_prefix("app.atoms.L1_persistence.sqlite_tx", ap) for ap in allowed_l0)

    layer_targets = {
        "L1_persistence": "from app.atoms.L1_persistence.a_l1 import fn",
        "L2_domain": "from app.atoms.L2_domain.a_l2 import fn",
        "L3_protocol_bridge": "from app.atoms.L3_protocol_bridge.a_l3 import fn",
        "L4a_cli": "from app.atoms.L4a_cli.a_l4a import fn",
        "L4b_http": "from app.atoms.L4b_http.a_l4b import fn",
    }
    bad_cases: list[tuple[str, str]] = [
        ("L0_foundation", layer_targets["L1_persistence"]),
        ("L0_foundation", layer_targets["L2_domain"]),
        ("L0_foundation", layer_targets["L3_protocol_bridge"]),
        ("L0_foundation", layer_targets["L4a_cli"]),
        ("L0_foundation", layer_targets["L4b_http"]),
        ("L1_persistence", layer_targets["L2_domain"]),
        ("L1_persistence", layer_targets["L3_protocol_bridge"]),
        ("L1_persistence", layer_targets["L4a_cli"]),
        ("L1_persistence", layer_targets["L4b_http"]),
        ("L2_domain", layer_targets["L3_protocol_bridge"]),
        ("L2_domain", layer_targets["L4a_cli"]),
        ("L2_domain", layer_targets["L4b_http"]),
        ("L3_protocol_bridge", layer_targets["L4a_cli"]),
        ("L3_protocol_bridge", layer_targets["L4b_http"]),
        ("L4a_cli", layer_targets["L4b_http"]),
        ("L4b_http", layer_targets["L4a_cli"]),
        ("L0_foundation", '__import__("app.atoms.L1_persistence.a_l1")'),
        ("L0_foundation", "import app.atoms"),
        ("L0_foundation", "from app import main"),
        ("L4b_http", "import sqlite3"),
    ]
    for src_layer, bad_stmt in bad_cases:
        target_file = atom_files[src_layer]
        original = target_file.read_text(encoding="utf-8")
        try:
            target_file.write_text(original + bad_stmt + "\n", encoding="utf-8")
            with pytest.raises(AssertionError):
                test_b4_one_way_dag_and_no_http_sql()
        finally:
            target_file.write_text(original, encoding="utf-8")


def test_b1_b6_b8_hardening_rejects_bypasses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Negative-case guard test: __init__.py B1/B6 bypasses, L0/L4b Tx violations, and B8 edge cases fail."""
    atom_files = _build_synthetic_app_tree(tmp_path)
    _patch_guard_paths(monkeypatch, tmp_path)

    # 1. B1/B2 bypass via def/call inside atom __init__.py
    l0_init = atom_files["L0_foundation"].parent / "__init__.py"
    orig_l0_init = l0_init.read_text(encoding="utf-8")
    try:
        l0_init.write_text(orig_l0_init + "def hidden_logic():\n    return 42\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b1_b2_b3_atom_structure_limits_and_headers()
    finally:
        l0_init.write_text(orig_l0_init, encoding="utf-8")

    # 2. B6 violations in L4b_http/L0_foundation (Tx: owner, .commit(), .executescript(), sqlite3.connect(), and in __init__.py)
    l4b_atom = atom_files["L4b_http"]
    orig_l4b = l4b_atom.read_text(encoding="utf-8")
    try:
        l4b_atom.write_text(orig_l4b.replace("Tx: none", "Tx: owner"), encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b6_explicit_transaction_boundary()
        l4b_atom.write_text(orig_l4b + "def bad(c):\n    c.commit()\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b6_explicit_transaction_boundary()
        l4b_atom.write_text(orig_l4b + "def bad(c):\n    c.executescript('SELECT 1;')\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b6_explicit_transaction_boundary()
    finally:
        l4b_atom.write_text(orig_l4b, encoding="utf-8")

    l0_init_b6 = atom_files["L0_foundation"].parent / "__init__.py"
    try:
        l0_init_b6.write_text(orig_l0_init + "import sqlite3\nsqlite3.connect(':memory:')\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b6_explicit_transaction_boundary()
    finally:
        l0_init_b6.write_text(orig_l0_init, encoding="utf-8")

    # 3. B8: builtins.setattr, function-scoped class monkeypatch, pytest.importorskip, @mark.skip
    l0_atom = atom_files["L0_foundation"]
    orig_l0 = l0_atom.read_text(encoding="utf-8")
    try:
        l0_atom.write_text(orig_l0 + "import builtins\nbuiltins.setattr(object, 'x', 1)\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b8_no_monkeypatch_empty_tests_or_skip_abuse()
        l0_atom.write_text(orig_l0 + "def patch():\n    MyClass.x = fn\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b8_no_monkeypatch_empty_tests_or_skip_abuse()
    finally:
        l0_atom.write_text(orig_l0, encoding="utf-8")

    ok_test = tmp_path / "tests" / "atoms" / "test_ok.py"
    orig_test = ok_test.read_text(encoding="utf-8")
    try:
        ok_test.write_text("import pytest\ndef test_ok():\n    pytest.importorskip('foo')\n    assert True\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b8_no_monkeypatch_empty_tests_or_skip_abuse()
        ok_test.write_text("from pytest import mark\n@mark.skip(reason='no')\ndef test_ok():\n    assert True\n", encoding="utf-8")
        with pytest.raises(AssertionError):
            test_b8_no_monkeypatch_empty_tests_or_skip_abuse()
    finally:
        ok_test.write_text(orig_test, encoding="utf-8")

    # 4. B1 anti-packing: semicolon-packing, single-line compound suites, IIFE lambdas, and >140-col body lines
    test_b1_b2_b3_atom_structure_limits_and_headers()
    try:
        l0_atom.write_text(orig_l0 + "X = 1; Y = 2\n", encoding="utf-8")
        with pytest.raises(AssertionError, match="semicolon"):
            test_b1_b2_b3_atom_structure_limits_and_headers()

        l0_atom.write_text(orig_l0 + "def packed(): return 1\n", encoding="utf-8")
        with pytest.raises(AssertionError, match="single-line compound suite"):
            test_b1_b2_b3_atom_structure_limits_and_headers()

        l0_atom.write_text(orig_l0 + "IIFE_VAL = (lambda x: x + 1)(2)\n", encoding="utf-8")
        with pytest.raises(AssertionError, match="IIFE lambda"):
            test_b1_b2_b3_atom_structure_limits_and_headers()

        l0_atom.write_text(orig_l0 + 'LONG_STR = "' + ("a" * 135) + '"\n', encoding="utf-8")
        with pytest.raises(AssertionError, match="> 140 cols"):
            test_b1_b2_b3_atom_structure_limits_and_headers()

        l0_init.write_text(orig_l0_init + "import sys; sys.modules\n", encoding="utf-8")
        with pytest.raises(AssertionError, match="semicolon"):
            test_b1_b2_b3_atom_structure_limits_and_headers()
    finally:
        l0_atom.write_text(orig_l0, encoding="utf-8")
        l0_init.write_text(orig_l0_init, encoding="utf-8")

    # 5. B4 intra-layer import cycle rejection
    sibling_dir = l0_atom.parent.parent / "a_l0_b"
    sibling_dir.mkdir()
    try:
        (sibling_dir / "ATOM.md").write_text("Status: SPECIFIED\n", encoding="utf-8")
        (sibling_dir / "__init__.py").write_text("from .atom import helper\n__all__ = ['helper']\n", encoding="utf-8")
        (sibling_dir / "atom.py").write_text(
            '"""[ATOM] L0_foundation/a_l0_b — cycle probe\n'
            "Layer: L0_foundation\n"
            "CLI: none | Tool: none\n"
            "Tx: none | Inputs: None -> Outputs: int\n"
            '"""\n'
            "from app.atoms.L0_foundation.a_l0 import fn\n\n\n"
            "def helper():\n    return fn()\n",
            encoding="utf-8",
        )
        l0_atom.write_text(orig_l0 + "from app.atoms.L0_foundation.a_l0_b import helper\n", encoding="utf-8")
        with pytest.raises(AssertionError, match="intra-layer import cycle"):
            test_b4_one_way_dag_and_no_http_sql()
    finally:
        l0_atom.write_text(orig_l0, encoding="utf-8")
