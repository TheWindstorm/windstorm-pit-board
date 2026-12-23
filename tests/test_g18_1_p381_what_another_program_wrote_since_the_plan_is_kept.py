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

import pytest

from conftest import NO_CLAUDE_PATH, make_link
from pitboard import cli, folder, leave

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
        assert code == 0 and not home.exists(), (code, out, err)
    assert (world.read_text(encoding="utf-8") if os.path.lexists(world) else None) == newer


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


def test_G18_1_P381_a_folder_that_got_its_own_status_line_while_setup_ran_keeps_it(world, monkeypatch, tmp_path):
    """Setup for one folder reads the file again after Claude Code's own install; a status line made meanwhile stays."""
    put(world, text(**MINE))
    work = tmp_path / "work"
    (work / ".claude").mkdir(parents=True)
    local, mine = work / ".claude" / "settings.local.json", {"type": "command", "command": "echo folder"}
    listed = [False]

    def claude(argv, *a, **k):
        listed[0] = argv[1] == "install"
        if listed[0]:
            put(local, text(statusLine=mine, **DENY))
        return True, ""
    monkeypatch.setattr(folder, "_claude", claude)
    monkeypatch.setattr(folder, "installed_here", lambda *a: listed[0])
    monkeypatch.setattr(leave, "claude", lambda argv, *a, **k: claude(argv) + (False,))
    monkeypatch.setattr(leave, "listed_after", lambda *a: False)
    with pytest.raises(RuntimeError, match="got a statusLine of its own while setup ran"):
        folder.apply(str(work), home=str(world.parent.parent / "pb"), sessions=[])
    assert json.loads(local.read_text(encoding="utf-8")) == dict(DENY, statusLine=mine)
