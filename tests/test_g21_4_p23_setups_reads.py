"""P23 (G18.1), sixth layer: the reads that `pitboard setup --minimal` hangs a write on have three answers.

Each read below was seen with two answers in a made home (2026-11-26, on the 0.1.3 release head and on the layer
before this one), and "could not be read" was taken for "not there" or for "empty":
  - a file of Pit Board's own in its home that is there and cannot be opened (the status line wrapper, a file of the
    launcher copy) was planned as "create"; `--apply` then ended exit 1 with "unexpected error: Unread", and said
    neither what was written nor the next step;
  - a `statusLine` in the settings file that is there and is not an object (a text, a list, a number) was "no status
    line before": `--apply` ended exit 0 with Pit Board's own in its place and no word of the value that went (on
    the layer before this one it also told the person "It shows Pit Board's count of open asks.");
  - a setup record that reads as an object and holds a value of the wrong kind was read as empty: with "files" an
    object, what it held was written over by the one new entry; with "files" a number, `--apply` wrote the settings
    file and then ended exit 1 with "unexpected error: TypeError", the change in no record.
Each test fails one read and asks for the third answer, said as that, with nothing written.
"""
import hashlib
import io
import json
import os

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE, native, shut
from pitboard import cli, leave

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000")
SHUT = []                                       # what opens each path again: every one is opened after each test


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    listed_for_the_account(h / ".claude")             # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("COLUMNS", "200")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TMUX", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    del SHUT[:]
    yield h
    reopen()


def close(path, mode=0):
    SHUT.append(shut(path, mode))


def reopen():
    while SHUT:
        SHUT.pop()()


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    except BaseException as e:  # noqa: BLE001 - a fault of its own, not the test's end
        code = f"RAISED {type(e).__name__}: {e}"
    return code, out.getvalue(), err.getvalue()


def tree(top):
    """Every entry under a folder: its kind, its mode and, for a file that opens, the sum of its bytes."""
    seen = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            try:
                what = hashlib.sha256(open(p, "rb").read()).hexdigest()[:12] if os.path.isfile(p) else "folder"
            except OSError as e:
                what = type(e).__name__
            seen[os.path.relpath(p, top)] = (oct(st.st_mode & 0o7777), what)
    return seen


def actions(out):
    """The plan as printed: {item's name: [the first line under each of its numbered heads]}."""
    got, rows = {}, out.split("\n")
    for i, r in enumerate(rows[:-1]):
        head = r.split(". ", 1)
        if head[0].isdigit() and len(head) == 2 and ": " in head[1]:
            got.setdefault(head[1].split(": ", 1)[0], []).append(rows[i + 1].strip())
    return got


def stop_faults(label, code, out, err, names):
    """What a stop of setup owes (P65): exit 6, its own words, the place, "Nothing changed." and one next step."""
    if code != 6 or "unexpected error" in err:
        return [f"{label}: exit {code!r}, wanted 6 and setup's own words: {(err or out).strip()[-160:]!r}"]
    faults = []
    for word in names:
        if word not in err:
            faults.append(f"{label}: the stop does not say {word!r}: {err.strip()!r}")
    if "Nothing changed." not in err or "tell the person 1 of " not in err:       # P20: the step, in the block
        faults.append(f"{label}: the stop does not end in 'Nothing changed.' and one next step: {err.strip()[-300:]!r}")
    return faults


# ---------------------------------------------------------------- a file of Pit Board's own that cannot be opened

@NOT_ROOT
def test_G21_4_P23_a_file_of_pit_boards_own_that_could_not_be_read_is_never_planned_as_create(home):
    """Seen: the wrapper (and, each in turn, a file of the launcher copy) at mode 000: the plan said "create";
    `--apply` ended exit 1, "pitboard: unexpected error: Unread: ... could not be read (PermissionError)"."""
    faults = []
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    code, out, _ = run("setup", "--minimal")                            # the control: every file is read
    kept = actions(out)
    assert code == 0 and kept["stable launcher copy"] == ["keep (already up to date)"] * 4, out
    assert kept["status line wrapper"] == ["keep (already up to date)"], out
    wrapper = leave.wrapper_name()                                      # statusline.sh; on Windows statusline.py
    for rel, item in ((wrapper, "status line wrapper"), ("pitboard/launch.py", "stable launcher copy"),
                      ("pitboard/leave.py", "stable launcher copy"), ("bin/pitboard", "stable launcher copy"),
                      ("pitboard/copied-from", "stable launcher copy")):
        reopen()
        before = tree(home)
        close(pb / rel)
        shut = tree(home)
        for label, argv in ((f"{rel} at mode 000, the plan", ("setup", "--minimal")),
                            (f"{rel} at mode 000, --apply", ("setup", "--minimal", "--apply"))):
            code, out, err = run(*argv)
            if "create" in actions(out).get(item, []):
                faults.append(f"{label}: a file that is there is planned as 'create': {actions(out)[item]!r}")
            faults += stop_faults(label, code, out, err, ("could not be read", native("~/.pitboard/" + rel), "Permission denied"))
            if tree(home) != shut:
                faults.append(f"{label}: something changed: "
                              f"{sorted(k for k in set(shut) | set(tree(home)) if shut.get(k) != tree(home).get(k))!r}")
        reopen()
        if tree(home) != before:
            faults.append(f"{rel}: after the file is opened again the home is not as it was")
    reopen()
    os.remove(pb / wrapper)                                             # the control: a file that is not there
    code, out, err = run("setup", "--minimal")
    assert code == 0 and actions(out)["status line wrapper"] == ["create"], (out, err)
    assert run("setup", "--minimal", "--apply")[0] == 0 and os.path.isfile(pb / wrapper)
    assert not faults, "\n".join(faults)


@NOT_ROOT
def test_G21_4_P23_a_settings_file_that_could_not_be_read_is_never_no_settings_file(home):
    faults, sp = [], home / ".claude" / "settings.json"
    sp.write_text('{"model": "x"}\n')
    close(sp)
    shut = tree(home)
    for label, argv in (("the plan", ("setup", "--minimal")), ("--apply", ("setup", "--minimal", "--apply"))):
        code, out, err = run(*argv)
        faults += stop_faults(label, code, out, err, ("could not be read", native("~/.claude/settings.json"), "Permission denied"))
        if tree(home) != shut:
            faults.append(f"{label}: something changed: {sorted(set(shut) ^ set(tree(home)))!r}")
    reopen()
    code, out, err = run("setup", "--minimal", "--apply")               # the control: read, it goes on
    assert code == 0 and '"model": "x"' in sp.read_text(), (out, err)
    assert not faults, "\n".join(faults)


@NOT_ON_WINDOWS_MODE                                       # `version` prints that step for a mode alone (P188)
@NOT_ROOT
def test_G21_4_P23_version_never_says_create_of_a_launcher_copy_it_could_not_read(home):
    """Seen: copied-from at mode 000: under the step `version` prints, "stable launcher copy: create"."""
    faults = []
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    os.chmod(pb / "config.json", 0o664)                # a file of Pit Board's own that its group may write:

    def rows():                                        # `version` prints the step that closes it
        code, out, err = run("version")
        assert code == 0, err
        return [r.strip() for r in out.split("\n")]

    step = "to close them: ~/.pitboard/bin/pitboard setup --minimal --apply"
    got = rows()                                                        # the control: the step changes nothing else
    assert step in got and "that step also changes:" not in got, got
    for rel in ("pitboard/copied-from", "pitboard/launch.py", "statusline.sh"):
        reopen()
        close(pb / rel)
        got = rows()
        if step not in got:
            faults.append(f"{rel} at mode 000: `version` does not print the step: {got!r}")
        if any(r.endswith(": create") for r in got):
            faults.append(f"{rel} at mode 000: `version` says a file is to be created; it is there: {got!r}")
        if "what else that step changes could not be read; its plan form (without --apply) shows it" not in got:
            faults.append(f"{rel} at mode 000: `version` does not say that the step's changes could not be read")
    reopen()
    os.remove(pb / "statusline.sh")                                     # P377: said by a row of its own, once
    got = rows()
    assert any(r.startswith("status line setting: the statusline.sh it names is not there") for r in got), got
    assert "status line wrapper: create" not in got, got
    os.remove(pb / "pitboard" / "copied-from")                          # the control: a file that is not there
    got = rows()
    assert "that step also changes:" in got and any(r.endswith(": create") for r in got), got
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- the settings file's statusLine

def test_G21_4_P23_a_status_line_that_is_there_and_is_not_an_object_is_never_no_status_line(home):
    """Seen: "statusLine": "my-own-line.sh" (and a list, and a number): the plan said "no status line before";
    `--apply` set Pit Board's own in its place, exit 0, with no word of the value that went; on the layer before
    this one it told the person "It shows Pit Board's count of open asks."."""
    faults = []
    settings = home / ".claude" / "settings.json"
    for kind, value in (("a text", "my-own-line.sh"), ("a list", ["my-own-line.sh", 2]), ("a number", 7),
                        ("true", True), ("an empty text", "")):
        text = json.dumps({"statusLine": value, "mine": 1}) + "\n"
        settings.write_text(text)
        before = tree(home)
        for label, argv in ((f"statusLine is {kind}, the plan", ("setup", "--minimal")),
                            (f"statusLine is {kind}, --apply", ("setup", "--minimal", "--apply"))):
            code, out, err = run(*argv)
            if "no status line before" in out + err:
                faults.append(f"{label}: said 'no status line before'; one is there")
            if "It shows Pit Board's count of open asks." in out + err:
                faults.append(f"{label}: the person is told the status line is Pit Board's alone")
            faults += stop_faults(label, code, out, err, ("statusLine", native("~/.claude/settings.json"),
                                                          "not a JSON object"))
            if "my-own-line.sh" in out + err:
                faults.append(f"{label}: the person's own value is printed (it can hold a secret)")
            if settings.read_text() != text or tree(home) != before:
                faults.append(f"{label}: something changed: settings.json {settings.read_text()!r}; "
                              f"{sorted(set(tree(home)) - set(before))!r}")
    for kind, text, want in (("null (a control)", '{"statusLine": null, "mine": 1}\n', "no status line before"),
                             ("not there (a control)", '{"mine": 1}\n', "no status line before"),
                             ("an object with the person's command (a control)",
                              '{"statusLine": {"type": "command", "command": "my-own-line.sh"}, "mine": 1}\n',
                              "your own status line command is kept")):
        settings.write_text(text)
        code, out, err = run("setup", "--minimal")
        assert code == 0 and want in out, (kind, out, err)
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert json.loads(settings.read_text())["statusLine"]["command"].endswith(
        "statusline.cmd" if os.name == "nt" else "statusline.sh")       # P217: what setup's setting names here
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- setup's own record: the kinds inside it

def test_G21_4_P23_a_record_with_a_value_of_the_wrong_kind_is_never_read_as_empty_or_written_over(home):
    """Seen: "files" an object: `--apply` ended exit 0 and the record's "files" held the one new entry alone;
    "files" a number: the settings file was written, then exit 1 "unexpected error: TypeError", nothing recorded."""
    faults = []
    assert run("setup", "--minimal", "--apply")[0] == 0
    settings, record = home / ".claude" / "settings.json", home / ".pitboard" / "setup-record.json"
    whole = json.loads(record.read_text())
    entry = dict(whole["files"][0])
    cases = (("\"files\" is an object", {"files": {"kept": "by hand", "path": "/x"}}, '"files"'),
             ("\"files\" is a number", {"files": 5}, '"files"'),
             ("\"files\" is a text", {"files": "settings.json"}, '"files"'),
             ("\"files\" holds a number among its entries", {"files": [entry, 7]}, '"files"'),
             ("an entry's \"backups\" is a text", {"files": [dict(entry, backups="settings.json.bak-1")]}, '"backups"'),
             ("an entry's \"made_dirs\" is a number", {"files": [dict(entry, made_dirs=3)]}, '"made_dirs"'),
             ("\"made\" is a text", {"made": "config.json"}, '"made"'),
             ("\"made\" holds a number", {"made": ["config.json", 4]}, '"made"'),
             ("\"folders\" is a number", {"folders": 3}, '"folders"'),
             ("\"folders\" is an object", {"folders": {"/a/lane": True}}, '"folders"'))
    mine = '{"mine": 1}\n'
    for kind, change, key in cases:
        record.write_text(json.dumps(dict(whole, **change), indent=1) + "\n")
        settings.write_bytes(mine.encode())      # the person took the status line out: setup has a change to record
        before, was = tree(home), record.read_text()
        for label, argv in ((f"{kind}, the plan", ("setup", "--minimal")),
                            (f"{kind}, --apply", ("setup", "--minimal", "--apply"))):
            code, out, err = run(*argv)
            faults += stop_faults(label, code, out, err, ("its own record of what it changed cannot be read",
                                                          native("~/.pitboard/setup-record.json"), key,
                                                          "Setup makes no change it cannot record."))
            if record.read_text() != was:
                faults.append(f"{label}: the record was written over: {' '.join(record.read_text().split())[:200]!r}")
            if settings.read_text() != mine:
                faults.append(f"{label}: the settings file was written with the change in no record")
            if tree(home) != before:
                faults.append(f"{label}: something changed: "
                              f"{sorted(k for k in set(before) | set(tree(home)) if before.get(k) != tree(home).get(k))!r}")
    for kind, change in (("as setup wrote it (a control)", {}), ("\"files\" is null (a control)", {"files": None}),
                         ("\"folders\" is a list of texts (a control)", {"folders": ["/a/lane"]})):
        record.write_text(json.dumps(dict(whole, **change), indent=1) + "\n")
        settings.write_bytes(mine.encode())
        code, out, err = run("setup", "--minimal", "--apply")
        assert code == 0, (kind, out, err)
        now = json.loads(record.read_text())
        assert [e["before"] for e in now["files"]] == [mine], (kind, now)
        assert now.get("folders") == change.get("folders"), (kind, now)
    assert not faults, "\n".join(faults)
