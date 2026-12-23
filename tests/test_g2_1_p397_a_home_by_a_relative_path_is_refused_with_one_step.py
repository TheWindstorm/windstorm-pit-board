"""P397 (G2.1): PITBOARD_HOME is not a full path.

Seen on Linux with 0.1.6: with PITBOARD_HOME=rel-pb an ask added in one folder went to that folder's rel-pb, and a
session that started in another folder made a second home there, with asks of its own. Setup wrote the relative path
into the settings, so the status line ran from one folder only.

No command makes such a path a full one by itself. What writes refuses, with one step; what reads shows what is there
and says it; a hook makes nothing; uninstall takes off what an older setup wrote. Each test compares the whole made
account before and after: names, bytes and modes."""
import io
import json
import os
import shlex

import pytest

import winform as W
from pitboard import cli, leave
from pitboard import setup as S
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import done, flat, run, w  # noqa: F401
from test_g18_1_p391_a_setup_that_stops_leaves_everything_as_it_was import CLAUDES, differs, whole
from test_g6_3_p20_one_block import block_faults
from told import told

REL, SAID = "rel-pb", "PITBOARD_HOME is not a full path: rel-pb"
SID = "00000000-0000-4000-8000-000000000397"
KEY = ("--lane", "walk-one")
WRITES = {
    "add": ("add", *KEY, "--title", "Second?", "--suggested", "Yes"),
    "update": ("update", "A1", *KEY, "--title", "Another?"),
    "answer": ("answer", "A1", *KEY, "--by", "operator", "--answer", "Yes"),
    "ok": ("ok", "A1", *KEY),
    "no": ("no", "A1", *KEY),
    "done": ("done", "A1", *KEY),
    "withdraw": ("withdraw", "A1", *KEY, "--reason", "not needed"),
    "reopen": ("reopen", "A1", *KEY, "--reason", "not yet"),
    "page": ("page",),
    "list --seen": ("list", *KEY, "--seen"),
    "self-update --pin": ("self-update", "--pin", "0.1.6"),
    "self-update --unpin": ("self-update", "--unpin"),
    "setup, the plan": ("setup", "--minimal"),
    "setup": ("setup", "--minimal", "--apply"),
    "setup for one folder, the plan": ("setup", "--folder", "LANE"),
    "setup for one folder": ("setup", "--folder", "LANE", "--apply"),
}
READS = {"list": ("list", *KEY), "every lane": ("list", "--all-lanes"), "board": ("board", *KEY),
         "show": ("show", "A1", *KEY), "lane": ("lane", *KEY), "lanes": ("lanes",), "export": ("export", *KEY),
         "version": ("version",), "list --json": ("list", *KEY, "--json")}
HOOKS = ("session-start", "user-prompt-submit", "stop", "cwd-changed", "session-end", "pre-tool-use")


@pytest.fixture
def r(w, monkeypatch):  # noqa: F811
    """Two folders. In `one` stands a home with an ask, as an older version left it; in `two` there is none."""
    w.one, w.two = w.top / "one", w.top / "two"
    for d in (w.one, w.two):
        d.mkdir()
    w.home = w.one / REL
    monkeypatch.setenv("PITBOARD_HOME", str(w.home))
    done("add", *KEY, "--title", "Merge it?", "--suggested", "Yes")
    monkeypatch.setenv("PITBOARD_HOME", REL)
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    return w


def value_in(line):
    """The home a printed step's line sets, as that shell reads it: on Windows PowerShell's line is read."""
    if os.name != "nt":
        word, = shlex.split(line)[1:]
        assert line.startswith("export "), line
        return word.partition("=")[2]
    ps = line.split("\n")[1]
    assert ps.startswith("$env:PITBOARD_HOME = '") and ps.endswith("'"), line
    return ps[len("$env:PITBOARD_HOME = '"):-1].replace("''", "'")


@pytest.mark.parametrize("where", ["a home is there", "none is there"])
@pytest.mark.parametrize("name", WRITES)
def test_G2_1_P397_what_writes_refuses_a_relative_home_before_any_write_and_names_the_step(r, monkeypatch, name, where):
    monkeypatch.chdir(r.one if where == "a home is there" else r.two)
    argv = [r.lane if a == "LANE" else a for a in WRITES[name]]
    before = whole(r)
    code, said = run(*argv)
    assert not differs(before, whole(r)), (differs(before, whole(r)), said)
    assert code in (2, 14) and SAID in flat(said) and not r.log.exists(), (code, said)
    items, line = told(said)
    short = said.replace(value_in(line), "/x")                # the made world's long path is not what the width is about
    faults = block_faults(short)
    if len(value_in(line)) > 80:                              # nor is the one line more it takes
        faults = [f for f in faults if f != "the block is 8 lines, more than 7"]
    assert not faults, (faults, said)
    assert len(items) == 1 and "Set PITBOARD_HOME to" in items[0], said
    if where == "a home is there":                            # its full path is the value: the ask is found again
        assert os.path.samefile(value_in(line), r.home), said
        monkeypatch.setenv("PITBOARD_HOME", value_in(line))
        monkeypatch.chdir(r.two)
        assert "Merge it?" in run("list", *KEY)[1]
    else:
        assert "a full path" in items[0] and str(r.home) not in said, said


@pytest.mark.parametrize("name", READS)
def test_G2_1_P397_what_only_reads_shows_what_is_there_and_says_it_once(r, monkeypatch, name):
    monkeypatch.chdir(r.one)
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(list(READS[name]), stdout=out, stderr=err) == 0
    assert flat(err.getvalue()).count(SAID) == 1 and SAID not in flat(out.getvalue()), (out.getvalue(), err.getvalue())
    if name in ("list", "every lane", "board", "show", "export", "list --json"):
        assert "Merge it?" in out.getvalue(), out.getvalue()
    monkeypatch.chdir(r.two)                                  # and makes no home where none is
    before = whole(r)
    code, said = run(*READS[name])
    assert not differs(before, whole(r)) and flat(said).count(SAID) == 1, (code, differs(before, whole(r)), said)


def hook(monkeypatch, name, **more):
    obj = dict({"session_id": SID, "hook_event_name": name, "cwd": os.getcwd(), "source": "startup",
                "session_title": "Walk one"}, **more)
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(json.dumps(obj)))
    code, said = run("hook", name)
    assert code == 0, said
    return json.loads(said)["hookSpecificOutput"].get("additionalContext", "") if said else ""


@pytest.mark.parametrize("where", ["a home is there", "none is there"])
def test_G2_1_P397_a_hook_makes_no_home_and_the_session_start_tells_the_agent_the_step(r, monkeypatch, where):
    monkeypatch.chdir(r.one if where == "a home is there" else r.two)
    before, said = whole(r), {}
    for name in HOOKS:
        said[name] = hook(monkeypatch, name, prompt="how are you?", tool_name="CronCreate")
    typed = hook(monkeypatch, "user-prompt-submit", prompt="ok A1")
    board = hook(monkeypatch, "user-prompt-submit", prompt="/board")
    assert not differs(before, whole(r)), differs(before, whole(r))
    start = said.pop("session-start")
    assert SAID in start and "Set PITBOARD_HOME to" in start and "Tell the operator" in start, start
    assert (str(r.home) in start) is (where == "a home is there"), start
    assert not any(said.values()), said                       # nothing to say where nothing was asked of Pit Board
    for text in (typed, board):                               # a typed answer is never dropped in silence
        assert SAID in text and "was not recorded" in text and "Set PITBOARD_HOME to" in text, text


@pytest.mark.parametrize("where", ["a home is there", "none is there"])
def test_G2_1_P397_the_status_line_says_it_could_not_read_and_is_never_empty(r, monkeypatch, where):
    monkeypatch.chdir(r.one if where == "a home is there" else r.two)
    before = whole(r)
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(json.dumps({"session_id": SID})))
    code, said = run("status")
    assert code == 0 and said.startswith("Pit Board could not read its asks (" + SAID), (code, said)
    assert not differs(before, whole(r)), differs(before, whole(r))


def older_setup(r, monkeypatch, *argv):  # noqa: F811
    """What a setup before this row did, run in `one`: this row's own stops are stood out of the way."""
    monkeypatch.chdir(r.one)
    with monkeypatch.context() as m:
        m.setattr(leave, "part_home", lambda: None, raising=False)
        code, said = run(*argv, "--apply")
    assert code == 0, said


def command(path):
    return (json.loads(path.read_text(encoding="utf-8")).get("statusLine") or {}).get("command") if path.exists() else None


@pytest.mark.parametrize("named", ["not set", "relative", "full"])
@pytest.mark.parametrize("where", ["one", "two"])
def test_G2_1_P397_uninstall_takes_off_what_an_older_setup_wrote_with_a_relative_home(r, monkeypatch, where, named):
    older_setup(r, monkeypatch, "setup", "--minimal")
    assert REL in command(r.settings) and str(r.home) not in command(r.settings)              # the world this is about
    monkeypatch.chdir(r.one if where == "one" else r.two)
    if named == "not set":
        monkeypatch.delenv("PITBOARD_HOME")
    elif named == "full":
        monkeypatch.setenv("PITBOARD_HOME", str(r.home))
    code, said = run("uninstall", "--apply")
    left = {n for n in os.listdir(r.home)}
    if where == "one" or named == "full":                     # the home is found: all of it goes, the asks stay
        assert command(r.settings) == "echo mine" and left == {"lanes"}, (left, said)
    elif named == "relative":                                 # not from here: the setting goes, its home is spoken of
        assert command(r.settings) is None and "lanes" in left, said
    else:                                                     # nothing tells whose it is: named, never silent
        assert REL in command(r.settings) and f"{REL}{os.sep}{leave.wrapper_name()}" in flat(said), said
    assert f"named {REL}" in flat(said) and "other folders" in flat(said), said


@pytest.mark.skipif(os.name == "nt", reason="setup for one folder is refused on Windows")
@pytest.mark.parametrize("named", ["not set", "relative", "full"])
@pytest.mark.parametrize("where", ["one", "two", "the folder"])
@pytest.mark.parametrize("alone", [False, True], ids=["the whole", "that folder alone"])
def test_G2_1_P397_uninstall_takes_a_relative_home_out_of_a_folders_settings(r, monkeypatch, where, named, alone):
    ls = r.lane / ".claude" / "settings.local.json"
    mine = ls.read_text()
    older_setup(r, monkeypatch, "setup", "--folder", r.lane)
    assert json.loads(ls.read_text())["env"]["PITBOARD_HOME"] == REL and command(ls).startswith(REL)
    monkeypatch.chdir({"one": r.one, "two": r.two, "the folder": r.lane}[where])
    if named == "not set":
        monkeypatch.delenv("PITBOARD_HOME")
    elif named == "full":
        monkeypatch.setenv("PITBOARD_HOME", str(r.home))
    code, said = run("uninstall", *(["--folder", r.lane] if alone else []), "--apply")
    assert ls.read_text() == mine and not (r.lane / ".claude" / leave.FOLDER_RECORD).exists(), said
    if not alone:
        assert (set(os.listdir(r.home)) == {"lanes"}) is (where == "one" or named == "full"), said
        assert f"named {REL}" in flat(said) and "other folders" in flat(said), said


@pytest.mark.skipif(os.name == "nt", reason="setup for one folder is refused on Windows")
def test_G2_1_P397_a_folder_an_older_setup_gave_the_relative_home_gets_the_line_that_takes_it_out(r, monkeypatch):
    older_setup(r, monkeypatch, "setup", "--folder", r.lane)
    monkeypatch.chdir(r.lane)                                 # where its sessions run: its settings hand them the variable
    items, line = told(run("add", *KEY, "--title", "Second?", "--suggested", "Yes")[1])
    assert "settings.local.json" in items[0] and " uninstall --folder " in line, (items, line)
    start = hook(monkeypatch, "session-start")
    assert line in start, start
    code, said = run(*shlex.split(line)[1:])
    assert code == 0 and "PITBOARD_HOME" not in (r.lane / ".claude" / "settings.local.json").read_text(), said


def test_G2_1_P397_with_the_step_taken_setup_puts_the_full_path_in_place_of_the_relative_one(r, monkeypatch):
    older_setup(r, monkeypatch, "setup", "--minimal")
    monkeypatch.setenv("PITBOARD_HOME", str(r.home))
    monkeypatch.chdir(r.two)
    done("setup", "--minimal", "--apply")
    assert leave.reads_as(command(r.settings), S.wrapper_path(str(r.home))) is True, command(r.settings)
    assert S.original_from_wrapper(S.wrapper_path(str(r.home))) == "echo mine"      # the person's own, still kept
    done("uninstall", "--apply")
    assert command(r.settings) == "echo mine"


def test_G2_1_P397_control_a_full_path_and_none_go_on_as_before(r, monkeypatch):
    monkeypatch.chdir(r.two)
    for named in (str(r.home), None):
        monkeypatch.setenv("PITBOARD_HOME", named) if named else monkeypatch.delenv("PITBOARD_HOME")
        code, said = run(*WRITES["add"])
        assert code == 0 and "full path" not in said, said
        code, said = run("list", *KEY)
        assert code == 0 and "Second?" in said and "full path" not in said, said
    assert (r.user / ".pitboard" / "lanes").is_dir()


@pytest.mark.skipif(os.name == "nt", reason="Windows stood in; its own leg reads the real step above")
@pytest.mark.parametrize("top", ["my pb", "it's", "100% pb"])
def test_G2_1_P397_on_windows_the_step_sets_the_variable_in_each_shells_own_form(r, monkeypatch, top):
    at = r.top / top
    (at / REL / "lanes").mkdir(parents=True)
    monkeypatch.chdir(at)
    full = str(at / REL)
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        code, said = run(*WRITES["add"])
    line = told(said)[1] or ""
    ps = "$env:PITBOARD_HOME = '" + full.replace("'", "''") + "'"
    bash = "export PITBOARD_HOME='" + full.replace("'", "'\\''") + "'"
    if "%" in full:
        assert line.split("\n")[:4] == [W.PS_LABEL, ps, W.BASH_LABEL, bash] and "%" in line.split("\n")[4], said
    else:
        assert line == "\n".join([W.PS_LABEL, ps, W.CMD_LABEL, f'set "PITBOARD_HOME={full}"', W.BASH_LABEL, bash]), said


def test_G2_1_P397_what_counts_as_a_full_path(monkeypatch):
    import ntpath
    for mod, full, part in ((os.path, "/x/pb", ("rel-pb", "./pb", "~/pb", "../pb")),
                            (ntpath, r"C:\x\pb", ("rel-pb", r"C:pb", r"\pb", "/c/pb", "~/pb"))):
        if mod is os.path and os.name == "nt":
            continue
        with monkeypatch.context() as m:
            m.setattr(leave.os, "path", mod)
            got = []
            for v in (full, "") + part:
                m.setenv("PITBOARD_HOME", v)
                got.append(leave.part_home())
        assert got == [None, None] + list(part), got


def test_G2_1_P397_a_folder_with_no_name_is_never_asked_about(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert S._nearest("rel-pb") == (os.curdir, "rel-pb")
