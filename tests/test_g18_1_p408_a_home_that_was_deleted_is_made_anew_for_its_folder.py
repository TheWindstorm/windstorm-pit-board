"""P408 (G18.1): Pit Board's home was deleted, and a folder is still set up for it: setup for that folder makes the home
anew, and nothing names a step that is not there. `pitboard version` says of a launcher copy from before 0.1.5 that it
is older, never the name of an error.

Seen 2026-12-23 on Linux by whole commands, in 0.1.7's code and in 0.1.8's: with ~/.pitboard deleted, `setup --folder`
for the folder was refused with "already set up here. Undo it first." and no line to type, and `version` said "no
launcher copy in this home" and no more. Right after an update from 0.1.4, until the next session began, `version` ended
with "status line runs: unknown (AttributeError)"."""
import os
import shutil
import subprocess

import pytest

from pitboard import folder as F, leave, oldwrapper
from scratch import scratch_env
from test_g18_1_folder import ls_of, run, world  # noqa: F401
from test_g18_1_p394_setup_for_a_folder_writes_an_older_wrapper_anew import NOT_THERE, flat
from test_g21_4_p252_what_the_status_line_runs import last_line, world as cached  # noqa: F401


@NOT_THERE
@pytest.mark.parametrize("gone", ["the whole home", "the launcher copy alone"])
def test_G18_1_P408_setup_for_a_folder_that_is_set_up_makes_a_deleted_home_anew(world, gone):  # noqa: F811
    home, pb, lane = world
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    local, wrapper = ls_of(lane).read_bytes(), (pb / "statusline.sh").read_bytes()
    if gone == "the whole home":
        shutil.rmtree(pb)
        assert "no launcher copy (not set up or deleted): pitboard setup --minimal or --folder DIR" in run("version")[1]
    else:
        (pb / "bin" / "pitboard").unlink()
    left = sorted(p.name for p in pb.iterdir()) if pb.exists() else None
    code, out, err = run("setup", "--folder", str(lane))                    # the plan: one step, and nothing changes
    assert code == 0 and "One step is left:" in out and f"1. Pit Board home: {pb}" in out, (code, out, err)
    assert "older setup" not in out and "Nothing changed." in out, out
    assert (sorted(p.name for p in pb.iterdir()) if pb.exists() else None) == left
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    said = flat(out + err)
    assert code == 0 and f"made the Pit Board home {pb}" in said and "Pit Board's own files go in" in said, (code, said)
    assert "older setup" not in said and "written anew" not in said and "was on in" not in said, said
    assert F._home_made(str(pb)) and oldwrapper.read(str(pb)) == "this" and ls_of(lane).read_bytes() == local, said
    assert (pb / "statusline.sh").read_bytes() == wrapper and str(lane) in (pb / "setup-record.json").read_text()
    code, out, err = run("uninstall", "--folder", str(lane), "--apply")     # and the way back works
    assert code == 0 and not (lane / ".claude" / F.RECORD).exists(), (code, out, err)


@NOT_THERE
def test_G18_1_P408_a_stop_while_the_home_is_made_anew_takes_it_away_again(world, monkeypatch):  # noqa: F811
    home, pb, lane = world
    run("setup", "--folder", str(lane), "--apply")
    local = ls_of(lane).read_bytes()
    shutil.rmtree(pb)
    real = leave.write_atomic

    def write(path, *a, **k):
        if str(path).endswith("statusline.sh"):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(leave, "write_atomic", write)
        code, out, err = run("setup", "--folder", str(lane), "--apply")
    assert code == 6 and not pb.exists() and "tell the person 1 of 1: " in err, (code, out, err)
    assert "Nothing changed." in err and ls_of(lane).read_bytes() == local, err


@NOT_THERE
def test_G18_1_P408_where_nothing_is_left_to_do_the_refusal_gives_the_line_that_undoes_it(world):  # noqa: F811
    home, pb, lane = world
    run("setup", "--folder", str(lane), "--apply")
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    line = err.rstrip("\n").split("\n")[-1].strip()
    assert code == 2 and "already set up here" in err and "Undo it first" in err, err
    assert line.startswith("~/.pitboard/bin/pitboard uninstall --folder ") and line.endswith(" --apply"), err
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"]})
    subprocess.run(["/bin/sh", "-c", line], env=env, timeout=60)
    assert not (lane / ".claude" / F.RECORD).exists()


def test_G18_1_P408_version_says_that_a_launcher_copy_from_before_0_1_5_is_older(cached):  # noqa: F811
    """0.1.4's copy has neither keep_named() nor load()."""
    home, pb, ver = cached
    copy = pb / "pitboard" / "launch.py"
    text = copy.read_text(encoding="utf-8")
    assert "def keep_named(" in text and "def load(" in text
    copy.write_text(text.replace("def load(", "def _load(").replace("def keep_named(", "def _keep("), encoding="utf-8")
    assert last_line() == "status line runs: not known: the launcher copy is older than this version"
