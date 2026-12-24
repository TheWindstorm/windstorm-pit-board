"""P420 (G6.8): a path that Pit Board names in a line it wraps is never broken at a space inside it: it stays whole on
its line, whatever its folders are called.

Read 2026-12-23 in the log of a test on Windows 11, and shown the same evening on Linux with the printer's own
function: a line over 100 columns that holds a path with a space in it could break inside the path, at that space. The
printer knew a path by its slashes, word by word. Now it is told each path (leave.told), as leave.KEPT tells it the
lines to type.

Every command here runs in a home, and on a project folder, whose names hold one space, two spaces and letters outside
ASCII. Each name with a space in it is looked for in what was printed: as often as it stands there with each line break
read as a space, so often it must stand there unbroken. The widths are 30, 40 and 100 columns.
"""
import errno
import io
import os
import re

import pytest

import test_g21_p254_a_line_handed_to_type_is_printed_whole as P254
from pitboard import cli, folder, lane, leave, page, render, setup, store

NT = os.name == "nt"
WIDTHS = (30, 40, 100)
NAMES = ["Zoë van  der Berg", "my pit board", "a pröject  of mine", "old  things"]      # each folder's own name
LONG_HOME = os.path.join(NAMES[0], NAMES[1])


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made home, set up, with P254's stand-ins; its own path holds each kind of name."""
    user, pb = tmp_path / NAMES[0] / "home", tmp_path / LONG_HOME
    P254._home(pb)                                           # the launcher and its files, as setup leaves them
    (user / ".claude").mkdir(parents=True)
    P254.listed_for_the_account(user / ".claude")
    for name, value in (("HOME", user), ("USERPROFILE", user), ("PITBOARD_HOME", pb)):
        monkeypatch.setenv(name, str(value))
    for name in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(name, raising=False)
    return pb


def broken(said):
    """The names that a line break stands inside of: a break and the indent after it stand for the space it was at."""
    out = []
    for name in NAMES:
        whole = re.escape(name)
        loose = "".join(f"(?:{part}| *\n *)" if part.isspace() else re.escape(part) for part in re.split("( +)", name))
        n, found = len(re.findall(whole, said)), len(re.findall(loose, said))
        out += [f"{name!r}: {found - n} of {found} broken"] if found != n else []
    return out


def test_G6_8_P420_the_check_sees_a_break_at_each_space_of_a_name():
    for name in NAMES:
        for m in re.finditer(" +", name):
            for gap in ("\n", "\n  ", " \n    "):
                assert broken(f"in /x/{name[:m.start()]}{gap}{name[m.end():]}/y") == [f"{name!r}: 1 of 1 broken"], gap
        assert not broken(f"in\n  /x/{name}/y\n{name}")


def at(width, monkeypatch, *argv, more=()):
    """What a command prints at this width: every printer of the CLI is given it, the stops' and setup's (100 columns
    in the product) too."""
    monkeypatch.setenv("COLUMNS", str(width))
    by_words, wrapped = cli.by_words, cli._wrapped
    out = io.StringIO()
    with monkeypatch.context() as m:
        m.setattr(cli, "by_words", lambda text, w=None: by_words(text, width))
        m.setattr(cli, "_wrapped", lambda text, w=None: wrapped(text, width))
        m.setattr(leave, "WRAP", width)
        m.setattr(cli.sys, "stdin", io.StringIO(""))
        for obj, name, value in more:
            m.setattr(obj, name, value)
        cli.main(list(argv), stdout=out, stderr=out)
    return out.getvalue()


def refused(path, code=errno.EACCES):
    def stop(*a, **k):
        raise OSError(code, os.strerror(code), str(path))
    return stop


def steps(home, tmp_path):
    """name: (the command, what is made to fail): every printed step of setup, uninstall and the views, and stops."""
    project = tmp_path / NAMES[2]
    log = store.log_path("walk-one")
    a_stop = {"the lane's log cannot be written": (("add", "--lane", "walk-one", "--title", "T", "--suggested", "y"),
                                                   [(store, "append", refused(log))]),
              "whether it was written is not known": (("done", "A1", "--lane", "walk-one"),
                                                      [(store, "append", not_known(log))]),
              "the lane's log cannot be read": (("list", "--lane", "walk-one"), [(store, "read_state", refused(log))]),
              "an error no one foresaw": (("board", "--lane", "walk-one"),
                                          [(cli, "_lane_asks", refused(home / NAMES[3] / "file"))]),
              "setup stops at a write": (("setup", "--minimal", "--apply"),
                                         [(setup, "apply", refused(home / "config.json"))]),
              "the lanes folder is not read": (("list", "--all-lanes"), [(store, "lane_keys", unread(home / "lanes"))]),
              "which lane": (("list",), [(store, "lane_keys", unread(home / "lanes"))]),
              "the page is not written": (("page",), [(page, "rebuild", refused(home / "views"))])}
    folders = {} if NT else {
        "a folder's plan": (("setup", "--folder", str(project)), ()),
        "no such folder": (("setup", "--folder", str(project / NAMES[3])), ()),
        "sessions run there": (("setup", "--folder", str(project)), [(folder, "sessions_in", lambda f: [1, 2])]),
        "the home folder": (("setup", "--folder", os.environ["HOME"]), ()),
        "a folder's setup": (("setup", "--folder", str(project), "--apply"), [(folder, "sessions_in", lambda f: [])]),
        "a folder set up already": (("setup", "--folder", str(project)), [(folder, "sessions_in", lambda f: [])]),
        "its plan to leave": (("uninstall", "--folder", str(project)), ()),
        "it leaves": (("uninstall", "--folder", str(project), "--apply"), ())}
    return {"setup's plan": (("setup", "--minimal"), ()), "setup": (("setup", "--minimal", "--apply"), ()),
            "setup once more": (("setup", "--minimal", "--apply"), ()), "version": (("version",), ()),
            "add": (("add", "--lane", "walk-one", "--title", "T", "--suggested", "y"), ()),
            "the board": (("board", "--lane", "walk-one"), ()), "the page": (("page",), ()),
            "the list": (("list", "--all-lanes"), ()), **a_stop, **folders,
            "uninstall's plan": (("uninstall",), ()), "uninstall": (("uninstall", "--apply"), ())}


def not_known(path):
    def stop(*a, **k):
        raise store.NotKnown(str(path), OSError("full"), OSError("full"))
    return stop


def unread(path):
    def stop(*a, **k):
        raise store.Unread("lanes folder", str(path), "PermissionError")
    return stop


@pytest.mark.parametrize("width", WIDTHS)
def test_G6_8_P420_no_printed_step_breaks_a_path_at_a_space_in_it(home, tmp_path, monkeypatch, width):
    (tmp_path / NAMES[2]).mkdir()
    faults, named = [], {}
    for name, (argv, more) in steps(home, tmp_path).items():
        said = at(width, monkeypatch, *argv, more=more)
        named[name] = sum(said.count(n) for n in NAMES)
        faults += [f"{name}: {f}\n{said}" for f in broken(said)]
    assert not faults, f"{len(faults)} at {width} columns\n" + "\n".join(faults)
    silent = [n for n, k in named.items() if not k and n not in ("add", "the list", "version")]
    assert not silent, f"no path was named by: {silent}"


@pytest.mark.parametrize("width", WIDTHS)
def test_G6_8_P420_each_wrapper_keeps_a_path_it_was_told_whole_and_every_other_word_wraps(monkeypatch, width):
    monkeypatch.setattr(leave, "PATHS", set())
    sep = "C:\\Users\\" if NT else "/home/"
    path = leave.told(sep + NAMES[0] + os.sep + NAMES[2])
    text = f"  the record that it needs is in {path}, and it could not be read, so nothing at all was changed there"
    for wrap in (lambda: cli.by_words(text, width), lambda: cli._wrapped(text, width),
                 lambda: "\n".join(render.wrap(text, width, "  ")), lambda: "\n".join(render.wrap_whole(text, width)),
                 lambda: "\n".join(leave.tell_lines(text, width))):
        said = wrap()
        assert path in said and leave.SPACE not in said, said
        assert " ".join(said.replace(path, "PATH").split()) == " ".join(text.replace(path, "PATH").split()), said
        assert all(len(ln) <= width or path in ln for ln in said.split("\n")), said


def test_G6_8_P420_a_path_not_told_is_not_guessed_and_none_is_carried_into_the_next_command(home, capsys):
    leave.told("/one/a b")
    cli.main(["lanes"])
    assert "/one/a b" not in leave.PATHS and lane._short("/two/c d") in leave.PATHS
    words = "read and/or write on that file and give both back to it"
    assert leave.hold(words) == words                            # a slash is no sign of a path
