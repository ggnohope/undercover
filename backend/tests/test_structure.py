"""The backend's structure, checked: each rule in docs/CODE_STANDARDS.md that a
test can see. A failure here names the rule and the files that break it."""

import ast
import re
from pathlib import Path

from backend import db

BACKEND = Path(__file__).parents[1]
MODULES = sorted([*BACKEND.glob("*.py"), *BACKEND.glob("routes/*.py")])
ROUTES = sorted(BACKEND.glob("routes/[a-z]*.py"))
TESTS = sorted((BACKEND / "tests").glob("*.py"))
MAX_FILE_LINES = 300
MAX_FUNCTION_LINES = 40
SQL = r"\b(SELECT|INSERT INTO|UPDATE \w+ SET|DELETE FROM|CREATE TABLE)\b"
# Calls that read a file or the database.
LOADS = {"load", "loads", "read_text", "open", "connect", "transaction", "glob"}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def modules_matching(pattern: str) -> set[str]:
    return {path.name for path in MODULES if re.search(pattern, text(path))}


def test_only_the_store_and_the_database_hold_sql():
    assert modules_matching(SQL) <= {"store.py", "db.py"}


def test_routes_hold_no_rules():
    for path in ROUTES:
        tree = ast.parse(text(path))
        assert not any(isinstance(node, ast.If | ast.IfExp) for node in ast.walk(tree))
        assert "store" not in text(path), path.name


def test_only_the_claim_rules_change_a_claim_status():
    assert modules_matching(r"set_claim_status\(") <= {"claims.py", "store.py"}


def annotations(tree: ast.Module) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation:
            found.append(ast.unparse(node.annotation))
        elif isinstance(node, ast.FunctionDef) and node.returns:
            found.append(ast.unparse(node.returns))
    return found


def test_money_is_never_a_float():
    floats = [
        f"{path.name}: {annotation}"
        for path in MODULES
        for annotation in annotations(ast.parse(text(path)))
        if re.search(r"\bfloat\b", annotation)
    ]
    assert floats == []


def test_no_column_is_a_float(client):
    with db.connect() as connection:
        tables = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        ]
        columns = [
            f"{table}.{column[1]}"
            for table in tables
            for column in connection.execute(f"PRAGMA table_info({table})")
            if column[2].upper() == "REAL"
        ]
    assert columns == []


def calls_at_import(tree: ast.Module) -> list[str]:
    statements = [
        node
        for node in tree.body
        if not isinstance(
            node, ast.FunctionDef | ast.ClassDef | ast.Import | ast.ImportFrom
        )
    ]
    return [
        ast.unparse(call)
        for statement in statements
        for call in ast.walk(statement)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute | ast.Name)
        and (call.func.attr if isinstance(call.func, ast.Attribute) else call.func.id)
        in LOADS
    ]


def test_nothing_is_loaded_at_import():
    loaded = [
        f"{path.name}: {call}"
        for path in MODULES
        for call in calls_at_import(ast.parse(text(path)))
    ]
    assert loaded == []


def test_modules_and_functions_stay_small():
    too_big = []
    for path in MODULES + TESTS:
        lines = len(text(path).splitlines())
        if lines > MAX_FILE_LINES:
            too_big.append(f"{path.name}: {lines} lines")
        for node in ast.walk(ast.parse(text(path))):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                if length > MAX_FUNCTION_LINES:
                    too_big.append(f"{path.name}: {node.name}() {length} lines")
    assert too_big == []
