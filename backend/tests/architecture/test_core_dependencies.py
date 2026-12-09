"""The core must not depend on anything outside itself.

core may import:  the Python standard library and app.core.*
core may not import: app.adapters.*, app.main, or any third-party package (fastapi, sqlalchemy, paddleocr, ...)

If this test fails, a dependency is pointing the wrong way: move the code to an adapter
and let the core talk to it through a port.
"""

import ast
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
CORE_DIR = BACKEND_DIR / "app" / "core"


def imported_modules(path: Path) -> list[str]:
    """Absolute names of every module the file imports, relative imports included."""
    package = list(path.relative_to(BACKEND_DIR).with_suffix("").parts[:-1])  # e.g. app/core/domain
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                modules.append(node.module or "")
            else:  # from ..x import y -> resolve against the file's package
                base = package[: len(package) - (node.level - 1)]
                modules.append(".".join(base + ([node.module] if node.module else [])))
    return modules


def is_allowed(module: str) -> bool:
    top_level = module.split(".")[0]
    return module == "app.core" or module.startswith("app.core.") or top_level in sys.stdlib_module_names


def test_core_folder_exists():
    assert any(CORE_DIR.rglob("*.py")), f"no Python files found in {CORE_DIR}"


def test_core_imports_only_itself_and_the_standard_library():
    violations = [
        f"{path.relative_to(BACKEND_DIR)}: imports {module}"
        for path in sorted(CORE_DIR.rglob("*.py"))
        for module in imported_modules(path)
        if not is_allowed(module)
    ]
    assert not violations, "core has forbidden imports:\n" + "\n".join(violations)
