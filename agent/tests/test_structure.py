"""The agent's structure, checked: each rule in docs/CODE_STANDARDS.md that a
test can see. A failure here names the rule and the files that break it."""

import ast
import re
from pathlib import Path
from typing import TypeGuard

AGENT = Path(__file__).parents[1]
MODULES = sorted(AGENT.glob("*.py"))
TESTS = sorted((AGENT / "tests").glob("*.py"))
MAX_FILE_LINES = 300
MAX_FUNCTION_LINES = 40


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def modules_matching(pattern: str) -> set[str]:
    return {path.name for path in MODULES if re.search(pattern, text(path), re.M)}


def test_only_the_client_reaches_the_backend():
    assert modules_matching(r'"/api|f"/api|import httpx') <= {"api.py"}


def test_only_the_settings_read_the_environment():
    assert modules_matching(r"os\.getenv|os\.environ|load_dotenv") <= {"config.py"}


def test_only_the_command_line_prints():
    assert modules_matching(r"\bprint\(") <= {"__main__.py"}


def test_the_harness_knows_nothing_of_undercover():
    assert not re.search(
        r"claim|policy|undercover|queue", text(AGENT / "harness.py"), re.I
    )


def test_no_module_is_called_main():
    assert not (AGENT / "main.py").exists()


def test_no_error_is_recognized_by_its_text():
    assert modules_matching(r"startswith\(.Error") == set()


def test_no_mutable_state_at_module_level():
    assert modules_matching(r"^\w+ = threading\.Lock\(\)|^\s*global ") == set()


def is_tool(node: ast.AST) -> TypeGuard[ast.FunctionDef]:
    return isinstance(node, ast.FunctionDef) and any(
        isinstance(decorator, ast.Name) and decorator.id == "tool"
        for decorator in node.decorator_list
    )


def test_tools_are_defined_at_module_level():
    nested = []
    for path in MODULES:
        tree = ast.parse(text(path))
        nested += [
            f"{path.name}: {node.name}"
            for node in ast.walk(tree)
            if is_tool(node) and node not in tree.body
        ]
    assert nested == []


def test_tests_pass_dependencies_in():
    patched = {
        path.name for path in TESTS if re.search(r"monkeypatch\.setattr\(", text(path))
    }
    assert patched == set()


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
