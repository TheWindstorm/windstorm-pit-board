"""P347 (G18.3, #506): uninstall never leaves a settings file more open than it found it, whatever setup's record says.

Seen 2026-12-22 on Linux with 0.1.6 and 0.1.5: a settings file of mode 644 before setup, closed to 600 by the person
after it, its text still what setup wrote. Uninstall put the text back and the mode back to 644, and said only "put
back byte for byte". A settings file can hold keys. "More open": a permission bit set that was not set when uninstall
read the file.

Every test goes through the whole `pitboard uninstall`, in a made home, on both roads: the account's settings file, and
one folder's (by `--folder`, and by the plain uninstall, which goes through each folder setup was run for).

The second part, seen the same day in both versions: the backup setup keeps beside the account's settings file took the
file's mode, 644, and stayed so after the person closed the file to 600. It holds the same keys. A new one is 600 from
its first byte, and setup and uninstall close the older ones."""
import io
import json
import os
import re
import stat
import subprocess

import pytest

from claude_list import LIST, listed_for_the_account
from conftest import NO_CLAUDE_PATH, make_link, stand_in_claude
from pitboard import cli
from pitboard import folder as F
from pitboard import leave as L

has_modes = pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes: there a mode reads 666 or 444 only, "
                                "and who can open a file is set by its folder's access list (P347: darwin, linux)")

MINE = json.dumps({"env": {"MY_KEY": "made-up"}, "model": "x"}, indent=4) + "\n"
# Claude Code's own uninstall for a folder edits that folder's settings; here it can also leave the file more open
STAND_IN = r'''#!/usr/bin/env python3
import os, sys
''' + LIST + r'''as_claude_code_does()
if sys.argv[2:3] == ["uninstall"] and sys.argv[-1] == "local" and os.environ.get("P347_OPENS"):
    os.chmod(os.path.join(os.getcwd(), ".claude", "settings.local.json"), 0o666)
'''
ROADS = ["the account", "one folder", "one folder, by the plain uninstall"]
TEXTS = ["the text as setup wrote it", "a changed text"]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def mode(p):
    return stat.S_IMODE(os.stat(str(p)).st_mode)


class Road:
    def __init__(self, road, home):
        folder = home / "work" / "lane"
        self.home, self.account = home, road == "the account"
        self.file = home / ".claude" / "settings.json" if self.account else folder / ".claude" / "settings.local.json"
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.setup = ["setup", "--minimal", "--apply"] if self.account else ["setup", "--folder", str(folder), "--apply"]
        self.uninstall = ["uninstall"] + (["--folder", str(folder)] if road == "one folder" else [])

    def set_up(self, before, found, text=TEXTS[0]):
        """The person's file at mode `before`, setup, and then the person's own `chmod found`."""
        self.file.write_text(MINE)
        os.chmod(str(self.file), before)
        code, said = run(*self.setup)
        assert code == 0 and mode(self.file) == before and "statusline" in self.file.read_text(), said
        if text == TEXTS[1]:
            d = json.loads(self.file.read_text())
            d["model"] = "y"
            self.file.write_text(json.dumps(d, indent=2) + "\n")
        os.chmod(str(self.file), found)

    def is_back(self, text):
        now = self.file.read_text()
        return now == MINE if text == TEXTS[0] else json.loads(now) == dict(json.loads(MINE), model="y")


@pytest.fixture
def on(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("COLUMNS", "300")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR", "P347_OPENS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(L, "_FOUND", {}).clear()
    return lambda road: Road(road, home)


def mode_words(said):
    """What a run says of the settings file's mode, in the settings file's own row."""
    return [re.sub("; (then Claude Code's own uninstall changed|through the link)\\b.*", "", w) for w in
            re.findall(r"^  (?:gone|would go): .*?; (its mode .*)\)$", said, re.M)]


def words(before, found):
    if before == found:
        return []
    if found == 0o600:
        return [f"its mode (600) is not the {before:o} it had before setup, and nothing shows that Pit Board made it "
                "600: left as it is"]
    return [f"its mode ({found:o}) is not the {before:o} it had before setup: it was changed since setup, left as it is"]


@has_modes
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("before, found", [(0o644, 0o600), (0o664, 0o640), (0o640, 0o604), (0o600, 0o644),
                                           (0o644, 0o644)], ids=lambda m: f"{m:o}")
def test_G18_3_P347_uninstall_never_leaves_a_settings_file_more_open_than_it_found_it(on, road, text, before, found):
    """The mode stays as uninstall found it, and where it is not the one from before setup the run says so in P250's
    words: more closed (the sighting), partly so, and more open. The plan says the same words and changes nothing."""
    r = on(road)
    r.set_up(before, found, text)
    was = r.file.read_bytes()
    code, plan = run(*r.uninstall)
    assert code == 0 and r.file.read_bytes() == was and mode(r.file) == found, plan
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.is_back(text), said
    assert not mode(r.file) & ~found, f"found at {found:o}, left at {mode(r.file):o}\n{said}"
    assert mode(r.file) == found, f"found at {found:o}, left at {mode(r.file):o}\n{said}"
    assert mode_words(said) == words(before, found), said
    assert mode_words(plan) == mode_words(said), plan


@has_modes
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("version", ["0.1.3", "0.1.4"])
def test_G18_3_P347_a_file_an_earlier_setup_made_600_stays_600_and_the_step_is_said(on, version, text):
    """The maintainer's ruling 2026-12-22, stricter than P250's: a record of 0.1.3 or 0.1.4 shows that Pit Board made
    the file 600, and uninstall still never opens it. The row says so, and hands the one line that does; run as
    printed, it gives the file its mode from before setup."""
    r = on("the account")
    r.set_up(0o664, 0o600, text)
    _recorded_by(r, version)
    code, plan = run(*r.uninstall)
    assert code == 0, plan
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.is_back(text), said
    assert mode(r.file) == 0o600, f"{mode(r.file):o}\n{said}"
    line = "chmod 664 ~/.claude/settings.json"
    row = ("  kept: the mode of ~/.claude/settings.json (600, not the 664 it had before setup: a setup of 0.1.3 or 0.1.4 "
           "made it 600, and uninstall never leaves the file more open than it found it. To give it that mode back, run:)"
           f"\n      {line}\n")
    assert row in said and row in plan, (plan, said)
    subprocess.run(["sh", "-c", line], check=True, timeout=30, stdin=subprocess.DEVNULL)
    assert mode(r.file) == 0o664


def _recorded_by(r, version, before=None):
    rp = r.home / ".pitboard" / "setup-record.json"
    rec = json.loads(rp.read_text())
    rec["version"] = version
    if before is not None:
        rec["files"][0]["before_mode"] = before
    rp.write_text(json.dumps(rec, indent=1) + "\n")


@has_modes
@pytest.mark.parametrize("text", TEXTS)
def test_G18_3_P347_a_mode_more_closed_than_the_600_an_earlier_setup_gave_is_still_put_back(on, text):
    """What P250 promised stays where it opens nothing: 400 before a setup of 0.1.4 (setup now refuses such a file, so
    the record is planted), 600 since, 400 again after."""
    r = on("the account")
    r.set_up(0o600, 0o600, text)
    _recorded_by(r, "0.1.4", 0o400)
    code, plan = run(*r.uninstall)
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.is_back(text) and mode(r.file) == 0o400, said
    assert mode_words(said) == mode_words(plan) == ["its mode is back to 400, as it was before setup"], said


@has_modes
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("road", ROADS)
def test_G18_3_P347_at_no_moment_of_the_write_is_the_file_or_one_beside_it_more_open(on, monkeypatch, road, text):
    """Read after each step of the write (the open, the mode set, the bytes down, the rename), under umask 0, which
    takes no bit away: the settings file and each temporary file beside it."""
    r = on(road)
    r.set_up(0o644, 0o600, text)
    seen, open_ = [], []

    def looked(name, real):
        def f(*a, **k):
            got = real(*a, **k)
            for p in r.file.parent.iterdir():
                if p.name.startswith(r.file.name) and ".bak-" not in p.name:
                    seen.append((name, p.name.endswith(".tmp")))
                    if mode(p) & ~0o600:
                        open_.append((name, p.name, f"{mode(p):o}"))
            return got
        return f
    old = os.umask(0)
    try:
        with monkeypatch.context() as m:
            for name in ("open", "fchmod", "chmod", "fsync", "replace"):
                m.setattr(os, name, looked(name, getattr(os, name)))
            code, said = run(*r.uninstall, "--apply")
    finally:
        os.umask(old)
    assert code == 0 and r.is_back(text), said
    assert {("open", True), ("fsync", True), ("replace", False)} <= set(seen), seen       # the write was watched
    assert open_ == [], open_


@has_modes
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize("road", ROADS[1:])
def test_G18_3_P347_a_folders_file_opened_by_claude_codes_own_uninstall_is_closed_again(on, monkeypatch, road, text):
    """Uninstall for a folder reads the file, runs Claude Code's own uninstall there, then writes. Whatever mode that
    program leaves (a stand-in opens the file here), the file ends no more open than uninstall found it."""
    r = on(road)
    r.set_up(0o600, 0o600, text)
    monkeypatch.setenv("P347_OPENS", "1")
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.is_back(text), said
    assert mode(r.file) == 0o600, f"{mode(r.file):o}\n{said}"


@has_modes
@pytest.mark.parametrize("already", [False, True], ids=["setup's bytes", "the first bytes already back"])
def test_G18_3_P347_a_folders_file_with_its_bytes_already_back_is_closed_again_too(on, monkeypatch, already):
    r = on("one folder")
    r.set_up(0o600, 0o600)
    if already:
        r.file.write_text(MINE)
    monkeypatch.setenv("P347_OPENS", "1")
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.file.read_text() == MINE and mode(r.file) == 0o600, f"{mode(r.file):o}\n{said}"


@has_modes
@pytest.mark.parametrize("road", ROADS)
def test_G18_3_P347_through_a_link_the_file_it_leads_to_stays_as_closed(on, road):
    """The person moved the file into a folder of their own since setup, linked it back and closed it."""
    r = on(road)
    r.set_up(0o644, 0o644)
    target = r.home / "dots.json"
    os.rename(str(r.file), str(target))
    make_link(str(target), str(r.file))
    os.chmod(str(target), 0o600)
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and target.read_text() == MINE and os.path.islink(str(r.file)), said
    assert mode(target) == 0o600 and mode_words(said) == words(0o644, 0o600), said


@has_modes
def test_G18_3_P347_a_folder_set_up_before_its_mode_was_recorded_stays_as_closed(on):
    """A folder's record of 0.1.6 or before holds no mode: the file stays as it was found, and no mode is named."""
    r = on("one folder")
    r.set_up(0o644, 0o600)
    rp = r.file.parent / L.FOLDER_RECORD
    rec = json.loads(rp.read_text())
    rec.pop("settings_local_mode", None)
    rp.write_text(json.dumps(rec, indent=1) + "\n")
    code, said = run(*r.uninstall, "--apply")
    assert code == 0 and r.file.read_text() == MINE and mode(r.file) == 0o600, said
    assert "its mode" not in said, said


# ------------------------------------------------------------------ the backups beside the account's settings file
STAMPED = "settings.json.bak-20261124-110203"


def backups(r):
    return sorted(p for p in r.file.parent.iterdir() if p.name.startswith("settings.json.bak-"))


def planted(r, name=STAMPED, m=0o644):
    p = r.file.parent / name
    p.write_text(MINE)
    os.chmod(str(p), m)
    return p


@has_modes
@pytest.mark.parametrize("before", [0o644, 0o664, 0o600], ids=lambda m: f"{m:o}")
def test_G18_3_P347_a_new_backup_is_600_from_its_first_byte(on, monkeypatch, before):
    """Read at each step of the write, under umask 0: no backup is ever more open than 600. Setup's plan says the mode."""
    r = on("the account")
    r.file.write_text(MINE)
    os.chmod(str(r.file), before)
    code, plan = run("setup", "--minimal")
    says = f"the file keeps its mode ({before:o}); its backup is made 600" in plan
    assert code == 0 and says is (before != 0o600), plan
    seen = []

    def looked(real):
        def f(*a, **k):
            got = real(*a, **k)
            seen.extend(f"{mode(p):o}" for p in backups(r))
            return got
        return f
    old = os.umask(0)
    try:
        with monkeypatch.context() as m:
            for name in ("open", "fchmod", "chmod", "fsync", "replace", "utime"):
                m.setattr(os, name, looked(getattr(os, name)))
            code, said = run(*r.setup)
    finally:
        os.umask(old)
    assert code == 0 and mode(r.file) == before, said
    bak, = backups(r)
    assert bak.read_text() == MINE and set(seen) == {"600"}, seen


@has_modes
def test_G18_3_P347_the_backup_of_pit_boards_own_wrapper_is_600_too(on):
    """The wrapper holds the person's own status line command. Its backup is made by the same step."""
    r = on("the account")
    r.set_up(0o644, 0o644)
    w = r.home / ".pitboard" / "statusline.sh"
    w.write_text(w.read_text() + "# an earlier version's\n")
    was = mode(w)
    code, said = run(*r.setup)
    bak, = w.parent.glob("statusline.sh.bak-*")
    assert code == 0 and mode(bak) == 0o600 and mode(w) == was, (said, f"{mode(bak):o}")


NOT_OURS = ["settings.json.bak-20261114-statusline", "settings.json.bak-20261124-110203.old", "settings.json.bak-1",
            "settings.json.bak-20261124-110203-", "settings.json.bak-20261124-110203\n", "my-settings.json.bak-20261124-110203",
            "settings.local.json.bak-20261124-110203"]


def _by(who, r):
    """(the plan, the run that does it), after the world is made: setup once more, or uninstall."""
    return (("setup", "--minimal"), ("setup", "--minimal", "--apply")) if who == "setup" else (
        ("uninstall",), ("uninstall", "--apply"))


@has_modes
@pytest.mark.parametrize("who", ["setup", "uninstall"])
def test_G18_3_P347_older_backups_are_closed_to_600_and_counted(on, who):
    """Two that are open are closed, one of the same second (-2) among them; one at 400 is not opened, one at 600 is as
    it was; a file with any other name is not touched. The plan says it and changes nothing; the count is said."""
    r = on("the account")
    r.set_up(0o644, 0o600)
    open_ = [planted(r), planted(r, STAMPED + "-2", 0o666)]
    shut = planted(r, "settings.json.bak-20261124-110204", 0o400)
    done = planted(r, "settings.json.bak-20261124-110205", 0o600)
    others = [planted(r, n) for n in NOT_OURS]
    plan, act = _by(who, r)
    code, planned = run(*plan)
    assert code == 0 and [mode(p) for p in open_] == [0o644, 0o666], planned
    code, said = run(*act)
    assert code == 0 and [mode(p) for p in open_] == [0o600, 0o600], said
    assert mode(shut) == 0o400 and mode(done) == 0o600 and [mode(p) for p in others] == [0o644] * len(others)
    assert all(p.read_text() == MINE for p in open_ + [shut, done] + others)
    if who == "setup":
        assert "would close to 600: 2 files named as setup names its backups" in planned, planned
        assert "\n   closed to 600: 2 files named as setup names its backups" in said, said
        assert "Pit Board's setup closes 2 files named as setup names its backups of" in said, said
        code, twice = run(*act)
        assert code == 0 and "to 600: " not in twice, twice                        # nothing left to close, nothing said
    else:
        row = "  kept: 2 files named as setup names its backups of ~/.claude/settings.json ("
        assert row + "their mode would be closed to 600: it is more open)\n" in planned, planned
        assert row + "their mode is closed to 600: it was more open)\n" in said, said


@has_modes
@pytest.mark.parametrize("who", ["setup", "uninstall"])
def test_G18_3_P347_a_backup_that_is_a_link_or_a_folder_or_anothers_is_left_and_named(on, monkeypatch, who):
    r = on("the account")
    r.set_up(0o644, 0o600)
    aside = r.home / "aside.json"
    aside.write_text("theirs")
    os.chmod(str(aside), 0o644)
    link = r.file.parent / STAMPED
    make_link(str(aside), str(link))
    folder = r.file.parent / "settings.json.bak-20261124-110204"
    folder.mkdir()
    os.chmod(str(folder), 0o755)
    pipe = r.file.parent / "settings.json.bak-20261124-110205"
    os.mkfifo(str(pipe))
    os.chmod(str(pipe), 0o644)
    theirs = planted(r, "settings.json.bak-20261124-110206")
    ino, real = os.lstat(str(theirs)).st_ino, {n: getattr(os, n) for n in ("lstat", "fstat")}

    def stands_in(name):                                    # another account's file, by what the system says of it
        def f(*a, **k):
            st = real[name](*a, **k)
            return os.stat_result(st[:4] + (st[4] + 1,) + st[5:10]) if st.st_ino == ino else st
        return f
    for name in real:
        monkeypatch.setattr(os, name, stands_in(name))
    plan, act = _by(who, r)
    for argv in (plan, act):
        code, said = run(*argv)
        assert code == 0, said
        for p, why in ((link, "it is a link"), (folder, "it is not a plain file"), (pipe, "it is not a plain file"),
                       (theirs, "it is another account's")):
            named = f"~/.claude/{p.name}"
            assert (f"left as it is, {why}: {named}" if who == "setup" else
                    f"  kept: {named} (left as it is: {why})") in said, said
        assert "to 600: " not in said and "closed to 600" not in said, said
    assert [mode(aside), mode(folder), mode(pipe), mode(theirs)] == [0o644, 0o755, 0o644, 0o644]
    assert os.path.islink(str(link))


@has_modes
@pytest.mark.parametrize("who", ["setup", "uninstall"])
def test_G18_3_P347_a_link_put_in_a_backups_place_leads_the_close_nowhere(on, monkeypatch, who):
    """The backup is looked at, and before it is opened a link stands in its place: the file the link leads to keeps
    its mode, and the run names what it could not close."""
    r = on("the account")
    r.set_up(0o644, 0o600)
    bak = planted(r)
    aside = r.home / "aside.json"
    aside.write_text("theirs")
    os.chmod(str(aside), 0o644)
    real = os.open

    def swapped(path, flags, *a, **k):
        if str(path) == str(bak) and not os.path.islink(str(bak)):
            os.unlink(str(bak))
            os.symlink(str(aside), str(bak))
        return real(path, flags, *a, **k)
    monkeypatch.setattr(os, "open", swapped)
    code, said = run(*_by(who, r)[1])
    assert code == 0 and os.path.islink(str(bak)), said                             # the swap was met
    assert mode(aside) == 0o644, f"{mode(aside):o}\n{said}"
    assert f"~/.claude/{bak.name}" in said and "its mode could not be closed to 600 (OSError)" in said, said


@has_modes
def test_G18_3_P347_a_setup_that_stops_puts_nothing_back_from_a_backup(on, monkeypatch):
    """Setup's own way back: the settings file is written whole or not at all, so where that write is refused the file
    is as it was, its mode too, and the backup this run made is taken away. No mode comes from a backup."""
    r = on("the account")
    r.file.write_text(MINE)
    os.chmod(str(r.file), 0o640)
    real = os.replace

    def refused(src, dst, *a, **k):
        if str(dst) == str(r.file):
            raise PermissionError(13, "Permission denied (planted)", str(dst))
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", refused)
    code, said = run(*r.setup)
    assert code != 0 and r.file.read_text() == MINE and mode(r.file) == 0o640, said
    assert backups(r) == [], said


@has_modes
def test_G18_3_P347_version_names_the_close_where_it_hands_the_setup_step(on):
    """P114: where `pitboard version` hands setup's line for something else, it names all that the line changes."""
    r = on("the account")
    r.set_up(0o644, 0o600)
    planted(r)
    os.chmod(str(r.home / ".pitboard" / "state"), 0o777)       # what version hands the step for
    code, said = run("version")
    assert code == 0 and "  older backups of your settings file: closed to 600: 1\n" in said, said
