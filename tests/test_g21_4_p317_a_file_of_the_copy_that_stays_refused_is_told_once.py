"""P317 (G21.4): a file of the stable copy that a session start cannot replace is named to the person once, with the
one step that ends it, and is not tried again without a word at every session start.

Read 2026-12-17: each start staged the new copy, started it, was refused, and wrote a line to the hook log only."""
import json
import os
import stat
import sys
import time

import pytest

from pitboard import cli, hooks as H, launch, stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import DONE, NOT_ROOT, OLD_LEAVE, READ_ONLY_RELS, V, world  # noqa: F401

SAY = "Tell the operator this once"


class Starts:
    """Session starts through the hook itself, on this made home; the refresh told where the made version folder is."""
    def __init__(self, w, monkeypatch):
        self.w, self.n, real = w, 0, SC.refresh
        monkeypatch.setattr(SC, "refresh", lambda home, cfg, **k: real(home, cfg, root=str(w.ver), claude_dir=str(w.claude), **k))
        monkeypatch.setattr(H, "no_person_in_it", lambda *a, **k: None)
        self.pb = w.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n")

    def __call__(self):
        """(what the session is told of the copy, the hook log's new lines of it, whether the new launcher was run)"""
        self.n += 1
        log, ran = self.pb / "logs" / "pitboard.log", len(self.w.started)
        had = log.read_text(encoding="utf-8") if log.exists() else ""
        out = H.handle("session-start", json.dumps({"session_id": f"s{self.n}", "source": "startup", "cwd": str(self.w.home)}))
        text = out["hookSpecificOutput"]["additionalContext"]
        assert "Pit Board" in text, text                                    # the control: the reminder came
        new = [ln.rsplit(" v=", 1)[0] for ln in log.read_text(encoding="utf-8")[len(had):].splitlines() if "stable launcher" in ln]
        return [ln for ln in text.splitlines() if "own copy of its command" in ln], new, len(self.w.started) > ran, text


def shut(w, path):
    """A real refusal that lasts: Windows' read-only mark on the file; elsewhere the file's folder closed for writing."""
    if os.name == "nt":
        w.close(path, stat.S_IREAD)
        return f'"{path}"' if " " in str(path) else str(path), "attrib"
    w.close(path.parent, 0o555)
    return str(path.parent).replace(str(w.home), "~", 1), "chmod u+w"


@NOT_ROOT
@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G21_4_P317_a_file_that_stays_refused_is_told_once_with_its_step_and_not_tried_again_in_silence(world, monkeypatch, rel):  # noqa: F811
    start = Starts(world, monkeypatch)
    pb, before = start.pb, {r: (start.pb / r).read_bytes() for r in READ_ONLY_RELS}
    where, step = shut(world, pb / rel)
    told, logged, ran, text = start()
    first = "pitboard/leave.py" if os.name != "nt" and rel != "bin/pitboard" else rel     # a folder closes both its files
    assert len(told) == 1 and SAY in told[0] and os.path.basename(first) in told[0], text
    assert step in text and where in text, text
    assert len(logged) == 1 and "left the copy as it was" in logged[0] and "could not be replaced" in logged[0], logged
    for _ in range(3):                                                      # it stays so: said, so not again and not tried
        told, logged, ran, text = start()
        assert (told, logged, ran) == ([], [], False), (told, logged, ran)
    assert {r: (pb / r).read_bytes() for r in READ_ONLY_RELS} == before
    world.reopen()                                                          # the person's step
    told, logged, ran, text = start()
    assert told == [] and len(logged) == 1 and logged[0].endswith(DONE.format("0.1.5")), logged
    assert {r: (pb / r).read_bytes() for r in READ_ONLY_RELS} == {r: (world.ver / r).read_bytes() for r in READ_ONLY_RELS}
    assert os.listdir(pb / "update" / "generation-shown") == []             # nothing remembered of what is over


def test_G21_4_P317_a_refusal_with_no_cause_to_be_seen_is_tried_again_and_told_when_it_stays(world, monkeypatch):  # noqa: F811
    """A program that holds the file for a moment is no news; one that still does after ten minutes is told, once."""
    start, real = Starts(world, monkeypatch), os.replace
    leave = str(start.pb / "pitboard" / "leave.py")

    def replace(src, dst, *a, **k):
        if str(dst) == leave:
            raise PermissionError(13, "in use (a stand-in for a file another program holds open)", str(dst))
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", replace)
    for _ in range(2):                                                      # two windows opened together: not "it stays"
        told, logged, ran, text = start()
        assert told == [] and ran and len(logged) == 1 and logged[0].endswith("the next session start tries again"), logged
    shown = start.pb / "update" / "generation-shown"
    for n in os.listdir(shown):
        os.utime(shown / n, (time.time() - 3600,) * 2)
    told, logged, ran, text = start()
    assert len(told) == 1 and "leave.py" in told[0] and SAY in told[0] and ran and len(logged) == 1, text
    told, logged, ran, text = start()
    assert told == [] and ran and len(logged) == 1, (told, logged)          # told: still tried, and the log says so
    monkeypatch.setattr(os, "replace", real)
    told, logged, ran, text = start()
    assert told == [] and logged[0].endswith(DONE.format("0.1.5")) and os.listdir(shown) == []


@NOT_ROOT
def test_G21_4_P317_version_never_says_the_next_start_refreshes_a_copy_it_cannot(world, monkeypatch):  # noqa: F811
    start = Starts(world, monkeypatch)
    shut(world, start.pb / "bin" / "pitboard")
    assert "launcher copy from 0.1.5; the next session start refreshes it" in cli.cmd_version(None).message   # the control
    start()
    said = cli.cmd_version(None).message.split("\n")
    assert "launcher copy from 0.1.5; no start can replace bin/pitboard" in said, said
    world.reopen()
    assert "launcher copy from 0.1.5; the next session start refreshes it" in cli.cmd_version(None).message


@NOT_ROOT
def test_G21_4_P317_what_is_remembered_is_a_name_every_release_takes_as_its_own(world, monkeypatch):  # noqa: F811
    """An uninstall of this release, or of an earlier one, still finds nothing foreign in the home."""
    from pitboard import leave
    start = Starts(world, monkeypatch)
    shut(world, start.pb / "bin" / "pitboard")
    start()
    names = os.listdir(start.pb / "update" / "generation-shown")
    assert names and all(leave.OWN_NAMES["update/generation-shown"].fullmatch(n)
                         and launch.OWN_IN["update/generation-shown"].fullmatch(n) for n in names), names
    assert [n for n in leave.foreign(str(start.pb)) if "generation-shown" in n] == []


@pytest.mark.parametrize("system", ["win32", "linux"])
def test_G21_4_P317_a_refusal_whose_cause_is_not_seen_names_no_cause_as_the_fact(monkeypatch, system):
    """P288: Windows refuses with one error where a program holds the file and where a permission is missing. So the step
    names both there, as P372's does, and elsewhere, where an open file refuses nothing, never a program."""
    monkeypatch.setattr(sys, "platform", system)
    said = SC._words(os.path.join("x", "launch.py"), "0.1.8", "0.1.6", "stays", "PermissionError", True)
    step = said.split("with the step that ends it: ", 1)[1]
    assert "the program that has it open" not in said and "as the system still refuses it (PermissionError)." in said, said
    assert step.startswith("close any program that has that file open, or restart" if system == "win32" else "restart"), said
    assert "restart the computer, or give your account permission to replace that file, then start a new session." in step
