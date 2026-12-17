"""P23 (G21.4, G21.10, G6.2), fourth layer: the reads that `pitboard self-update --pin`, `--unpin` and `pitboard
version` hang a decision or a word on have three answers.

Each read below was seen with two answers in a made home (2026-11-26, on the 0.1.3 release head and on the tree before
this layer), and the answer "could not be read" was taken for "not there":
  - `update/bad-versions` that could not be read was an empty list: `self-update --pin VER` of a version that file
    lists wrote the pin, over the pin that was there. A write on a failed read;
  - `update/` that could not be entered was "no pin": `self-update --unpin` ended exit 0 with a version line that
    names no pin, and the pin was still there;
  - a plugin cache that could not be listed was "no runnable VER in the plugin cache" of a version that is there;
  - a pin that could not be read was no pin in `version`, in its words and in its JSON, and no line named the file;
  - "the launcher copy finds no installed version" was said when the launcher copy could not make a read;
  - "no launcher copy in this home" was said of a copy that could not be looked at;
  - "launcher copy from before-0.1.2; the next session start refreshes it" was said of a `copied-from` that could
    not be read, while the session start leaves such a copy as it is.
Each test fails one read and asks: nothing written, nothing removed, and the third answer said as that.
"""
import io
import json
import os
import shutil

import pytest

from conftest import FOLDER_AS_FILE, IS_ROOT, NO_POSIX_MODES

from pitboard import __version__, cli, launch as L

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and searches any folder")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OLD, NEW = "0.1.2", "0.1.9"                     # two installed versions; a copy from 0.1.2 on is refreshed
NONE_INSTALLED = "status line runs nothing: the launcher copy finds no installed version"
NO_COPY = "status line runs: no launcher copy in this home"
BEFORE = "launcher copy from before-0.1.2; the next session start refreshes it"


class World:
    def __init__(self, tmp_path, monkeypatch, win=None):
        self.win = win                                  # on Windows, its own failures (conftest WinWorld) in chmod's place
        self.home, self.pb = tmp_path / "home", tmp_path / "pb"
        self.claude = self.home / ".claude"
        self.base = self.claude / "plugins" / "cache" / "mk" / L.PLUGIN
        self.folders = {}
        for v in (OLD, NEW):
            f = self.base / v
            (f / "pitboard").mkdir(parents=True)
            (f / "pitboard" / "__init__.py").write_text(f'__version__ = "{v}"\n')
            (f / "pitboard" / "cli.py").write_text("def main():\n    print('ran %s')\n    return 0\n" % v)
            self.folders[v] = str(f)
        self.plugin_list = self.claude / "plugins" / "installed_plugins.json"
        self.plugin_list.write_text(json.dumps({"version": 2, "plugins": {f"{L.PLUGIN}@mk": [
            {"scope": "local", "projectPath": "/x", "installPath": self.folders[v], "version": v} for v in (OLD, NEW)]}}))
        for d in ("bin", "pitboard", "update"):
            (self.pb / d).mkdir(parents=True)
        os.chmod(self.pb, 0o700)
        shutil.copy(os.path.join(ROOT, "bin", "pitboard"), self.pb / "bin" / "pitboard")
        shutil.copy(os.path.join(ROOT, "pitboard", "launch.py"), self.pb / "pitboard" / "launch.py")
        (self.pb / "pitboard" / "copied-from").write_text(NEW + "\n")
        self.update, self.pin, self.bad = self.pb / "update", self.pb / "update" / "pin", self.pb / "update" / "bad-versions"
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("PITBOARD_HOME", str(self.pb))
        for name in ("PITBOARD_SELF_UPDATE", "PITBOARD_LAUNCH_UNREAD", "PITBOARD_LANE", "TMUX"):
            monkeypatch.delenv(name, raising=False)
        self.shut = []

    def close(self, path, mode=0):
        self.shut.append((str(path), os.stat(path).st_mode & 0o7777))
        os.chmod(path, mode)

    def deny_read(self, path):
        """A file that cannot be opened for reading: mode 000 on Linux and macOS; on Windows a deny of reading its
        data (WinWorld.shut_file), proven made before it counts."""
        if self.win is not None:
            self.win.shut_file(path)
        else:
            self.close(path)

    def reopen(self):
        if self.win:
            self.win.reopen()
        while self.shut:
            path, mode = self.shut.pop()
            try:
                os.chmod(path, mode)
            except OSError:
                pass

    def run(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        notes = list(L.UNREAD)
        try:
            code = cli.main(list(argv), stdout=out, stderr=err)
        except BaseException as e:  # noqa: BLE001 - a fault of its own, not the test's end
            code, err = f"RAISED {type(e).__name__}: {e}", io.StringIO(err.getvalue())
        self.left_notes = [n for n in L.UNREAD[len(notes):] if n[0].startswith(str(self.pb))]   # this command's own reads
        self.left_cache = [n for n in L.UNREAD[len(notes):] if "plugin cache" in n[0]]
        del L.UNREAD[len(notes):]
        return code, out.getvalue(), err.getvalue()

    def pinned(self):
        """What update/pin holds now (every mode put back first): its text, or None when it is not there."""
        self.reopen()
        return self.pin.read_text() if self.pin.exists() else None


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    w = World(tmp_path, monkeypatch, request.getfixturevalue("win_world") if NO_POSIX_MODES else None)
    yield w
    w.reopen()


def unread_cases(w, path, good):
    """One file, failed three ways on every system: it cannot be opened (mode 000; on Windows a deny of reading its
    data), it holds bytes that are not UTF-8, a folder is in its place."""
    def denied():
        path.write_text(good)
        w.deny_read(path)

    def not_utf8():
        path.write_bytes(good.encode() + b"\xff\xfe\n")

    def a_folder():
        path.mkdir()
    return (("denied its reading", denied, "PermissionError"),
            ("with bytes that are not UTF-8", not_utf8, "UnicodeDecodeError"), ("a folder in its place", a_folder, FOLDER_AS_FILE))


def clear(w, path):
    w.reopen()
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def version_row(w, flag=None):
    code, out, err = w.run("version", *([flag] if flag else []))
    return code, out, err, (out.rstrip("\n").split("\n") or [""])


# ---------------------------------------------------------------- self-update --pin: update/bad-versions

@NOT_ROOT
def test_G21_4_P23_a_bad_versions_that_cannot_be_read_never_lets_a_pin_be_written(world):
    """Seen: exit 0, "pinned 0.0.9", and update/pin written over the pin that was there, for a version that
    update/bad-versions lists, when that file could not be read."""
    w, faults = world, []
    w.bad.write_text(OLD + "\n")
    w.pin.write_text(NEW + "\n")
    code, out, err = w.run("self-update", "--pin", OLD)                 # the control: the file reads, and lists it
    assert code == 2 and "is in update/bad-versions, so it is not pinned. Nothing changed." in err and w.pinned() == NEW + "\n"
    for label, fail, why in unread_cases(w, w.bad, OLD + "\n"):
        clear(w, w.bad)
        w.pin.write_text(NEW + "\n")
        fail()
        code, out, err = w.run("self-update", "--pin", OLD)
        now = w.pinned()
        if now != NEW + "\n":
            faults.append(f"bad-versions {label}: update/pin now holds {now!r}; the pin that was there is gone")
        if code != 1:
            faults.append(f"bad-versions {label}: exit {code!r}, wanted 1")
        if "pinned " + OLD in out:
            faults.append(f"bad-versions {label}: the version line says pinned {OLD}")
        if w.left_notes:
            faults.append(f"bad-versions {label}: the read's note was left in the launcher's own list: {len(w.left_notes)}")
        want = (f"pitboard: update/bad-versions could not be read ({why}), and it may list {OLD},\n"
                f"so {OLD} is not pinned. Nothing changed.\n")
        if err != want:
            faults.append(f"bad-versions {label}: the third answer is not said: {err.strip()!r}")
    clear(w, w.bad)
    w.bad.write_text(NEW + "\n")                                        # controls: it reads and lists another; it is not there
    assert w.run("self-update", "--pin", OLD)[0] == 0 and w.pinned() == OLD + "\n"
    clear(w, w.bad)
    assert w.run("self-update", "--pin", NEW)[0] == 0 and w.pinned() == NEW + "\n"
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- self-update --unpin: the pin itself

@NOT_ROOT
def test_G21_4_P23_a_pin_that_cannot_be_looked_at_is_never_said_to_be_released(world):
    """Seen: update/ at mode 000: `self-update --unpin` ended exit 0 with a version line that names no pin; the pin
    was still there."""
    w, faults = world, []
    if NO_POSIX_MODES:                  # Windows: the pin hidden from stat by name; the pin held open, so not removed
        worlds = (("update/pin hidden (its read attributes and update/'s listing denied)", w.win.hide_file, "looked at"),
                  ("update/pin held open (seen, and not removed)", w.win.hold_open, "removed"))
    else:
        worlds = tuple((label, lambda p, m=mode: w.close(p.parent, m), word) for label, mode, word in (
            ("update/ at mode 000", 0, "looked at"), ("update/ at mode 600", 0o600, "looked at"),
            ("update/ at mode 500 (the pin can be seen and not removed)", 0o500, "removed")))
    for label, shut, word in worlds:
        w.reopen()
        w.pin.write_text(OLD + "\n")
        shut(w.pin)
        code, out, err = w.run("self-update", "--unpin")
        now = w.pinned()
        if now != OLD + "\n":
            faults.append(f"{label}: update/pin now holds {now!r}")
            continue
        if code != 1:
            faults.append(f"{label}: exit {code!r}, wanted 1 (the pin is still there)")
        if out.strip():
            faults.append(f"{label}: a version line was printed as if the pin were released: {out.strip().splitlines()[0]!r}")
        want = f"pitboard: update/pin could not be {word} (PermissionError),\nso the pin is not released. Nothing changed.\n"
        if err != want:
            faults.append(f"{label}: the third answer is not said: {err.strip()!r}")
    w.reopen()                                                          # controls: a pin that is there goes; none is fine
    code, out, _ = w.run("self-update", "--unpin")
    assert code == 0 and "pinned" not in out and w.pinned() is None
    assert w.run("self-update", "--unpin")[0] == 0
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- self-update --pin: Claude Code's plugin cache

@NOT_ROOT
def test_G21_4_P23_a_plugin_cache_that_cannot_be_read_is_never_no_runnable_version(world):
    """Seen: the cache's folder of versions at mode 300: "no runnable 0.0.9 in the plugin cache, so it is not
    pinned." of a version that is there."""
    w, faults = world, []
    cli_py = w.base / OLD / "pitboard" / "cli.py"
    if NO_POSIX_MODES:                  # Windows: the listings _cached makes, denied; the version's cli.py hidden from stat
        cases = (("the folder of versions, its listing denied", w.base, w.win.shut_folder, "Claude Code's plugin cache"),
                 ("the cache's own folder, its listing denied", w.base.parent.parent, w.win.shut_folder, "Claude Code's plugin cache"),
                 ("the version's own pitboard/cli.py hidden", cli_py, w.win.hide_file, f"Pit Board {OLD} in Claude Code's plugin cache"))
    else:
        cases = tuple((label, path, lambda p, m=mode: w.close(p, m), what) for label, path, mode, what in (
            ("the folder of versions at mode 300", w.base, 0o300, "Claude Code's plugin cache"),
            ("the folder of versions at mode 000", w.base, 0, "Claude Code's plugin cache"),
            ("the cache's own folder at mode 300", w.base.parent.parent, 0o300, "Claude Code's plugin cache"),
            ("the version's own pitboard/ at mode 000", w.base / OLD / "pitboard", 0, f"Pit Board {OLD} in Claude Code's plugin cache")))
    for label, path, shut, what in cases:
        w.reopen()
        clear(w, w.pin)
        shut(path)
        code, out, err = w.run("self-update", "--pin", OLD)
        if w.pinned() is not None:
            faults.append(f"{label}: a pin was written")
        if code != 1:
            faults.append(f"{label}: exit {code!r}, wanted 1")
        if "no runnable" in err:
            faults.append(f"{label}: said 'no runnable {OLD}' of a version that is there")
        if w.left_cache:
            faults.append(f"{label}: the read's note was left in the launcher's own list: {len(w.left_cache)}")
        want = f"pitboard: {what} could not be read (PermissionError),\nso {OLD} is not pinned. Nothing changed.\n"
        if err != want:
            faults.append(f"{label}: the third answer is not said: {err.strip()!r}")
    w.reopen()
    other = w.claude / "plugins" / "cache" / "other"                    # a control: another marketplace's folder cannot be
    (other / L.PLUGIN).mkdir(parents=True)                              # listed; the version asked for is there and runs
    w.win.shut_folder(other) if NO_POSIX_MODES else w.close(other)
    code, out, err = w.run("self-update", "--pin", OLD)
    assert code == 0 and f"pinned {OLD}" in out and w.pinned() == OLD + "\n", (code, err)
    shutil.rmtree(other)
    clear(w, w.pin)
    code, _, err = w.run("self-update", "--pin", "0.1.5")               # controls: a version that is not there; one that is
    assert code == 2 and "no runnable 0.1.5 in the plugin cache, so it is not pinned. Nothing changed." in err and w.pinned() is None
    assert w.run("self-update", "--pin", OLD)[0] == 0 and w.pinned() == OLD + "\n"
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- version: the pin

@NOT_ROOT
def test_G21_4_P23_version_never_shows_no_pin_of_a_pin_it_could_not_read(world):
    """Seen: the pin at mode 000: `version` named no pin, its JSON said "pinned": null, and no line named the file."""
    w, faults = world, []
    (w.pb / "pitboard" / "copied-from").write_text(OLD + "\n")          # an older copy: with no pin its line is said
    w.pin.write_text(OLD + "\n")                                        # the control: a pin that reads
    code, out, _ = w.run("version")
    assert code == 0 and out.startswith(f"{__version__} (installed {NEW}, pinned {OLD}, ") and "\nlauncher copy" not in out
    data = json.loads(w.run("version", "--json")[1])["data"]
    assert data["pinned"] == OLD
    if data.get("pin_file") != "read":
        faults.append(f"a pin that reads: the JSON's pin_file is {data.get('pin_file')!r}, wanted 'read'")
    for label, fail, why in unread_cases(w, w.pin, OLD + "\n"):
        clear(w, w.pin)
        fail()
        code, out, err = w.run("version")
        first = out.split("\n")[0]
        if code != 0:
            faults.append(f"the pin {label}: version ended {code!r}: {err.strip()!r}")
        if f"(installed {NEW}, pin not read, " not in first:
            faults.append(f"the pin {label}: the first line does not say the pin was not read: {first!r}")
        if f"  update/pin could not be read ({why})" not in out.split("\n"):
            faults.append(f"the pin {label}: no line names the file and why: {out.split(chr(10))[:3]!r}")
        got = json.loads(w.run("version", "--json")[1])
        if got["data"].get("pin_file") != "could not be read" or got["data"].get("pinned") is not None:
            faults.append(f"the pin {label}: the JSON says pinned {got['data'].get('pinned')!r}, pin_file {got['data'].get('pin_file')!r}")
        if "\nlauncher copy" in out:
            faults.append(f"the pin {label}: a line about the launcher copy's refresh was said with the pin not known")
        if w.left_notes:
            faults.append(f"the pin {label}: the read's note was left in the launcher's own list: {len(w.left_notes)}")
    clear(w, w.pin)                                                     # the control: no pin
    code, out, _ = w.run("version")
    assert code == 0 and out.startswith(f"{__version__} (installed {NEW}, hooks gen ") and "update/pin" not in out
    assert f"launcher copy from {OLD}; the next session start refreshes it" in out.split("\n")
    data = json.loads(w.run("version", "--json")[1])["data"]
    assert data["pinned"] is None
    if data.get("pin_file") != "not there":
        faults.append(f"no pin: the JSON's pin_file is {data.get('pin_file')!r}, wanted 'not there'")
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- version: what the status line runs

@NOT_ROOT
def test_G21_4_P23_version_never_says_no_installed_version_when_the_launcher_copy_could_not_read(world):
    """Seen: with update/pin, good-versions or bad-versions at mode 000, or Claude Code's plugin list cut short:
    "status line runs nothing: the launcher copy finds no installed version"."""
    w, faults = world, []
    assert version_row(w)[3][-1] == f"status line runs {NEW} (step 6)"                     # the control
    for name, text in (("pin", OLD + "\n"), ("good-versions", NEW + "\n"), ("bad-versions", "0.0.8\n")):
        path = w.update / name
        for label, fail, why in unread_cases(w, path, text):
            clear(w, path)
            fail()
            code, out, err, rows = version_row(w)
            if code != 0:
                faults.append(f"update/{name} {label}: version ended {code!r}: {err.strip()!r}")
            if rows[-1] == NONE_INSTALLED:
                faults.append(f"update/{name} {label}: said 'finds no installed version'; two are installed")
            elif rows[-1] != f"status line runs nothing: update/{name} could not be read ({why})":
                faults.append(f"update/{name} {label}: the last row is {rows[-1]!r}")
        clear(w, path)
    whole = w.plugin_list.read_text()
    w.plugin_list.write_text(whole[:-3])
    code, out, err, rows = version_row(w)
    if rows[-1] == NONE_INSTALLED:
        faults.append("the plugin list cut short: said 'finds no installed version'")
    elif rows[-1] != "status line runs nothing: Claude Code's plugin list could not be read (JSONDecodeError)":
        faults.append(f"the plugin list cut short: the last row is {rows[-1]!r}")
    w.plugin_list.write_text(whole)
    if NO_POSIX_MODES:                                                  # Windows: the newest version's cli.py hidden from stat
        w.win.hide_file(w.base / NEW / "pitboard" / "cli.py")
    else:
        w.close(w.base / NEW / "pitboard")                              # the newest version's folder cannot be looked into
    code, out, err, rows = version_row(w)
    if rows[-1] != f"status line runs nothing: Pit Board {NEW} in Claude Code's plugin cache could not be read":
        faults.append(f"the newest version's pitboard/ {'cli.py hidden' if NO_POSIX_MODES else 'at mode 000'}: the last row is {rows[-1]!r}")
    if any(len(r) > cli.WIDTH for r in rows[-1:]):
        faults.append(f"the last row is longer than {cli.WIDTH} columns")
    w.reopen()
    w.plugin_list.unlink()                                              # the control: nothing installed, every read made
    shutil.rmtree(w.claude / "plugins" / "cache")
    assert version_row(w)[3][-1] == NONE_INSTALLED
    assert not faults, "\n".join(faults)


@NOT_ROOT
def test_G21_4_P23_version_never_says_no_launcher_copy_of_one_it_could_not_look_at(world):
    """Seen: the home's pitboard/ at mode 000: "status line runs: no launcher copy in this home". It is there."""
    w, faults = world, []
    launch_py = w.pb / "pitboard" / "launch.py"
    if NO_POSIX_MODES:                  # Windows: the copy's launch.py hidden from stat (its read attributes, the listing)
        worlds = (("pitboard/launch.py hidden", lambda: w.win.hide_file(launch_py)),)
    else:
        worlds = tuple((label, lambda m=mode: w.close(w.pb / "pitboard", m))
                       for label, mode in (("pitboard/ at mode 000", 0), ("pitboard/ at mode 600", 0o600)))
    for label, shut in worlds:
        w.reopen()
        shut()
        code, out, err, rows = version_row(w)
        if code != 0:
            faults.append(f"{label}: version ended {code!r}: {err.strip()!r}")
        if rows[-1] == NO_COPY:
            faults.append(f"{label}: said 'no launcher copy in this home'; it is there")
        elif rows[-1] != "status line runs: not known: the launcher copy could not be looked at (PermissionError)":
            faults.append(f"{label}: the last row is {rows[-1]!r}")
    w.reopen()
    w.win.shut_file(launch_py) if NO_POSIX_MODES else w.close(launch_py)   # a control: there, and cannot be opened
    assert version_row(w)[3][-1] == "status line runs: unknown (PermissionError)"
    w.reopen()
    (w.pb / "pitboard" / "launch.py").unlink()                          # the control: no copy
    assert version_row(w)[3][-1] == NO_COPY
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- version: where the launcher copy came from

@NOT_ROOT
def test_G21_4_P23_version_never_says_a_start_refreshes_a_copy_whose_copied_from_it_could_not_read(world):
    """Seen: copied-from at mode 000, and of 0 bytes: "launcher copy from before-0.1.2; the next session start
    refreshes it". The session start leaves such a copy as it is, and says so in the log."""
    w, faults = world, []
    marker = w.pb / "pitboard" / "copied-from"
    cases = [(label, fail, why) for label, fail, why in unread_cases(w, marker, OLD + "\n")]

    def nothing_in_it():
        marker.write_bytes(b"")

    def a_word():
        marker.write_text("newer\n")
    cases += [("of 0 bytes", nothing_in_it, "no version in it"), ("holding a word", a_word, "no version in it")]
    for label, fail, why in cases:
        clear(w, marker)
        fail()
        code, out, err, rows = version_row(w)
        if code != 0:
            faults.append(f"copied-from {label}: version ended {code!r}: {err.strip()!r}")
        if any(r.startswith("launcher copy from ") for r in rows):
            faults.append(f"copied-from {label}: said {[r for r in rows if r.startswith('launcher copy from ')][0]!r}")
        want = f"launcher copy: no start refreshes it: pitboard/copied-from could not be read ({why})"
        if want not in rows:
            faults.append(f"copied-from {label}: the third answer is not said; rows 1-2: {rows[1:3]!r}")
        if rows[-1] != f"status line runs {NEW} (step 6)":
            faults.append(f"copied-from {label}: the last row is {rows[-1]!r}")
    clear(w, marker)
    for label, fail, why in unread_cases(w, w.bad, "0.0.8\n"):          # the list the same line reads
        clear(w, w.bad)
        fail()
        code, out, err, rows = version_row(w)
        if any(r.startswith("launcher copy from ") for r in rows):
            faults.append(f"bad-versions {label}: said {[r for r in rows if r.startswith('launcher copy from ')][0]!r}")
        if f"launcher copy: no start refreshes it: update/bad-versions could not be read ({why})" not in rows:
            faults.append(f"bad-versions {label}: the third answer is not said; rows 1-2: {rows[1:3]!r}")
    clear(w, w.bad)
    assert BEFORE in version_row(w)[3]                                  # controls: no copied-from; an older one; the newest
    marker.write_text(OLD + "\n")
    assert f"launcher copy from {OLD}; the next session start refreshes it" in version_row(w)[3]
    marker.write_text(NEW + "\n")
    assert not any(r.startswith("launcher copy") for r in version_row(w)[3])
    assert not faults, "\n".join(faults)
