"""P139 (#218, G18.3): the person's own status line is put back across two Pit Board homes, and uninstall never says
the setting is put back while the setting runs a wrapper the same run removed.

Seen 2026-11-26 in a made home, with a stand-in for Claude Code's own command: one account set up twice, first with
the default Pit Board home, then with PITBOARD_HOME naming a second home. `pitboard uninstall --apply`, run with the
variable set, ended exit 0 and said the status line setting was put back byte for byte; the account's setting then
ran the first home's wrapper, which the same run had removed, and the person's own status line command was only in
the first backup of settings.json that setup made. A second run took the entry out.

The second home's setup found the setting running the first home's wrapper, so what it puts back is that; the first
home's setup found the person's own. The step that puts a settings file back goes round once for each home, so the
first home answers in the same run for what the second put back, and the person's own command is the last thing
written."""
import builtins
import io
import json
import os
import shlex

import pytest

from conftest import native
from pitboard import folder as F, leave as L
from test_g18_1_p128_status_line_not_put_back import put, text_of
from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import MINE, NOTHING, ROOT, WORLDS, World

PLUGINS = shlex.quote(os.path.join(ROOT, "bin", "pitboard"))
BACK = "put back byte for byte"


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)


# The file the status line setting names in a home: the sh wrapper on Linux and macOS; on Windows statusline.cmd,
# beside the Python wrapper (P191, P217).
WRAPPER = L.WRAPPER_CMD if os.name == "nt" else L.WRAPPER


def setting(w):
    """The account's status line setting as it stands, or None."""
    return json.loads((w.home / ".claude" / "settings.json").read_text()).get("statusLine")


def names_home(home, command):
    """The setting's command names a file in this home. On Linux and macOS the home's path in its text, as before; on
    Windows the setting names statusline.cmd as one bare word in forward slashes (P191), so the paths are compared
    after normcase and normpath."""
    if os.name != "nt":
        return str(home) in command
    return os.path.normcase(os.path.normpath(str(home))) + os.sep in os.path.normcase(os.path.normpath(command))


def runs_a_wrapper_that_is_gone(w):
    command = (setting(w) or {}).get("command", "")
    return [str(h) for h in (w.default, w.other) if names_home(h, command) and not (h / WRAPPER).exists()]


@pytest.mark.parametrize("variable", [True, False], ids=["with the variable as at setup", "without the variable"])
def test_G18_3_P139_the_persons_own_status_line_is_put_back_across_two_homes(tmp_path, monkeypatch, variable):
    w = World(tmp_path, monkeypatch, WORLDS[1])
    assert names_home(w.other, setting(w)["command"]) and (w.default / WRAPPER).is_file()     # the control: the world
    rc, said = w.take(PLUGINS + " uninstall --apply", variable, python=True)
    faults = [what for what, wrong in [
        (f"exit {rc}, not 0", rc != 0),
        (f"the setting runs a wrapper this run removed: {runs_a_wrapper_that_is_gone(w)}", runs_a_wrapper_that_is_gone(w)),
        (f"the person's own status line is not back; the setting is {setting(w)!r}", setting(w) != MINE["statusLine"]),
        ("the default home is still there", w.default.exists()),
        ("the second home is still there", w.other.exists()),
    ] if wrong]
    assert not faults, "\n".join(faults) + "\n" + said
    was = (w.home / ".claude" / "settings.json").read_text()
    rc, said = w.take(PLUGINS + " uninstall --apply", variable, python=True)  # a second run has nothing left to do
    assert rc == 0 and NOTHING in said and (w.home / ".claude" / "settings.json").read_text() == was, said


@pytest.mark.parametrize("variable", [True, False], ids=["with the variable as at setup", "without the variable"])
def test_G18_3_P139_no_run_says_put_back_and_leaves_a_setting_that_runs_a_wrapper_it_removed(tmp_path, monkeypatch, variable):
    """Whatever the run could do, its words and the file agree: where a line says the setting was put back byte for
    byte, the setting does not run a wrapper that is gone."""
    w = World(tmp_path, monkeypatch, WORLDS[1])
    rc, said = w.take(PLUGINS + " uninstall --apply", variable, python=True)
    assert not (BACK in said and runs_a_wrapper_that_is_gone(w)), (runs_a_wrapper_that_is_gone(w), said)
    assert not (rc == 0 and runs_a_wrapper_that_is_gone(w)), (rc, runs_a_wrapper_that_is_gone(w), said)


# ------------------------------------------------------------------ the plan, and one line for one file

ACCT = native("status line setting in ~/.claude/settings.json")
OWN_BACK, NOT_BACK = "your own status line is back", "could not be put back"
COMMAND_LINE = "# pitboard-original-command: "


def about(said, what=ACCT):
    return [ln.strip() for ln in said.splitlines() if what in ln and ln.lstrip().startswith(("gone:", "would go:", "kept:"))]


BAK = native("~/.claude/settings.json.bak-<time>")                 # a backup's name as World.flat leaves it


def backups(w):
    return sorted(p.name for p in (w.home / ".claude").iterdir() if p.name.startswith("settings.json.bak-"))


@pytest.mark.parametrize("variable", [True, False], ids=["with the variable as at setup", "without the variable"])
def test_G18_3_P139_the_plan_says_of_the_setting_what_the_run_then_does_in_one_line(tmp_path, monkeypatch, variable):
    w = World(tmp_path, monkeypatch, WORLDS[1])
    before = w.end()
    rc, plan = w.take(PLUGINS + " uninstall", variable, python=True)
    assert rc == 0 and w.end() == before, plan                                   # a plan changes nothing
    assert about(plan) == [f"would go: {ACCT} ({BACK})"], plan
    assert plan.count(f"yours: {BAK}") == 2 == len(backups(w)), plan              # each of setup's two backups, named
    rc, said = w.take(PLUGINS + " uninstall --apply", variable, python=True)
    mine = about(said)
    assert rc == 0 and len(mine) == 1 and mine[0].startswith(f"gone: {ACCT} ({BACK}"), said
    assert setting(w) == MINE["statusLine"], setting(w)


# ------------------------------------------------------------------ a home with no word of what its setup found

def no_record(home):
    """As a home first set up before 0.1.3: its setup kept no record."""
    (home / L.SETUP_RECORD).unlink()


def no_command_line(home):
    """Pit Board's own wrapper without the line that holds the command setup found."""
    wr = home / L.wrapper_name()                            # statusline.py on Windows (P191)
    text = text_of(wr)
    assert text.count(COMMAND_LINE) == 1, text
    put(wr, "".join(ln for ln in text.splitlines(True) if not ln.startswith(COMMAND_LINE)))


def test_G18_3_P139_a_second_home_with_no_record_puts_back_the_first_homes_wrapper_and_the_first_home_answers(
        tmp_path, monkeypatch):
    """The second home's wrapper holds the command its setup found, which runs the first home's wrapper. That is put
    back by the second home's step; the first home's own step then answers for it in the same run."""
    w = World(tmp_path, monkeypatch, WORLDS[1])
    no_record(w.other)
    rc, plan = w.take(PLUGINS + " uninstall", True, python=True)
    assert rc == 0 and len(about(plan)) == 1 and BACK in about(plan)[0], plan
    rc, said = w.take(PLUGINS + " uninstall --apply", True, python=True)
    faults = [what for what, wrong in [
        (f"exit {rc}, not 0", rc != 0),
        (f"the setting runs a wrapper this run removed: {runs_a_wrapper_that_is_gone(w)}", runs_a_wrapper_that_is_gone(w)),
        (f"the person's own status line is not back; the setting is {setting(w)!r}", setting(w) != MINE["statusLine"]),
        (f"the setting has {len(about(said))} lines, not one: {about(said)}", len(about(said)) != 1),
        ("the first home is still there", w.default.exists()),
        ("the second home's wrapper is still there", (w.other / WRAPPER).exists()),
    ] if wrong]
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.parametrize("second", ["with its record", "with no record"])
def test_G18_3_P139_where_the_persons_own_cannot_be_put_back_the_entry_goes_in_that_run_and_it_is_said(
        tmp_path, monkeypatch, second):
    """The first home holds no word of the person's own command: no record, and a wrapper without its line. The entry
    is taken out in the same run, no line says the setting is put back or that the person's own is back, and the
    numbered block names each backup of the settings file as the place to look."""
    w = World(tmp_path, monkeypatch, WORLDS[1])
    no_record(w.default)
    no_command_line(w.default)
    if second == "with no record":
        no_record(w.other)
    baks, before = backups(w), w.end()
    rc, plan = w.take(PLUGINS + " uninstall", True, python=True)  # the plan first: it says the same, changes nothing
    assert rc == 0 and w.end() == before and len(about(plan)) == 1, plan
    assert "cannot be put back" in about(plan)[0] and BACK not in plan and OWN_BACK not in plan, plan
    rc, said = w.take(PLUGINS + " uninstall --apply", True, python=True)
    block = said[said.index("tell the person 1"):] if "tell the person 1" in said else ""
    faults = [what for what, wrong in [
        (f"exit {rc}, not 0", rc != 0),
        (f"a status line entry is left: {setting(w)!r}", setting(w) is not None),
        ("the rest of the person's settings is not kept", json.loads((w.home / ".claude" / "settings.json").read_text()).get("theme") != "dark"),
        (f"the setting has {len(about(said))} lines, not one: {about(said)}", len(about(said)) != 1),
        ("a line says the setting is put back", BACK in said),
        ("a line says the person's own status line is back", OWN_BACK in said),
        ("no line says it could not be put back", NOT_BACK not in "".join(about(said))),
        ("the numbered block does not name each of the two backups", block.count(BAK) != 2 or len(baks) != 2),
        ("a backup of that file is called yours", f"yours: {BAK}" in said or "yours to keep or delete" in said),
        ("a wrapper is still there", (w.default / WRAPPER).exists() or (w.other / WRAPPER).exists()),
    ] if wrong]
    assert not faults, "\n".join(faults) + "\n" + said


def test_G18_3_P139_where_it_cannot_be_put_back_no_backup_is_read(tmp_path, monkeypatch):
    """Each backup of the settings file is named, and none is opened: neither the plan nor the run takes a word of it."""
    from test_g21_4_p23_the_uninstalls_reads import run
    w = World(tmp_path, monkeypatch, WORLDS[1])
    no_record(w.default)
    no_command_line(w.default)
    baks = backups(w)
    assert len(baks) == 2, baks                                                  # the control: the world has two
    opened, was_open, was_os_open = [], builtins.open, os.open

    def seen(f):
        def opens(path, *a, **k):
            if isinstance(path, (str, bytes, os.PathLike)):
                opened.append(os.fsdecode(path))
            return f(path, *a, **k)
        return opens
    monkeypatch.setattr(builtins, "open", seen(was_open))
    monkeypatch.setattr(io, "open", seen(was_open))
    monkeypatch.setattr(os, "open", seen(was_os_open))
    for argv, words in ((("uninstall",), "cannot be put back"), (("uninstall", "--apply"), NOT_BACK)):
        code, said = run(*argv)[:2]
        assert code == 0 and words in said and all(b in said for b in baks), (argv, code, said)
    assert any(p.endswith("settings.json") for p in opened), opened              # the control: the watch saw its reads
    assert not [p for p in opened if ".bak-" in p], f"a backup was opened: {[p for p in opened if '.bak-' in p]}"
    assert setting(w) is None, setting(w)                                        # and no command came out of one


def test_G18_3_P139_a_settings_file_that_cannot_be_read_is_said_and_nothing_is_reported_gone(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, WORLDS[1])
    s = w.home / ".claude" / "settings.json"
    s.write_text(s.read_text()[:-2])                         # cut short: not an object any more
    before, was = w.end(), s.read_bytes()
    for tail in ("", " --apply"):
        rc, said = w.take(PLUGINS + " uninstall" + tail, True, python=True)
        assert rc == 11 and not [ln for ln in about(said) if not ln.startswith("kept:")] and BACK not in said, said
        assert "the file was not touched" in "".join(about(said)) and s.read_bytes() == was, said
        assert (w.default / WRAPPER).is_file() and (w.other / WRAPPER).is_file(), said
    assert w.end()["the account's settings"] == before["the account's settings"]


# ------------------------------------------------------------------ the same from other ways in

def test_G18_3_P139_the_homes_set_up_in_the_other_order_end_the_same(tmp_path, monkeypatch):
    """The second home first, then the default home; the variable as at the second home's setup. This order ended
    right before, with the setting's line said twice; one file has one line."""
    from test_g21_4_p23_the_uninstalls_reads import run
    w = World(tmp_path, monkeypatch, WORLDS[0])
    monkeypatch.delenv("PITBOARD_HOME")
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert names_home(w.default, setting(w)["command"])                          # the control: the default home is last
    rc, said = w.take(PLUGINS + " uninstall --apply", True, python=True)
    assert rc == 0 and setting(w) == MINE["statusLine"] and not w.default.exists() and not w.other.exists(), said
    assert len(about(said)) == 1 and BACK in about(said)[0], said


def test_G18_3_P139_the_same_in_a_settings_file_the_records_name_that_is_not_the_accounts(tmp_path, monkeypatch):
    """Each home's step goes through every file its record names, round for round, as for the account's file."""
    w = World(tmp_path, monkeypatch, WORLDS[1])
    acct = w.home / ".claude" / "settings.json"
    far = w.home / "elsewhere" / "settings.json"
    far.parent.mkdir()
    far.write_bytes(acct.read_bytes())
    acct.write_text("{}\n")
    for h in (w.default, w.other):
        d = json.loads((h / L.SETUP_RECORD).read_text())
        assert [e["path"] for e in d["files"]] == [str(acct)], d["files"]
        d["files"][0]["path"] = str(far)
        (h / L.SETUP_RECORD).write_text(json.dumps(d))
    rc, said = w.take(PLUGINS + " uninstall --apply", True, python=True)
    now = json.loads(far.read_text()).get("statusLine")
    assert rc == 0 and now == MINE["statusLine"] and not w.default.exists() and not w.other.exists(), (now, said)
    assert about(said, native("status line setting in ~/elsewhere/settings.json")) == [
        native(f"gone: status line setting in ~/elsewhere/settings.json ({BACK})")], said

