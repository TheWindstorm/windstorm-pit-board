"""P404 (G18.3): a project folder that was moved since, with a link to it in its place. Seen 2026-12-23 with the real
Claude Code 2.1.356 on Linux in made homes, with 0.1.6, the code of 0.1.7 and of 0.1.8: it compares the path in its list
with the real path of the folder it runs in, so it refuses to take the plugin off through that link, from either path.
Pit Board put the folder's settings back, handed a line that ends 1, and ended "not yet off" each time, though no
session there ran a hook of its any more. Many people keep such a link for good. Now all of Pit Board's goes there as
anywhere else, Claude Code's own uninstall is not called, and the row that stays in Claude Code's list is said to be
that, with the lines that take it off too while the link stays.
"""
import json
import os
import shutil
import subprocess

import pytest

from conftest import make_link
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import NAME, PLAIN, listed, made  # noqa: F401
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import parts, row
from test_g18_3_uninstall import run_cli


JUNCTION_ON_WINDOWS_ONLY = "a junction is a link only Windows makes; on Linux and macOS the tests above make links"
LINES_ON_POSIX_ONLY = "three lines for a POSIX shell; Windows gets the step in words, with Claude Code's line"
NEVER = ("did not set up here", "not yet off", "uninstall said", "could not be read", "still load",
         "loads Pit Board again")
STEP = f"claude plugin uninstall {NAME} --scope local"


def one(text):
    return " ".join(text.split())


@pytest.fixture(params=["the folder", "a folder above it"])
def gone_to(made, tmp_path, request):  # noqa: F811
    """go(account): the folder set up, then it, or the one above it, moved, with a link to it in its place."""
    def go(account=False):
        home, lane, ls = made(PLAIN, account)
        at, to = lane if request.param == "the folder" else lane.parent, tmp_path / "elsewhere"
        shutil.move(str(at), str(to))
        make_link(str(to), str(at), target_is_directory=True)

        def back():
            os.rmdir(at) if os.name == "nt" else os.unlink(at)
            shutil.move(str(to), str(at))
        return home, lane, ls, (at, to), back
    return go


def the_row(out, lane, at, to):
    """The row that stays, as it is said: why, that nothing runs by it, and the step for whoever wants it gone too."""
    assert not [w for w in NEVER if w in out], out
    rows = parts(out)[-1][0]
    mine = one(row(rows, f"plugin {NAME} in {lane} (local scope)"))
    assert "is a link now" in mine and at.name in mine and "it can stay: nothing of Pit Board's runs by it" in mine, out
    assert "To take it off too, and keep the link" in mine and STEP in mine, out
    assert "tell the person" not in out or STEP not in out.split("tell the person", 1)[1], out     # offered, not asked


@pytest.mark.parametrize("account", [False, True], ids=["the folder alone", "the account too"])
def test_G18_3_P404_where_the_link_is_kept_for_good_all_of_pit_boards_goes_and_the_row_is_named(gone_to, account):
    home, lane, ls, (at, to), back = gone_to(account)
    before, record = ls.read_bytes(), lane / ".claude" / "pitboard-folder.json"
    code, out, err = run_cli("uninstall")                     # the plan says what --apply does
    assert code == 0 and ls.read_bytes() == before and record.exists(), (code, out, err)
    the_row(out, lane, at, to)
    code, out, err = run_cli("uninstall", "--apply")
    assert code == 0 and "takes Pit Board off your account" in out, (code, out, err)
    the_row(out, lane, at, to)
    assert ls.read_text() == PLAIN and not record.exists() and not (home / ".pitboard").exists(), out
    assert listed(home) == ["local"], out
    for more in (("--apply",), ("--folder", str(lane), "--apply"), ()):      # each later run ends the same way
        code, out, err = run_cli("uninstall", *more)
        assert code == 0 and ls.read_text() == PLAIN, (code, out, err)
        the_row(out, lane, at, to)


@pytest.mark.parametrize("named", ["by its link", "by where it is now"])
def test_G18_3_P404_uninstall_for_that_folder_does_the_same_and_so_does_a_second_run(gone_to, named):
    home, lane, ls, (at, to), back = gone_to()
    before, record = ls.read_bytes(), lane / ".claude" / "pitboard-folder.json"
    folder = str(lane) if named == "by its link" else os.path.realpath(lane)
    code, out, err = run_cli("uninstall", "--folder", folder)
    assert code == 0 and ls.read_bytes() == before and record.exists(), (code, out, err)
    the_row(out, lane, at, to)
    for second in (False, True):
        code, out, err = run_cli("uninstall", "--folder", folder, "--apply")
        assert code == 0 and ls.read_text() == PLAIN and not record.exists(), (code, out, err)
        assert second or "Claude Code's own entry for the plugin stays in its list" in one(out), out
        assert not second or "Nothing changed." in out, out
        the_row(out, lane, at, to)
    assert json.loads((home / ".pitboard" / "setup-record.json").read_text())["folders"] == [], out


def test_G18_3_P404_for_that_folder_alone_the_accounts_own_install_is_said_as_that_and_stays(gone_to):
    home, lane, ls, (at, to), _ = gone_to(account=True)
    st = home / ".claude" / "settings.json"
    st.write_text(json.dumps(dict(json.loads(st.read_text()), enabledPlugins={NAME: True})))     # as its install does
    for _ in range(2):
        code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
        assert code == 0 and "load Pit Board by the install for your account" in one(out), (code, out, err)
        assert "Pit Board is off in" not in out and "it can stay" in one(out) and ls.read_text() == PLAIN, out
    assert sorted(listed(home)) == ["local", "user"], out


@pytest.mark.skipif(os.name == "nt", reason=LINES_ON_POSIX_ONLY)
def test_G18_3_P404_the_lines_offered_take_the_row_off_and_the_person_keeps_the_link(gone_to):
    home, lane, ls, (at, to), _ = gone_to()
    (lane / "mine.txt").write_text("mine")
    (at.parent / f"{at.name}.link").mkdir()                   # a name that is taken is never used
    code, out, err = run_cli("uninstall", "--apply")
    lines = [ln.strip() for ln in out.split("\n") if ln.startswith("      ")]
    mine = lines[[ln.startswith("mv ") for ln in lines].index(True):][:3]
    assert code == 0 and listed(home) == ["local"] and mine[1].endswith(STEP) and "link2" in mine[0], (out, err)
    for line in mine:                                         # typed as printed
        r = subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, (line, r.stdout, r.stderr)
    assert listed(home) == [] and os.readlink(at) == str(to), out
    assert (lane / "mine.txt").read_text() == "mine" and ls.read_text() == PLAIN, out
    assert not (at.parent / f"{at.name}.link2").exists() and os.listdir(at.parent / f"{at.name}.link") == [], out


@pytest.mark.parametrize("why", ["the home folder is under the link", "the link's folder is not ours to write"])
def test_G18_3_P404_where_the_link_cannot_be_put_aside_the_folder_itself_in_its_place_is_the_step(
        gone_to, monkeypatch, why):
    home, lane, ls, (at, to), back = gone_to()
    with monkeypatch.context() as m:
        if why.startswith("the home"):
            m.setattr(L, "_home_dir", lambda: str(at / "me"))
        else:
            m.setattr(L.os, "access", lambda p, mode: p != str(at.parent))
        said = one(L._row_off(NAME, str(lane), str(at), str(to)))
    assert "in that link's place" in said and "mv " not in said and STEP in said, said
    assert ("your home folder is under that link" in said) == why.startswith("the home"), said
    assert run_cli("uninstall", "--apply")[0] == 0 and listed(home) == ["local"]
    back()
    ok, tail, _ = L.claude(["plugin", "uninstall", NAME, "--scope", "local"], str(lane))
    assert ok and listed(home) == [], tail


@pytest.mark.parametrize("road", [(), ("--folder",)], ids=["the account's", "the folder's"])
def test_G18_3_P404_shared_settings_that_still_switch_it_on_there_are_named_and_hold_nothing_up(gone_to, road):
    """Seen 2026-12-23 with the real Claude Code 2.1.356: with that link in place and the plugin switched on in the
    folder's shared settings, a session there ran no hook of Pit Board's: "enabled in project settings but isn't
    installed"."""
    home, lane, ls, (at, to), back = gone_to()
    shared = lane / ".claude" / "settings.json"
    shared.write_text(json.dumps({"enabledPlugins": {NAME: True}}))
    for more in ((), ("--apply",)):
        code, out, err = run_cli("uninstall", *road, *(road and (str(lane),)), *more)
        mine = one(row(parts(out)[-1][0], f"plugin {NAME} in "))
        assert code == 0 and "settings.json still switches the plugin on, but Claude Code finds it not installed " \
            "there" in mine, (code, out, err)
        the_row(out, lane, at, to)
        assert "switch it on now" not in out and "switch it on after" not in out, out
    assert ls.read_text() == PLAIN and (road or not (home / ".pitboard").exists()), out


def test_G18_3_P404_settings_there_that_cannot_be_read_are_said_as_that(gone_to):
    home, lane, ls, _, _ = gone_to()
    (lane / ".claude" / "settings.json").write_text("{not json")
    code, out, err = run_cli("uninstall", "--apply")
    mine = one(row(parts(out)[-1][0], f"plugin {NAME} in "))
    assert code == 0 and "What the settings there say of the plugin could not be read" in mine, (code, out, err)
    assert "switch it on now" not in mine and "it can stay" in mine and not (home / ".pitboard").exists(), out


def test_G18_3_P404_an_install_made_where_the_folder_is_now_is_taken_off_as_any(gone_to):
    """Claude Code's list may hold both: the path from before the move, and an install made after it."""
    home, lane, ls, (at, to), _ = gone_to()
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    d = json.loads(reg.read_text())
    d["plugins"][NAME].append(dict(d["plugins"][NAME][0], projectPath=os.path.realpath(lane)))
    reg.write_text(json.dumps(d))
    code, out, err = run_cli("uninstall", "--apply")
    assert code == 0 and not (home / ".pitboard").exists(), (code, out, err)
    assert [e["projectPath"] for e in json.loads(reg.read_text())["plugins"][NAME]] == [str(lane)], out
    the_row(out, lane, at, to)


def test_G18_3_P404_where_claude_codes_list_holds_no_install_for_it_no_row_is_named(gone_to):
    home, lane, ls, _, _ = gone_to()
    (home / ".claude" / "plugins" / "installed_plugins.json").unlink()
    code, out, err = run_cli("uninstall", "--apply")
    assert code == 0 and ls.read_text() == PLAIN and not (home / ".pitboard").exists(), (code, out, err)
    assert "is a link now" not in out, out


@pytest.mark.parametrize("own", [False, True], ids=["setup switched it on", "the person switched it on before"])
def test_G18_3_P404_sessions_are_said_to_load_an_install_only_where_the_settings_switch_it_on(
        made, tmp_path, monkeypatch, own):  # noqa: F811
    """Seen 2026-12-23 with the real Claude Code 2.1.356: with that folder's settings back, no session there ran a hook
    of Pit Board's, while its plugin list still held the install."""
    home, lane, ls = made(PLAIN)
    if own:                                                   # the account's own settings switch it on, setup's do not
        (home / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {NAME: True}}))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "other"))     # so Claude Code's own uninstall is not run
    for more, when in (((), "after --apply"), (("--apply",), "now")):
        code, out, err = run_cli("uninstall", *more)
        said = one(out)
        assert code == L.INCOMPLETE and "used by the install Claude Code still lists (local scope" in said, (out, err)
        assert ("still load Pit Board, and their hooks" in said) == own, out
        assert (f"switch it on {when}, so sessions started there do not load it" in said) == (not own), out
        assert own or "loads Pit Board again" not in said, out
    assert ls.read_text() == PLAIN and listed(home) == ["local"], out


def test_G18_3_P404_settings_that_cannot_be_read_are_said_as_that(made, tmp_path, monkeypatch):  # noqa: F811
    home, lane, ls = made(PLAIN)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "other"))
    (lane / ".claude" / "settings.json").write_text("{not json")
    said = one(run_cli("uninstall", "--apply")[1])
    assert "Whether sessions started there still load it could not be read" in said, said
    assert "do not load it" not in said and "still load Pit Board" not in said, said


@pytest.mark.skipif(os.name != "nt", reason=JUNCTION_ON_WINDOWS_ONLY)
def test_G18_3_P404_on_windows_a_junction_in_the_folders_place_is_named_the_same(made, tmp_path):  # noqa: F811
    home, lane, ls = made(PLAIN, False)
    to = tmp_path / "elsewhere"
    shutil.move(str(lane), str(to))                           # a junction needs no right of its own
    subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(lane), str(to)], check=True, capture_output=True, timeout=60)
    for more in ((), ("--apply",), ("--apply",)):
        code, out, err = run_cli("uninstall", *more)
        assert code == 0 and "is a link now" in out and "it can stay" in one(out), (code, out, err)
    assert ls.read_text() == PLAIN and listed(home) == ["local"] and not (home / ".pitboard").exists(), out
