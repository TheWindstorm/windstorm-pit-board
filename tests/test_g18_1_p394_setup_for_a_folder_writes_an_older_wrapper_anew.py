"""P394 (G18.1): `setup --folder` writes this version's status line wrapper where another version's setup wrote the one
in Pit Board's home, and `pitboard version` names that step.

Seen 2026-12-23 on Linux: with Pit Board set up for one folder only, by 0.1.6, `version` said that the wrapper is
another version's and that setup for one folder does not write it anew, and named no step. Setup for a second folder,
and uninstall and setup of the same one, left it byte for byte, without a word; the same folder was refused.

A wrapper a person changed, or that is no wrapper of Pit Board's, is never written over by this road, and the
account's own settings are not touched. The wrappers are the released versions' own texts (P362's fixtures); each
world is a made home with a stand-in for Claude Code. Windows: setup for one folder stops there, as before (P180).
"""
import json
import os
import subprocess

import pytest

from conftest import shut
from pitboard import folder as F, oldwrapper, setup as S
from scratch import scratch_env
from test_g10_4_p362_an_older_setups_wrapper_is_said import World, text_of
from test_g18_1_folder import ls_of, run, world  # noqa: F401 - `world` is a fixture

NOT_THERE = pytest.mark.skipif(os.name == "nt", reason="setup for one folder stops on Windows: it counts no sessions")
OTHER = "status line wrapper: written by another version's setup"
STEP = "~/.pitboard/bin/pitboard setup --folder "


def flat(text):
    return " ".join(text.split())


@pytest.fixture
def old(world):                                               # noqa: F811
    """Pit Board set up for one folder, `lane`, with the wrapper that 0.1.6's setup wrote."""
    home, pb, lane = world
    run("setup", "--folder", str(lane), "--apply")
    assert ls_of(lane).exists() and oldwrapper.read(str(pb)) == "this"
    wrapper = pb / "statusline.sh"
    wrapper.write_bytes(text_of("0.1.6.sh", str(pb), "my-line").encode("utf-8"))
    account = (home / ".claude" / "settings.json").read_bytes()
    yield home, pb, lane, wrapper
    assert (home / ".claude" / "settings.json").read_bytes() == account      # never the account's own settings


def baks(pb):
    return sorted(pb.glob("statusline.sh.bak-*"))


def anew(pb, was, said):
    """This version's wrapper stands, the person's own line in it; the one before is a backup, and it is named."""
    assert oldwrapper.read(str(pb)) == "this" and oldwrapper._called((pb / "statusline.sh").read_text())[1] == "my-line"
    assert [b.read_bytes() for b in baks(pb)] == [was] and baks(pb)[0].name in said, said


@NOT_THERE
def test_G18_1_P394_the_step_version_names_writes_the_wrapper_anew_where_the_folder_is_set_up(old):
    home, pb, lane, wrapper = old
    was, local = wrapper.read_bytes(), ls_of(lane).read_bytes()
    said = run("version")[1]
    assert OTHER in said and STEP in said and str(lane) in said and "does not write it anew" not in said, said
    code, out, err = run("setup", "--folder", str(lane))       # the plan: one step, and nothing changes
    assert code == 0 and "already set up here" in out and "1. status line wrapper: " in out, (code, out, err)
    assert "2. " not in out and "Nothing changed." in out and wrapper.read_bytes() == was and not baks(pb), out
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    anew(pb, was, out + err)
    assert ls_of(lane).read_bytes() == local and OTHER not in run("version")[1], (code, out, err)
    code, out, err = run("setup", "--folder", str(lane), "--apply")          # nothing left to do: as before
    assert code == 2 and "already set up here" in err and len(baks(pb)) == 1, (code, out, err)


@NOT_THERE
@pytest.mark.parametrize("again", [False, True], ids=["another folder", "the same one, taken off first"])
def test_G18_1_P394_setup_for_a_folder_names_the_older_wrapper_in_its_plan_and_writes_it_anew(old, tmp_path, again):
    home, pb, lane, wrapper = old
    if again:
        F.undo(str(lane))
        work = lane
    else:
        work = tmp_path / "work" / "second"
        work.mkdir()
    assert wrapper.exists()
    was = wrapper.read_bytes()
    code, out, err = run("setup", "--folder", str(work))
    assert code == 0 and f"status line wrapper: {wrapper}" in out and "backup kept" in out, (code, out, err)
    assert wrapper.read_bytes() == was and not baks(pb)
    code, out, err = run("setup", "--folder", str(work), "--apply")
    anew(pb, was, out + err)
    assert "status line file" in flat(out + err) and ls_of(work).exists(), (code, out, err)     # P28: said before it


@NOT_THERE
@pytest.mark.parametrize("what, launcher", [
    ("changed by hand", "there"), ("not Pit Board's", "there"), ("a newer setup's", "there"),
    ("changed by hand", "gone"), ("not Pit Board's", "gone"), ("a newer setup's", "gone")])       # a home with no launcher copy is made anew
def test_G18_1_P394_a_wrapper_a_person_changed_or_a_newer_setups_is_never_written_over(old, tmp_path, what, launcher):
    home, pb, lane, wrapper = old
    second = tmp_path / "work" / "second"
    second.mkdir()
    if what == "a newer setup's":
        rec = json.loads((pb / "setup-record.json").read_text())
        (pb / "setup-record.json").write_text(json.dumps(dict(rec, version="99.0.0")))
        wrapper.write_text(oldwrapper.signed("#!/bin/sh\n# a later form\n"))
    else:
        wrapper.write_text(wrapper.read_text() + "# mine\n" if what == "changed by hand" else "#!/bin/sh\necho hello\n")
    mine = wrapper.read_bytes()
    if launcher == "gone":
        (pb / "bin" / "pitboard").unlink()
    else:
        assert STEP not in run("version")[1] and "for one folder does not write it anew" in run("version")[1]
    by_hand = "that file was changed by hand: yours, left as it is"
    assert (by_hand in run("setup", "--folder", str(second))[1]) is (what != "a newer setup's")     # named in the plan
    if launcher == "gone":                                    # P408: the home is made whole for that folder, but for it
        assert (by_hand in run("setup", "--folder", str(lane))[1]) is (what != "a newer setup's")
        rec = (pb / "setup-record.json").read_bytes()
        assert run("setup", "--folder", str(lane), "--apply")[0] == 0 and wrapper.read_bytes() == mine and not baks(pb)
        (pb / "bin" / "pitboard").unlink()
        (pb / "setup-record.json").write_bytes(rec)           # the newer setup's own: it says whose the wrapper is
    else:
        assert run("setup", "--folder", str(lane), "--apply")[0] == 2                     # refused, as before
    code, out, err = run("setup", "--folder", str(second), "--apply")
    assert ls_of(second).exists() and wrapper.read_bytes() == mine and not baks(pb), (code, out, err)
    assert (pb / "bin" / "pitboard").exists()


@NOT_THERE
def test_G18_1_P394_the_line_version_prints_works_as_it_is_pasted(tmp_path):
    """The whole of it by commands: the home's own launcher copy, in a shell, with this version in the plugin cache."""
    w, lane = World(tmp_path), tmp_path / "home" / "my work" / "it's a lane"
    lane.mkdir(parents=True)
    listed = w.home / ".claude" / "plugins" / "installed_plugins.json"
    d = json.loads(listed.read_text())
    entry = next(iter(d["plugins"].values()))[0]
    d["plugins"]["windstorm-pit-board@thewindstorm"] = [dict(entry, scope="local", projectPath=str(lane))]
    listed.write_text(json.dumps(d))                          # Claude Code's own install for that folder: kept
    w.settings.write_text(json.dumps({"enabledPlugins": {"windstorm-pit-board@thewindstorm": True}}))        # P412
    w.run("setup", "--folder", str(lane), "--apply")
    w.settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))   # a folder alone
    was = text_of("0.1.6.sh", str(w.pb)).encode("utf-8")
    w.wrapper.write_bytes(was)
    line = next(ln for ln in w.run("version").split("\n") if "setup --folder" in ln).strip()
    r = subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, cwd=str(tmp_path), timeout=120,
                       stdin=subprocess.DEVNULL, env=scratch_env({"HOME": str(w.home), "PATH": os.environ["PATH"]}))
    assert r.returncode == 0 and "written anew" in r.stdout, (line, r.stdout, r.stderr)
    assert w.wrapper.read_bytes() != was and [b.read_bytes() for b in baks(w.pb)] == [was]
    assert "status line wrapper" not in w.run("version")


@NOT_THERE
def test_G18_1_P394_taking_one_folder_off_leaves_the_wrapper_that_another_still_uses(old, tmp_path):
    home, pb, lane, wrapper = old
    second = tmp_path / "work" / "second"
    second.mkdir()
    run("setup", "--folder", str(second), "--apply")
    new = wrapper.read_bytes()
    run("uninstall", "--folder", str(second), "--apply")
    assert not ls_of(second).exists() and wrapper.read_bytes() == new and ls_of(lane).exists()


@NOT_THERE
def test_G18_1_P394_a_wrapper_that_cannot_be_written_stops_setup_and_the_folder_is_as_it_was(old, tmp_path, monkeypatch):
    home, pb, lane, wrapper = old
    was, second, real = wrapper.read_bytes(), tmp_path / "work" / "second", S.leave.write_atomic
    second.mkdir()

    def refused(path, *a, **k):
        if str(path) == str(wrapper):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **k)
    monkeypatch.setattr(S.leave, "write_atomic", refused)
    for work, said in ((second, "undone"), (lane, "Nothing changed.")):
        local = ls_of(work).read_bytes() if ls_of(work).exists() else None
        code, out, err = run("setup", "--folder", str(work), "--apply")
        assert code == 6 and said in err and "statusline.sh" in err, (code, out, err)
        assert wrapper.read_bytes() == was and not baks(pb), list(pb.iterdir())
        assert (ls_of(work).read_bytes() if ls_of(work).exists() else None) == local


def whole(top):
    """Each path under `top`, with its mode and its bytes; not the log of the stand-in for Claude Code."""
    return {str(p.relative_to(top)): (p.stat().st_mode, p.read_bytes() if p.is_file() else None)
            for p in sorted(top.rglob("*")) if p.name != "calls.log" and "__pycache__" not in p.parts
            and "plugins" not in p.parts}


@NOT_THERE
@pytest.mark.parametrize("which", ["another folder", "the same folder"])
@pytest.mark.parametrize("stops", ["the wrapper is refused", "the home's record is refused", "after the wrapper's write"])
def test_G18_1_P394_a_setup_that_stops_later_puts_the_older_wrapper_back(old, tmp_path, monkeypatch, which, stops):
    """P391 for this step: Pit Board's home is as it was, by names, modes and bytes, and no backup is left."""
    home, pb, lane, wrapper = old
    work = lane if which == "the same folder" else tmp_path / "work" / "second"
    work.mkdir(exist_ok=True)
    before, write, note, do = whole(tmp_path), S.leave.write_atomic, S.note, S.apply

    def refused(at):
        raise PermissionError(13, "Permission denied", str(at))
    if stops == "the wrapper is refused":
        monkeypatch.setattr(S.leave, "write_atomic",
                            lambda p, *a, **k: refused(p) if str(p) == str(wrapper) else write(p, *a, **k))
    elif stops == "the home's record is refused":
        monkeypatch.setattr(S, "note", lambda h, *a, **k: refused(h) if "folder" in k else note(h, *a, **k))
    else:
        def then(items, **k):
            do(items, **k)
            assert oldwrapper.read(str(pb)) == "this" and len(baks(pb)) == 1          # it was written, and then:
            refused(wrapper)
        monkeypatch.setattr(S, "apply", then)
    code, out, err = run("setup", "--folder", str(work), "--apply")
    after = whole(tmp_path)
    assert code == 6 and "written anew" not in out + err and "Traceback" not in err, (code, out, err)
    assert after == before, ({k for k in {**before, **after} if before.get(k) != after.get(k)}, err)
    assert ("; undone" if which == "another folder" else "Nothing changed.") in err, err


@NOT_THERE
def test_G18_1_P394_control_a_wrapper_nobody_changed_stops_nothing_where_the_launcher_copy_is_gone(old, tmp_path):
    """The person has another status line of their own since: the plan writes the wrapper with it, and so does setup."""
    home, pb, lane, wrapper = old
    second, account = tmp_path / "work" / "second", home / ".claude" / "settings.json"
    second.mkdir()
    was = account.read_bytes()
    run("setup", "--folder", str(lane), "--apply")            # this version's wrapper
    account.write_text('{"statusLine": {"type": "command", "command": "echo another"}}')
    (pb / "bin" / "pitboard").unlink()
    code, out, err = run("setup", "--folder", str(second), "--apply")
    account.write_bytes(was)
    assert code == 0 and oldwrapper._called(wrapper.read_text())[1] == "echo another", (code, out, err)


@NOT_THERE
@pytest.mark.parametrize("which", ["another folder", "the same folder"])
@pytest.mark.parametrize("since", ["changed by hand", "another program's file"])
def test_G18_1_P394_a_wrapper_changed_after_the_plan_was_read_is_not_written_over(old, tmp_path, monkeypatch, which,
                                                                                  since):
    """The change comes while Claude Code's own install runs, or, for a folder that is set up, just before the write.
    Setup stops, puts the folder back and says to run it once more; that run leaves the file and says so."""
    home, pb, lane, wrapper = old
    work = lane if which == "the same folder" else tmp_path / "work" / "second"
    work.mkdir(exist_ok=True)
    mine = wrapper.read_text() + "# mine\n" if since == "changed by hand" else "#!/bin/sh\necho hello\n"
    local = ls_of(work).read_bytes() if ls_of(work).exists() else None
    at = (F, "_claude") if work != lane else (S, "note")
    real = getattr(*at)
    with monkeypatch.context() as m:
        m.setattr(*at, lambda *a, **k: (wrapper.write_text(mine), real(*a, **k))[1])
        code, out, err = run("setup", "--folder", str(work), "--apply")
    said = flat(out + err)
    assert wrapper.read_text() == mine and not baks(pb), (code, said)
    assert code == 6 and "written anew" not in said and "changed since" in said, (code, said)
    assert "Run setup once more: its plan then reads that file as it is now." in said, said
    assert (ls_of(work).read_bytes() if ls_of(work).exists() else None) == local, said
    if work != lane:                                          # the step, taken
        assert run("setup", "--folder", str(work), "--apply")[0] == 0 and wrapper.read_text() == mine and not baks(pb)


@NOT_THERE
@pytest.mark.parametrize("which", ["another folder", "the same folder"])
@pytest.mark.parametrize("stop", ["the account's settings are no JSON", "the home cannot be written"])
def test_G18_1_P394_what_can_stop_the_wrappers_write_is_said_by_the_plan(old, tmp_path, stop, which):
    """P391: the plan and --apply refuse alike, before Pit Board's home is touched and before Claude Code is started."""
    home, pb, lane, wrapper = old
    work = lane if which == "the same folder" else tmp_path / "work" / "second"
    work.mkdir(exist_ok=True)
    account, log = home / ".claude" / "settings.json", tmp_path / "calls.log"
    text, calls = account.read_bytes(), log.read_bytes()
    if stop == "the home cannot be written":
        back = shut(pb, 0o555)
    else:
        account.write_text("{ mine")

        def back():
            account.write_bytes(text)
    before = whole(tmp_path)
    got = [run("setup", "--folder", str(work), *more) for more in ((), ("--apply",))]
    after = whole(tmp_path)
    back()
    assert after == before and log.read_bytes() == calls, got
    for code, out, err in got:
        assert code == 2 and "Nothing changed." in err and "tell the person 1 of 1: " in err, (code, out, err)
        assert ("no write permission in" if "home" in stop else "could not be read as JSON") in flat(err), err


@NOT_THERE
def test_G18_1_P394_with_every_recorded_folder_gone_version_says_when_it_is_written(old):
    home, pb, lane, wrapper = old
    lane.rename(lane.parent / "moved")
    said = run("version")[1]
    assert OTHER in said and STEP not in said and "the next setup for one folder writes this version's" in said, said
