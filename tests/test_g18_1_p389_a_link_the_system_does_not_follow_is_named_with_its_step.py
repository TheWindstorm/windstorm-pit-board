"""P389 (G18.1): a link the system does not follow, on the way to a place Pit Board reads or writes, is said as that, by
its path, with one step the person can take, and nothing is written.

Seen over ssh on Windows 11: Windows refused to follow a link an ordinary account made (Windows error 448). Why it
refuses is not known here, and never said.

The stand-in, on every system: a real link, and for it and every path behind it what Windows 11 answered (P310): what
goes through the link raises OSError 22 with Windows error 448, open() raises OSError 22 with no Windows error, exists
answers False. What looks at the link itself (lstat, readlink) works."""
import builtins
import io
import json
import os
import shutil

import pytest

from claude_list import LIST, listed_for_the_account
from conftest import NO_CLAUDE_PATH, NO_LINK_HERE, make_link, stand_in_claude
from pitboard import cli, folder, leave

UNTRUSTED = "The path cannot be traversed because it contains an untrusted mount point"
SAID = "is a link, and the system did not follow it here (Windows error 448)"
SID = "00000000-0000-4000-8000-000000000389"


def refuse(m, link):
    """The system does not follow `link` from now on, in this process."""
    top = os.path.abspath(str(link))

    def behind(p, itself):
        if not isinstance(p, (str, bytes, os.PathLike)):
            return None
        q = os.path.abspath(os.fsdecode(p))
        return q if (itself and q == top) or q.startswith(top + os.sep) else None

    def stood_in(f, itself, answer):
        def g(p=".", *a, **k):
            q = behind(p, itself and k.get("follow_symlinks", True))
            return answer(q) if q is not None else f(p, *a, **k)
        return g

    def refused(q):
        e = OSError(22, UNTRUSTED, q, 448)
        if getattr(e, "winerror", None) is None:              # off Windows OSError keeps no Windows error: given
            e.winerror = 448
        raise e

    def invalid(q):
        raise OSError(22, "Invalid argument", q)
    for name in ("stat", "listdir", "scandir", "chdir", "chmod", "utime"):
        m.setattr(os, name, stood_in(getattr(os, name), True, refused))
    for name in ("lstat", "readlink", "unlink", "remove", "rmdir", "mkdir"):
        m.setattr(os, name, stood_in(getattr(os, name), False, refused))
    m.setattr(os.path, "realpath", stood_in(os.path.realpath, True, refused))
    m.setattr(os, "access", stood_in(os.access, True, lambda q: False))
    for name in ("exists", "isfile", "isdir"):
        m.setattr(os.path, name, stood_in(getattr(os.path, name), True, lambda q: False))
    m.setattr(os, "open", stood_in(os.open, True, invalid))
    for mod in (builtins, io):
        m.setattr(mod, "open", stood_in(mod.open, True, invalid))


class World:
    def __init__(self, tmp):
        self.top, self.user, self.lane = tmp, tmp / "user", tmp / "work" / "lane"
        self.pb, self.other = self.user / ".pitboard", tmp / "other-pb"
        self.settings, self.log = self.user / ".claude" / "settings.json", tmp / "claude.log"

    def link(self, path):
        """`path` becomes a link to the same thing in another place: (the link, that place)."""
        to = self.top / "elsewhere" / path.name.lstrip(".")
        to.parent.mkdir(exist_ok=True)
        folder_there = path.is_dir()
        shutil.move(str(path), str(to))
        try:                                 # not make_link: it skips where Windows follows none, this row's own world
            os.symlink(str(to), str(path), target_is_directory=folder_there)
        except OSError as e:
            if getattr(e, "winerror", None) == 1314:
                pytest.skip(f"{NO_LINK_HERE} (WinError 1314: {e.strerror})")
            raise
        return str(path), str(to)

    def tree(self):
        out = {}
        for at, dirs, files in os.walk(self.top):
            for n in dirs + files:
                p = os.path.join(at, n)
                if n != "__pycache__" and "__pycache__" not in at:
                    try:
                        out[p] = os.readlink(p)              # a link, and on Windows a junction too, also to nothing
                    except OSError:
                        out[p] = "" if os.path.isdir(p) else leave.read_bytes(p)
        return out


@pytest.fixture
def w(tmp_path, monkeypatch):
    w = World(tmp_path)
    (w.user / ".claude").mkdir(parents=True)
    (w.lane / ".claude").mkdir(parents=True)
    (w.lane / ".claude" / "settings.local.json").write_text('{"env": {"X": "1"}}')
    listed_for_the_account(w.user / ".claude")
    w.settings.write_text('{"statusLine": {"type": "command", "command": "echo mine"}}')
    ours = stand_in_claude(tmp_path / "bin", "#!/usr/bin/env python3\nimport sys\n" + LIST + f"""
open({str(w.log)!r}, 'a').write(' '.join(sys.argv[1:]) + ';')
as_claude_code_does()
""")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    assert shutil.which("claude").lower() == ours.lower()     # never the machine's own
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(w.user))
    for k in ("PITBOARD_HOME", "PITBOARD_LAUNCH_HOME", "PITBOARD_LANE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT",
              "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_PID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(folder, "sessions_in", lambda *a, **k: [])
    return w


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main([str(a) for a in argv], stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def done(*argv):
    code, said = run(*argv)
    assert code == 0, said


ADD = ("add", "--lane", "walk-one", "--title", "Merge it?", "--suggested", "Yes")
LANE = ("--lane", "walk-one")
SETUP, OFF = ("setup", "--minimal"), ("uninstall",)
ONE, ONE_OFF = ("setup", "--folder", "LANE"), ("uninstall", "--folder", "LANE")
A = ("--apply",)
CASES = {   # the link: the commands run
    "home": [SETUP, SETUP + A, OFF, OFF + A, ONE, ONE + A, ADD, ("ok", "A1") + LANE, ("show", "A1") + LANE,
                    ("list",) + LANE, ("list", "--all-lanes"), ("board",) + LANE, ("page",), ("lanes",)],
    "PITBOARD_HOME": [SETUP + A, OFF + A, ADD, ("board",) + LANE],
    "settings.json": [SETUP, SETUP + A, OFF, OFF + A],
    "settings.json, and no home yet": [SETUP + A, ONE, ONE + A],
    ".claude": [SETUP, SETUP + A, OFF, OFF + A, ONE, ONE + A, ONE_OFF, ONE_OFF + A],
    "the folder's settings": [ONE, ONE + A, ONE_OFF, ONE_OFF + A, OFF, OFF + A],
    "the folder's .claude": [ONE, ONE + A, ONE_OFF, ONE_OFF + A, OFF, OFF + A],
    "the folder": [ONE, ONE + A, ONE_OFF, ONE_OFF + A, OFF, OFF + A],
    "a folder above the folder": [ONE + A, ONE_OFF + A, OFF + A],
}


def set_up(w, monkeypatch, place):
    """Pit Board set up and one ask in it; then the link: (the link, what it leads to)."""
    if place == "PITBOARD_HOME":
        monkeypatch.setenv("PITBOARD_HOME", str(w.other))
    if "no home yet" not in place:
        done(*SETUP + A)
        done(*ADD)
    if "folder" in place:
        done("setup", "--folder", w.lane, "--apply")
    if w.log.exists():
        w.log.unlink()
    return w.link({"home": w.pb, "PITBOARD_HOME": w.other, "settings.json": w.settings, ".claude": w.user / ".claude",
                   "settings.json, and no home yet": w.settings,
                   "the folder's settings": w.lane / ".claude" / "settings.local.json",
                   "the folder's .claude": w.lane / ".claude", "the folder": w.lane,
                   "a folder above the folder": w.lane.parent}[place])


def flat(text):
    """One line. A path wider than the page stands alone on its line, and its full stop begins the next."""
    return " ".join(text.split()).replace(" . ", ". ").replace(" , ", ", ")


@pytest.mark.parametrize("place,argv", [(p, a) for p, runs in CASES.items() for a in runs],
                         ids=lambda x: x if isinstance(x, str) else " ".join(x))
def test_G18_1_P389_a_link_the_system_does_not_follow_is_named_with_one_step_and_nothing_is_written(
        w, monkeypatch, place, argv):
    link, to = set_up(w, monkeypatch, place)
    before = w.tree()
    with monkeypatch.context() as m:
        refuse(m, link)
        code, said = run(*[str(w.lane) if a == "LANE" else a for a in argv])
    text = flat(said)
    assert f"{leave._short(link)} {SAID}" in text, said
    assert "unexpected error" not in said and "[Errno" not in said and "does not know" not in said, said
    assert said.count("tell the person ") == 1 and "tell the person 1 of 1: " in said, said        # one step
    assert code == {"setup": 6, "uninstall": leave.INCOMPLETE}.get(argv[0], cli.LOG_UNWRITTEN), (code, said)
    if place == "PITBOARD_HOME":
        step = f"Set PITBOARD_HOME to the folder the link leads to, {leave._short(to)}, then run"
    elif argv[1:2] == ("--folder",) and place in ("the folder", "a folder above the folder"):
        real = to if place == "the folder" else os.path.join(to, "lane")
        step = f"Name the folder by the path the link leads to, {leave._short(real)}, then run"
    else:
        kind = "file" if "settings" in place else "folder"
        step = f"It leads to {leave._short(to)}. Put that {kind} itself in the link's place, then run"
    assert step in text, said
    assert w.tree() == before, "something was written"
    assert not w.log.exists(), w.log.read_text()              # Claude Code's own command was not started either


@pytest.mark.parametrize("place", ["home", "PITBOARD_HOME", "settings.json", "the folder"])
def test_G18_1_P389_the_step_it_names_works(w, monkeypatch, place):
    link, to = set_up(w, monkeypatch, place)
    lane = str(w.lane)
    if place == "PITBOARD_HOME":
        monkeypatch.setenv("PITBOARD_HOME", to)
    elif place == "the folder":
        lane = to
    else:
        os.unlink(link)
        shutil.move(to, link)
    with monkeypatch.context() as m:
        if os.path.islink(link):
            refuse(m, link)
        for argv in ((ONE_OFF,) if place == "the folder" else (("list",) + LANE, SETUP)):
            code, said = run(*[lane if a == "LANE" else a for a in argv])
            assert code == 0 and "did not follow" not in said, (code, said)


@pytest.mark.parametrize("place", ["home", "settings.json", ".claude"])
def test_G18_1_P389_a_hook_and_the_status_line_let_the_session_go_on(w, monkeypatch, place):
    from pitboard import hooks
    link, to = set_up(w, monkeypatch, place)
    inp = {"session_id": SID, "session_title": "Walk One", "cwd": str(w.top)}
    with monkeypatch.context() as m:
        refuse(m, link)
        start = hooks.handle("session-start", json.dumps(dict(inp, hook_event_name="SessionStart", source="startup")))
        prompt = hooks.handle("user-prompt-submit", json.dumps(dict(inp, hook_event_name="UserPromptSubmit",
                                                                   prompt="hello there")))
        stop = hooks.handle("stop", json.dumps(dict(inp, hook_event_name="Stop")))
        m.setattr("sys.stdin", io.StringIO(json.dumps(inp)))
        code, status = run("status")
    said = start["hookSpecificOutput"]["additionalContext"]
    assert (prompt or {}).get("decision") != "block" and (stop or {}).get("decision") != "block", (prompt, stop)
    assert code == 0 and status.strip() and "unexpected error" not in status, (code, status)
    if place == "home":                                      # its log is behind the link: the agent hears the step
        assert f"{leave._short(link)} {SAID}" in said and "Put that folder itself in the link's place" in said, said
    else:
        assert "Merge it?" in said and "did not follow" not in said, said


@pytest.mark.parametrize("place,argv", [("home", ONE_OFF + A), ("settings.json", ONE_OFF + A),
                                        ("settings.json", ONE + A)],
                         ids=lambda x: x if isinstance(x, str) else " ".join(x))
def test_G18_1_P389_a_command_that_does_not_need_the_place_behind_the_link_is_not_stopped(w, monkeypatch, place, argv):
    """One folder's uninstall reads neither; its setup, on a home that is made, never the account's settings."""
    done(*SETUP + A)
    if argv == ONE_OFF + A:
        done("setup", "--folder", w.lane, "--apply")
    link, to = w.link(w.pb if place == "home" else w.settings)
    with monkeypatch.context() as m:
        refuse(m, link)
        code, said = run(*[w.lane if a == "LANE" else a for a in argv])
    assert code == 0 and "did not follow" not in said, (code, said)
    now = json.loads((w.lane / ".claude" / "settings.local.json").read_text())
    assert now["env"] == {"X": "1"} and ("statusLine" in now) is (argv == ONE + A), now


@pytest.mark.parametrize("place", ["home", "settings.json"])
def test_G18_1_P389_version_names_the_link(w, monkeypatch, place):
    link, to = set_up(w, monkeypatch, place)
    with monkeypatch.context() as m:
        refuse(m, link)
        code, said = run("version")
    assert code == 0 and f"{leave._short(link)} {SAID}" in flat(said) and "Put that " in flat(said), said


def test_G18_1_P389_a_link_the_system_follows_is_no_stop(w, monkeypatch):
    """The control: the same links, followed."""
    make_link(str(w.top), str(w.top / "probe"), target_is_directory=True)              # a skip by name where none is
    for path in (w.pb, w.settings):
        if path == w.pb:
            done(*SETUP + A)
            done(*ADD)
        w.link(path)
    for argv in (("list",) + LANE, SETUP, OFF, ("version",)):
        code, said = run(*argv)
        assert code == 0 and "did not follow" not in said, (argv, code, said)
