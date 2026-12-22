"""No file in tests/ defines the same top-level function or class name twice.

Python keeps the last of two definitions with one name, and says nothing. A second `pytest_configure` that came
in with a cherry-pick (2026-12-03, the Windows trial branch) hid the first, and the guard it carried failed about a
thousand tests; a second test function with one name would drop the first test from the run with no line at all.
Read from the source (ast), so a file that does not import on this system is read too.
"""
import ast
import collections
import pathlib

TESTS = pathlib.Path(__file__).resolve().parent


def twice(source):
    """{name: [line, line, ...]} for each top-level def or class name defined more than once."""
    seen = collections.defaultdict(list)
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            seen[node.name].append(node.lineno)
    return {n: lines for n, lines in seen.items() if len(lines) > 1}


def test_G21_twice_finds_a_second_definition_and_passes_one():
    assert twice("def pytest_configure(config):\n    pass\n\ndef pytest_configure(config):\n    pass\n") == \
        {"pytest_configure": [1, 4]}
    assert twice("class A:\n    pass\n\nasync def A():\n    pass\n") == {"A": [1, 4]}
    assert twice("def a():\n    def a():\n        pass\n\nclass B:\n    def a(self):\n        pass\n") == {}


def test_G21_no_test_file_defines_a_top_level_name_twice():
    found = {}
    files = sorted(TESTS.rglob("*.py"))
    assert files, "no test files read"
    for p in files:
        got = twice(p.read_text(encoding="utf-8"))
        if got:
            found[str(p.relative_to(TESTS))] = got
    assert found == {}, found
