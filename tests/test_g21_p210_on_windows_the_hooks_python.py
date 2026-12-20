"""P210 (G21, issue 289): on Windows the hooks and the launcher start Pit Board with python3, then python, on the PATH,
and never with py, the Python launcher. The README said a real Python "run as `python` (or `py -3` where the Python
launcher is)" was enough: with only py and the Microsoft Store's aliases on the PATH (a python.org install with "Add
python.exe to PATH" left off, its full installer's default), py -3 answers and no hook can start Pit Board. Setup on
Windows, run by a real Python, saw the alias, named its own Python in the status line setting, and ended "Done" with no
word that every hook would fail to start.

Read in the code 2026-12-05, not seen on a machine. These tests read the README against what hooks.json and
bin/pitboard try, and run setup with Windows stood in and the PATH's python stood in as the Store's alias.
"""
import io
import json
import os
import re
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from pitboard import cli, setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALIAS = "the python on the PATH is the Microsoft Store's alias, with no Python behind it"
TRY = re.compile(r"(?:^|[;\n])\s*P=(\w+)\s*[;\n]\s*\1 -I -c pass[^|]*\|\| P=(\w+)\s*[;\n]")


def tried(command):
    """The Python words a hook or the launcher tries, in order, read from its own text."""
    m = TRY.search(command)
    assert m, f"no python3-then-python try found in: {command!r}"
    assert not re.search(r"(?<![\w./-])py(?![\w.-])", command), f"a py word in: {command!r}"
    return [m.group(1), m.group(2)]


def every_road():
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        hooks = json.load(f)["hooks"]
    roads = {f"hooks.json {event} {n}": h["command"] for event, groups in hooks.items()
             for g in groups for n, h in enumerate(g["hooks"]) if h.get("type") == "command"}
    with open(os.path.join(ROOT, "bin", "pitboard"), encoding="utf-8") as f:
        roads["bin/pitboard"] = f.read()
    return roads


def test_G21_P210_the_readme_names_the_pythons_the_hooks_and_the_launcher_try_and_never_py():
    roads = every_road()
    assert len(roads) >= 7, sorted(roads)                       # six hooks and the launcher
    words = {name: tried(cmd) for name, cmd in roads.items()}
    first, then = next(iter(words.values()))
    assert all(w == [first, then] for w in words.values()), words
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    assert "py -3" not in readme, "the README still names py -3, which nothing of Pit Board runs"
    said = f"the hooks and `pitboard` try `{first}`, then `{then}`, and never `py`, the Python launcher"
    assert readme.count(said) == 1, f"the README does not say once what the hooks try: {said!r}"
    assert 'tick "Add python.exe to PATH", which is off by default' in readme


@pytest.fixture
def windows(tmp_path, monkeypatch):
    home, pb = tmp_path / "home", tmp_path / "home" / ".pitboard"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        monkeypatch.delattr(os, name, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setitem(sys.modules, "grp", None)
    yield home, pb, monkeypatch
    os.chmod(home, 0o755)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def flat(text):
    return " ".join(text.split())


@pytest.mark.parametrize("found", [ALIAS, "there is no python on the PATH",
                                   "the python on the PATH is 3.8, below Pit Board's 3.9"])
def test_G21_P210_on_windows_setup_says_the_hooks_cannot_start_and_the_one_next_step(windows, found):
    home, pb, monkeypatch = windows
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", found))
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        rc, out, err = run(*argv)
        assert rc == 0, err
        said = flat(out)
        faults = [w for w in ("Pit Board's hooks", "cannot start Pit Board until a Python 3.9 or newer answers as "
                              "python on your PATH", found,
                              'install Python from python.org (in its full installer, tick "Add python.exe to PATH", '
                              "which is off by default), then start Claude Code again") if w not in said]
        assert faults == [], (argv, faults, out)
    assert "Done:" in out
    sl = json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]
    assert sl["command"], sl                                    # setup still did its work


def test_G21_P210_the_hooks_line_is_what_a_person_must_hear_before_the_way_back(windows):
    home, pb, monkeypatch = windows
    probes = []
    monkeypatch.setattr(S, "python_on_path", lambda: probes.append(1) or ("no", ALIAS))
    items = S.plan_minimal()
    assert len(probes) == 1, f"one plan asked the PATH's python {len(probes)} times"   # the line and the hooks: one answer
    hear = S.must_hear(items, str(pb))
    at = [n for n, line in enumerate(hear) if line.startswith("Pit Board's hooks cannot start Pit Board")]
    assert len(at) == 1 and at[0] == len(hear) - 2, hear        # the way back stays last, alone with its command
    assert ALIAS in hear[at[0]] and "\n" not in hear[at[0]], hear[at[0]]
    kept = [it for it in items if it.name == S.HOOKS_ITEM]
    assert len(kept) == 1 and kept[0].name_only, [it.name for it in items]
    assert S.must_hear([it for it in items if it.name_only or it.name == S.HOOKS_ITEM], str(pb)) == [hear[at[0]]]


def test_G21_P210_on_windows_a_python_that_answers_gives_no_hooks_line(windows):
    home, pb, monkeypatch = windows
    monkeypatch.setattr(S, "python_on_path", lambda: ("yes", "C:\\Python314\\python.exe"))
    rc, out, err = run("setup", "--minimal")
    assert rc == 0, err
    assert "Pit Board's hooks" not in out and "cannot start Pit Board" not in out, out
    assert all(it.name != S.HOOKS_ITEM for it in S.plan_minimal())
