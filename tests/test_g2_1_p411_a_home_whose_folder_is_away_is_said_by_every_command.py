"""P411 (G2.1): where Pit Board's home is a link to a folder that is not there (a drive not attached), every command
says so, not setup alone (P406).

Seen 2026-12-23 on Linux by whole commands, with an ask on record and the folder then taken away: `list` said "no asks
are on record here", `lanes` "no lane yet", `add` ended "unexpected error: FileNotFoundError", and `uninstall --apply`
took Pit Board off and said "Pit Board holds no ask of yours here"."""
import json
import os
import re

import pytest

from conftest import make_link, unreadable
from pitboard import cli, hooks, leave
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import (  # noqa: F401
    A, ADD, LANE, OFF, ONE_OFF, SETUP, SID, done, flat, run, w)
from test_g18_3_p324_uninstall_never_goes_through_a_link_in_pit_boards_home import plant
from told import told

FALSE = ("no asks are on record", "no lane yet", "no open ask", "has no lane", "not found", "unexpected error",
         "FileNotFoundError", "no ask of yours", "could not be read")
RUNS = [ADD, ("ok", "A1") + LANE, ("no", "A1") + LANE, ("answer", "A1", "--answer", "x") + LANE,
        ("withdraw", "A1", "--reason", "x") + LANE, ("list",) + LANE, ("list", "--all-lanes"), ("board",),
        ("board",) + LANE, ("show", "A1") + LANE, ("lanes",), ("export",) + LANE, ("page",), OFF, OFF + A, ONE_OFF,
        ONE_OFF + A]


def set_up(w, monkeypatch, which="the home itself", junction=False):  # noqa: F811
    """Pit Board set up behind a link, with one ask; then the link's folder is away: (the link, the folder, away)."""
    monkeypatch.setenv("COLUMNS", "400")
    drive, link = w.top / "drive", w.pb
    (drive / "pb").mkdir(parents=True)
    to = drive / "pb"
    if which == "a folder above it":
        link, to = w.user / "kept", drive
        monkeypatch.setenv("PITBOARD_HOME", str(link / "pb"))
    if junction:                                              # on Windows a real one; elsewhere a link that
        plant(link, to, monkeypatch)                          # os.path.islink does not see (P324)
    else:
        make_link(str(to), str(link), target_is_directory=True)
    done(*SETUP + A)
    done(*ADD)
    if os.name != "nt":                                       # setup for one folder is refused on Windows
        done("setup", "--folder", w.lane, "--apply")
    if w.log.exists():
        w.log.unlink()
    away = w.top / "away"
    os.rename(drive, away)
    return str(link), os.path.realpath(to), lambda: os.rename(away, drive)


def named(said, link, to, cut=False):
    """`cut`: `version` ends a path that is longer than its line with an ellipsis (GitHub's Windows has such a one)."""
    link, to = leave._short(link), leave._short(to)
    m = re.search(re.escape(f"{link} is a link, and the folder it leads to, ") + "(.+?) ?, is not there[.]", flat(said))
    return bool(m) and (m[1] == to or cut and len(m[1]) > 60 and m[1][-1] == "\u2026" and to.startswith(m[1][:-1]))


@pytest.mark.parametrize("which", ["the home itself", "a folder above it"])
@pytest.mark.parametrize("argv", RUNS, ids=" ".join)
def test_G2_1_P411_every_command_names_the_link_and_the_folder_that_is_away(w, monkeypatch, which, argv):  # noqa: F811
    if os.name == "nt" and "--folder" in argv:
        pytest.skip("setup for one folder stops on Windows: it counts no sessions")
    link, to, _ = set_up(w, monkeypatch, which)
    before = w.tree()
    code, said = run(*[str(w.lane) if a == "LANE" else a for a in argv])
    assert code == (leave.INCOMPLETE if argv[0] == "uninstall" else cli.LOG_UNWRITTEN), (code, said)
    assert named(said, link, to) and not [x for x in FALSE if x in said], said
    words, _ = told(said) or ([""], None)
    assert len(words) == 1 and "Make that folder reachable" in words[0] and "take the link away" in words[0], said
    assert w.tree() == before and not w.log.exists(), "something was changed, or Claude Code's own command was started"


@pytest.mark.parametrize("argv", [ADD, ("list",) + LANE, ("lanes",), OFF + A, SETUP, SETUP + A], ids=" ".join)
def test_G2_1_P411_a_junction_to_a_folder_that_is_away_is_named_as_a_link_is(w, monkeypatch, argv):  # noqa: F811
    """os.path.islink is false for a junction, the link a person makes on Windows with no right of its own."""
    link, to, _ = set_up(w, monkeypatch, junction=True)
    before = w.tree()
    code, said = run(*argv)
    assert code == {"setup": 6, "uninstall": leave.INCOMPLETE}.get(argv[0], cli.LOG_UNWRITTEN), (code, said)
    assert named(said, link, to) and not [x for x in FALSE + ("permission",) if x in said], said
    assert w.tree() == before and not w.log.exists()


def test_G2_1_P411_nothing_is_gone_once_the_folder_is_back(w, monkeypatch):  # noqa: F811
    """An open ask, an answer recorded before, and the person's own status line."""
    was = w.settings.read_bytes()
    link, to, back = set_up(w, monkeypatch)
    back()
    done("add", *LANE, "--title", "Which colour?", "--suggested", "Blue")
    done("answer", "A2", *LANE, "--by", "operator", "--answer", "green")
    log = w.pb / "lanes" / "walk-one.jsonl"
    lines = log.read_bytes()
    os.rename(w.top / "drive", w.top / "away")
    for argv in (OFF + A, ADD, ("ok", "A1") + LANE, SETUP + A):
        assert run(*argv)[0] != 0
    hook("session-start", source="startup")
    hook("user-prompt-submit", prompt="ok A1")
    back()
    assert log.read_bytes() == lines and "green" in run("show", "A2", *LANE)[1] and "Merge it?" in run("list", *LANE)[1]
    done("ok", "A1", *LANE)
    done(*OFF + A)
    assert w.settings.read_bytes() == was


@pytest.mark.parametrize("step", ["the folder is there again", "the link is taken away"])
def test_G2_1_P411_each_half_of_the_step_works(w, monkeypatch, step):  # noqa: F811
    link, to, back = set_up(w, monkeypatch)
    if step == "the folder is there again":
        back()
        assert "Merge it?" in run("list", *LANE)[1]
        assert run("ok", "A1", *LANE)[0] == 0
    else:
        os.unlink(link)
        assert run(*ADD)[0] == 0 and "Merge it?" in run("list", *LANE)[1]
    code, said = run(*OFF + A)
    text = w.settings.read_text()
    assert code == 0 and ".pitboard" not in text, (code, said)
    assert ("echo mine" in text) is (step == "the folder is there again"), text      # it was kept in that folder


def hook(name, **more):
    out = hooks.handle(name, json.dumps({"session_id": SID, "cwd": os.getcwd(), **more}))
    return "" if out is None else out["hookSpecificOutput"]["additionalContext"]


def test_G2_1_P411_the_session_start_and_a_typed_ok_name_the_link_and_other_prompts_say_nothing(
        w, monkeypatch):  # noqa: F811
    link, to, back = set_up(w, monkeypatch)
    before = w.tree()
    start = hook("session-start", source="startup")
    assert "Pit Board could not read its asks" in start and named(start, link, to), start
    assert "Make that folder reachable" in start and "\n" not in start and "log could not" not in start, start
    assert hook("user-prompt-submit", prompt="go on") == "" and hook("stop") == ""
    typed = hook("user-prompt-submit", prompt="ok A1")
    assert "was not recorded" in typed and named(typed, link, to) and "FileNotFoundError" not in typed, typed
    assert w.tree() == before
    back()
    assert "Merge it?" in run("list", *LANE)[1]               # the ask is open still: the ok is typed once more


def test_G2_1_P411_version_names_the_link_and_the_status_line_is_never_empty(w, monkeypatch):  # noqa: F811
    link, to, _ = set_up(w, monkeypatch)
    code, said = run("version")
    assert code == 0 and named(said, link, to, cut=True), said
    out = cli.cmd_status(cli._status_parser().parse_args(["status", "--lane", "walk-one"]))
    assert "could not read its asks" in out.message and "is a link" in out.message, out.message


@pytest.mark.parametrize("why", [PermissionError(13, "Permission denied"), OSError(5, "Input/output error")], ids=repr)
def test_G2_1_P411_a_folder_that_could_not_be_looked_at_is_never_said_to_be_away(w, monkeypatch, why):  # noqa: F811
    link, to, back = set_up(w, monkeypatch)
    assert leave.away(link, "", "")
    real = os.lstat

    def lstat(p, *a, **k):
        if os.path.abspath(os.fspath(p)) == to:
            raise why
        return real(p, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(os, "lstat", lstat)
        assert leave.away(link, "", "") is None


def test_G2_1_P411_a_drive_closed_to_reading_is_said_as_not_read_not_as_away(w, monkeypatch):  # noqa: F811
    link, to, back = set_up(w, monkeypatch)
    back()
    unreadable(w.top / "drive")                               # on Windows a name in it still answers: the asks are read
    for argv in (("list",) + LANE, ("lanes",), OFF):
        code, said = run(*argv)
        assert "is not there" not in said and "no asks are on record" not in said, said
        assert os.name == "nt" or (code != 0 and "could not be read" in said), (code, said)


@pytest.mark.skipif(os.name == "nt", reason="setup for one folder stops on Windows: it counts no sessions")
def test_G2_1_P411_uninstall_stops_too_where_only_a_folders_own_home_is_away(w, monkeypatch):  # noqa: F811
    done(*SETUP + A)
    drive, link = w.top / "drive", w.user / "other"
    (drive / "pb").mkdir(parents=True)
    make_link(str(drive / "pb"), str(link), target_is_directory=True)
    monkeypatch.setenv("PITBOARD_HOME", str(link))
    done("setup", "--folder", w.lane, "--apply")
    done(*ADD)
    monkeypatch.delenv("PITBOARD_HOME")
    os.rename(drive, w.top / "away")
    before = w.tree()
    for argv in (OFF + A, ("uninstall", "--folder", str(w.lane), "--apply")):
        code, said = run(*argv)
        assert code == leave.INCOMPLETE and named(said, str(link), str(drive / "pb")), (code, said)
    assert w.tree() == before
