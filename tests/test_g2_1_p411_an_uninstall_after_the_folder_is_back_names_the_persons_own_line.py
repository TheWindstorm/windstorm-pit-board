"""P411 (G2.1): an uninstall in a home that release 0.1.7 left behind names where the person's own status line is.

Seen 2026-12-23 on Linux by whole commands: 0.1.7's uninstall ran while the folder that ~/.pitboard leads to was away.
It took Pit Board's status line setting and the plugin off, and could not put the person's own line back. With the
folder there again, the next uninstall deleted Pit Board's status line file, which held their command, and said nothing
of it: the command was then only in a settings.json.bak- file that this run did not name.

How the state is made here: this version's own setup over a status line of the person's, then what 0.1.7's uninstall
did to the files outside the home, by hand: the statusLine entry taken out of settings.json, written as uninstall
writes it, and the plugin out of Claude Code's list. The home and setup's backup of settings.json stay as they were."""
import json
import os

import pytest

from pitboard import cli, leave, setup
from claude_list import listed_for_the_account
from conftest import SETTING_NAMES
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import (  # noqa: F401
    A, ADD, OFF, SETUP, done, flat, run, w)
from told import told

MINE = "echo mine"
NAMED = "A status line command of your own"


def left_behind(w, now=None):  # noqa: F811
    """(Pit Board's status line file, setup's backup of settings.json); `now`: the command in settings.json now."""
    done(*SETUP + A)
    done(*ADD)
    d = json.loads(w.settings.read_text(encoding="utf-8"))
    d.pop("statusLine")
    if now:
        d["statusLine"] = {"type": "command", "command": now}
    w.settings.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
    (w.settings.parent / "plugins" / "installed_plugins.json").write_text('{"version": 2, "plugins": {}}')
    ours, baks = w.pb / leave.wrapper_name(), backups(w)
    assert leave.wrapper_read(str(ours)) == ("command", MINE) and len(baks) == 1 and MINE in baks[0].read_text()
    return ours, baks[0]


def backups(w):  # noqa: F811
    return sorted(w.settings.parent.glob("settings.json.bak-*"))


def lines(said):
    return [flat(x) for x in (told(said) or ([], None))[0] if NAMED in flat(x)]


@pytest.mark.parametrize("now", [None, "echo another"], ids=["no status line now", "another one now"])
@pytest.mark.parametrize("argv", [OFF, OFF + A], ids=" ".join)
def test_G2_1_P411_an_uninstall_after_the_folder_is_back_names_the_backup_with_the_persons_line(
        w, monkeypatch, argv, now):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = left_behind(w, now)
    newer = bak.with_name("settings.json.bak-29991231-000000")          # a newer one that does not hold it
    newer.write_text('{"statusLine": {"type": "command", "command": "echo else"}}')
    before = w.settings.read_bytes()
    code, said = run(*argv)
    assert code == 0, said
    assert lines(said), f"nothing says where the person's own status line is: {said}"
    (line,) = lines(said)
    assert leave._short(str(bak)) in line and newer.name not in line and "copy" in line and "statusLine" in line, said
    assert MINE not in said, "the command itself is never printed: it can hold a secret"
    assert w.settings.read_bytes() == before and MINE in bak.read_text()
    assert ours.exists() == (argv == OFF)


@pytest.mark.parametrize("why", ["no backup", "a backup with another line", "a backup that could not be read",
                                 "the backups could not be listed"])
def test_G2_1_P411_the_only_file_with_the_persons_line_is_not_deleted(w, monkeypatch, why):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = left_behind(w)
    if why == "no backup":
        bak.unlink()
    elif why == "a backup with another line":
        bak.write_text('{"statusLine": {"type": "command", "command": "echo else"}}')
    elif why == "a backup that could not be read":
        real = leave.read_bytes

        def read(p, *a, **k):
            if os.path.abspath(str(p)) == str(bak):
                raise leave.Unread(f"{p} could not be read (PermissionError)")
            return real(p, *a, **k)
        monkeypatch.setattr(leave, "read_bytes", read)
    else:
        monkeypatch.setattr(leave, "_backups", lambda path: None)
    held = ours.read_bytes()
    for argv in (OFF + A, OFF, OFF + A):                      # the next uninstall keeps it and says it too
        code, said = run(*argv)
        assert code == 0, said
        assert ours.exists() and ours.read_bytes() == held, f"the only file with the person's line is gone: {said}"
        (line,) = lines(said)
        assert leave._short(str(ours)) in line and leave.MARK.strip() in line and MINE not in said, said
    assert not (w.pb / "bin").exists() and not (w.pb / "config.json").exists()


def test_G2_1_P411_a_status_line_file_whose_command_could_not_be_read_is_not_deleted(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, _ = left_behind(w)
    text = ours.read_text(encoding="utf-8")
    ours.write_text(text.replace(leave.MARK + json.dumps(MINE), leave.MARK + '"echo mi'), encoding="utf-8")
    code, said = run(*OFF + A)
    assert code == 0 and ours.exists(), said
    (line,) = lines(said)
    assert leave._short(str(ours)) in line and "could not be read" in line, said


@pytest.mark.parametrize("argv", [OFF, OFF + A], ids=" ".join)
def test_G2_1_P411_nothing_more_is_said_where_the_persons_line_is_in_the_settings(w, monkeypatch, argv):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = left_behind(w, MINE)
    bak.unlink()
    code, said = run(*argv)
    assert code == 0 and not lines(said), said
    assert ours.exists() == (argv == OFF)


# ------------------------------------------------------------------ setup over such a home, and the uninstall after it

def installed_again(w, now=None):  # noqa: F811
    """left_behind, and then the plugin installed again, as the README has it."""
    ours, bak = left_behind(w, now)
    listed_for_the_account(w.user / ".claude")
    return ours, bak


def kept_aside(ours):
    """What setup kept of its status line file: the copies beside it, oldest first."""
    return sorted(ours.parent.glob(ours.name + ".bak-*"))


@pytest.mark.parametrize("now", [None, "echo another"], ids=["no status line now", "another one now"])
def test_G2_1_P411_a_setup_over_such_a_home_names_the_backup_with_the_persons_line(w, monkeypatch, now):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = installed_again(w, now)
    code, said = run(*SETUP)
    assert code == 0 and NAMED in flat(said) and leave._short(str(bak)) in flat(said), said
    assert MINE not in said and not kept_aside(ours), said
    was = w.settings.read_bytes()
    code, said = run(*SETUP + A)
    assert code == 0 and lines(said), f"nothing says where the person's own status line is: {said}"
    (line,) = lines(said)
    assert leave._short(str(bak)) in line and "statusLine" in line and "setup once more" in line, said
    assert MINE not in said and leave.wrapper_read(str(ours)) == (("command", now) if now else ("none", "")), said
    code, said = run(*OFF + A)
    assert code == 0 and w.settings.read_bytes() == was and "put back byte for byte" in said, said
    assert len(lines(said)) == (now is None) and MINE in bak.read_text() and not kept_aside(ours), said


@pytest.mark.parametrize("now", [None, "echo another"], ids=["no status line now", "another one now"])
def test_G2_1_P411_the_only_file_with_the_persons_line_outlives_a_setup_and_an_uninstall(
        w, monkeypatch, now):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = installed_again(w, now)
    bak.unlink()
    held = ours.read_bytes()
    code, said = run(*SETUP)
    assert code == 0 and NAMED in flat(said) and leave._short(str(ours)) + ".bak-" in flat(said), said
    code, said = run(*SETUP + A)
    assert code == 0 and lines(said), f"nothing says where the person's own status line is: {said}"
    (line,), (aside,) = lines(said), kept_aside(ours)
    assert aside.read_bytes() == held and MINE not in said, said
    assert line.count(leave._short(str(aside))) == 1 and leave.MARK.strip() in line, said
    assert flat(said).count(leave._short(str(aside))) == 2, f"the step and the block name the copy: {said}"
    for argv in (OFF + A, OFF, OFF + A):
        code, said = run(*argv)
        assert code == 0 and aside.exists() and aside.read_bytes() == held, f"the only copy is gone: {said}"
        (line,) = lines(said)
        assert leave._short(str(aside)) in line and MINE not in said, said
    assert not ours.exists()


def test_G2_1_P411_the_step_setup_gives_brings_the_persons_line_back(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = installed_again(w)
    bak.unlink()
    done(*SETUP + A)
    d = json.loads(w.settings.read_text(encoding="utf-8"))
    d["statusLine"] = {"type": "command", "command": MINE}    # the step, by hand
    w.settings.write_text(json.dumps(d), encoding="utf-8")
    was = w.settings.read_bytes()
    code, said = run(*SETUP + A)
    assert code == 0 and not lines(said) and leave.wrapper_read(str(ours)) == ("command", MINE), said
    code, said = run(*OFF + A)
    assert code == 0 and not lines(said) and w.settings.read_bytes() == was and not kept_aside(ours), said


def test_G2_1_P411_an_update_over_a_status_line_of_the_persons_says_nothing_more(w, monkeypatch):  # noqa: F811
    """The everyday case: the settings run Pit Board's file, an older one, and setup writes it anew."""
    monkeypatch.setenv("COLUMNS", "400")
    done(*SETUP + A)
    ours = w.pb / leave.wrapper_name()
    ours.write_text(ours.read_text(encoding="utf-8") + "# older\n", encoding="utf-8")
    code, said = run(*SETUP + A)
    assert code == 0 and not lines(said) and kept_aside(ours), said
    code, said = run(*OFF + A)
    assert code == 0 and not lines(said) and MINE in w.settings.read_text() and not w.pb.exists(), said


def test_G2_1_P411_setup_keeps_a_status_line_file_whose_command_could_not_be_read(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    ours, _ = installed_again(w)
    text = ours.read_text(encoding="utf-8")
    ours.write_text(text.replace(leave.MARK + json.dumps(MINE), leave.MARK + '"echo mi'), encoding="utf-8")
    for argv in (SETUP + A, OFF + A):
        code, said = run(*argv)
        assert code == 0 and len(kept_aside(ours)) == 1, said
        (line,) = lines(said)
        assert leave._short(str(kept_aside(ours)[0])) in line and "could not be read" in line, said


# ------------------------------------------------------------ a line that setup never took out of the settings (P381)

def stopped(w, monkeypatch, then):  # noqa: F811
    """setup --apply that stops just before it writes settings.json: another program writes `then` there first."""
    real = cli._make_home

    def make(*a):
        got = real(*a)
        w.settings.write_text(then, encoding="utf-8")
        return got
    with monkeypatch.context() as m:
        m.setattr(cli, "_make_home", make)
        code, said = run(*SETUP + A)
    assert code == 6 and "changed since the plan was read" in flat(said), said


@pytest.mark.parametrize("then", ['{"statusLine": {"type": "command", "command": "echo another"}}\n', "{}\n"],
                         ids=["another line", "no line"])
def test_G2_1_P411_after_a_setup_that_stopped_the_file_stays_until_the_person_deletes_it(
        w, monkeypatch, then):  # noqa: F811
    """Setup's record does not tell whether setup took the line out or another program did: what is not told is kept."""
    monkeypatch.setenv("COLUMNS", "400")
    stopped(w, monkeypatch, then)
    ours = w.pb / leave.wrapper_name()
    for argv in (OFF, OFF + A, OFF, OFF + A):
        code, said = run(*argv)
        (line,) = lines(said)
        assert code == 0 and leave._short(str(ours)) in line and "delete that file" in line and MINE not in said, said
        assert leave.wrapper_read(str(ours)) == ("command", MINE)
    assert [p.name for p in w.pb.iterdir()] == [ours.name], "nothing else of Pit Board's stays"
    ours.unlink()                                              # the last words of the step, by hand
    code, said = run(*OFF + A)
    assert code == 0 and not lines(said) and not w.pb.exists(), said
    assert w.settings.read_text(encoding="utf-8") == then


def test_G2_1_P411_a_setup_killed_after_it_wrote_the_settings_still_owes_the_line(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")

    class Killed(BaseException):
        pass
    real = setup.note

    def note(home, settings=None, **k):
        if settings:
            raise Killed
        return real(home, settings=settings, **k)
    with monkeypatch.context() as m:
        m.setattr(setup, "note", note)
        with pytest.raises(Killed):
            run(*SETUP + A)
    ours = w.pb / leave.wrapper_name()
    assert SETTING_NAMES in w.settings.read_text(encoding="utf-8") and "files" not in json.loads(
        (w.pb / leave.SETUP_RECORD).read_text(encoding="utf-8"))
    w.settings.write_text("{}\n", encoding="utf-8")            # an uninstall while the folder was away, as above
    for b in backups(w):
        b.unlink()
    code, said = run(*OFF + A)
    assert code == 0 and lines(said) and leave.wrapper_read(str(ours)) == ("command", MINE), said


def test_G2_1_P411_a_kept_only_copy_outlives_a_later_setup_that_stops(w, monkeypatch):  # noqa: F811
    """Uninstall keeps the only copy and takes setup's record; a later setup stops before the settings, and its new
    record knows nothing of that copy."""
    monkeypatch.setenv("COLUMNS", "400")
    ours, bak = left_behind(w, "echo another")
    bak.unlink()
    done(*OFF + A)
    assert ours.exists() and not (w.pb / leave.SETUP_RECORD).exists()
    listed_for_the_account(w.user / ".claude")
    stopped(w, monkeypatch, "{}\n")
    (aside,) = kept_aside(ours)
    code, said = run(*OFF + A)
    assert code == 0 and any(leave._short(str(aside)) in x for x in lines(said)), said
    assert leave.wrapper_read(str(aside)) == ("command", MINE), said
