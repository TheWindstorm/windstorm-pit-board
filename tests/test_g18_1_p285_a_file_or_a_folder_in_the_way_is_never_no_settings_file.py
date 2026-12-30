"""P285 (G18.1): a plain file at .claude, or a link whose file is now a folder, is said as that on Windows too, and
nothing is changed.

Windows answers two looks in its own way, and Pit Board took each answer for something else:
  - a path under a plain file is "not found" there (Linux and macOS: "not a directory"), and that was read as "no
    settings file": the plan went on, and --apply made Pit Board's home before it stopped;
  - a link to a file whose place a folder has taken is "Access is denied" there (error 5), and the stop that names
    the link was not reached.
On Windows the tests run with Windows' own answers. Elsewhere those two answers stand in, on real files and links.
`setup --folder` refuses on Windows before it gets here, because it cannot count the folder's sessions: P389's world
stubs that count. The refusal itself stays (test_g18_1_folder.py holds the two together)."""
import builtins
import io
import os
import stat

import pytest

from conftest import make_link
from pitboard import leave
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import done, flat, run, w  # noqa: F401

FILE, LINK = "a file at .claude", "a link whose file is a folder"
A = ("--apply",)


def as_windows_answers(m):
    """The two answers, for every look this process makes from now on. On Windows itself nothing stands in."""
    if os.name == "nt":
        return
    look, look_at = os.stat, os.lstat

    def is_a(kind, p, how):
        try:
            return kind(how(p).st_mode)
        except (OSError, TypeError, ValueError):
            return False

    def answers(f, through):
        def g(p=".", *a, **k):
            follows = through and k.get("follow_symlinks", True)
            if follows and is_a(stat.S_ISLNK, p, look_at) and is_a(stat.S_ISDIR, p, look):
                e = PermissionError(13, "Access is denied", p)
                e.winerror = 5
                raise e
            try:
                return f(p, *a, **k)
            except NotADirectoryError:
                if is_a(stat.S_ISREG, p, look):               # the file itself, listed: not a folder there too
                    raise
                e = FileNotFoundError(2, "The system cannot find the path specified", p)
                e.winerror = 3
                raise e from None
        return g
    for name in ("stat", "listdir", "scandir", "open"):
        m.setattr(os, name, answers(getattr(os, name), True))
    for name in ("lstat", "mkdir", "readlink", "unlink", "remove", "rmdir"):
        m.setattr(os, name, answers(getattr(os, name), False))
    m.setattr(os.path, "isdir", lambda p: is_a(stat.S_ISDIR, p, os.stat))
    for mod in (builtins, io):
        m.setattr(mod, "open", answers(mod.open, True))


def in_the_way(w, what, claude):
    """`what` in this .claude folder: (the settings file by its path, what the link leads to)."""
    settings = claude / ("settings.json" if claude.parent == w.user else "settings.local.json")
    if what == FILE:
        for at, dirs, files in os.walk(claude, topdown=False):
            for n in files:
                os.unlink(os.path.join(at, n))
            os.rmdir(at)
        claude.write_text("mine\n")
        return settings, None
    to = w.top / "dots" / "settings.json"
    to.parent.mkdir()
    to.write_text("{}")
    settings.unlink()
    make_link(str(to), str(settings))                         # a link to a file, as a person makes it
    to.unlink()
    to.mkdir()                                                # and now a folder stands there
    return settings, to


def asked(w, monkeypatch, *argv):
    """One command under Windows' answers: (its exit, its words), with nothing written, made or started."""
    monkeypatch.setenv("COLUMNS", "400")
    before = w.tree()
    with monkeypatch.context() as m:
        as_windows_answers(m)
        code, said = run(*argv)
    assert "Traceback" not in said and "[Errno" not in said and "[WinError" not in said, said
    after = w.tree()
    changed = sorted(p for p in {**before, **after} if before.get(p) != after.get(p))
    assert not changed, (changed, said)
    assert not w.log.exists(), w.log.read_text()
    return code, said


def named(said, what, settings, to):
    """The words of the stop: the file that could not be read and why; or the link, its file and the one step."""
    if what == FILE:
        assert leave._short(str(settings)) in said, said
        assert "could not be read" in flat(said) and "Not a directory" in flat(said), said
        return
    assert "is a link, and the file it leads to" in flat(said) and "is not a plain file" in flat(said), said
    assert leave._short(str(settings)) in said and leave._short(os.path.realpath(to)) in said, said


@pytest.mark.parametrize("more", [(), A], ids=["plan", "apply"])
@pytest.mark.parametrize("what", [FILE, LINK])
def test_G18_1_P285_setup_for_one_folder_names_what_is_in_the_way_and_makes_nothing(
        w, monkeypatch, what, more):  # noqa: F811
    settings, to = in_the_way(w, what, w.lane / ".claude")
    code, said = asked(w, monkeypatch, "setup", "--folder", w.lane, *more)
    assert code == 2 and said.startswith("pitboard: setup --folder refused:\n"), (code, said)
    assert "Nothing changed." in said.splitlines() and "1. record:" not in flat(said), said
    named(said, what, settings, to)
    if what == FILE:
        assert 'that is never taken for "no settings file"' in flat(said), said
    else:
        assert flat(said).count("tell the person ") == 1 and "Point the link at your settings file" in flat(said), said


def test_G18_1_P285_a_file_at_the_accounts_claude_folder_is_never_no_plugin_list(w, monkeypatch):  # noqa: F811
    in_the_way(w, FILE, w.user / ".claude")
    code, said = asked(w, monkeypatch, "setup", "--folder", w.lane, "--apply")
    assert code == 2 and "Claude Code's plugin list could not be read (NotADirectoryError)" in flat(said), (code, said)
    assert said.splitlines()[-1] == "Nothing changed.", said


@pytest.mark.parametrize("more", [(), A], ids=["plan", "apply"])
@pytest.mark.parametrize("what", [FILE, LINK])
def test_G18_1_P285_the_accounts_setup_names_it_too_and_never_a_permission(w, monkeypatch, what, more):  # noqa: F811
    settings, to = in_the_way(w, what, w.user / ".claude")
    code, said = asked(w, monkeypatch, "setup", "--minimal", *more)
    assert code == 6 and "Nothing changed." in said.splitlines(), (code, said)
    named(said, what, settings, to)
    assert "permission" not in said.lower() and flat(said).count("tell the person ") == 1, said


@pytest.mark.parametrize("more", [(), A], ids=["plan", "apply"])
@pytest.mark.parametrize("what", [FILE, LINK])
def test_G18_1_P285_uninstall_for_one_folder_says_what_it_could_not_read(w, monkeypatch, what, more):  # noqa: F811
    done("setup", "--folder", w.lane, "--apply")
    w.log.unlink()
    settings, _ = in_the_way(w, what, w.lane / ".claude")
    code, said = asked(w, monkeypatch, "uninstall", "--folder", w.lane, *more)
    assert code == 11 and "could not be read" in flat(said) and "did not set up here" not in flat(said), (code, said)
    assert ("NotADirectoryError" if what == FILE else "IsADirectoryError") in said, said
    assert "an error uninstall does not know" not in flat(said) and leave._short(str(settings.parent)) in said, said


def test_G18_1_P285_uninstall_never_ends_as_done_where_the_accounts_settings_could_not_be_read(
        w, monkeypatch):  # noqa: F811
    done("setup", "--minimal", "--apply")
    settings, _ = in_the_way(w, FILE, w.user / ".claude")
    code, said = asked(w, monkeypatch, "uninstall", "--apply")
    assert code == 11 and leave._short(str(settings)) in said and "could not be read" in flat(said), (code, said)
    assert (w.pb / "bin" / "pitboard").is_file()              # the step it names needs it


def test_G18_1_P285_control_a_folder_with_no_claude_folder_is_still_no_settings_file(w, monkeypatch):  # noqa: F811
    (w.lane / ".claude" / "settings.local.json").unlink()
    (w.lane / ".claude").rmdir()
    code, said = asked(w, monkeypatch, "setup", "--folder", w.lane)
    assert code == 0 and said.startswith("1. record: "), (code, said)
    assert "(the rest of the file is kept)" not in flat(said), said
