"""Enforces the dependency rule from ADR-006 by parsing source with `ast` (never importing it)."""

import ast
from pathlib import Path

import pytest

PACKAGE = "case_chronology"
SRC = Path(__file__).resolve().parent.parent / "src" / PACKAGE

DOMAIN_FORBIDDEN = (
    "mcp",
    f"{PACKAGE}.infra",
    f"{PACKAGE}.server",
    f"{PACKAGE}.config",
    "os",
    "pathlib",
    "io",
    "shutil",
    "subprocess",
    "socket",
    "requests",
    "httpx",
)
INFRA_FORBIDDEN = ("mcp", f"{PACKAGE}.server")


def _matches(module: str, forbidden: str) -> bool:
    return module == forbidden or module.startswith(forbidden + ".")


def _module_package(rel: Path) -> list[str]:
    """Package parts of a file, e.g. domain/models.py -> [case_chronology, domain]."""
    parts = [PACKAGE, *rel.with_suffix("").parts]
    # __init__.py *is* its package; any other module lives in the package above it.
    return parts if rel.name == "__init__.py" else parts[:-1]


def imported_modules(source: str, rel: Path) -> list[tuple[int, str]]:
    """Return (line, absolute dotted module) for every import, resolving relative imports."""
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.extend((node.lineno, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = _module_package(rel)
                base = base[: len(base) - (node.level - 1)]
                module = ".".join([*base, *([node.module] if node.module else [])])
            else:
                module = node.module or ""
            found.append((node.lineno, module))
            # `from case_chronology import infra` imports a submodule via the names list.
            found.extend((node.lineno, f"{module}.{a.name}") for a in node.names)
    return found


def open_calls(source: str) -> list[int]:
    """Lines of calls to the builtin open()."""
    return [
        n.lineno
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "open"
    ]


def check(source: str, rel: Path) -> list[str]:
    """Return human-readable violations for one source file at `rel` (relative to the package)."""
    problems: list[str] = []
    layer = rel.parts[0] if len(rel.parts) > 1 else rel.stem
    forbidden: tuple[str, ...] = ()
    if layer == "domain":
        forbidden = DOMAIN_FORBIDDEN
    elif layer == "infra":
        forbidden = INFRA_FORBIDDEN
    imports = imported_modules(source, rel)
    for line, module in imports:
        for bad in forbidden:
            if _matches(module, bad):
                problems.append(f"{rel.as_posix()}:{line} ({layer}) must not import '{module}'")
        # Only the top-level server.py may import mcp (domain/infra are already covered above).
        if rel.as_posix() != "server.py" and _matches(module, "mcp") and not forbidden:
            problems.append(f"{rel.as_posix()}:{line} only server.py may import '{module}'")
    if layer == "domain":
        problems.extend(
            f"{rel.as_posix()}:{n} (domain) must not call open()" for n in open_calls(source)
        )
    return sorted(set(problems))


def _py_files() -> list[Path]:
    return sorted(p for p in SRC.rglob("*.py"))


@pytest.mark.parametrize("path", _py_files(), ids=lambda p: str(p.relative_to(SRC)))
def test_source_respects_layering(path: Path) -> None:
    rel = path.relative_to(SRC)
    problems = check(path.read_text(encoding="utf-8"), rel)
    assert not problems, "\n".join(problems)


def test_only_server_imports_mcp() -> None:
    offenders = [
        f"{p.relative_to(SRC).as_posix()}:{line} imports '{m}'"
        for p in _py_files()
        if p.name != "server.py" or p.parent != SRC
        for line, m in imported_modules(p.read_text(encoding="utf-8"), p.relative_to(SRC))
        if _matches(m, "mcp")
    ]
    assert not offenders, "\n".join(offenders)


@pytest.mark.parametrize(
    ("source", "rel", "expected"),
    [
        ("import os\n", "domain/x.py", "must not import 'os'"),
        ("from pathlib import Path\n", "domain/x.py", "must not import 'pathlib'"),
        ("from case_chronology.infra import store\n", "domain/x.py", "case_chronology.infra"),
        ("from ..infra import store\n", "domain/x.py", "case_chronology.infra"),
        ("from .. import config\n", "domain/x.py", "case_chronology.config"),
        ("with open('f') as fh: pass\n", "domain/x.py", "must not call open()"),
        ("import mcp.server\n", "infra/x.py", "must not import 'mcp.server'"),
        ("from ..server import mcp\n", "infra/x.py", "case_chronology.server"),
        ("from mcp.server.fastmcp import FastMCP\n", "config.py", "only server.py"),
    ],
)
def test_checker_catches_violations(source: str, rel: str, expected: str) -> None:
    problems = check(source, Path(rel))
    assert any(expected in p for p in problems), problems
    assert all(p.startswith(f"{rel}:") for p in problems)  # message names the file and line


@pytest.mark.parametrize(
    ("source", "rel"),
    [
        ("from pydantic import BaseModel\nimport re\n", "domain/x.py"),
        ("from ..domain import models\n", "infra/x.py"),
        ("from .config import Settings\n", "server.py"),
        ("from mcp.server.fastmcp import FastMCP\n", "server.py"),
        ("from ..config import Settings\nimport os\n", "infra/x.py"),
    ],
)
def test_checker_allows_legal_imports(source: str, rel: str) -> None:
    assert check(source, Path(rel)) == []


def test_workbench_and_server_package_never_import_each_other() -> None:
    """ADR-012: the workbench reaches case_chronology only through MCP."""
    src = SRC.parent
    for package, forbidden in (("workbench", PACKAGE), (PACKAGE, "workbench")):
        for path in (src / package).rglob("*.py"):
            rel = path.relative_to(src / package)
            for line, module in imported_modules(path.read_text("utf-8"), rel):
                assert not _matches(module, forbidden), f"{package}/{rel}:{line} imports {module}"
