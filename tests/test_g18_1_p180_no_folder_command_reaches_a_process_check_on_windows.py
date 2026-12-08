"""P180 (G18.1), and W-KILL (b) in the Windows plan: on Windows no folder command reaches folder._lives.

folder._lives asks whether a process is there with os.kill(pid, 0). On Windows that call is not a question: signal 0
is CTRL_C_EVENT there, sent to every process on the console, so from a person's Claude Code console it would
interrupt the session (the family's rule 52 (g)). In 0.1.5 the call is not reached on Windows: folder.py is imported
in one place only, cli._setup_folder, and cmd_setup stops on win32 (P180) before it gets there; uninstall --folder
does not import folder.py at all. These tests hold both, until W-KILL (0.1.6) gives Windows its own check.

They run on every system with sys.platform "win32" around the command; on the Windows leg they run in the job's own
console, where a call that got through would send the event for real.
"""
import ast
import io
import json
import os
import pathlib

import pytest

from pitboard import cli
from pitboard import folder as F

PKG = pathlib.Path(cli.__file__).resolve().parent


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    (h / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    (h / "project").mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    return h


@pytest.mark.parametrize("argv", [["setup", "--folder", "PROJECT"], ["setup", "--folder", "PROJECT", "--apply"],
                                  ["setup", "--folder", "PROJECT", "--undo"],
                                  ["uninstall", "--folder", "PROJECT"], ["uninstall", "--folder", "PROJECT", "--apply"]],
                         ids=["setup-plan", "setup-apply", "setup-undo", "uninstall-plan", "uninstall-apply"])
def test_G18_1_P180_on_windows_no_folder_command_reaches_a_process_check(home, monkeypatch, argv):
    argv = [str(home / "project") if a == "PROJECT" else a for a in argv]
    reached = []

    def tripwire(name):
        def f(*a, **k):
            reached.append(name)
            raise AssertionError(f"{name} reached on Windows")
        return f

    out, err = io.StringIO(), io.StringIO()
    with monkeypatch.context() as m:
        m.setattr(cli.sys, "platform", "win32")
        m.delattr(os, "getuid", raising=False)
        for name in ("_lives", "_ps_lines", "_cwd_of", "sessions_in"):
            m.setattr(F, name, tripwire(f"folder.{name}"))
        m.setattr(os, "kill", tripwire("os.kill"))
        try:
            cli.main(argv, stdout=out, stderr=err)
        except SystemExit:
            pass
    assert reached == [], f"{argv[:3]}: {reached}"


def _imports_folder(tree):
    """(line, enclosing function) of every import of pitboard.folder in a module's tree."""
    found = []

    def walk(node, fn):
        for child in ast.iter_child_nodes(node):
            here = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn
            if isinstance(child, ast.ImportFrom) and (
                    (child.level == 1 and child.module == "folder")
                    or (child.level == 1 and child.module is None and any(a.name == "folder" for a in child.names))
                    or (child.module == "pitboard" and any(a.name == "folder" for a in child.names))
                    or child.module == "pitboard.folder"):
                found.append((child.lineno, fn))
            if isinstance(child, ast.Import) and any(a.name == "pitboard.folder" for a in child.names):
                found.append((child.lineno, fn))
            walk(child, here)
    walk(tree, None)
    return found


def test_G18_1_P180_folder_py_is_imported_only_by_the_setup_road_that_stops_on_windows():
    seen = {}
    for p in sorted(PKG.glob("*.py")):
        if p.name == "folder.py":
            continue
        got = _imports_folder(ast.parse(p.read_text(encoding="utf-8")))
        if got:
            seen[p.name] = [fn for _, fn in got]
    assert seen == {"cli.py": ["_setup_folder"]}, seen
    tree = ast.parse((PKG / "cli.py").read_text(encoding="utf-8"))
    callers = [fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
               for c in ast.walk(fn) if isinstance(c, ast.Call) and getattr(c.func, "id", None) == "_setup_folder"]
    assert callers == ["cmd_setup"], callers
    setup = next(fn for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef) and fn.name == "cmd_setup")
    first = setup.body[1] if isinstance(setup.body[0], ast.Expr) and isinstance(setup.body[0].value, ast.Constant) \
        else setup.body[0]
    assert isinstance(first, ast.Expr) and getattr(first.value.func, "id", None) == "_setup_on_windows", \
        "cmd_setup's first step is no longer the Windows stop"
