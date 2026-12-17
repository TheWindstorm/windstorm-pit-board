"""G18.1, G18.3: a settings file that is a plain file of another account (not a link to one) stops setup, for the
whole account and for one folder, before anything is written, with no step, as a link to such a file does; and
uninstall leaves it as it is, named in its plan.

Read in the code of the build for 0.1.5: only a link's file was asked whose it is; a plain file of another account
went to the write. Stand-in: another account's file cannot be made in a test, so the owner read (leave._owner)
answers another account for that one file."""
import json
import os

from conftest import NOT_ON_WINDOWS_OWNER
from test_g18_1_p144_a_settings_file_that_is_a_link import LOCAL, MINE, run, world  # noqa: F401  the same homes
from pitboard import leave as L


def theirs(monkeypatch, p):
    real = os.path.realpath(str(p))
    monkeypatch.setattr(L, "_owner", lambda path: os.geteuid() + 1 if os.path.realpath(path) == real
                        else os.stat(path).st_uid)


def names(root):
    return sorted(os.path.relpath(os.path.join(d, n), str(root)) for d, ds, fs in os.walk(str(root)) for n in ds + fs)


# On Windows setup reads no owner yet (P268); the stand-in answers another account's POSIX number (os.geteuid() + 1).
WINDOWS_ACL_NOTE = ("Pit Board reads none and sets none, so it does not say whether another account can write "
                    "here.")      # setup's designed note on Windows, read flat (the CLI wraps it at short lines)


@NOT_ON_WINDOWS_OWNER
def test_G18_1_setup_for_the_account_stops_at_a_plain_settings_file_of_another_account(world, monkeypatch):
    settings = world / ".claude" / "settings.json"
    settings.write_text(MINE)
    theirs(monkeypatch, settings)
    before, st = names(world), os.stat(str(settings))
    for step in ([], ["--apply"]):
        code, said = run("setup", "--minimal", *step)
        flat = " ".join(said.split())
        assert code != 0 and "Done" not in said, said
        assert "is another account's" in flat and "Pit Board writes nothing into another account's file" in flat
        assert "There is no step for Pit Board to name." in flat and "is a link" not in flat, said
    assert names(world) == before and settings.read_text() == MINE
    assert os.stat(str(settings)).st_mtime_ns == st.st_mtime_ns


def test_G18_1_setup_for_one_folder_stops_at_a_plain_settings_file_of_another_account(world, monkeypatch):
    d = world / "work" / "lane"
    (d / ".claude").mkdir(parents=True)
    ls = d / ".claude" / "settings.local.json"
    ls.write_text(LOCAL)
    theirs(monkeypatch, ls)
    before = names(world)
    code, said = run("setup", "--folder", str(d), "--apply")
    flat = " ".join(said.split())
    assert code != 0 and "Nothing changed." in said, said
    assert "is another account's" in flat and "There is no step for Pit Board to name." in flat, said
    assert "is a link" not in flat, said
    assert names(world) == before and ls.read_text() == LOCAL


@NOT_ON_WINDOWS_OWNER
def test_G18_3_uninstall_leaves_a_settings_file_that_is_now_another_accounts_as_it_is(world, monkeypatch):
    settings = world / ".claude" / "settings.json"
    settings.write_text(MINE)
    assert run("setup", "--minimal", "--apply")[0] == 0
    now = settings.read_text()
    assert now != MINE
    theirs(monkeypatch, settings)
    code, said = run("uninstall")
    flat = " ".join(said.split())
    assert "is another account's" in flat and "the file was not touched" in flat and "is a link" not in flat, said
    run("uninstall", "--apply")
    assert settings.read_text() == now, "uninstall wrote into another account's file"


def test_G18_1_a_plain_settings_file_of_ones_own_goes_on_as_before(world):
    settings = world / ".claude" / "settings.json"
    settings.write_text(MINE)
    code, said = run("setup", "--minimal", "--apply")
    rest = said
    if os.name == "nt":       # the designed note is there once, word for word; no other line names another account
        flat = " ".join(said.split())
        assert flat.count(WINDOWS_ACL_NOTE) == 1, said
        rest = flat.replace(WINDOWS_ACL_NOTE, "")
    assert code == 0 and "another account" not in rest, said
    assert json.loads(settings.read_text())["model"] == "x"
