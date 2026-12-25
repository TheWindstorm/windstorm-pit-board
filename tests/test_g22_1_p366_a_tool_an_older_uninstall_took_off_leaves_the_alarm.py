"""P366 (G22.1): a tool that was taken off by an uninstall that does not know the alarm leaves the alarm all the same.

Seen 2026-12-22 in a made home on Linux: set up with 0.1.6, updated, setup run again (so the alarm joined), then
`uninstall --apply` typed in a session opened before the update. That session runs 0.1.6's uninstall, which was made
before the alarm: Pit Board went, and the alarm, its timer and its line in the terminal's file stayed, and said "Could
not be read: what Pit Board asks of you". 0.1.6 cannot be changed, so the alarm's own run looks for it.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import alarm, cli, store
from test_g22_1_p340_the_alarm_tells_what_waits import ROOT, change, home, own  # noqa: F401  (fixtures)


def joined(own):
    """Pit Board's own join, with its two program files in place; the answer to the alarm comes from this checkout."""
    h = store.home()
    for name in ("pitboard/launch.py", "bin/pitboard"):
        p = os.path.join(h, *name.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").close()
    cli.alarm_join()
    p = alarm.here("tools", "pit-board.json")
    argv = alarm.load(p)["asks"]
    change(p, asks=argv[:2] + [os.path.join(ROOT, "pitboard", "launch.py")] + argv[3:])
    return h, [p for p, _ in alarm.timer_files()]


def old_uninstall(h, asks_too=False):
    """What 0.1.6's uninstall takes: its program files, and with the longer line the whole home. The plain one keeps
    the asks."""
    os.makedirs(os.path.join(h, "lanes"), exist_ok=True)
    if asks_too:
        shutil.rmtree(h)
        return
    for name in ("pitboard", "bin"):
        shutil.rmtree(os.path.join(h, name))


@pytest.mark.parametrize("asks_too", [False, True], ids=["the asks kept", "the asks deleted too"])
def test_G22_1_P366_the_alarm_goes_with_a_tool_an_older_uninstall_took_off(own, asks_too):
    h, files = joined(own)
    assert alarm.main(["run"]) == 0 and os.path.isdir(alarm.here()), "it left while its tool was there"
    says = alarm.login_file()[0]
    assert all(os.path.exists(f) for f in files) and alarm.MARK in open(says, encoding="utf-8").read()
    old_uninstall(h, asks_too)
    assert alarm.main(["run"]) == 0
    assert not os.path.exists(alarm.here()) and not any(os.path.exists(f) for f in files)
    assert not os.path.exists(says) or alarm.MARK not in open(says, encoding="utf-8").read()
    assert not os.path.exists(alarm.base()) and own.notices == []


def test_G22_1_P366_another_tool_keeps_the_alarm(own):
    h, files = joined(own)
    alarm.join("mirror", "1.0.0")
    old_uninstall(h)
    assert alarm.main(["run"]) == 0
    assert list(alarm.tools()[0]) == ["mirror"] and all(os.path.exists(f) for f in files)
    assert json.load(open(alarm.here("waiting.json"), encoding="utf-8"))["unread"] == 0


@pytest.mark.parametrize("why", ["one of the two files is there", "a folder on a drive that is not there",
                                 "a file that could not be looked at", "a tool that named no files"])
def test_G22_1_P366_what_is_not_surely_gone_is_said_as_not_read_and_nothing_leaves(own, monkeypatch, tmp_path, why):
    if why.startswith("a folder on a drive"):
        monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "drive" / "pb"))
    h, files = joined(own)
    p = alarm.here("tools", "pit-board.json")
    change(p, asks=[sys.executable, "-I", os.path.join(h, "pitboard", "launch.py"), "alarm", "--waits"])
    if why.startswith("one of"):
        shutil.rmtree(os.path.join(h, "pitboard"))
    else:
        old_uninstall(h, asks_too=why.startswith("a folder on a drive"))
    if why.startswith("a file that"):
        real = os.lstat

        def refused(path, *a, **k):
            if str(path).startswith(h):
                raise PermissionError(13, "Permission denied", str(path))
            return real(path, *a, **k)
        monkeypatch.setattr(alarm.os, "lstat", refused)
    if why.startswith("a tool that"):
        one = alarm.load(p)
        alarm.save(p, {k: v for k, v in one.items() if k not in ("files", "folder")})
    assert alarm.main(["run"]) == 0
    assert os.path.exists(p) and all(os.path.exists(f) for f in files)
    assert json.load(open(alarm.here("waiting.json"), encoding="utf-8"))["unread"] == 1


def link(at, to):
    """A folder's link as a person makes one: on Windows a junction, which needs no right of its own."""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)
    else:
        os.symlink(str(to), str(at))


@pytest.mark.parametrize("home_is", ["a link to a drive that is away", "an empty mount point, its drive away",
                                     "a link to a drive that is there"])
def test_G22_1_P366_a_home_on_a_drive_that_is_away_is_never_taken_for_an_uninstall(own, tmp_path, home_is):
    """Pit Board is back when the drive is. With the drive there and Pit Board truly taken off, the alarm goes."""
    drive, away = tmp_path / "drive", tmp_path / "away"
    drive.mkdir()
    at = os.path.join(str(own), ".pitboard")
    if home_is.startswith("a link"):
        link(at, drive)
    h, files = joined(own)
    (drive if home_is.startswith("a link") else own / ".pitboard").joinpath("lanes").mkdir()
    p = alarm.here("tools", "pit-board.json")
    change(p, asks=[sys.executable, "-I", os.path.join(h, "pitboard", "launch.py"), "alarm", "--waits"])
    if home_is.endswith("is there"):
        old_uninstall(h)
        assert alarm.main(["run"]) == 0 and not os.path.exists(alarm.here())
        return
    if home_is.startswith("a link"):
        drive.rename(away)
    else:
        (own / ".pitboard").rename(away)
        (own / ".pitboard").mkdir()
    assert alarm.main(["run"]) == 0
    assert os.path.exists(p) and all(os.path.exists(f) for f in files), "the alarm went while the drive was away"
    assert json.load(open(alarm.here("waiting.json"), encoding="utf-8"))["unread"] == 1


def test_G22_1_P366_on_a_mac_the_agent_that_runs_it_is_taken_out_last(own, monkeypatch):
    """launchd ends the program when its agent is taken out, so all else is done before that call."""
    monkeypatch.setattr(alarm, "MAC", True)
    monkeypatch.setattr(alarm, "WINDOWS", False)
    monkeypatch.setattr(alarm.os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(alarm, "timer_on", lambda: (True, "every 20 minutes"))
    h, files = joined(own)
    for f in files:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, "w").close()
    seen = []

    def agent(*first):
        seen.append((first, os.path.exists(alarm.here()), [f for f in files if os.path.exists(f)]))
        return "off", ""
    monkeypatch.setattr(alarm, "_agent", agent)
    old_uninstall(h)
    assert alarm.main(["run"]) == 0
    assert seen == [(("bootout", f"gui/501/{alarm.LABEL}"), False, [])]
