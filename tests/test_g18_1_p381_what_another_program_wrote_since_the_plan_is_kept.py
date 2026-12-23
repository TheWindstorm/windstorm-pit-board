"""P381 (G18.1): what another program writes into the settings file after setup read it for its plan is never lost.

Seen 2026-12-23 on Linux, in 0.1.6 and in the code after it: `pitboard setup --minimal --apply`, typed at a terminal,
waits at "Press Enter alone to go on". A program changed the settings file while it waited (another model, and a deny
rule); after Enter the file held what the plan had read, with Pit Board's status line, and nothing said so.

Setup now puts its one entry into the file as it stands at the write. Where the status line itself is another one now,
or the file is gone, is a link or cannot be read, it writes nothing there and names the one step. Each case runs twice:
changed while the command waits for the person's Enter, and changed after that, just before the write. One more runs at
a real terminal device, where the system has one (not on Windows). Uninstall then gives back the newer file.
"""
import io
import json
import os
import re

import pytest

from conftest import NO_CLAUDE_PATH, make_link
from pitboard import cli, folder, leave, setup

DENY = {"permissions": {"deny": ["Read(./secret)"]}}
WAITS, LATER = "while it waits for Enter", "just before the write"


def text(**d):
    return json.dumps(d, indent=4) + "\n"                       # the person's own layout


MINE = {"model": "opus", "statusLine": {"type": "command", "command": "echo mine"}}
KEPT = {                                                        # (what the plan reads, what stands there at the write)
    "a key added": (text(**MINE), text(**MINE, **DENY)),
    "a value changed": (text(**MINE), text(**dict(MINE, model="sonnet"))),
    "a key removed": (text(**MINE), text(statusLine=MINE["statusLine"])),
    "no file at the plan": (None, text(**DENY)),
}
STOPS = {                                                       # (what stands there at the write, why)
    "another status line": (text(**dict(MINE, statusLine={"type": "command", "command": "echo new"})),
                            "another status line is set in it now"),
    "the status line taken out": (text(model="opus"), "another status line is set in it now"),
    "the file gone": (None, "it is not there any more"),
    "emptied, to be written anew": ("", "it is empty now"),     # many programs empty a file first and write after
    "blanks only": (" \n", "it is empty now"),
    "a file cut in the middle": (text(**MINE)[:30], "could not be read"),
    "no object": ("[]\n", "is not a JSON object"),
}


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    for k, v in {"HOME": str(home), "USERPROFILE": str(home), "PITBOARD_HOME": str(home / "pb"),
                 "PATH": NO_CLAUDE_PATH, "PITBOARD_MACHINE": "studio-1"}.items():
        monkeypatch.setenv(k, v)
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    return home / ".claude" / "settings.json"


def put(path, what):
    if what is None:
        if os.path.lexists(path):
            os.unlink(path)
    else:
        path.write_bytes(what.encode("utf-8"))


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def set_up(monkeypatch, when, change):
    """`pitboard setup --minimal --apply`, with `change` made by "another program" at that moment."""
    name = "_own_eyes" if when == WAITS else "_make_home"
    real = getattr(cli, name)

    def then(*a):
        got = real(*a)
        change()
        return got
    monkeypatch.setattr(cli, name, then)
    try:
        return run("setup", "--minimal", "--apply")
    finally:
        monkeypatch.setattr(cli, name, real)


@pytest.mark.parametrize("when", [WAITS, LATER])
@pytest.mark.parametrize("case", list(KEPT))
def test_G18_1_P381_what_another_program_wrote_since_the_plan_is_kept(world, monkeypatch, case, when):
    at_plan, newer = KEPT[case]
    put(world, at_plan)
    code, out, err = set_up(monkeypatch, when, lambda: put(world, newer))
    now = json.loads(world.read_text(encoding="utf-8"))
    ours = now.pop("statusLine", {}).get("command", "")
    want = json.loads(newer)
    want.pop("statusLine", None)
    assert now == want and "statusline" in ours, (now, out, err)
    assert "that file changed since the plan was read: what it holds now is kept" in out + err, (out, err)
    baks = sorted(p for p in world.parent.iterdir() if p.name.startswith("settings.json.bak-"))
    assert [p.read_text(encoding="utf-8") for p in baks] == [newer], baks         # the backup is of the newer file
    code, out, err = run("uninstall", "--apply")
    assert code == 0 and world.read_text(encoding="utf-8") == newer, (code, out, err)


@pytest.mark.parametrize("when", [WAITS, LATER])
@pytest.mark.parametrize("case", list(STOPS) + ["a link now"])
def test_G18_1_P381_where_setup_cannot_decide_it_writes_nothing_there_and_names_the_step(world, monkeypatch, case, when):
    put(world, text(**MINE))
    other = world.parent / "other.json"
    if case == "a link now":
        put(other, text(**MINE))
        make_link(str(other), str(world.parent / "probe"))      # skips where this account may make none
        os.unlink(world.parent / "probe")

        def change():
            os.unlink(world)
            os.symlink(other, world)
        newer, why = text(**MINE), "it is a link now, or leads to another file"
    else:
        newer, why = STOPS[case]

        def change():
            put(world, newer)
    code, out, err = set_up(monkeypatch, when, change)
    said, home = " ".join(err.split()), world.parent.parent / "pb"
    assert (code, out) == (6, ""), (code, out, err)
    assert (world.read_text(encoding="utf-8") if os.path.lexists(world) else None) == newer
    assert os.path.islink(world) is (case == "a link now")
    assert why in said and "changed since the plan was read" in said, err
    assert err.count("tell the person 1 of 1: ") == 1, err          # P20: one block
    assert "Run setup once more: its plan then reads that file as it is now." in said, err
    assert "the system refused" not in said and not list(world.parent.glob("*.bak-*")), err
    if when == WAITS:
        assert "Nothing changed." in err and not home.exists(), err
        return
    assert "Setup wrote nothing to your settings file: " in err, err
    code, out, err = run("uninstall", "--apply")                 # the command it names takes the done steps back
    if case not in ("a file cut in the middle", "no object"):    # a file uninstall cannot read stops it, as before
        ours, said = home / leave.wrapper_name(), " ".join((out + err).split())
        if case == "a link now":                                 # the settings still hold the person's own command
            assert code == 0 and not home.exists(), (code, out, err)
        else:                                                    # P411: they do not: the file that holds it stays
            assert code == 0 and [p.name for p in home.iterdir()] == [ours.name], (code, out, err)
            assert leave.wrapper_read(str(ours)) == ("command", "echo mine") and "echo mine" not in said, said
            assert re.search(r"tell the person \d of \d: A status line command of your own, kept by", said), said
            assert "put a statusLine entry with that command into" in said, said
            ours.unlink()                                        # by hand, as the step says; setup's record is gone
            code, out, err = run("uninstall", "--apply")
            assert code == 0 and "Pit Board does not know who made it" in out and "before setup" not in out, out
    assert (world.read_text(encoding="utf-8") if os.path.lexists(world) else None) == newer


def test_G18_1_P381_with_no_status_line_at_the_plan_the_uninstall_after_a_stop_leaves_nothing(world, monkeypatch):
    put(world, text(model="opus"))
    newer = STOPS["another status line"][0]
    code, out, err = set_up(monkeypatch, LATER, lambda: put(world, newer))
    home = world.parent.parent / "pb"
    assert (code, out) == (6, "") and (home / leave.wrapper_name()).exists(), (code, out, err)
    code, out, err = run("uninstall", "--apply")
    assert code == 0 and not home.exists() and "status line command of your own" not in out + err, (code, out, err)
    assert world.read_text(encoding="utf-8") == newer


def test_G18_1_P381_a_link_made_since_that_the_system_does_not_follow_is_said_the_same_way(world, monkeypatch):
    """Windows follows no link an ordinary account made in some sessions (error 448, seen over ssh on Windows 11)."""
    put(world, text(**MINE))

    def change():
        def refused(path):
            raise OSError(22, "The path cannot be traversed because it contains an untrusted mount point")
        monkeypatch.setattr(leave, "link_target", refused)
    code, out, err = set_up(monkeypatch, WAITS, change)
    assert (code, out) == (6, "") and "it is a link now, or leads to another file" in " ".join(err.split()), (code, err)
    assert "Nothing changed." in err and world.read_text(encoding="utf-8") == text(**MINE), err


@pytest.mark.parametrize("when", [WAITS, LATER])
def test_G18_1_P381_emptied_with_no_status_line_before_is_not_written_over(world, monkeypatch, when):
    """No status line at the plan and none in the empty file: the two agree, and still the file is not as it was."""
    put(world, text(model="opus", **DENY))
    code, out, err = set_up(monkeypatch, when, lambda: put(world, ""))
    assert world.read_text(encoding="utf-8") == "", (code, out, err)
    assert (code, out) == (6, "") and "it is empty now" in " ".join(err.split()), (code, out, err)
    assert not list(world.parent.glob("*.bak-*")), list(world.parent.iterdir())


@pytest.mark.parametrize("when", [WAITS, LATER])
def test_G18_1_P381_a_file_made_since_the_plan_and_still_empty_is_not_written_either(world, monkeypatch, when):
    code, out, err = set_up(monkeypatch, when, lambda: put(world, ""))
    assert world.read_text(encoding="utf-8") == "" and code == 6, (code, err)
    assert "it is empty now" in " ".join(err.split()), err


@pytest.mark.parametrize("name", ["through_link", "link_target"])
def test_G18_1_P381_a_settings_file_whose_link_is_not_followed_at_the_plan_is_a_stop_with_its_step(world, monkeypatch,
                                                                                                  name):
    """Error 448 at the plan itself: named as a file that could not be read, never "unexpected error"."""
    put(world, text(**MINE))

    def refused(path):
        raise OSError(22, "The path cannot be traversed because it contains an untrusted mount point")
    monkeypatch.setattr(leave, name, refused)
    if name == "through_link":                                  # and so ends opening it, as Windows does
        monkeypatch.setattr(leave, "open", lambda p, *a, **k: refused(p) if str(p) == str(world) else open(p, *a, **k),
                            raising=False)
    code, out, err = run("setup", "--minimal", "--apply")
    assert (code, out) == (6, "") and "the settings file could not be read" in err, (code, out, err)
    assert "unexpected" not in err and err.count("tell the person 1 of 1: ") == 1, err
    assert world.read_text(encoding="utf-8") == text(**MINE) and "Nothing changed." in err, err


def test_G18_1_P381_setup_for_one_folder_never_asks_where_the_accounts_settings_file_leads(world, monkeypatch):
    """That road reads the account's file only for the command the wrapper carries on."""
    put(world, text(**MINE))

    def refused(path):
        raise OSError(22, "The path cannot be traversed because it contains an untrusted mount point")
    monkeypatch.setattr(leave, "link_target", refused)
    assert [i for i in setup.plan_minimal(setting=False) if i.name == "status line wrapper"]


@pytest.mark.skipif(os.name == "nt", reason="Windows gives a test no terminal device of this kind")
def test_G18_1_P381_at_a_real_terminal_a_deny_rule_added_before_the_enter_stays(world, monkeypatch):
    from test_g18_1_p28_own_eyes import at_terminal
    monkeypatch.delenv("PITBOARD_HOME")
    put(world, text(**MINE))
    newer = text(**MINE, **DENY)
    _, after, code, asked = at_terminal(["setup", "--minimal", "--apply"], b"\n", lambda: put(world, newer))[:4]
    now = json.loads(world.read_text(encoding="utf-8"))
    assert asked and now.get("permissions") == DENY["permissions"], (code, now, after)
    assert "statusline" in now["statusLine"]["command"], after


THEIRS = {"type": "command", "command": "echo folder"}


@pytest.mark.parametrize("before, newer, why", [
    (None, text(statusLine=THEIRS, **DENY), "got a statusLine of its own while setup ran"),
    (text(**DENY), "", "is empty now"),
    (text(**DENY), None, "is not there any more"),
], ids=["its own status line", "emptied, to be written anew", "the file gone"])
def test_G18_1_P381_a_folders_settings_file_changed_while_setup_ran_is_not_written_over(world, monkeypatch, tmp_path,
                                                                                       before, newer, why):
    """Setup for one folder reads the file again after Claude Code's own install; what it does not decide, it leaves."""
    put(world, text(**MINE))
    work = tmp_path / "work"
    (work / ".claude").mkdir(parents=True)
    local = work / ".claude" / "settings.local.json"
    put(local, before)
    listed = [False]

    def claude(argv, *a, **k):
        listed[0] = argv[1] == "install"
        if listed[0]:
            put(local, newer)
        return True, ""
    monkeypatch.setattr(folder, "_claude", claude)
    monkeypatch.setattr(folder, "installed_here", lambda *a: listed[0])
    monkeypatch.setattr(leave, "claude", lambda argv, *a, **k: claude(argv) + (False,))
    monkeypatch.setattr(leave, "listed_after", lambda *a: False)
    with pytest.raises(RuntimeError, match=why):
        folder.apply(str(work), home=str(world.parent.parent / "pb"), sessions=[])
    if newer:
        assert json.loads(local.read_text(encoding="utf-8")) == json.loads(newer)
    else:                                                       # its own undo writes nothing there either
        assert (local.read_text(encoding="utf-8") if local.exists() else None) == newer


@pytest.mark.parametrize("before", [None, text(**DENY)], ids=["none before setup", "one before setup"])
@pytest.mark.parametrize("newer", ["", None], ids=["empty now", "not there any more"])
def test_G18_1_P381_uninstall_for_a_folder_leaves_an_emptied_settings_file_alone(world, tmp_path, monkeypatch, before,
                                                                                newer):
    work = tmp_path / "work"
    (work / ".claude").mkdir(parents=True)
    local, rec = work / ".claude" / "settings.local.json", work / ".claude" / leave.FOLDER_RECORD
    put(local, newer)
    put(rec, json.dumps({"plugin": "windstorm-pit-board@thewindstorm", "settings_local_before": before,
                         "claude_dir_existed": True, "home": str(world.parent.parent / "pb"),
                         "installed_before": False}))
    monkeypatch.setattr(leave, "claude", lambda *a, **k: (True, "", False))
    monkeypatch.setattr(leave, "listed_after", lambda *a: False)
    lines, _ = leave.folder_undo(str(work))
    assert (local.read_text(encoding="utf-8") if local.exists() else None) == newer, lines
    assert not rec.exists() and ("nothing of Pit Board's is in it; left as it is" in "\n".join(lines)) is (
        newer == "" or before is not None), lines


def test_G18_1_P381_uninstall_leaves_the_accounts_emptied_settings_file_alone(world):
    put(world, text(**MINE))
    assert "statusline" in (run("setup", "--minimal", "--apply"), world.read_text(encoding="utf-8"))[1]
    put(world, "")
    said = run("uninstall", "--apply")
    assert world.read_text(encoding="utf-8") == "", said
