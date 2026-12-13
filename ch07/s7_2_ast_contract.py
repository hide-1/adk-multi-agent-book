"""第7章 7.2節『単体テスト・統合テスト・E2Eテスト』

AST で import 規約の違反を検出します。
実行: python -m pytest ch07/s7_2_ast_contract.py
前提: Off
"""

import ast
import textwrap
from pathlib import Path

import pytest


FORBIDDEN_PREFIXES = ("helpdesk.ticket_client",)
SCAN_ROOTS = (Path("tests"),)


def imported_module_names(source: str) -> set[str]:
    tree = ast.parse(source)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def find_forbidden_imports(root: Path) -> list[str]:
    violations = []
    for path in sorted(root.glob("**/*.py")):
        for name in sorted(imported_module_names(path.read_text(encoding="utf-8"))):
            if any(name.startswith(p) for p in FORBIDDEN_PREFIXES):
                violations.append(f"{path}: {name}")
    return violations


def test_tests_never_import_ticket_client_directly():
    for root in SCAN_ROOTS:
        assert root.is_dir(), "収集対象が空だと素通しで合格してしまう"
        assert find_forbidden_imports(root) == []


@pytest.fixture(autouse=True)
def _project_tree(tmp_path, monkeypatch):
    """規約を守っている tests/ のミニ構成を作り、そこへ chdir する。"""
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "replay.py").write_text(
        textwrap.dedent(
            """\
            import datetime

            from helpdesk.ticket_gateway import fetch_ticket
            """
        ),
        encoding="utf-8",
    )
    (tests / "test_deadline.py").write_text(
        "from helpdesk.ticket_gateway import fetch_ticket\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)


def test_contract_detects_forbidden_import():
    """禁止クライアントを直接 import すると違反として列挙されることを確認する。"""
    bad = Path("tests") / "shortcut.py"
    bad.write_text(
        "from helpdesk.ticket_client import create_ticket\n",
        encoding="utf-8",
    )
    violations = find_forbidden_imports(Path("tests"))
    assert violations == [f"{bad}: helpdesk.ticket_client"]
