"""P128 (#209, G18.1): uninstall never ends 0 having taken the status line entry out without one of two things in its
last lines: the person's own status line is back, or it could not be put back, why, and each backup of the settings
file by name as the place to look. Those words are in the numbered block for the person, the last thing printed.

Seen 2026-11-26 in made homes with the 0.1.3 release head: in a home with no setup record (first set up before 0.1.3,
or the record gone or empty) and a status line wrapper that was not there, uninstall ended 0, took Pit Board's entry
out, left no status line entry and said nothing; the backups of the settings file, which held the person's command,
were called "yours to keep or delete". With an unreadable record `--apply` took the plugin off before it stopped.

Each test builds its own home; the stand-in for Claude Code's own command notes every call. The wrapper is the one
setup writes on this system (leave.wrapper_name): statusline.sh on Linux and macOS, statusline.py on Windows, where
the setting names statusline.cmd beside it (P217). A file that cannot be opened is made as each system makes one."""
import io
import json
import os
import subprocess

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH, make_link, native, unreadable
from claude_list import found_only, listed_for_the_account
from pitboard import cli, leave as L, setup as S
from told import step_line

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "kept"}
MINE_TEXT = json.dumps(MINE, indent=4) + "\n"
OURS = "# Written by pitboard setup"                     # the wrapper's own second line
COMMAND_LINE = "# pitboard-original-command: "
CUT_MARK = "\u2026"                                           # where the CLI cut a line at its width


def text_of(path):
    return path.read_bytes().decode("utf-8")


def put(path, text):
    """The text as it is: Windows' write_text would change its line ends and its letters' code."""
    path.write_bytes(text.encode("utf-8"))


def opens(path):
    """Whether this account can open the file to read it: asked by opening it, on every system."""
    try:
        with open(path, "rb"):
            return True
    except PermissionError:
        return False


def opened_again(path):
    """What unreadable() took, given back at the place the file has now: the person's step, done."""
    if os.name == "nt":
        subprocess.run(["icacls", str(path), "/remove:d", "*S-1-1-0"], check=True, capture_output=True)
    else:
        os.chmod(path, 0o600)
    assert opens(path), path


def world(root, monkeypatch, record="gone", own=True):
    """A made HOME that setup set up over the person's own status line, with Pit Board in Claude Code's plugin list.
    record: "gone" (as a home first set up before 0.1.3), "empty" (0 bytes) or "whole"."""
    home = root / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT if own else json.dumps({"model": "kept"}) + "\n")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": str(root / "nowhere"), "version": "0"}]}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", found_only(root) + os.pathsep + NO_CLAUDE_PATH)       # P56: a claude to be found; the
    out, err = io.StringIO(), io.StringIO()                                          # run is the test's own stand-in
    assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
    pb = home / ".pitboard"
    assert COMMAND_LINE + json.dumps("echo mine" if own else "") in text_of(pb / L.wrapper_name())
    if record == "gone":
        os.remove(pb / "setup-record.json")
    elif record == "empty":
        (pb / "setup-record.json").write_bytes(b"")
    return home, pb


def damage(pb, how):
    w = pb / L.wrapper_name()
    if how == "not there":
        os.remove(w)
    elif how == "empty":
        w.write_bytes(b"")
    elif how == "Pit Board's own, without the line for the command":
        put(w, "".join(ln for ln in text_of(w).splitlines(True) if not ln.startswith(COMMAND_LINE)))
        assert OURS in text_of(w) and COMMAND_LINE not in text_of(w)
    elif how == "the person's own file":
        put(w, "#!/bin/sh\necho a line of my own\n")
    elif how == "cannot be opened":
        unreadable(w)
        assert not opens(w), "the world was not made: the wrapper opens"
    elif how == "the line for the command cut":
        t = text_of(w)
        assert t.count(COMMAND_LINE + json.dumps("echo mine")) == 1
        put(w, t.replace(COMMAND_LINE + json.dumps("echo mine"), COMMAND_LINE + '"echo mi'))
    elif how == "written anew, the command not known":
        t = text_of(w)
        assert t.count(COMMAND_LINE + json.dumps("echo mine")) == 1
        put(w, t.replace(COMMAND_LINE + json.dumps("echo mine"), COMMAND_LINE + "null"))
    else:
        assert how == "whole", how


def run(*argv, stdin=None, out=None):
    out, err, calls = io.StringIO() if out is None else out, io.StringIO(), []

    def claude(args, **kw):
        calls.append(" ".join(args[1:]))
        if args[1:3] == ["plugin", "uninstall"]:          # as Claude Code does: its list no longer names the install
            path = os.path.join(os.environ["HOME"], ".claude", "plugins", "installed_plugins.json")
            with open(path, "w") as f:
                json.dump({"version": 2, "plugins": {}}, f)
        return subprocess.CompletedProcess(args, 0, "", "")
    code = L.main(list(argv), stdin=io.StringIO("") if stdin is None else stdin, stdout=out, stderr=err, run=claude)
    return code, out.getvalue() + err.getvalue(), [c for c in calls if "uninstall" in c]


def settings(home):
    return json.loads((home / ".claude" / "settings.json").read_text())


def backups(home):
    d = home / ".claude"
    return {n: (d / n).read_bytes() for n in sorted(os.listdir(d)) if n.startswith("settings.json.bak-")}


def block(text):
    """The numbered block for the person when it is the last thing printed: its lines joined, else ""."""
    lines = text.rstrip("\n").split("\n")
    starts = [i for i, ln in enumerate(lines) if ln.startswith("Give the person the ")]
    if not starts:
        return ""
    rest = lines[starts[-1] + 1:]
    if not rest or not all(ln.startswith(("tell the person ", "  ")) for ln in rest):
        return ""
    return " ".join(ln.strip() for ln in rest)


def stop_words(name, text):
    """A run that stops before anything changes says so of each thing: nothing "would go", no backup is called
    the person's to delete, and the step is not "fix that file"."""
    faults = []
    if "would go: " in text or "gone: " in text:
        faults.append(f"{name}: a line says that something goes, in a run that takes nothing off")
    if "yours to keep or delete" in text:
        faults.append(f"{name}: a backup of the settings file is called \"yours to keep or delete\"")
    if "fix that file" in text:
        faults.append(f"{name}: \"fix that file\" with no word on which file or how")
    if "Nothing changed." not in " ".join(text.split()):
        faults.append(f"{name}: does not say that nothing changed")
    return faults


CANNOT_TELL = ("not there", "empty", "Pit Board's own, without the line for the command")


@pytest.mark.parametrize("record", ("gone", "empty"))
@pytest.mark.parametrize("wrapper", CANNOT_TELL)
def test_G18_1_P128_a_status_line_that_could_not_be_put_back_is_said_in_the_block_with_each_backup_by_name(
        tmp_path, monkeypatch, record, wrapper):
    home, pb = world(tmp_path, monkeypatch, record)
    damage(pb, wrapper)
    kept_before, faults = backups(home), []
    settings_before = (home / ".claude" / "settings.json").read_bytes()
    assert kept_before and all(json.loads(b)["statusLine"] == MINE["statusLine"] for b in kept_before.values())
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        if code != 0:
            faults.append(f"{name}: exit {code}, not 0: uninstall goes on and says so")
        last = block(text)
        if "could not be put back" not in last and "cannot be put back" not in last:
            faults.append(f"{name}: the numbered block, the last thing printed, does not say that the person's own "
                          "status line could not be put back")
        row = [ln for ln in text.split("\n") if "status line setting in" in ln]
        if not any("be put back: " in ln for ln in row):
            faults.append(f"{name}: the line for the status line setting does not say that it was not put back, and why")
        for b in kept_before:
            if b not in last:
                faults.append(f"{name}: the block does not name the backup {b[:22]}...")
        if "yours to keep or delete" in text:
            faults.append(f"{name}: a backup of the settings file is called \"yours to keep or delete\"")
        if "your own status line is back" in text:
            faults.append(f"{name}: says the person's own status line is back")
        if apply:
            now = settings(home)
            if "statusLine" in now or now.get("model") != "kept":
                faults.append(f"--apply: the settings file holds {sorted(now)}: the entry out, the rest kept")
            if calls != ["plugin uninstall windstorm-pit-board@thewindstorm --scope user"]:
                faults.append(f"--apply: Claude Code's own uninstall was called {len(calls)} time(s)")
        elif (home / ".claude" / "settings.json").read_bytes() != settings_before:
            faults.append("the plan changed the settings file")
        if backups(home) != kept_before:
            faults.append(f"{name}: a backup of the settings file was changed, renamed or removed")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("record", ("gone", "empty"))
def test_G18_1_P128_a_file_at_the_wrappers_path_that_is_the_persons_own_stays_with_its_entry_and_that_is_said(
        tmp_path, monkeypatch, record):
    home, pb = world(tmp_path, monkeypatch, record)
    damage(pb, "the person's own file")
    file_before, faults = (pb / L.wrapper_name()).read_bytes(), []
    settings_before = (home / ".claude" / "settings.json").read_bytes()
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        if "Traceback" in text:
            faults.append(f"{name}: a Python error")
        if not os.path.exists(pb / L.wrapper_name()) or (pb / L.wrapper_name()).read_bytes() != file_before:
            faults.append(f"{name}: the person's own file at the wrapper's path is gone or changed")
        if (home / ".claude" / "settings.json").read_bytes() != settings_before:
            faults.append(f"{name}: the settings file changed, though its entry runs the person's own file")
        said = [ln for ln in text.split("\n") if L.wrapper_name() in ln and "yours" in ln]
        if not said:
            faults.append(f"{name}: no line says that the file at the wrapper's path is the person's and stays")
        if not any("that file is yours, so the entry and the file stay" in ln for ln in said):
            faults.append(f"{name}: the line does not say whose the file is, and that it and the entry stay: {said}")
        if "your own status line is back" in text:
            faults.append(f"{name}: says the person's own status line is back")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("wrapper", ("cannot be opened", "the line for the command cut"))
def test_G18_1_P128_a_wrapper_that_cannot_be_opened_stops_uninstall_with_nothing_taken_off_and_one_next_step(
        tmp_path, monkeypatch, wrapper):
    if wrapper == "cannot be opened" and IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "gone")
    whole = (pb / L.wrapper_name()).read_bytes()
    damage(pb, wrapper)
    settings_before, faults = (home / ".claude" / "settings.json").read_bytes(), []
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        if code != L.INCOMPLETE:
            faults.append(f"{name}: exit {code}, not {L.INCOMPLETE}")
        if calls:
            faults.append(f"{name}: Claude Code's own uninstall was called, though the plan already stops")
        if (home / ".claude" / "settings.json").read_bytes() != settings_before:
            faults.append(f"{name}: the settings file changed")
        if L.wrapper_name() not in text:
            faults.append(f"{name}: the wrapper is not named")
        row = [ln for ln in text.split("\n") if "status line setting in" in ln]
        if not any("(do not delete it" in ln for ln in row):
            faults.append(f"{name}: the line for the status line setting gives no step that keeps the file")
        if wrapper != "cannot be opened" and any("et your account read" in ln for ln in row):
            faults.append(f"{name}: the step is to let the account read a file it can read")
        faults += stop_words(name, text)
        if "uninstall" not in (step_line(text) or ""):        # P20: in the numbered block printed last
            faults.append(f"{name}: the block printed last is not the one next step and its line to type")
        if not os.path.exists(pb / "bin" / "pitboard"):
            faults.append(f"{name}: the home's launcher, which the step needs, is gone")
    if wrapper == "cannot be opened":
        opened_again(pb / L.wrapper_name())                # put right what the lines name; then the step finishes
    else:
        (pb / L.wrapper_name()).write_bytes(whole)
    code, text, calls = run("--apply")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
    assert code == 0 and settings(home) == MINE, text


class Tty(io.StringIO):
    def isatty(self):
        return True


@pytest.mark.parametrize("keys", ("", "\n"))
def test_G18_1_P128_at_the_persons_own_terminal_the_lines_are_read_before_anything_changes(tmp_path, monkeypatch, keys):
    home, pb = world(tmp_path, monkeypatch, "gone")
    damage(pb, "not there")
    kept_before, settings_before, faults = backups(home), (home / ".claude" / "settings.json").read_bytes(), []
    seen = {}

    class Keys(Tty):                                      # what stands on disk when the key is asked for
        def readline(self, *a):
            seen["settings"] = (home / ".claude" / "settings.json").read_bytes()
            seen["shown"] = out.getvalue()
            return super().readline(*a)
    out = Tty()
    code, text, calls = run("--apply", stdin=Keys(keys), out=out)
    if not seen:
        pytest.fail("uninstall --apply at a terminal did not ask for a key:\n" + text)
    if seen["settings"] != settings_before:
        faults.append("the settings file changed before the key")
    head = "everything below before anything changes:" if os.name == "nt" else \
        "numbered lines below before anything changes:"

    def after_head(shown):                                # the lines under the last such head, joined
        return " ".join(ln.strip() for ln in shown.rsplit(head, 1)[-1].split("\n")) if head in shown else ""
    if "cannot be put back" not in after_head(seen["shown"]):
        faults.append("before the key: the numbered lines do not say that the person's own status line cannot be put back")
    for b in kept_before:
        if b not in after_head(seen["shown"]):
            faults.append(f"before the key: the numbered lines do not name the backup {b[:22]}...")
    if keys == "":                                        # no Enter: nothing changes
        if (home / ".claude" / "settings.json").read_bytes() != settings_before or backups(home) != kept_before or calls:
            faults.append("no Enter was given, and something changed")
    else:
        tail = " ".join(ln.strip() for ln in text[len(seen["shown"]):].split("\n"))
        if "could not be put back" not in tail:
            faults.append("after Enter: what is printed after the change does not say that the status line could not "
                          "be put back")
        for b in kept_before:
            if b not in tail:
                faults.append(f"after Enter: the lines after the change do not name the backup {b[:22]}...")
        if "statusLine" in settings(home):
            faults.append("after Enter: the entry is still in the settings file")
    assert code == 0 and not faults, f"exit {code}; {len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("how", ("cut short", "not JSON", "a list", "cannot be opened"))
def test_G18_1_P128_a_record_that_cannot_be_read_stops_uninstall_before_the_plugin_is_taken_off_and_names_the_step(
        tmp_path, monkeypatch, how):
    if how == "cannot be opened" and IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "whole")
    rec = pb / "setup-record.json"
    whole = rec.read_bytes()
    if how == "cut short":
        rec.write_bytes(whole[: len(whole) * 2 // 3])
    elif how == "not JSON":
        rec.write_bytes(b"{not json at all,\n")
    elif how == "a list":
        rec.write_bytes(b'["a list"]\n')
    else:
        unreadable(rec)
        assert not opens(rec), "the world was not made: the record opens"
    settings_before, faults = (home / ".claude" / "settings.json").read_bytes(), []
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        if code != L.INCOMPLETE:
            faults.append(f"{name}: exit {code}, not {L.INCOMPLETE}")
        if calls:
            faults.append(f"{name}: Claude Code's own uninstall was called, though the plan already stops at the record")
        if (home / ".claude" / "settings.json").read_bytes() != settings_before:
            faults.append(f"{name}: the settings file changed")
        if "setup-record.json" not in text:
            faults.append(f"{name}: the record is not named")
        faults += stop_words(name, text)
        if "do not delete it" not in " ".join(text.split()):
            faults.append(f"{name}: no line says to move the record out of Pit Board's home and not to delete it")
        if "uninstall" not in (step_line(text) or ""):        # P20: in the numbered block printed last
            faults.append(f"{name}: the block printed last is not the one next step and its line to type")
    os.rename(rec, home / "setup-record.json.moved-aside")    # the step as the line names it: moved, never deleted
    code, text, calls = run("--apply")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
    assert code == 0 and settings(home) == MINE, text        # the wrapper is whole: the person's command is back
    assert "your own status line is back" in text and len(calls) == 1


def command_line(pb):
    return [ln for ln in text_of(pb / L.wrapper_name()).splitlines() if ln.startswith(COMMAND_LINE)]


@pytest.mark.parametrize("wrapper", CANNOT_TELL + ("the line for the command cut",))
def test_G18_1_P128_a_wrapper_setup_writes_anew_does_not_say_that_there_was_no_command(tmp_path, monkeypatch, wrapper):
    """Seen 2026-11-26 in a made home: no record, the wrapper damaged, setup run once more: the new wrapper said that
    there was no command, and uninstall then took the entry out at exit 0 with no word."""
    home, pb = world(tmp_path, monkeypatch, "gone")
    damage(pb, wrapper)
    kept_before, faults = backups(home), []
    for n in (1, 2):                                      # the second run keeps what the first wrote
        out, err = io.StringIO(), io.StringIO()
        assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
        if command_line(pb) != [COMMAND_LINE + "null"]:
            faults.append(f"setup, run {n}: the new wrapper's line for the command is {command_line(pb)}: it does "
                          "not say 'not known'")
    assert OURS in text_of(pb / L.wrapper_name())
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        if code != 0:
            faults.append(f"{name}: exit {code}, not 0")
        last = block(text)
        if "be put back" not in last:
            faults.append(f"{name}: the numbered block, the last thing printed, does not say that the person's own "
                          "status line cannot be put back")
        for b in kept_before:
            if b not in last:
                faults.append(f"{name}: the block does not name the backup {b[:22]}...")
        if "your own status line is back" in text:
            faults.append(f"{name}: says the person's own status line is back")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


def test_G18_1_P128_an_account_that_had_no_status_line_of_its_own_is_not_told_that_one_could_not_be_put_back(
        tmp_path, monkeypatch):
    home, pb = world(tmp_path, monkeypatch, "gone", own=False)
    faults = []
    for n in (1, 2):
        out, err = io.StringIO(), io.StringIO()
        assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
        if command_line(pb) != [COMMAND_LINE + '""']:
            faults.append(f"setup, run {n}: the wrapper's line for the command is {command_line(pb)}, not that there "
                          "was none")
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        if code != 0 or "be put back" in text or "status line is back" in text:
            faults.append(f"{'--apply' if apply else 'the plan'}: exit {code}, or it speaks of a status line of the "
                          "person's own, and there was none")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
    assert settings(home) == {"model": "kept"}


@pytest.mark.parametrize("how", ("0 bytes", "cut short", "not JSON", "a list"))
def test_G18_1_P128_the_record_is_never_written_over(tmp_path, monkeypatch, how):
    """Below the command's own stop: the one function that writes the record leaves such a file as it is."""
    from pitboard import setup as setup_mod
    home, pb = world(tmp_path, monkeypatch, "whole")
    rec = pb / "setup-record.json"
    damaged = {"0 bytes": b"", "cut short": rec.read_bytes()[:40], "not JSON": b"{not json at all,\n",
               "a list": b'["a list"]\n'}[how]
    rec.write_bytes(damaged)
    setup_mod.note(str(pb), made=["config.json"])
    setup_mod.note(str(pb), made_home=True)
    setup_mod.note(str(pb), folder=str(home / "proj"))
    assert rec.read_bytes() == damaged


def snapshot(home):
    """Every file under the made home: its bytes (or that it cannot be opened) and its mode."""
    out = {}
    for d, dirs, files in os.walk(home):
        for n in dirs + files:
            p = os.path.join(d, n)
            try:
                body = open(p, "rb").read() if os.path.isfile(p) else None
            except OSError:
                body = "cannot be opened"
            out[os.path.relpath(p, home)] = (body, os.lstat(p).st_mode)
    return out


@pytest.mark.parametrize("how", ("0 bytes", "cut short", "not JSON", "a list", "cannot be opened"))
@pytest.mark.parametrize("to_change", ("the config file", "the wrapper", "nothing"))
def test_G18_1_P128_setup_makes_no_change_it_cannot_record(tmp_path, monkeypatch, how, to_change):
    if how == "cannot be opened" and IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "whole")
    rec = pb / "setup-record.json"
    whole = rec.read_bytes()
    if how == "0 bytes":
        rec.write_bytes(b"")
    elif how == "cut short":
        rec.write_bytes(whole[: len(whole) * 2 // 3])
    elif how == "not JSON":
        rec.write_bytes(b"{not json at all,\n")
    elif how == "a list":
        rec.write_bytes(b'["a list"]\n')
    else:
        unreadable(rec)
        assert not opens(rec), "the world was not made: the record opens"
    if to_change == "the config file":                        # something for setup to make, were it to go on
        os.remove(pb / "config.json")
    elif to_change == "the wrapper":
        os.remove(pb / L.wrapper_name())
    (home / "proj").mkdir()
    before, faults = snapshot(home), []
    folder = [] if os.name == "nt" else [["setup", "--folder", str(home / "proj")],        # refused on Windows (P191)
                                         ["setup", "--folder", str(home / "proj"), "--apply"]]
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"], *folder,
                 ["setup", "--minimal", "--apply", "--json"]):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(argv, stdout=out, stderr=err)
        text, name = out.getvalue() + err.getvalue(), " ".join(argv).replace(str(home), "~")
        if argv[-1] == "--json":
            text = json.loads(text)["message"]
        if code != 6:
            faults.append(f"{name}: exit {code}, not 6")
        if "setup-record.json" not in text:
            faults.append(f"{name}: the record is not named")
        flat = " ".join(text.split())                          # P20: in the block, wrapped
        if "Nothing changed." not in flat:
            faults.append(f"{name}: does not say that nothing changed")
        if "tell the person 1 of " not in text or "do not delete it" not in flat:
            faults.append(f"{name}: no next step that says to move the record and not to delete it")
        if "unexpected error" in text or "Traceback" in text:
            faults.append(f"{name}: an error setup does not know")
        if argv[-1] != "--json" and (CUT_MARK in text or "once more." not in flat):
            faults.append(f"{name}: a line is cut, or the next step does not reach its end")
        after = snapshot(home)
        if after != before:
            changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
            faults.append(f"{name}: changed on disk: {', '.join(changed[:6])}")
            before = after
    os.rename(rec, home / "setup-record.json.moved-aside")    # the step as printed: moved, never deleted
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err)
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
    assert code == 0, out.getvalue() + err.getvalue()
    if to_change != "nothing":
        assert isinstance(json.loads(rec.read_text()), dict)   # what it changed now is recorded anew


@pytest.mark.parametrize("wrapper", ("whole",) + CANNOT_TELL + ("the person's own file",))
def test_G18_1_P128_with_setups_record_whole_the_settings_file_goes_back_byte_for_byte_whatever_the_wrapper(
        tmp_path, monkeypatch, wrapper):
    home, pb = world(tmp_path, monkeypatch, "whole")
    damage(pb, wrapper)
    code, text, calls = run("--apply")
    assert code == 0, text
    assert (home / ".claude" / "settings.json").read_text() == MINE_TEXT
    assert "could not be put back" not in text


IF_ONE = "if you had one before Pit Board"


@pytest.mark.parametrize("wrapper", CANNOT_TELL + ("written anew, the command not known",))
def test_G18_1_P128_where_pit_board_cannot_know_of_a_status_line_its_words_say_if_you_had_one(
        tmp_path, monkeypatch, wrapper):
    home, pb = world(tmp_path, monkeypatch, "gone")
    damage(pb, wrapper)
    kept, faults = backups(home), []
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        last = block(text)
        row = " ".join(ln for ln in text.split("\n") if "status line setting in" in ln)
        for where, words in (("the numbered block", last), ("the line for the status line setting", row)):
            if f"which held your own status line command {IF_ONE}," not in words:
                faults.append(f"{name}: {where} does not say that the wrapper held the command {IF_ONE}")
        if "Look for a statusLine entry in " not in last or ", and if there is one, put it into " not in last:
            faults.append(f"{name}: the block's step does not say to look for an entry and, if there is one, to put "
                          "it back")
        for said in ("which held your command", "for your command", "Look for your statusLine entry",
                     "for your own status line before"):
            if said in text:
                faults.append(f"{name}: says \"{said}\", which is more than was read")
        for b in kept:
            if b not in last:
                faults.append(f"{name}: the block does not name the backup {b[:22]}...")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("wrapper", ("cannot be opened", "the line for the command cut"))
def test_G18_1_P128_a_stop_says_if_you_had_one_only_where_the_wrappers_line_was_not_read(
        tmp_path, monkeypatch, wrapper):
    if wrapper == "cannot be opened" and IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "gone")
    damage(pb, wrapper)
    faults = []
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        row = " ".join(ln for ln in text.split("\n") if "status line setting in" in ln)
        if code != 11 or "it holds your own status line command" not in row:
            faults.append(f"{name}: exit {code}; the stop's line does not say what the wrapper holds")
        if wrapper == "cannot be opened" and f"it holds your own status line command {IF_ONE};" not in row:
            faults.append(f"{name}: a wrapper that was not read: the stop's line does not say \"{IF_ONE}\"")
        if wrapper != "cannot be opened":
            if IF_ONE in text or "if you had one" in text:
                faults.append(f"{name}: the line was read and is cut: the words say \"if you had one\"")
            if "what is left of your command is in it" not in text:
                faults.append(f"{name}: does not say that what is left of the command is in the file")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


OPEN_STEP = L.or_held("Let your account read that file; if you cannot, move it out of Pit Board's home (do not "
                          "delete it)")                       # P372: on Windows a program may hold it open


@pytest.mark.parametrize("half", ("made readable", "moved out"))
def test_G18_1_P128_the_stop_at_a_wrapper_that_cannot_be_opened_names_one_step_and_each_half_holds_as_printed(
        tmp_path, monkeypatch, half):
    if IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "gone")
    w = pb / L.wrapper_name()
    whole = w.read_bytes()
    damage(pb, "cannot be opened")
    faults = []
    for apply in (False, True):
        code, text, calls = run(*(["--apply"] if apply else []))
        name = "--apply" if apply else "the plan"
        row = " ".join(ln for ln in text.split("\n") if "status line setting in" in ln)
        if code != L.INCOMPLETE or OPEN_STEP not in row:
            faults.append(f"{name}: exit {code}; the stop's line does not name the one step: first to let the account "
                          "read the file, and where that cannot be, to move it out")
        if "could not be read (PermissionError)" not in row:
            faults.append(f"{name}: the stop's line does not say that the file could not be read, with the error's "
                          "class")
        if "Look for a statusLine entry" in text or "is not there" in text:
            faults.append(f"{name}: the words send the person to a backup, or say that the wrapper is not there")
    if half == "made readable":
        opened_again(w)
        code, text, calls = run("--apply")
        if code != 0 or settings(home) != MINE or "your own status line is back" not in text:
            faults.append(f"made readable: exit {code}; the person's own status line is not back")
    else:
        aside = home / "the-wrapper-moved-out.sh"
        os.rename(w, aside)
        code, text, calls = run("--apply")
        last = block(text)
        if code != 0 or "is not there" not in last or "could not be put back" not in last:
            faults.append(f"moved out: exit {code}; the block does not say that the wrapper is not there and that the "
                          "person's own status line could not be put back")
        if "Look for a statusLine entry in " not in last:
            faults.append("moved out: the block does not name the look in the backup")
        if opens(aside):
            faults.append("moved out: the moved file opens now: something changed who may read it")
        opened_again(aside)
        if aside.read_bytes() != whole:
            faults.append("moved out: the moved file is not byte for byte what the person moved")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("record", ("gone", "whole"))
def test_G18_1_P128_setup_writes_nothing_over_a_wrapper_it_cannot_open(tmp_path, monkeypatch, record):
    """A control: it passed before the one-step words too. It holds only that the wrapper keeps its bytes and
    stays closed; what setup says and does over such a wrapper is not this promise's and is not cured here."""
    if IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, record)
    w = pb / L.wrapper_name()
    whole = w.read_bytes()
    damage(pb, "cannot be opened")
    faults = []
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        cli.main(argv, stdout=io.StringIO(), stderr=io.StringIO())
        if not os.path.isfile(w) or opens(w):
            faults.append(f"{' '.join(argv)}: the wrapper is gone, or it opens now")
    opened_again(w)
    if w.read_bytes() != whole:
        faults.append("the wrapper's bytes changed")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("how", ("cannot be opened", "the line for the command cut"))
def test_G18_1_P128_the_stop_at_a_wrapper_that_could_not_be_read_has_its_words_in_one_place(tmp_path, monkeypatch, how):
    """The words and the one step of this stop are made by one function of leave.py, so that another reader of the
    wrapper can stop with the same words; what uninstall prints is what that function gives."""
    if IS_ROOT:
        pytest.skip("root opens every file")
    home, pb = world(tmp_path, monkeypatch, "gone")
    w = str(pb / L.wrapper_name())
    damage(pb, how)
    faults = []
    one_place = getattr(L, "wrapper_stop", None)
    said = None
    try:
        L.wrapper_read(w)
    except L.Unread as e:
        said = e
    if one_place is None:
        faults.append("leave.py has no one place for the words of this stop")
    if said is None:
        faults.append("the wrapper's reader does not say that it could not read the file")
    if one_place is not None and said is not None:
        holds, step = one_place(w, said)
        if (step == OPEN_STEP) != (how == "cannot be opened") or (L.IF_ONE in holds) != (how == "cannot be opened"):
            faults.append("the one place gives the step or the 'if you had one' of the other stop")
        if not holds.startswith(str(said)) or "holds your own status line command" not in holds:
            faults.append("the one place does not begin with what the reader said, or does not say what the file holds")
        for args in ([], ["--apply"]):
            code, text, calls = run(*args)
            row = " ".join(ln for ln in text.split("\n") if "status line setting in" in ln)
            if code != L.INCOMPLETE or f"({holds}; the settings file was not touched. {step}" not in row:
                faults.append(f"uninstall {' '.join(args)} (exit {code}) does not print the one place's words")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---- what was put back is Pit Board's own, of another home

def two_homes(root, monkeypatch, how):
    """Set up for home Y and then for home X, over the person's own status line: in the account's settings file with
    an edit of the person's since, or by way of a settings file that is a link into a folder set up for Y."""
    from pitboard import folder as F
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    acct = home / ".claude" / "settings.json"
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", found_only(root) + os.pathsep + NO_CLAUDE_PATH)

    def setup(pb, *argv):
        monkeypatch.setenv("PITBOARD_HOME", str(home / pb))
        out, err = io.StringIO(), io.StringIO()
        assert cli.main(["setup", *argv, "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
    if how == "the account's own file":
        acct.write_text(MINE_TEXT)
        setup("y-pb", "--minimal")
        setup("x-pb", "--minimal")
        acct.write_text(json.dumps(dict(settings(home), theme="dark"), indent=2) + "\n")
    else:                                                 # as a setup of before this row's stop left it
        monkeypatch.setattr(S, "ask_folder", lambda *a: None, raising=False)
        monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
        monkeypatch.setattr(F, "_kept", lambda *a, **k: True, raising=False)      # P412: loaded there already
        monkeypatch.setattr(F, "installed_here", lambda *a, **k: True)
        lane = home / "work" / "lane"
        (lane / ".claude").mkdir(parents=True)
        (lane / ".claude" / "settings.local.json").write_text("{}")
        make_link(str(lane / ".claude" / "settings.local.json"), str(acct))
        setup("y-pb", "--folder", str(lane))
        setup("x-pb", "--minimal")
        os.remove(lane / ".claude" / F.RECORD)            # the folder's own way back was taken
        os.remove(home / "x-pb" / L.SETUP_RECORD)
    return home


@pytest.mark.parametrize("how", ["the account's own file", "a link into a folder"])
def test_G18_1_P128_where_what_is_put_back_runs_another_home_the_line_says_so_and_never_your_own(
        tmp_path, monkeypatch, how):
    home = two_homes(tmp_path, monkeypatch, how)
    path = home / ".claude" / "settings.json"
    was = path.read_bytes()
    code, plan, _ = run()
    assert native("; the setting then runs Pit Board in ~/y-pb") in plan \
        and "your own status line is back" not in plan, plan
    assert code == 0 and path.read_bytes() == was, plan
    code, text, _ = run("--apply")
    assert native("; the setting now runs Pit Board in ~/y-pb") in text \
        and "your own status line is back" not in text, text
    names = S.speaker_word(str(home / "y-pb"))[0] if os.name == "nt" else str(home / "y-pb" / "statusline.sh")    # P217
    assert code == 0 and names and settings(home)["statusLine"]["command"] == names, text


def test_G18_1_P128_a_line_of_the_persons_that_is_no_marked_wrapper_is_still_called_their_own(tmp_path, monkeypatch):
    home, pb = world(tmp_path, monkeypatch)
    own = home / "mine" / L.wrapper_name()
    own.parent.mkdir()
    own.write_text("#!/bin/sh\necho mine\n")
    w = pb / L.wrapper_name()
    put(w, text_of(w).replace(COMMAND_LINE + json.dumps("echo mine"), COMMAND_LINE + json.dumps(str(own))))
    code, text, _ = run("--apply")
    assert code == 0 and settings(home)["statusLine"]["command"] == str(own), text
    assert "your own status line is back" in text and "runs Pit Board in" not in text, text
