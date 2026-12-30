"""P28 (G18.1), the block's paths: a person or an agent can take every path in a "tell the person" block exactly, with
no guess where it begins or ends. A path in the block's prose is never broken at a space and never cut; where it does
not fit on its line, or holds a space, it stands whole on a line of its own. Plan lines and error lines keep their own
rule.

Seen 2026-11-26 (a test run with a long temporary folder): the block's word wrap broke a folder's path at the space in
the folder's own name, its first part at the end of one line and the rest at the start of the next; no mark showed it.
"""
import io
import json
import os
import re
import sys

import pytest

from conftest import C0_IN_A_NAME, NO_CLAUDE_PATH, stand_in_claude, native
from claude_list import LIST, listed_for_the_account
from told import PASTE
from pitboard import cli, folder as F, leave as L
import winform as W

MINE = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=4) + "\n"
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
ep = d.setdefault("enabledPlugins", {})
if sys.argv[2] == "install":
    ep[sys.argv[3]] = True
else:
    ep.pop(sys.argv[3], None)
    if not ep: d.pop("enabledPlugins")
os.makedirs(os.path.dirname(ls), exist_ok=True)
json.dump(d, open(ls, "w"))
as_claude_code_does()
'''


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "COLUMNS", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(L, "_FOUND", {}).clear()
    return home, tmp_path


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def block(text):
    """The block's own lines: those after the line that says to hand it on."""
    lines = text.splitlines()
    at = next(i for i, ln in enumerate(lines) if PASTE.fullmatch(ln))
    return lines[at + 1:]


def lane_at(tmp, *parts):
    p = tmp.joinpath(*parts)
    p.mkdir(parents=True)
    return str(p)


def held_whole(lines, path):
    """Where the path is in the block: each line that names any first part of it (up to a space or a slash) names
    it whole; returns the lines that name it."""
    starts = {path[:i] for i, ch in enumerate(path) if ch in " /" and i > len(path) // 2}
    for ln in lines:
        if ln.startswith("    "):                          # a command stands whole on its own line, as before
            continue
        for s in starts:
            assert s not in ln or path in ln, f"a line holds part of the path {path!r}: {ln!r}"
    return [ln for ln in lines if path in ln and not ln.startswith("    ")]


def prose_fits(lines, *alone):
    for ln in lines:
        if ln.startswith("    ") or ln in alone:
            continue
        assert len(ln) <= 100 and "…" not in ln, f"a line of the block is cut or wider than 100 columns: {ln!r}"


@pytest.mark.parametrize("road", ["long", "short"])
def test_G18_1_P28_a_folder_path_that_holds_a_space_stands_whole_on_a_line_of_its_own(world, road):
    """A folder whose name holds a space: under a path longer than the width, and under one that would fit."""
    home, tmp = world
    lane = lane_at(tmp, "d" * 110, "work", "my lane") if road == "long" else lane_at(tmp, "work", "my lane")
    short = L._short(lane)
    for argv in (["setup", "--folder", lane, "--apply"], ["uninstall", "--folder", lane, "--apply"]):
        code, text = run(*argv)
        assert code == 0, text
        lines = block(text)
        named = held_whole(lines, short)
        assert named == ["  " + short], (argv[0], named, lines)
        prose_fits(lines, "  " + short)


def test_G18_1_P28_a_long_path_with_no_space_stands_whole_on_a_line_of_its_own(world):
    home, tmp = world
    lane = lane_at(tmp, "e" * 110, "work", "lane")
    short = L._short(lane)
    code, text = run("setup", "--folder", lane, "--apply")
    assert code == 0, text
    lines = block(text)
    assert held_whole(lines, short) == ["  " + short], lines
    prose_fits(lines, "  " + short)


def test_G18_1_P28_a_short_path_with_no_space_stays_in_its_sentence(world):
    home, tmp = world
    lane = lane_at(tmp, "work", "lane")
    code, text = run("setup", "--folder", lane, "--apply")
    assert code == 0, text
    lines = block(text)
    assert any(native("Pit Board's own files go in ~/.pitboard;") in ln for ln in lines), lines
    prose_fits(lines, "  " + L._short(lane))               # this run's own folder may be wider than a line: then alone


@pytest.mark.parametrize("as_json", [False, True])
def test_G18_1_P28_nothing_but_text_leaves_pit_board_from_a_block(world, as_json):
    """Every block-making command here, plain and as JSON: no character a terminal or a reader would not show as
    text (a line feed aside), in the printed lines, in the JSON's own text, or in any of its strings."""
    home, tmp = world
    lane = lane_at(tmp, "f" * 110, "work", "my lane")
    more = ["--json"] if as_json else []
    for argv in (["setup", "--folder", lane, "--apply"], ["uninstall", "--folder", lane, "--apply"],
                 ["setup", "--folder", lane, "--apply"], ["uninstall", "--apply"]):
        code, text = run(*argv, *more)
        assert code == 0, (argv, text)
        assert not CONTROL.search(text), (argv, text)
        if as_json:
            assert not re.search(r"\\u00[01][0-9a-fA-F]|\\u007[fF]", text), (argv, text)
            obj = json.loads(text.strip().splitlines()[-1])
            strings = []

            def walk(v):
                if isinstance(v, str):
                    strings.append(v)
                elif isinstance(v, dict):
                    for x in v.values():
                        walk(x)
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
            walk(obj)
            assert not any(CONTROL.search(s.replace("\n", "")) for s in strings), (argv, obj)


# ---------------------------------------------------------------- the marks: none leaves Pit Board, and one owner
MARK = "�"                                          # the one rule's visible mark (P123)


def every_string(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from every_string(x)
    elif isinstance(v, list):
        for x in v:
            yield from every_string(x)


@pytest.mark.skipif(sys.platform == "win32", reason=C0_IN_A_NAME)
def test_G18_1_P28_a_folder_named_with_the_marks_own_character_comes_out_by_the_rule_whole(world):
    """A person's value can never carry the mark: the character in a folder's name is shown by the one rule (P123)
    before the path is marked, so the name comes out whole, the mark in its place, nothing split, nothing lost."""
    home, tmp = world
    lane = lane_at(tmp, "work", "my\x1e lane")                     # a space too: the name stands alone, whole
    shown = L._short(lane).replace("\x1e", MARK)
    for argv in (["setup", "--folder", lane, "--apply"], ["uninstall", "--folder", lane, "--apply"]):
        code, text = run(*argv)
        assert code == 0, text
        assert L.PATH_MARK not in text, (argv, text)
        lines = block(text)
        assert held_whole(lines, shown) == ["  " + shown], (argv[0], lines)
    for argv in (["setup", "--folder", lane, "--apply", "--json"], ["uninstall", "--folder", lane, "--apply", "--json"]):
        code, text = run(*argv)
        assert code == 0 and L.PATH_MARK not in text, (argv, text)
        tell = json.loads(text)["data"]["tell"]
        assert any(f"\n  {shown}\n" in item for item in tell), (argv, tell)


# Each command of the command table, and uninstall, by the roads that make its "tell the person" list where it has
# one. A command added to the table is red here until it has its line: the list is not typed by hand alone.
def roads(home, lane):
    return {
        "setup": [["setup", "--minimal", "--apply"], ["setup", "--folder", lane, "--apply"],
                  ["setup", "--folder", str(home)], ["setup", "--minimal"]],
        "uninstall": [["uninstall"], ["uninstall", "--folder", lane, "--apply"], ["uninstall", "--apply"]],
        "page": [["page"]],
        "hook": [["hook", "SessionStart"], ["hook", "UserPromptSubmit"], ["hook", "Stop"]],
        "add": [["add", "--title", "a title"]],
        "update": [["update", "A1", "--title", "a new title"]],
        "answer": [["answer", "A1", "--answer", "yes"]],
        "ok": [["ok", "A1"]], "no": [["no", "A1"]], "done": [["done", "A1"]],
        "withdraw": [["withdraw", "A1", "--reason", "r"]], "reopen": [["reopen", "A1", "--reason", "r"]],
        "note": [["note", "the tests of the import pass"]], "notes": [["notes"]],
        "list": [["list", "--all"], ["list", "--all-lanes"]], "board": [["board", "--plain"], ["board", "--all"]],
        "status": [["status", "--plain"]], "show": [["show", "A1"]], "lane": [["lane"]], "lanes": [["lanes"]],
        "export": [["export"]], "version": [["version"]], "self-update": [["self-update", "--check"]],
        "shortcut": [["shortcut"]],
    }


@pytest.mark.parametrize("more", [[], ["--json"]], ids=["plain", "json"])
def test_G18_1_P28_no_mark_leaves_pit_board_by_any_command(world, monkeypatch, more):
    """Every command, plain and as JSON: the printed lines, the JSON answer's every text (its "tell" and uninstall's
    "next" among them), and every file in Pit Board's home after, its log too. From reading: a tell list reaches no
    hook's output and no log line (a hook prints its own words, and the log is written with its own); both are read
    here all the same. No value here holds the mark's own character, so any found is a mark that leaked. Each form
    runs the roads in a world of its own, so a change one run makes is never missing from the other's."""
    home, tmp = world
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("PITBOARD_LANE", "leak-lane")
    lane = lane_at(tmp, "g" * 110, "work", "my lane x")
    table = roads(home, lane)
    assert set(table) == set(cli.COMMANDS) | {"uninstall"}, set(table) ^ (set(cli.COMMANDS) | {"uninstall"})
    seen, faults = 0, []
    for name in sorted(table):
        if name == "page":                                   # the page's own stop names a path of the person's
            assert run("setup", "--minimal", "--apply")[0] == 0
            views = home / ".pitboard" / "views"
            views.mkdir(exist_ok=True)
            (views / "asks.html").write_text("<p>my own notes</p>\n")
        for argv in table[name]:
            out, err = io.StringIO(), io.StringIO()
            cli.main(argv + more, stdout=out, stderr=err)
            text = out.getvalue() + err.getvalue()
            seen += "tell the person 1 of" in text
            if L.PATH_MARK in text:
                faults.append(f"{' '.join(argv + more)}: the mark in what was printed")
            for ln in out.getvalue().splitlines() if more else []:
                obj = json.loads(ln) if ln.startswith("{") else None
                if obj is not None and any(L.PATH_MARK in s for s in every_string(obj)):
                    faults.append(f"{' '.join(argv + more)}: the mark in a text of the JSON answer")
    for p in (home / ".pitboard").rglob("*"):
        if p.is_file() and L.PATH_MARK.encode() in p.read_bytes():
            faults.append(f"the mark in Pit Board's file {p.name}")
    assert seen >= 5, f"only {seen} answers held a tell list: the roads do not reach the blocks"
    assert not faults, "\n".join(faults)


def test_G18_1_P28_one_function_owns_the_marks():
    """Only path_in writes the mark and only tell_lines reads it: no other line of Pit Board names it."""
    import pathlib
    root = pathlib.Path(L.__file__).parent
    names = []
    for f in sorted(root.glob("*.py")):
        for n, ln in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "PATH_MARK" in ln or "\\x1e" in ln or "\x1e" in ln:
                names.append((f.name, ln.strip()))
    assert all(f == "leave.py" for f, _ in names), names
    assert "\x1e" not in (root / "leave.py").read_text(encoding="utf-8")      # the mark as an escape, never raw
    uses = [ln for _, ln in names if not ln.startswith(("PATH_MARK =", "#"))]
    assert len(uses) == 3, uses        # path_in's one, and tell_lines' two (its sentence's, its commands')


@pytest.mark.parametrize("text", ["an odd \x1e~/a b mark", "two \x1e~/a\x1e and one \x1e more", "\x1e", "a\x1eb\nc\x1e d"])
def test_G18_1_P28_an_odd_or_unmatched_mark_is_taken_out_and_the_line_goes_out_plain(text):
    """Never an exception, never a dropped line: the sentence as it was, the marks out, and its command too."""
    plain = text.replace(L.PATH_MARK, "")
    said, *commands = plain.split("\n")
    head = "tell the person 1 of 1: "
    assert L.tell_lines(text, L.WRAP, head=head) == [(head + said).rstrip()] + ["    " + c for c in commands]
    assert "\n".join(L.tell_lines(text)) == plain


def test_G18_1_P28_the_json_tell_puts_a_path_alone_by_its_space_only_and_keeps_count_and_numbering(world):
    home, tmp = world
    spaced = lane_at(tmp, "work", "my lane")
    code, text = run("setup", "--folder", spaced, "--apply", "--json")
    assert code == 0, text
    obj = json.loads(text)
    tell, short = obj["data"]["tell"], L._short(spaced)
    assert len(tell) == len([ln for ln in block(obj["message"]) if ln.startswith("tell the person ")]), tell
    first = tell[0].split("\n")
    assert first[1] == "  " + short and first[2].startswith("  ") and not first[2].startswith("   "), first
    last = tell[-1].split("\n")
    if os.name == "nt":                                      # P216: each window's own line, none of them set in
        assert last[1:] == W.said([W.own_argv(home / ".pitboard", "uninstall", "--folder", spaced, "--apply")]).split(
            "\n"), last
    else:
        assert last[-1].startswith(L._shell(os.path.join(str(home), ".pitboard", "bin", "pitboard"))), last
    long = lane_at(tmp, "h" * 110, "lane")                   # no space: the width never decides in JSON
    code, text = run("setup", "--folder", long, "--apply", "--json")
    assert code == 0, text
    item = json.loads(text)["data"]["tell"][0]
    assert L._short(long) in item.split("\n")[0], item


def test_G18_1_P28_uninstalls_next_keeps_a_path_inside_its_sentence():
    said = "Pit Board's uninstall changed nothing: the setting in \x1e~/my dir/settings.json\x1e runs it."
    assert L.tell_lines(said, in_sentence=True) == [said.replace("\x1e", "")]


def test_G18_1_P28_the_mark_is_not_counted_in_the_width():
    p = "/" + "p" * 97                                        # 98: two spaces in, a line of exactly 100
    lines = L.tell_lines(f"one {L.PATH_MARK}{p}{L.PATH_MARK} two", 100)
    assert "  " + p in lines and all(len(ln) <= 100 for ln in lines), lines
    words = "w" * 50 + " " + L.PATH_MARK + "/" + "q" * 48 + L.PATH_MARK          # 100 without the marks
    assert L.tell_lines(words, 100) == [words.replace(L.PATH_MARK, "")]
    longer = "/" + "r" * 98                                   # 99: it would not fit two spaces in, so it stands alone
    assert "  " + longer in L.tell_lines(f"one {L.PATH_MARK}{longer}{L.PATH_MARK} two", 100)


def test_G18_1_P28_uninstalls_next_from_a_sentence_holds_its_path_inside_it_and_no_mark(tmp_path, monkeypatch):
    """The one road where uninstall's "next" is a sentence of the block (P133: the account's status line names the
    wrapper of a home where nothing that runs is left): the home's path, which holds a space, is inside that
    sentence there with no mark, and on a line of its own in the block and in the JSON item."""
    import shutil
    from test_g18_3_p133_a_home_the_status_line_setting_names import NO_RECORD, other_case
    from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import WORLDS, World
    w = World(tmp_path / "n", monkeypatch, WORLDS[0], pb="other pb")
    other_case(w, NO_RECORD)
    shutil.rmtree(w.other / "bin")
    shutil.rmtree(w.other / "pitboard")
    monkeypatch.delenv("PITBOARD_HOME")
    short = native("~/other pb")
    for argv in (["uninstall", "--apply", "--json"], ["uninstall", "--json"]):     # its stop, and its plan
        code, text = run(*argv)
        obj = json.loads(text)
        nxt, tell = obj["data"]["next"], obj["data"]["tell"]
        assert code == 11 and "nothing of Pit Board's that runs is left there" in nxt, (argv, code, obj)
        assert f"wrapper of {short}, and" in nxt and "\n" not in nxt and L.PATH_MARK not in text, (argv, nxt)
        assert any(f"\n  {short}\n" in item for item in tell), (argv, tell)
    code, text = run("uninstall", "--apply")
    assert code == 11 and L.PATH_MARK not in text and "  " + short in block(text), text
