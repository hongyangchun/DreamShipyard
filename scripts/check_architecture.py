"""
Python / Blender Architecture Guardrails for DreamShipyard.

Enforces across `blender/*.py` and `scripts/*.py`:
1. Zero syntax errors (`py_compile`).
2. Zero circular imports among `blender/*.py`.
3. Max 220 lines per function.
4. No unused top-level imports (except explicit `# noqa`), parsing AST annotations accurately.
5. Pure-Python modules (all 12 modules in `PURE_PYTHON_MODULES`: `ship_spec`,
   `hull_lines`, `export_lines_preview`, `skeleton_parts`, `blueprint_nesting`,
   `export_laser_cut`, `export_tiled_pdf`, `sprint2_parts`, `export_sprint2_blueprints`,
   `sprint3_rigging`, `export_sprint3_blueprints`, `export_web_catalog`) MUST NOT
   import `bpy` or `bmesh`.
6. Canonical `PROJECT_DIR` definition inside `blender/*.py` belongs exclusively to `ship_spec.py`.
"""
from __future__ import annotations

import ast
import glob
import os
import py_compile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")

MAX_FUNCTION_LINES = 220
PURE_PYTHON_MODULES = {
    "ship_spec",
    "hull_lines",
    "export_lines_preview",
    "skeleton_parts",
    "blueprint_nesting",
    "export_laser_cut",
    "export_tiled_pdf",
    "sprint2_parts",
    "export_sprint2_blueprints",
    "sprint3_rigging",
    "export_sprint3_blueprints",
    "export_web_catalog",
    "export_sprint5_pe_and_bom",
    "sprint6_paint_and_led",
    "export_sprint6_blueprints",
    "sprint7_animations",
}
FORBIDDEN_BLENDER_MODULES = {"bpy", "bmesh"}


def _collect_py_files(directory: str) -> list[str]:
    return sorted(glob.glob(os.path.join(directory, "*.py")))


def _parse_files(py_files: list[str]) -> dict[str, tuple[str, str, ast.Module]]:
    parsed: dict[str, tuple[str, str, ast.Module]] = {}
    for path in py_files:
        py_compile.compile(path, doraise=True)
        mod_name = os.path.splitext(os.path.basename(path))[0]
        with open(path, "r", encoding="utf-8") as handle:
            src = handle.read()
        parsed[mod_name] = (path, src, ast.parse(src, filename=path))
    return parsed


def _check_cycles(graph: dict[str, set[str]]) -> list[str]:
    errors: list[str] = []
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(node: str, trail: list[str]) -> None:
        state[node] = 1
        for nxt in sorted(graph.get(node, ())):
            if state.get(nxt, 0) == 1:
                cycle = " -> ".join(trail[trail.index(nxt) :] + [nxt])
                errors.append(f"Circular import detected in blender/: {cycle}")
            elif state.get(nxt, 0) == 0:
                dfs(nxt, trail + [nxt])
        state[node] = 2

    for mod in sorted(graph):
        if state.get(mod, 0) == 0:
            dfs(mod, [mod])
    return errors


def _extract_annotation_names(ann_node: ast.AST | None) -> set[str]:
    """Collect identifier names referenced inside a type-annotation AST (including string forward refs)."""
    names: set[str] = set()
    if ann_node is None:
        return names
    for sub in ast.walk(ann_node):
        if isinstance(sub, ast.Name):
            names.add(sub.id)
        elif isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            try:
                expr_tree = ast.parse(sub.value, mode="eval")
            except SyntaxError:
                continue
            for expr_node in ast.walk(expr_tree):
                if isinstance(expr_node, ast.Name):
                    names.add(expr_node.id)
    return names


def _collect_used_names(tree: ast.Module) -> set[str]:
    """Collect all identifier references across executable AST nodes and parsed type annotations."""
    used: set[str] = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            used.update(_extract_annotation_names(node.annotation))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.returns is not None:
            used.update(_extract_annotation_names(node.returns))
        elif isinstance(node, ast.AnnAssign) and node.annotation is not None:
            used.update(_extract_annotation_names(node.annotation))
    return used


def _audit_group(parsed: dict[str, tuple[str, str, ast.Module]], is_blender_dir: bool) -> list[str]:
    errors: list[str] = []
    local_mods = set(parsed.keys())
    graph: dict[str, set[str]] = {m: set() for m in local_mods}

    for mod_name, (path, source, tree) in parsed.items():
        if is_blender_dir and mod_name != "ship_spec":
            for node in tree.body:
                if isinstance(node, ast.Assign):
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name) and tgt.id == "PROJECT_DIR":
                            errors.append(f"{path}: duplicate PROJECT_DIR (import from ship_spec.py)")

        imported_top: list[tuple[str, int]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and getattr(node, "end_lineno", None):
                fn_lines = node.end_lineno - node.lineno + 1
                if fn_lines > MAX_FUNCTION_LINES:
                    errors.append(
                        f"{path}:{node.lineno}: function `{node.name}` has {fn_lines} lines (limit {MAX_FUNCTION_LINES})"
                    )
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if is_blender_dir and mod_name in PURE_PYTHON_MODULES and root_mod in FORBIDDEN_BLENDER_MODULES:
                        errors.append(f"{path}: pure-Python module must not import `{alias.name}`")
                    if is_blender_dir and root_mod in local_mods:
                        graph[mod_name].add(root_mod)
                    if node in tree.body:
                        imported_top.append((alias.asname or root_mod, node.lineno))
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module == "__future__":
                    continue
                root_mod = node.module.split(".")[0]
                if is_blender_dir and mod_name in PURE_PYTHON_MODULES and root_mod in FORBIDDEN_BLENDER_MODULES:
                    errors.append(f"{path}: pure-Python module must not import from `{node.module}`")
                if is_blender_dir and root_mod in local_mods:
                    graph[mod_name].add(root_mod)
                if node in tree.body:
                    for alias in node.names:
                        if alias.name != "*":
                            imported_top.append((alias.asname or alias.name, node.lineno))

        used_names = _collect_used_names(tree)
        lines = source.splitlines()
        for sym, lineno in imported_top:
            line_txt = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
            if "# noqa" in line_txt:
                continue
            if sym not in used_names:
                errors.append(f"{path}:{lineno}: unused top-level import `{sym}`")

    if is_blender_dir:
        errors.extend(_check_cycles(graph))
    return errors


def main() -> int:
    blender_files = _collect_py_files(BLENDER_DIR)
    script_files = _collect_py_files(SCRIPTS_DIR)

    try:
        blender_parsed = _parse_files(blender_files)
        scripts_parsed = _parse_files(script_files)
    except (SyntaxError, py_compile.PyCompileError) as exc:
        print(f"ARCHITECTURE CHECK FAILED (syntax): {exc}")
        return 1

    errors = _audit_group(blender_parsed, is_blender_dir=True) + _audit_group(scripts_parsed, is_blender_dir=False)
    if errors:
        print("ARCHITECTURE GUARDRAILS FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"OK: Architecture guardrails passed "
        f"({len(blender_files)} blender modules, {len(script_files)} scripts; "
        f"0 cycles, <= {MAX_FUNCTION_LINES} lines/fn, pure-Python isolation enforced)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
