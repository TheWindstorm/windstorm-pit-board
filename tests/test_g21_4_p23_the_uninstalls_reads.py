"""P23 (G21.4), second layer: the reads `pitboard uninstall` hangs a decision on have three answers.

Each read below was seen with two answers in a made home (2026-11-26), and the answer "could not be read" was taken
for "not there":
  - a lane's lock file that could not be opened was "no writer": the files went under a session that was writing;
  - a folder's record under a .claude that could not be looked into was "not set up there": the folder was named in
    no row, and the home's record and the wrapper its settings still name were removed, exit 0;
  - Pit Board's entry in Claude Code's plugin list, of another shape than a list of installs, was "no install";
  - the setup record of a home that only a folder's record names was never read: one that could not be read was
    removed and said gone;
  - "Pit Board holds no ask of yours here" was said at a terminal of asks that were not counted;
  - a folder of Pit Board's own that could not be listed was walked as empty: the plan said it would go;
  - "No backup of that file is beside it." was said of a folder that could not be listed;
  - a folder's status line setting that could not be read stayed in the file while the run said Pit Board's entries
    were removed, and the folder's record was removed;
  - the undo of a failed `setup --folder` that could not read the folder's record said "did not set up here";
  - the git ignore file that could not be looked at was passed over as not there.
Each test fails one read and asks: nothing removed, nothing started, and the third answer said as that.

`claude` is a stand-in: it keeps Claude Code's plugin list and a folder's settings file as Claude Code was seen to
(the key is taken off the list with its last install). What Claude Code's own uninstall does in a folder whose
.claude it cannot enter is not seen.
"""
import io
import json
import os
import shutil

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH, after_install, stand_in_claude, native, slashed
from pitboard import cli, folder as F, leave as L
from told import step_line

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and searches any folder")
KEY = "windstorm-pit-board@thewindstorm"
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
home = os.path.expanduser("~")
open(os.path.join(home, "claude-calls.log"), "a").write(" ".join(sys.argv[1:]) + "\n")
verb, name, scope = sys.argv[2], sys.argv[3], sys.argv[sys.argv.index("--scope") + 1]
lp = os.path.join(home, ".claude", "plugins", "installed_plugins.json")
d = json.load(open(lp)) if os.path.exists(lp) else {"version": 2, "plugins": {}}
rows = d["plugins"].get(name, [])
rows = [r for r in (rows if isinstance(rows, list) else [])
        if not (r.get("scope") == scope and (scope != "local" or r.get("projectPath") == os.getcwd()))]
if verb == "install":
    rows.append(dict({"scope": scope, "installPath": os.path.join(home, "cache", "0.1.3"), "version": "0.1.3"},
                     **({"projectPath": os.getcwd()} if scope == "local" else {})))
if rows:
    d["plugins"][name] = rows
else:
    d["plugins"].pop(name, None)
os.makedirs(os.path.dirname(lp), exist_ok=True)
json.dump(d, open(lp, "w"))
if scope == "local":
    ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
    s = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
    ep = s.setdefault("enabledPlugins", {})
    if verb == "install":
        ep[name] = True
    else:
        ep.pop(name, None)
        if not ep: s.pop("enabledPlugins")
    os.makedirs(os.path.dirname(ls), exist_ok=True)
    json.dump(s, open(ls, "w"))
    if verb == "install" and os.environ.get("P23_STAND_IN") == "shutdir" and os.name != "nt":   # .claude cannot be
        os.chmod(os.path.dirname(ls), 0)                 # entered after it (Windows: the test's WinWorld, see there)
'''


class Tty(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "P23_STAND_IN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    shut = []

    def close(path, mode=0):
        """One path, by name: its mode now, to be put back when the test ends (the last closed first)."""
        shut.append((str(path), os.stat(path).st_mode & 0o7777))
        os.chmod(path, mode)

    def lane(name):
        d = home / "work" / name
        d.mkdir(parents=True)
        return d
    yield home, lane, close
    for path, mode in reversed(shut):
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def at_terminal(*argv):
    """`pitboard uninstall ...` at a person's own terminal, who types "n" and Enter where a key is asked for."""
    out = Tty()
    code = L.main(list(argv), stdin=Tty("n\n"), stdout=out, stderr=out)
    return code, out.getvalue()


def flat(text):
    return " ".join(text.split())


def calls(home):
    p = home / "claude-calls.log"
    return p.read_text().splitlines() if p.exists() else []


def whole(home, ask=True):
    """Pit Board's home, set up for the account; with one open ask in lane api."""
    assert run("setup", "--minimal", "--apply")[0] == 0
    if ask:
        assert run("add", "--lane", "api", "--title", "Go?", "--suggested", "yes")[0] == 0
    return home / ".pitboard"


def ls_of(lane):
    return lane / ".claude" / "settings.local.json"


def rec_of(lane):
    return lane / ".claude" / L.FOLDER_RECORD


def goes(text):
    """The census lines that say something of Pit Board's home goes or went, each read in one form (slashed): a line
    Pit Board printed in Windows' form is picked as one in "/" is, and returned in "/"."""
    lines = (slashed(ln) for ln in text.splitlines())
    return [ln for ln in lines if ln.startswith(("  gone: ~/", "  would go: ~/")) and "/.claude/" not in ln]


def test_G21_4_P23_goes_picks_a_line_in_either_form():
    """Planted lines: goes() picks Pit Board's home going in "/" and in Windows' form, and nothing else. Before it read
    each line through slashed(), the Windows lines went unseen, and a check that nothing goes passed there by that."""
    said = "\n".join(["  would go: ~\\.pitboard\\bin", "  gone: ~/.pitboard/state", "  gone: ~\\.claude\\settings.json.bak",
                      "  kept: ~\\.pitboard\\logs (yours)", "  gone: status line setting in ~\\.claude\\settings.json"])
    assert goes(said) == ["  would go: ~/.pitboard/bin", "  gone: ~/.pitboard/state"], goes(said)


# ---------------------------------------------------------------- a lane's lock

@NOT_ROOT
@pytest.mark.skipif(os.name == "nt", reason="the test holds the lane's lock with fcntl.flock, which Windows' Python does not have")
def test_G21_4_P23_a_lane_lock_that_cannot_be_opened_is_never_no_writer(world):
    import fcntl                                         # Unix only: imported here, so the file is collected on Windows
    home, lane, close = world
    faults = []
    pbh = whole(home)
    lock, launcher = pbh / "lanes" / "api.lock", pbh / "bin" / "pitboard"
    if not lock.exists():
        lock.write_bytes(b"")
    fd = os.open(lock, os.O_RDWR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)                   # a session is writing to lane api
        code, text = run("uninstall")                    # the controls: a plan takes no lock and waits for none;
        assert code == 0 and "a session is writing" not in text and native("  would go: ~/.pitboard/bin") in text.splitlines(), text
        code, text = run("uninstall", "--apply")         # and a lock that is read as held is a wait
        assert code == L.BUSY and "a session is writing to lane api now" in text and launcher.exists(), text
        close(lock)
        for more in ((), ("--apply",)):                  # the plan says it too: it opens each lock file
            code, text = run("uninstall", *more)
            lines, label = text.splitlines(), f"held, the lock file at mode 000, uninstall {' '.join(more)}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            want = native(f"  kept: Pit Board's files in ~/.pitboard ({lock} could not be opened (PermissionError), so whether "
                          "a session is writing there now could not be told; nothing in this home was changed)")
            if want not in lines:
                faults.append(f"{label}: the lock is not named as not opened: {text!r}")
            if goes(text) or not lock.exists() or not launcher.exists() or not (pbh / "statusline.sh").exists():
                faults.append(f"{label}: Pit Board's files went, or are said to go, under the writer: {goes(text)}")
            if step_line(text) != "~/.pitboard/bin/pitboard uninstall" + "".join(" " + m for m in more):   # P20
                faults.append(f"{label}: the block printed last is not the one next step: {lines[-6:]}")
    finally:
        os.close(fd)
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)
    os.chmod(lock, 0o600)

    other = pbh / "lanes.json.lock"                      # the lane map's lock, held by no one: not known is not "free"
    if not other.exists():
        other.write_bytes(b"")
    close(other)
    code, text = run("uninstall", "--apply")
    if code != L.INCOMPLETE or f"{other} could not be opened (PermissionError)" not in text or goes(text) \
            or not launcher.exists():
        faults.append(f"the lane map's lock at mode 000: exit {code}: {text!r}")
    os.chmod(other, 0o600)

    close(pbh / "lanes", 0o300)                          # the read of the lanes folder, by itself
    try:
        got = L.lock_holder(str(pbh))
        faults.append(f"lanes/ not listable: lock_holder answered {got!r}, as if no lock were there")
    except L.Unread as e:
        if f"{pbh / 'lanes'} could not be read (PermissionError)" != str(e):
            faults.append(f"lanes/ not listable: {e}")
    os.chmod(pbh / "lanes", 0o700)
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    assert L.lock_holder(str(pbh)) is None               # the controls: read, and none held; and no lock at all
    assert L.lock_holder(str(home / "nowhere")) is None
    code, text = run("uninstall", "--apply")
    assert code == 0 and native("  gone: ~/.pitboard/bin") in text.splitlines() and not launcher.exists(), text


# ---------------------------------------------------------------- a folder's record

@NOT_ROOT
def test_G21_4_P23_a_folders_record_that_cannot_be_looked_at_is_never_not_set_up_there(world):
    home, lane, close = world
    faults = []
    a = lane("a")
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    pbh, lp = home / ".pitboard", home / ".claude" / "plugins" / "installed_plugins.json"
    assert json.loads(lp.read_text())["plugins"][KEY][0]["projectPath"] == str(a)
    n = len(calls(home))
    kept = (f"  kept: Pit Board in {a} (whether setup --folder set it up could not be seen: {rec_of(a)} could not be "
            "looked at (PermissionError); nothing there was changed)")
    for world_is, shut in (("Claude Code's list names the folder", a / ".claude"), ("only the home's record names it",
                           a / ".claude"), ("only the home's record names it, and the folder itself is shut", a)):
        if world_is.startswith("only") and lp.exists():
            lp.unlink()
        close(shut)
        for more in ((), ("--apply",)):
            code, text = run("uninstall", *more)
            lines, label = text.splitlines(), f"{world_is}, uninstall {' '.join(more)}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            if kept not in lines:
                faults.append(f"{label}: the folder is not named as not seen: {text!r}")
            if world_is.startswith("Claude") and not any(ln.startswith(
                    f"  kept: plugin {KEY} in {a} (local scope) (not taken off: ") for ln in lines):
                faults.append(f"{label}: the folder's install is not kept by name: {text!r}")
            if goes(text):
                faults.append(f"{label}: Pit Board's home is said to go: {goes(text)}")
            if "they stay so that ~/.pitboard/bin/pitboard uninstall can run again" not in text:
                faults.append(f"{label}: the home is not kept for the next run: {text!r}")
            if step_line(text) != "~/.pitboard/bin/pitboard uninstall" + "".join(" " + m for m in more):   # P20
                faults.append(f"{label}: the block printed last is not the one next step: {lines[-6:]}")
        os.chmod(shut, 0o700)
        if len(calls(home)) != n:
            faults.append(f"{world_is}: claude was started: {calls(home)[n:]}")
        gone = [str(p) for p in (pbh / "setup-record.json", pbh / "statusline.sh", pbh / "bin" / "pitboard", rec_of(a))
                if not p.exists()]
        if gone:
            faults.append(f"{world_is}: removed: {gone}")
        assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    close(rec_of(a))                                     # the record itself is there, and cannot be opened
    for more in ((), ("--apply",)):
        code, text = run("uninstall", *more)
        label = f"the record cannot be opened, uninstall {' '.join(more)}"
        want = f"  kept: Pit Board in {a} ({rec_of(a)} could not be read (PermissionError); nothing there was changed)"
        if code != L.INCOMPLETE or want not in text.splitlines():
            faults.append(f"{label}: exit {code}, or the folder is not named as not read: {text!r}")
    os.chmod(rec_of(a), 0o600)
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)
    assert rec_of(a).exists() and ls_of(a).exists()

    shutil.rmtree(a)                                     # the control: looked at, and not there: passed over
    code, text = run("uninstall", "--apply")
    assert code == 0 and str(a) not in text and not pbh.exists(), text


# ---------------------------------------------------------------- Claude Code's plugin list

def test_G21_4_P23_an_entry_of_another_shape_in_the_plugin_list_is_never_no_install(world):
    home, lane, close = world
    faults = []
    pbh = whole(home, ask=False)
    lp = home / ".claude" / "plugins" / "installed_plugins.json"
    code, text = run("uninstall")                        # the floor: with no plugin list the home is said to go, and
    assert [ln for ln in goes(text) if "/.pitboard" in ln], text   # the check below sees it (it asks that none does)
    lp.parent.mkdir(parents=True, exist_ok=True)
    row = {"scope": "user", "installPath": "/x", "version": "0.1.3"}
    for shape, value in (("an object", row), ("a list that holds a text", ["0.1.3"]), ("a text", "0.1.3")):
        lp.write_text(json.dumps({"version": 2, "plugins": {KEY: value}}))
        for more in ((), ("--apply",)):
            code, text = run("uninstall", *more)
            label = f"{shape}, uninstall {' '.join(more)}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            want = (f"  kept: Pit Board's installs in Claude Code ({lp} could not be read (its entry for Pit Board is "
                    "not a list of installs); no plugin install was changed)")
            if want not in text.splitlines():
                faults.append(f"{label}: the list is not said as not read: {text!r}")
            if [ln for ln in goes(text) if "/.pitboard" in ln]:
                faults.append(f"{label}: Pit Board's home is said to go: {goes(text)}")
        try:
            got = L.listed_after(KEY, "user")
            faults.append(f"{shape}: after an uninstall the list would be read as {got!r}")
        except L.Unread:
            pass
        if not (pbh / "bin" / "pitboard").exists():
            faults.append(f"{shape}: Pit Board's home went while Claude Code still lists the plugin")
        assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)
    assert calls(home) == []

    cdir = str(home / ".claude")                         # the controls: the three shapes that are read
    lp.write_text(json.dumps({"version": 2, "plugins": {KEY: []}}))
    assert L.registry(cdir) == [] and L.listed_after(KEY, "user") is False
    lp.write_text(json.dumps({"version": 2, "plugins": {}}))
    assert L.registry(cdir) == [] and L.listed_after(KEY, "user") is False
    lp.write_text(json.dumps({"version": 2, "plugins": {KEY: [row]}}))
    assert L.registry(cdir) == [(KEY, "user", "")] and L.listed_after(KEY, "user") is True
    code, text = run("uninstall", "--apply")
    assert code == 0 and calls(home) == [f"plugin uninstall {KEY} --scope user"] and not pbh.exists(), text


# ---------------------------------------------------------------- the record of a home a folder's record names

@NOT_ROOT
def test_G21_4_P23_the_record_of_a_home_that_only_a_folder_names_is_read_before_anything_changes(world, monkeypatch):
    home, lane, close = world
    faults = []
    a, other = lane("a"), home / "other-pb"
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    monkeypatch.delenv("PITBOARD_HOME")                  # uninstall runs without the variable
    rec = other / "setup-record.json"
    good, settings, n = rec.read_bytes(), ls_of(a).read_bytes(), len(calls(home))
    assert json.loads(good)["made_home"] is True
    for state, raw in (("not JSON", b"{not json"), ("JSON that is no object", b"[]\n"), ("cannot be opened", None)):
        rec.write_bytes(good if raw is None else raw)
        if raw is None:
            close(rec)
        for more in ((), ("--apply",)):
            code, text = run("uninstall", *more)
            lines, label = text.splitlines(), f"the record {state}, uninstall {' '.join(more)}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            if not any(ln.startswith(native("  kept: the setup record in ~/other-pb (")) and ln.endswith(
                    "Move that file out of Pit Board's home (do not delete it))") for ln in lines):
                faults.append(f"{label}: no stop that names the record and its step: {text!r}")
            if [ln for ln in goes(text) if "other-pb" in ln] or "so it is yours" in text:
                faults.append(f"{label}: the home's files are said to go, or the home is called yours: {text!r}")
            if "Nothing changed." not in lines:
                faults.append(f"{label}: 'Nothing changed.' is not said: {text!r}")
        if raw is None:
            os.chmod(rec, 0o600)
        if not rec.exists() or not ls_of(a).exists() or ls_of(a).read_bytes() != settings or not rec_of(a).exists() \
                or len(calls(home)) != n:
            faults.append(f"the record {state}: something was changed, or claude was started: {calls(home)[n:]}")
        assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    rec.write_bytes(b"{not json")                        # the home's own read, by itself: nothing goes on it
    census = L.Census(True)
    L.home_off(str(other), census, True)
    if not rec.exists() or not (other / "statusline.sh").exists() or not census.failed or census.code != L.INCOMPLETE \
            or not any(st == "kept" and "setup-record.json could not be read" in why for st, _, why in census.rows):
        faults.append(f"home_off on a record that is not JSON: {census.rows}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    rec.write_bytes(good)                                # the control: read, and setup made that home
    code, text = run("uninstall", "--apply")
    assert code == 0 and native("  gone: ~/other-pb (Pit Board's home, empty)") in text.splitlines() and not other.exists(), text


# ---------------------------------------------------------------- what a person is told of their asks

@NOT_ROOT
def test_G21_4_P23_no_ask_of_yours_is_never_said_of_asks_that_were_not_counted(world, win):
    """On Windows, which gives no POSIX mode: the lane log denied its reading (WinWorld.shut_file: it is opened),
    the home denied its listing (WinWorld.shut_folder: it is listed)."""
    home, lane, close = world
    faults = []
    pbh = whole(home, ask=False)
    code, text = at_terminal("--apply")                  # the controls: counted and none; counted and one
    assert code == 0 and "Pit Board holds no ask of yours here, so nothing of yours goes with it." in flat(text), text
    assert run("add", "--lane", "api", "--title", "Go?", "--suggested", "yes")[0] == 0
    code, text = at_terminal("--apply")
    assert code == 0 and "Your asks stay where they are" in flat(text), text     # P161: its logs/ is empty, so it goes
    assert L.NOT_GONE_ON in text and (pbh / "bin" / "pitboard").exists()

    log, lp = pbh / "lanes" / "api.jsonl", home / ".claude" / "plugins" / "installed_plugins.json"
    lp.parent.mkdir(parents=True, exist_ok=True)
    for state in ("a lane log cannot be opened", "the home cannot be listed", "the home is kept for a read above"):
        if state.startswith("a lane"):
            close(log) if win is None else win.shut_file(log)
        elif state.startswith("the home cannot"):
            os.chmod(log, 0o600) if win is None else win.reopen()
            close(pbh, 0o300) if win is None else win.shut_folder(pbh)
        else:
            os.chmod(pbh, 0o700) if win is None else win.reopen()
            lp.write_text("{not json")
        code, text = at_terminal("--apply")
        if "holds no ask of yours" in flat(text):
            faults.append(f"{state}: 'holds no ask of yours' is said: {text!r}")
        if ("Any asks of yours and any log of what Pit Board did stay where they are: this run did not count them, "
                "and the census says why.") not in flat(text):
            faults.append(f"{state}: not said that the asks were not counted: {text!r}")
        if L.NOT_GONE_ON not in text:
            faults.append(f"{state}: the key was not asked for: {text!r}")
    assert log.exists() and (pbh / "bin" / "pitboard").exists()
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


# ---------------------------------------------------------------- Pit Board's own folders in its home

@NOT_ROOT
def test_G21_4_P23_a_folder_of_pit_boards_own_that_cannot_be_listed_is_never_walked_as_empty(world):
    home, lane, close = world
    faults = []
    pbh = whole(home)
    deep = pbh / "state" / "deep"                        # a control: a folder there that is not Pit Board's, shut:
    deep.mkdir(parents=True)                             # nothing is asked of it, and it stops nothing
    close(deep)
    code, text = run("uninstall")
    assert code == 0 and "could not be read" not in text and (native("  kept: ~/.pitboard/state (Pit Board's, left because "
            "state/deep in it is not; yours to delete after looking inside)")) in text.splitlines(), text
    os.chmod(deep, 0o700)
    deep.rmdir()
    for rel, own in (("state", "held.json"), ("update", "pin"), (os.path.join("update", "generation-shown"), "0.1.3")):
        d = pbh / rel
        d.mkdir(parents=True, exist_ok=True)
        (d / own).write_text("{}")
        close(d)
        for more in ((), ("--apply",)):
            code, text = run("uninstall", *more)
            lines, label = text.splitlines(), f"{rel} at mode 000, uninstall {' '.join(more)}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            want = native(f"  kept: Pit Board's files in ~/.pitboard ({d} could not be read (PermissionError); nothing in "
                          "this home was changed)")
            if want not in lines:
                faults.append(f"{label}: the folder is not named as not read: {text!r}")
            if [ln for ln in goes(text) if "/.pitboard" in ln]:
                faults.append(f"{label}: something in the home is said to go: {goes(text)}")
            if "could not be removed" in text or "Stopped by an error" in text:
                faults.append(f"{label}: said as a failed removal or an unknown error: {text!r}")
            if step_line(text) != "~/.pitboard/bin/pitboard uninstall" + "".join(" " + m for m in more):   # P20
                faults.append(f"{label}: the block printed last is not the one next step: {lines[-6:]}")
        os.chmod(d, 0o700)
        if not (d / own).exists() or not (pbh / "bin" / "pitboard").exists() or not (pbh / "statusline.sh").exists():
            faults.append(f"{rel}: something in the home was removed")
        assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)
    code, text = run("uninstall", "--apply")             # the control: every folder listed: they go
    assert code == 0 and not (pbh / "state").exists() and not (pbh / "update").exists(), text
    assert {native("  gone: ~/.pitboard/state"), native("  gone: ~/.pitboard/update")} <= set(text.splitlines()), text


# ---------------------------------------------------------------- the backups beside a settings file

@NOT_ROOT
def test_G21_4_P23_no_backup_beside_it_is_never_said_of_a_folder_that_could_not_be_listed(world):
    home, lane, close = world
    faults = []
    cd = home / ".claude"
    st = cd / "settings.json"
    st.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    pbh = whole(home, ask=False)
    (pbh / "setup-record.json").unlink()                 # as a home set up before 0.1.3 has none
    (pbh / "statusline.sh").write_text("")               # and the wrapper holds no command
    baks = sorted(p.name for p in cd.iterdir() if ".bak-" in p.name)
    assert len(baks) == 1, baks
    code, text = run("uninstall")
    assert code == 0 and native(f"Look for a statusLine entry in ~/.claude/{baks[0]},") in flat(text), text      # the control
    close(cd, 0o300)                                     # can be searched by name, cannot be listed
    code, text = run("uninstall")
    if "No backup of that file is beside it." in flat(text):
        faults.append(f"'No backup of that file is beside it.' is said of a folder not listed: {text!r}")
    want = native("Whether a backup of that file is beside it could not be seen: ~/.claude could not be listed. Look there "
            "yourself for files named settings.json.bak- and a date and time, and for a statusLine entry in each; "
            "delete none before you have looked.")
    if want not in flat(text):
        faults.append(f"not said that the folder could not be listed: {text!r}")
    if L._backups(str(st)) is not None:
        faults.append(f"_backups answered {L._backups(str(st))!r} for a folder that cannot be listed")
    os.chmod(cd, 0o700)
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    (cd / baks[0]).unlink()                              # the controls: listed, and none there; no such folder
    code, text = run("uninstall")
    assert code == 0 and "No backup of that file is beside it." in flat(text), text
    assert L._backups(str(home / "nowhere" / "settings.json")) == [] and L._backups(str(st)) == []


# ---------------------------------------------------------------- one folder's settings

@NOT_ROOT
def test_G21_4_P23_a_folders_status_line_setting_that_could_not_be_read_is_never_said_removed(world):
    home, lane, close = world
    faults = []
    a = lane("a")
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    ls, wrapper = ls_of(a), str(home / ".pitboard" / "statusline.sh")
    as_set_up, n = ls.read_text(), len(calls(home))
    d = json.loads(as_set_up)
    for form, command in (("a quote left open", "'" + wrapper), ("a number", 5)):
        d["statusLine"]["command"] = command
        ls.write_text(json.dumps(d))
        raw = ls.read_bytes()
        for argv in (("uninstall", "--folder", str(a)), ("uninstall", "--folder", str(a), "--apply"), ("uninstall", "--apply")):
            code, text = run(*argv)
            lines, label = text.splitlines(), f"{form}, {' '.join(argv[:1] + argv[-1:])}"
            if code != L.INCOMPLETE:
                faults.append(f"{label}: exit {code}, wanted {L.INCOMPLETE}: {text!r}")
            want = (f"  kept: status line setting in {ls} (statusLine.command could not be read; nothing in this "
                    "folder was changed, and the record stays for the next run)")
            if want not in lines:
                faults.append(f"{label}: the setting is not named as not read: {text!r}")
            if goes(text) or any(ln.startswith(("  gone: ", "  would go: ")) for ln in lines) or "Pit Board is off" in text:
                faults.append(f"{label}: something is said to go: {text!r}")
        if ls.read_bytes() != raw or not rec_of(a).exists() or len(calls(home)) != n \
                or not (home / ".pitboard" / "bin" / "pitboard").exists():
            faults.append(f"{form}: something was changed, or claude was started: {calls(home)[n:]}")
        assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    ls.write_text(as_set_up)                             # the file itself cannot be opened: claude is not started
    close(ls)
    for more in ((), ("--apply",)):
        code, text = run("uninstall", "--folder", str(a), *more)
        if code != L.INCOMPLETE or f"  kept: {ls} ({ls} could not be read (PermissionError); nothing in it was changed)" \
                not in text.splitlines() or any(ln.startswith(("  gone: ", "  would go: ")) for ln in text.splitlines()):
            faults.append(f"the settings file at mode 000, uninstall --folder {' '.join(more)}: exit {code}: {text!r}")
    os.chmod(ls, 0o600)
    if not rec_of(a).exists() or len(calls(home)) != n:
        faults.append(f"the settings file at mode 000: the record went, or claude was started: {calls(home)[n:]}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    code, text = run("uninstall", "--folder", str(a), "--apply")       # the control: read, and setup's own form
    assert code == 0 and not rec_of(a).exists() and f"Pit Board is off in {a}." in text.splitlines(), text
    assert calls(home)[n:] == [f"plugin uninstall {KEY} --scope local"]


# ---------------------------------------------------------------- the undo of a setup for one folder that failed

@NOT_ROOT
def test_G21_4_P23_an_undo_that_cannot_read_the_folders_record_never_says_did_not_set_up_here(world, monkeypatch, win):
    """.claude at mode 000 once the install has run. On Windows, which gives no POSIX mode, the same two reads failed
    when the install returns: the settings file denied its reading (WinWorld.shut_file: it is opened) and the record
    hidden (WinWorld.hide_file: it is looked at by lstat)."""
    home, lane, close = world
    faults = []
    a = lane("a")
    monkeypatch.setenv("P23_STAND_IN", "shutdir")        # Claude Code's install ends 0, and .claude cannot be entered
    if win is not None:
        after_install(monkeypatch, lambda: (win.shut_file(a / ".claude" / "settings.local.json"), win.hide_file(rec_of(a))))
    try:
        code, text = run("setup", "--folder", str(a), "--apply")
    finally:
        os.chmod(a / ".claude", 0o700) if win is None else win.reopen()
    monkeypatch.delenv("P23_STAND_IN")
    lines = text.splitlines()
    if "did not set up here" in text:
        faults.append(f"'did not set up here' is said of a record that could not be read: {text!r}")
    if code != 6 or not lines or not lines[0].endswith("; NOT undone"):
        faults.append(f"exit {code}, first line {lines[:1]}: wanted 6 and '...; NOT undone'")
    if step_line(text) != "~/.pitboard/bin/pitboard uninstall --folder ~/work/a --apply":    # P20: in the block
        faults.append(f"the one next step is not said: {text!r}")
    if not rec_of(a).exists():
        faults.append("the folder's record did not stay for the next run")

    rec_of(a).write_text("{not json")                    # the undo's own words, by themselves
    try:
        F.undo(str(a))
        faults.append("undo on a record that is not JSON raised nothing")
    except F.Refused as e:
        if "did not set up here" in str(e) or 'that is never taken for "not set up here"' not in str(e) \
                or native("  where: ~/work/a/.claude/pitboard-folder.json") not in str(e).splitlines():
            faults.append(f"undo on a record that is not JSON said: {e}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)

    rec_of(a).unlink()                                   # the control: looked for, and not there
    with pytest.raises(F.Refused, match="setup --folder did not set up here") as got:
        F.undo(str(a))
    assert type(got.value) is F.Refused and str(got.value).startswith("no readable record at "), got.value


# ---------------------------------------------------------------- the git ignore file

@NOT_ROOT
def test_G21_4_P23_a_git_ignore_file_that_could_not_be_looked_at_is_never_passed_over(world, win):
    """Its folder at mode 000; on Windows the file hidden (WinWorld.hide_file: it is looked at by lstat)."""
    home, lane, close = world
    a = lane("a")
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    gi = home / ".config" / "git" / "ignore"
    gi.parent.mkdir(parents=True)
    gi.write_text("**/.claude/settings.local.json\n")
    code, text = run("uninstall", "--folder", str(a))
    assert code == 0 and native("  kept: ~/.config/git/ignore (Claude Code's own install for one folder makes this file") in text, text
    close(gi.parent) if win is None else win.hide_file(gi)
    code, text = run("uninstall", "--folder", str(a))
    os.chmod(gi.parent, 0o700) if win is None else win.reopen()
    assert (native("  kept: ~/.config/git/ignore (whether it is there could not be seen (PermissionError); Claude Code's own "
            "install for one folder makes this file")) in text, text
    assert code == 0 and f"  would go: Pit Board in {a} (" in text, text
    gi.unlink()                                          # the control: looked at, and not there: not named
    code, text = run("uninstall", "--folder", str(a))
    assert code == 0 and "git/ignore" not in text, text
