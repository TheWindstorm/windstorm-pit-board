"""P391 (G18.1): a setup that stops leaves everything as it was, or names what is left.

`setup --folder DIR --apply` made Pit Board's home before it knew that the folder, and the account's own files, let it
go on. What the plan can see, the plan now says; a stop that comes later takes back what this run made, and nothing
else. "Nothing changed." is printed only where that is so.

Each test compares the whole made account before and after: names, bytes, modes and what each link leads to. On
Windows the count of a folder's sessions is stubbed, as in P285 (P389's world does it)."""
import errno
import json
import os
import stat

import pytest

from claude_list import LIST
from conftest import make_link, stand_in_claude
from pitboard import cli, folder, leave
from pitboard import setup as S
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import done, flat, run, w  # noqa: F401
from told import told

CLAUDES = ("claude.log", "installed_plugins.json")            # what Claude Code's own stand-in writes: its own
NOTHING = "Nothing changed."
PLAIN = pytest.mark.skipif(os.name == "nt" or getattr(os, "geteuid", lambda: 1)() == 0,
                           reason="a folder closed by its mode: not on Windows, and not for root")


APPLES = os.path.join("user", "Library", "Caches", "com.apple.python")      # where a Mac's own python3 keeps its compiled files


def whole(w, but=()):  # noqa: F811
    """Everything in the made account: its mode, and its bytes or what it leads to; without what a Mac's own python3,
    started by the stand-in claude, keeps for itself there, and the two folders above it where they hold nothing else."""
    out = {}
    for at, dirs, files in os.walk(w.top):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in dirs + files:
            p = os.path.join(at, n)
            if n not in but:
                mode = stat.S_IMODE(os.lstat(p).st_mode)
                out[os.path.relpath(p, w.top)] = (mode, os.readlink(p) if os.path.islink(p) else
                                                  "" if os.path.isdir(p) else
                                                  leave.read_bytes(p) if mode else "closed")
    if APPLES in out:
        out = {p: v for p, v in out.items() if p != APPLES and not p.startswith(APPLES + os.sep)}
        for up in (os.path.dirname(APPLES), os.path.dirname(os.path.dirname(APPLES))):
            if not any(p.startswith(up + os.sep) for p in out):
                del out[up]
    return out


def differs(before, after):
    return sorted(p for p in {**before, **after} if before.get(p) != after.get(p))


def to_nothing(w, at):  # noqa: F811
    """The folder `at` becomes a link to a folder that is not there."""
    for up, dirs, files in os.walk(at, topdown=False):
        for n in files:
            os.unlink(os.path.join(up, n))
        os.rmdir(up)
    make_link(str(w.top / "drive" / "claude"), str(at), target_is_directory=True)


ONE, ALL = ("setup", "--folder"), ("setup", "--minimal")


def dot_claude(w):  # noqa: F811
    to_nothing(w, w.lane / ".claude")
    return ["is a link", "drive"]


def accounts(w):  # noqa: F811
    to_nothing(w, w.user / ".claude")
    return ["is a link", "drive"]


def not_json(w):  # noqa: F811
    w.settings.write_text("{ mine")
    return ["the settings file could not be read as JSON"]


def a_folder(w):  # noqa: F811
    w.settings.unlink()
    w.settings.mkdir()
    return ["the settings file could not be read", "why: "]


def not_to_be_read(w):  # noqa: F811
    w.settings.chmod(0)
    return ["the settings file could not be read", "why: Permission denied"]


def link_to_nothing(w):  # noqa: F811
    w.settings.unlink()
    make_link(str(w.top / "drive" / "settings.json"), str(w.settings))
    return ["the settings file is a link", "is not there"]


def shut(at):
    def make(w):  # noqa: F811
        p = at(w)
        p.mkdir(exist_ok=True)
        p.chmod(0o555)
        return ["no write permission in"]
    return make


SEEN = {   # what the plan can see: (the command, what stands there)
    "one folder, its .claude a link to nothing": (ONE, dot_claude),
    "one folder, the account's .claude a link to nothing": (ONE, accounts),
    "one folder, the account's settings not JSON": (ONE, not_json),
    "one folder, a folder where the account's settings go": (ONE, a_folder),
    "one folder, the account's settings closed": (ONE, not_to_be_read),
    "one folder, the account's settings a link to nothing": (ONE, link_to_nothing),
    "one folder, its .claude closed": (ONE, shut(lambda w: w.lane / ".claude")),
    "one folder, the account's own folder closed": (ONE, shut(lambda w: w.user)),
    "the account, its .claude a link to nothing": (ALL, accounts),
    "the account, its settings not JSON": (ALL, not_json),
    "the account, a folder where its settings go": (ALL, a_folder),
    "the account, its settings a link to nothing": (ALL, link_to_nothing),
}


@pytest.mark.parametrize("more", [(), ("--apply",)], ids=["plan", "apply"])
@pytest.mark.parametrize("case", [pytest.param(c, marks=PLAIN) if c.endswith("closed") else c for c in SEEN])
def test_G18_1_P391_what_the_plan_can_see_it_says_and_apply_then_changes_nothing(
        w, monkeypatch, case, more):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    argv, make = SEEN[case]
    words = make(w)
    before = whole(w)
    code, said = run(*argv, *([w.lane] if argv == ONE else []), *more)
    after = whole(w)
    if case.endswith("closed"):
        (w.lane / ".claude").chmod(0o755), w.user.chmod(0o755), w.settings.chmod(0o600)
    assert code == (2 if argv == ONE else 6), (code, said)
    assert not differs(before, after), (differs(before, after), said)            # Claude Code's own stand-in too
    assert NOTHING in flat(said) and all(x in flat(said) for x in words), said
    assert "tell the person 1 of 1: " in flat(said) and "[Errno" not in said and "[WinError" not in said, said


BOTH = {"its .claude a link to nothing": dot_claude, "the account's settings cannot be read": not_json}


@pytest.mark.parametrize("home", ["no home", "a home with asks"])
@pytest.mark.parametrize("case", BOTH)
def test_G18_1_P391_one_folders_setup_stops_before_claude_code_is_called_and_before_a_home_is_made(
        w, monkeypatch, case, home):  # noqa: F811
    if home != "no home":
        for title in ("Merge it?", "Ship it?"):
            done("add", "--lane", "walk-one", "--title", title, "--suggested", "Yes")
    BOTH[case](w)
    before = whole(w)
    code, said = run("setup", "--folder", w.lane, "--apply")
    calls = w.log.read_text() if w.log.exists() else ""
    assert calls == "", calls                                 # no install, so none to take back
    assert os.path.lexists(w.pb) is (home != "no home"), said
    assert not differs(before, whole(w)), (differs(before, whole(w)), said)           # and its asks are as they were
    assert code == 2 and NOTHING in flat(said), (code, said)


def answers(w, does):  # noqa: F811
    """Claude Code's stand-in: its install, then `does`; an uninstall is as ever."""
    stand_in_claude(w.top / "bin", "#!/usr/bin/env python3\nimport os, sys\n" + LIST + f"""
open({str(w.log)!r}, 'a').write(' '.join(sys.argv[1:]) + ';')
as_claude_code_does()
if sys.argv[2:3] == ["install"]:
    home = {str(w.pb)!r}
    {does}
""")


def refuse(monkeypatch, end):
    """The system refuses the write of the file whose path ends so."""
    for name in ("write_atomic", "write_new"):                # P393: config.json is made by the second
        def write(path, *a, real=getattr(leave, name), **k):
            if str(path).replace(os.sep, "/").endswith(end):
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return real(path, *a, **k)
        monkeypatch.setattr(leave, name, write)


def broken_after(monkeypatch, change):
    """`change` is made by another program while the plan waits for the person's Enter."""
    monkeypatch.setattr(cli, "_own_eyes", lambda *a: change() and None)


def claude_fails(w, m):  # noqa: F811
    answers(w, "sys.stderr.write('no such plugin'), sys.exit(1)")


def folder_record(w, m):  # noqa: F811
    refuse(m, "/pitboard-folder.json")


def last_file(w, m):  # noqa: F811
    refuse(m, "/statusline.py" if os.name == "nt" else "/statusline.sh")


def folder_settings(w, m):  # noqa: F811
    refuse(m, "/lane/.claude/settings.local.json")


def home_record(w, m):  # noqa: F811
    real = S.note
    m.setattr(S, "note", lambda h, *a, **k: real(h, *a, **k) if "folder" not in k else refused(h))


def refused(at):
    raise PermissionError(errno.EACCES, "Permission denied", str(at))


def its_own_status_line(w, m):  # noqa: F811
    real = S.apply
    m.setattr(S, "apply", lambda items, **k: (real(items, **k), (w.lane / ".claude" / "settings.local.json").write_text(
        '{"env": {"X": "1"}, "statusLine": {"type": "command", "command": "echo theirs"}}'))[0])


def dot_claude_at_enter(w, m):  # noqa: F811
    broken_after(m, lambda: (w.lane / ".claude" / "settings.local.json").write_text("[]"))


def settings_at_enter(w, m):  # noqa: F811
    broken_after(m, lambda: w.settings.write_text("{ now"))


LATER = {"Claude Code's install fails": claude_fails, "the folder's record is refused": folder_record,
         "the last file of the home is refused": last_file, "the home's record is refused at the end": home_record,
         "the folder's settings are refused": folder_settings,
         "the folder got a status line of its own": its_own_status_line,
         "the folder's settings broke before Enter": dot_claude_at_enter,
         "the account's settings broke before Enter": settings_at_enter}
OWN = ("work/lane/.claude/settings.local.json", "user/.claude/settings.json")      # what the case itself changes


@pytest.mark.parametrize("home", ["no home", "a home with an ask", "a home of folders only", "an older home"])
@pytest.mark.parametrize("case", LATER)
def test_G18_1_P391_a_later_stop_takes_back_what_this_run_made_and_nothing_else(
        w, monkeypatch, case, home):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    if home == "a home with an ask":
        done("add", "--lane", "walk-one", "--title", "Merge it?", "--suggested", "Yes")
        (w.pb / "config.json").write_text('{"display_tz": "UTC"}')
        (w.pb / "state").chmod(0o750)
    elif home == "an older home":                             # its copy is replaced, and closed to others, by setup
        (w.pb / "bin").mkdir(parents=True)
        (w.pb / "bin" / "pitboard").write_text("#!/bin/sh\nexit 3\n")
        (w.pb / "bin" / "pitboard").chmod(0o775)
        (w.pb / "bin").chmod(0o775)
    elif home != "no home":
        w.pb.mkdir(0o750)
    before = whole(w, CLAUDES)
    LATER[case](w, monkeypatch)
    before = {**before, **{k: v for k, v in whole(w, CLAUDES).items() if k.startswith("bin")}}
    code, said = run("setup", "--folder", w.lane, "--apply")
    changed = [p for p in differs(before, whole(w, CLAUDES))]
    assert code in (2, 6), (code, said)
    theirs = [p.replace("/", os.sep) for p in OWN if "status line of its own" in case or "broke" in case]
    assert set(changed) <= set(theirs), (changed, said)
    assert not w.log.exists() or NOTHING not in flat(said), said    # Claude Code was started, and took its install back
    assert "[Errno" not in said and "Traceback" not in said, said
    if "broke" in case:
        assert NOTHING in flat(said) and not w.log.exists(), said
        return
    words, _ = told(said) or ([""], None)                     # the last thing printed: what stopped it, and one step
    assert len(words) == 1 and words[0].startswith("Pit Board's setup for ") and " was undone: " in words[0], said
    assert words[0].endswith("setup for that folder once more."), said
    assert (leave._short(str(w.lane / ".claude" / "settings.local.json")) if "of its own" in case else
            "Put right what stopped it" if "install fails" in case else "Put that right") in words[0], said
    assert ".tmp" not in said, said


@pytest.mark.parametrize("newer, why", [("", "is empty now"), (None, "is not there any more")])
def test_G18_1_P391_a_settings_file_lost_while_setup_ran_is_a_stop_with_a_step_that_works(
        w, monkeypatch, newer, why):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    local = w.lane / ".claude" / "settings.local.json"
    local.write_text('{"env": {"X": "1"}}')
    does = f"open({str(local)!r}, 'w').close()" if newer == "" else f"os.unlink({str(local)!r})"
    answers(w, does)
    code, said = run("setup", "--folder", w.lane, "--apply")
    words, _ = told(said) or ([""], None)
    assert code == 6 and why in said and words[0].endswith(S.PLAN_ANEW), (code, said)
    answers(w, "pass")
    code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 0 and "statusLine" in json.loads(local.read_text()), (code, said)


def test_G18_1_P391_the_systems_refusal_names_the_file_and_not_the_name_it_is_first_written_under(
        w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    real = leave.write_atomic

    def write(path, *a, **k):
        if str(path).endswith("setup-record.json"):
            refused(f"{path}.4711.tmp")
        return real(path, *a, **k)
    monkeypatch.setattr(leave, "write_atomic", write)
    code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 6 and f"Permission denied: {leave._short(str(w.pb / leave.SETUP_RECORD))}; undone" in said, said


def test_G18_1_P391_what_another_program_put_in_the_home_meanwhile_stays_and_is_named(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    answers(w, "open(os.path.join(home, 'lanes', 'other.jsonl'), 'w').write('theirs'); sys.exit(1)")
    before = whole(w, CLAUDES)
    code, said = run("setup", "--folder", w.lane, "--apply")
    new = differs(before, whole(w, CLAUDES))
    assert (w.pb / "lanes" / "other.jsonl").read_text() == "theirs" and code == 6, (code, said)
    names = {os.path.relpath(p, "user").replace(os.sep, "/") for p in new if p.startswith("user")}
    assert names == {".pitboard", ".pitboard/lanes", ".pitboard/lanes/other.jsonl", ".pitboard/setup-record.json"}, new
    assert json.loads((w.pb / "setup-record.json").read_text())["made_home"] is True      # so uninstall knows it
    assert "stays" in said and leave._short(str(w.pb)) in said and NOTHING not in flat(said), said


def test_G18_1_P391_a_home_another_setup_uses_by_then_is_left_whole(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    real = folder.leave.write_settings

    def write(path, *a, **k):                                 # another folder's setup recorded itself in the same home
        if str(path).endswith("settings.local.json"):
            rec = w.pb / "setup-record.json"
            rec.write_text(json.dumps(dict(json.loads(rec.read_text()), folders=["/work/other"])))
            refused(path)
        return real(path, *a, **k)
    monkeypatch.setattr(leave, "write_settings", write)
    code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 6 and folder._home_made(str(w.pb)), (code, said)
    assert "stays" in said and leave._short(str(w.pb)) in said and NOTHING not in flat(said), said


def test_G18_1_P391_a_folder_that_could_not_be_put_back_keeps_the_home_and_names_it(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    claude_fails(w, monkeypatch)
    monkeypatch.setattr(folder, "undo", lambda *a, **k: refused(w.lane / ".claude" / "settings.local.json"))
    code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 6 and "NOT undone" in flat(said) and w.pb.is_dir() and NOTHING not in flat(said), (code, said)
    assert "Pit Board's home, which this run wrote in, stays:" in flat(said) and leave._short(str(w.pb)) in said, said


def test_G18_1_P391_what_claude_codes_install_made_outside_the_folder_is_named(w, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    gi = leave.git_ignore()
    answers(w, f"os.makedirs({os.path.dirname(gi)!r}, exist_ok=True); open({gi!r}, 'w').write('x'); sys.exit(1)")
    code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 6 and os.path.exists(gi) and leave._short(gi) in said and NOTHING not in flat(said), (code, said)


@pytest.mark.parametrize("case", ["the first write is refused", "the settings broke at the second plan"])
@pytest.mark.parametrize("home", ["no home", "a home of folders only"])
def test_G18_1_P391_the_accounts_setup_says_nothing_changed_only_where_it_is_so(
        w, monkeypatch, case, home):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    if home != "no home":
        w.pb.mkdir(0o750)
    before = whole(w)
    if case.startswith("the first"):
        refuse(monkeypatch, "/config.json")
    else:                                                     # Windows plans once more when the home is made (P217)
        real, seen = S.plan_minimal, []

        def plan(*a, **k):
            seen.append(1)
            if len(seen) > 1:
                raise S.Stop(f"the settings file could not be read.\n{NOTHING}", tell=["one step"])
            return real(*a, **k) + [S.Item("status line speaker", str(w.pb / "x.cmd"), S.SPEAKER_LATER, name_only=True)]
        monkeypatch.setattr(S, "plan_minimal", plan)
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and NOTHING in flat(said) and "Traceback" not in said, (code, said)
    assert "tell the person 1 of 1: " in flat(said), said      # P20: its step, in the block
    assert not differs(before, whole(w)), (differs(before, whole(w)), said)


@pytest.mark.parametrize("home", ["no home", "a home of folders only"])
def test_G18_1_P391_control_a_setup_that_goes_through_keeps_what_it_made(w, home):  # noqa: F811
    if home != "no home":
        w.pb.mkdir()
    done("setup", "--folder", w.lane, "--apply")
    rec = json.loads((w.pb / "setup-record.json").read_text())
    assert rec["folders"] == [os.path.realpath(w.lane)] and rec.get("made_home", False) is (home == "no home")
    assert folder._home_made(str(w.pb)) and "statusline" in (w.lane / ".claude" / "settings.local.json").read_text()
