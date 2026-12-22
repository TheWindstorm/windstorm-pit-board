"""P284 (#443, G6.3): in `pitboard page`'s refusal, as in every line Pit Board tells a person, a path is printed whole
and with nothing added around it. The marks that keep a path whole (P28) are control characters, so a finished line
that holds them must never go through the showing of control characters (P123): that turned each mark into U+FFFD,
seen on Linux and on GitHub's Windows runners on 2026-12-13. What comes from outside is shown before the marks go in.
"""
import ast
import os

from pitboard import contract
from pitboard import leave as L
from conftest import native
from test_g21_4_p23_the_folder_installers_reads import run, world  # noqa: F401

PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pitboard")
SHOWING = {"shown", "_shown", "shown_all"}


def test_G6_3_P284_the_pages_refusal_says_its_path_whole_with_nothing_around_it(world):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    planted = home / ".pitboard" / "views" / "asks.html"
    planted.mkdir(parents=True)                               # a folder where the page goes: not Pit Board's
    code, said = run("page")
    faults = [] if code == 1 else [f"exit {code}, wanted 1"]
    if "�" in said:
        faults.append("a replacement character is printed: " + repr([ln for ln in said.splitlines() if "�" in ln]))
    if L.PATH_MARK in said:
        faults.append("a path mark is printed")
    tell = [ln for ln in said.splitlines() if ln.startswith("tell the person ") or ln.startswith("  ")]
    if not any(native("~/.pitboard/views/asks.html") in ln for ln in tell):
        faults.append("the block does not name the page's path whole")
    assert not faults, "\n".join(faults) + "\n" + said


def test_G6_3_P284_the_showing_never_lets_the_marks_own_character_through():
    for show in (contract.shown, L._shown):
        assert show(L.PATH_MARK) == "�"                  # so a person's own text cannot carry a mark
        assert show("a" + L.PATH_MARK + "b") == "a�b"


def _marked(node, marked_names):
    """The expression holds a path mark: a call to path_in, the mark itself (not taken out by a replace), or a name
    this function bound to such an expression."""
    if isinstance(node, ast.Call):
        f = node.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        if name == "path_in":
            return True
        if (name == "replace" and len(node.args) > 1 and _is_mark(node.args[0])
                and isinstance(node.args[1], ast.Constant) and node.args[1].value == ""):
            return False                                      # the marks taken out: what is left holds none
    if _is_mark(node) or (isinstance(node, ast.Name) and node.id in marked_names):
        return True
    return any(_marked(child, marked_names) for child in ast.iter_child_nodes(node))


def _is_mark(node):
    return (isinstance(node, ast.Name) and node.id == "PATH_MARK") or (
        isinstance(node, ast.Attribute) and node.attr == "PATH_MARK")


def _own_nodes(scope):
    """Every node of this function (or module) in its own scope: a def, class or lambda inside it is its own."""
    for child in ast.iter_child_nodes(scope):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        yield child
        yield from _own_nodes(child)


def _showings_of_marked_lines(source):
    """(line, call) for each showing whose argument holds a path mark, read function by function."""
    found = []
    tree = ast.parse(source)
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))] + [tree]:
        own = list(_own_nodes(fn))                            # this function's body, not the functions inside it
        marked_names = set()
        for node in own:
            if isinstance(node, ast.Assign) and _marked(node.value, marked_names):
                marked_names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        for node in own:
            if isinstance(node, ast.Call):
                f = node.func
                name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
                if name in SHOWING and node.args and _marked(node.args[0], marked_names):
                    found.append((node.lineno, name))
    return sorted(set(found))


def test_G6_3_P284_no_finished_line_holding_path_marks_goes_through_the_showing():
    faults = []
    for name in sorted(os.listdir(PKG)):
        if name.endswith(".py"):
            with open(os.path.join(PKG, name), encoding="utf-8") as f:
                faults += [f"pitboard/{name}:{line} passes a line holding path marks through {call}()"
                           for line, call in _showings_of_marked_lines(f.read())]
    assert not faults, "\n".join(faults)


def test_G6_3_P284_the_reading_finds_the_shape_it_looks_for():
    planted = ('def f(p):\n    a = shown(f"x {leave.path_in(p)}")\n    t = "y " + path_in(p)\n    b = _shown(t)\n'
               '    c = _shown(t.replace(PATH_MARK, ""))\n    d = shown(f"z {shown(p)}")\n'
               'def g(p):\n    out = path_in(p)\n'                # a name bound in one function is not another's
               'def h(out):\n    return _shown(out)\n')
    assert [line for line, _ in _showings_of_marked_lines(planted)] == [2, 4]
