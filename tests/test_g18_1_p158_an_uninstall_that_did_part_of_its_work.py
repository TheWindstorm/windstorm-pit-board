"""P158 (G18.1): an uninstall of one folder whose Claude Code half did not finish (exit 11) does not say it is off.

Seen on a stock guest: the folder's settings file was made a link, Claude Code's own uninstall refused to write through
it, Pit Board put the file back and printed "Pit Board is off in" and a line to restart, while Claude Code's list still
held the plugin. What holds now: on every road that ends 11 neither line is printed, and one numbered line for the
person says what was done, what failed, what that may leave and the one next step.
"""
import json
import os
import subprocess

import pytest

from pitboard import leave as L
import winform as W
from conftest import NO_CLAUDE_PATH, stand_in_claude
from test_g18_1_folder import PLUGIN, STAND_IN, ls_of, run, world  # noqa: F401 (the fixture)

KEEPS = "import sys; print('done'); sys.exit(0)"           # a claude that ends 0 and changes nothing


STARTS = "claude.cmd" if os.name == "nt" else "claude"     # the stand-in's file that a shell starts (stand_in_claude)


def folder_step(lane, road=None):
    """P216: on Windows the folder's step is pushd, then claude's uninstall, one chained line in each shell (the
    rule written on its own in winform.py); on Linux and macOS cd DIR && claude ... as before. P169: where Claude Code
    is pointed at another config folder, each shell runs it without CLAUDE_CONFIG_DIR and the window keeps its own."""
    cmds = [["pushd", str(lane)], ["claude", "plugin", "uninstall", PLUGIN, "--scope", "local"]]
    return W.said_without(cmds, "CLAUDE_CONFIG_DIR") if road == "another config folder" else W.said(cmds)


def whole_step(lane, pb, road=None):
    """On Windows the whole uninstall's step: the folder's, then the home's own uninstall, in the same one line."""
    cmds = [["pushd", str(lane)], ["claude", "plugin", "uninstall", PLUGIN, "--scope", "local"],
            W.own_argv(pb, "uninstall", "--apply")]
    return W.said_without(cmds, "CLAUDE_CONFIG_DIR") if road == "another config folder" else W.said(cmds)


def flat(t):
    return " ".join(t.split())


def set_up(lane):
    rc, _, err = run("setup", "--folder", str(lane), "--apply")
    assert rc == 0, err


def refuses(world, monkeypatch, tmp_path):
    monkeypatch.setenv("STAND_IN_FAIL", "1")


def keeps_its_row(world, monkeypatch, tmp_path):           # P105
    stand_in_claude(tmp_path / "bin", "#!/usr/bin/env python3\n" + KEEPS + "\n")


def not_on_the_path(world, monkeypatch, tmp_path):         # P58, at an install place of its own
    exe = world[0] / ".local" / "bin" / STARTS
    exe.parent.mkdir(parents=True)
    (tmp_path / "bin" / STARTS).rename(exe)
    keep = [d for d in os.environ["PATH"].split(os.pathsep)
            if not any(os.path.exists(os.path.join(d, n)) for n in ("claude", "claude.exe", "claude.cmd"))]
    monkeypatch.setenv("PATH", os.pathsep.join(keep))


def under_another_config(world, monkeypatch, tmp_path):
    monkeypatch.setattr(L, "other_config", lambda: "/other/config")


ROADS = {"refuses": (refuses, "uninstall of the plugin ended with an error"),
         "keeps its row": (keeps_its_row, "ended, and we could not see it leave the list"),
         "not on the PATH": (not_on_the_path, "was not run: claude was not found"),
         "another config folder": (under_another_config, "Claude Code's own uninstall of the plugin was not run")}


@pytest.mark.parametrize("road", sorted(ROADS))
def test_G18_1_P158_exit_11_says_what_was_done_what_failed_and_one_next_step_and_never_off(
        world, monkeypatch, tmp_path, road):
    home, pb, lane = world
    (lane / ".claude").mkdir()
    ls_of(lane).write_text('{"model": "y"}\n')
    set_up(lane)
    spoil, failed = ROADS[road]
    spoil(world, monkeypatch, tmp_path)
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    said = flat(out + err)
    assert rc == L.INCOMPLETE, said
    assert ls_of(lane).read_text() == '{"model": "y"}\n', "Pit Board's half is done"
    assert "Pit Board is off in" not in said and "Restart or resume the session" not in said, said
    assert f"Its asks stay in {pb}." in said
    at = said.index("tell the person 1 of 1: Pit Board's uninstall for")
    block = said[at:]
    assert "did part of its work. Done: that folder's settings file: " in block and failed in block
    assert "the plugin may still be in Claude Code's list, and a new session in that folder may load it; we have not " \
           "seen one." in block
    assert block.count("One next step") == 1
    text = out if not err.strip() else out + err
    step = text.rstrip().splitlines()[-1]
    if os.name == "nt":
        assert W.ends_with_step(text, folder_step(lane, road)), text
    else:
        assert f"plugin uninstall {PLUGIN} --scope local" in step and step.startswith("    cd "), step


def test_G18_1_P158_the_whole_uninstall_says_the_same_where_claude_is_at_an_install_place(world, monkeypatch, tmp_path):
    """P58's own line, with the path claude was found at, is the one step; the folder is never said to be off.
    P247 (2026-12-09): the step is one command, Pit Board's own, told which claude; typed as printed it finishes."""
    home, pb, lane = world
    set_up(lane)
    not_on_the_path(world, monkeypatch, tmp_path)
    rc, out, err = run("uninstall", "--apply")
    said = flat(out + err)
    assert rc == L.INCOMPLETE and f"Pit Board is off in {lane}." not in said, said
    assert "tell the person 1 of 1: Pit Board's uninstall for" in said and said.count("One next step") == 1, said
    if os.name == "nt":                                      # P184: every path whole; P216: each shell's own line
        step = W.said([W.own_argv(pb, "uninstall", "--apply", "--claude", home / ".local" / "bin" / STARTS)])
        assert W.ends_with_step(out + err, step) and "&&" not in step, said
    else:
        step = (out + err).rstrip().splitlines()[-1]
        assert step.endswith(" uninstall --apply --claude ~/.local/bin/claude") and "&&" not in step, step
        assert not step.strip().startswith("cd ") and step.count("uninstall --apply") == 1, step
    (tmp_path / "calls.log").write_text("")
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)               # a person's terminal: the system's tools, no claude on it
    r = typed(step, home, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"plugin uninstall {PLUGIN} --scope local" in (tmp_path / "calls.log").read_text(), r.stdout + r.stderr
    assert not (pb / "bin" / "pitboard").exists(), "Pit Board's own files are gone"


def typed(step, home, tmp_path):
    """The line as a person types it, by /bin/sh, with the stand-in claude on the PATH. On Windows the step's line for
    Command Prompt, by Command Prompt: the stand-in there is a claude.cmd, which Git Bash does not find as `claude`."""
    env = {"HOME": str(home), "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
           "STAND_IN_LOG": str(tmp_path / "calls.log")}
    if os.name == "nt":
        lines = step.split("\n")
        at = [i for i, ln in enumerate(lines) if ln in (W.BOTH_LABEL, W.CMD_LABEL)]
        assert len(at) == 1, step
        env = {**{k: v for k, v in os.environ.items() if k not in ("STAND_IN_FAIL", "CLAUDE_CODE_SESSION_ID")}, **env}
        return subprocess.run(f'"{os.environ["COMSPEC"]}" /d /s /c "{lines[at[0] + 1]}"', capture_output=True,
                              text=True, errors="replace", timeout=60, cwd=str(home), env=env)
    return subprocess.run(["/bin/sh", "-c", step.strip()], capture_output=True, text=True, timeout=60, cwd=str(home),
                          env=env)


@pytest.mark.parametrize("road", ["refuses", "another config folder", "keeps its row"])
def test_G18_1_P158_the_whole_uninstalls_line_ends_with_the_uninstall_again_and_both_halves_run(
        world, monkeypatch, tmp_path, road):
    home, pb, lane = world
    set_up(lane)
    ROADS[road][0](world, monkeypatch, tmp_path)
    rc, out, err = run("uninstall", "--apply")
    assert rc == L.INCOMPLETE and (pb / "bin" / "pitboard").exists(), out
    if os.name == "nt":
        step = whole_step(lane, pb, road)
        assert W.ends_with_step(out + err, step), out + err
    else:
        step = (out + err).rstrip().splitlines()[-1]
        again = f" && {L._short(str(pb))}/bin/pitboard uninstall --apply"
        assert step.startswith("    cd ") and step.endswith(again), step
    stand_in_claude(tmp_path / "bin", STAND_IN)
    (tmp_path / "calls.log").write_text("")
    r = typed(step, home, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"plugin uninstall {PLUGIN} --scope local" in (tmp_path / "calls.log").read_text()
    assert not (pb / "bin" / "pitboard").exists(), "the second half ran: Pit Board's own files are gone"


def test_G18_1_P158_the_second_half_of_the_whole_uninstalls_line_waits_for_the_first(world, monkeypatch, tmp_path):
    home, pb, lane = world
    set_up(lane)
    refuses(world, monkeypatch, tmp_path)
    text = "".join(run("uninstall", "--apply")[1:])
    step = whole_step(lane, pb) if os.name == "nt" else text.rstrip().splitlines()[-1]
    assert os.name != "nt" or W.ends_with_step(text, step), text
    stand_in_claude(tmp_path / "bin", "#!/usr/bin/env python3\nprint('it ran'); raise SystemExit(1)\n")
    r = typed(step, home, tmp_path)
    assert r.returncode != 0 and "it ran" in r.stdout and (pb / "bin" / "pitboard").exists(), (r.stdout, r.stderr)
    assert "census:" not in r.stdout, "the second half ran though the first had failed: " + r.stdout


def test_G18_1_P158_with_no_copy_left_that_runs_the_uninstall_once_more_is_said_in_words(world, monkeypatch, tmp_path):
    home, pb, lane = world
    set_up(lane)
    refuses(world, monkeypatch, tmp_path)
    (pb / "bin" / "pitboard").unlink()
    rc, out, err = run("uninstall", "--apply")
    said = flat(out + err)
    step = (out + err).rstrip().splitlines()[-1]
    assert rc == L.INCOMPLETE and step.endswith("--scope local"), said
    assert "After it, run Pit Board's uninstall once more." in said, said


def test_G18_1_P158_the_folder_road_keeps_the_one_line_alone(world, monkeypatch, tmp_path):
    home, pb, lane = world
    set_up(lane)
    refuses(world, monkeypatch, tmp_path)
    text = "".join(run("uninstall", "--folder", str(lane), "--apply")[1:])
    step = text.rstrip().splitlines()[-1]
    assert "once more" not in flat(text), text
    if os.name == "nt":
        assert W.ends_with_step(text, folder_step(lane)), text
    else:
        assert step.strip() == f"cd {L._shell(str(lane))} && claude plugin uninstall {PLUGIN} --scope local", step


@pytest.mark.parametrize("why", ["it is on the PATH after all", "a place could not be looked at"])
def test_G18_1_P158_where_claude_may_still_be_here_the_block_carries_the_kept_rows_own_step(
        world, monkeypatch, tmp_path, why):
    """P58's middle answer: the kept row names a step, so the block never says that there is none."""
    home, pb, lane = world
    set_up(lane)
    not_on_the_path(world, monkeypatch, tmp_path)
    exe = home / ".local" / "bin" / STARTS
    if why == "a place could not be looked at":
        monkeypatch.setattr(L, "claude_place", lambda: (None, "a place could not be looked at"))
    else:                                        # claude did not run, and its folder is on the PATH
        monkeypatch.setattr(L, "claude_path", lambda: None)
        monkeypatch.setenv("PATH", f"{exe.parent}{os.pathsep}{os.environ['PATH']}")
    rc, out, err = run("uninstall", "--apply")
    said = flat(out + err)
    assert rc == L.INCOMPLETE and "The claude command was not found on the PATH" in said, said
    assert "We know no step of ours" not in said, said
    assert "One next step, if Claude Code is still on this account: put its claude command on the PATH, then run:" in said, said
    if os.name == "nt":
        assert W.ends_with_step(out + err, W.said([W.own_argv(pb, "uninstall", "--apply")])), said
    else:
        assert (out + err).rstrip().splitlines()[-1].strip() == f"{L._short(str(pb))}/bin/pitboard uninstall --apply"


def test_G18_1_P158_with_two_folders_left_next_is_the_last_line_printed(world, monkeypatch, tmp_path):
    home, pb, lane = world
    other = lane.parent / "other"
    other.mkdir()
    set_up(lane)
    set_up(other)
    refuses(world, monkeypatch, tmp_path)
    rc, out, _ = run("uninstall", "--apply", "--json")
    got = json.loads(out)["data"]
    lefts = [t for t in got["tell"] if "did part of its work" in t]            # each item is one text (P28)
    # the step is the last item's own: its text ends with it, read as text, not as JSON (which doubles a backslash)
    assert len(lefts) == 2 and lefts[1].endswith("\n" + got["next"]) and got["next"] not in lefts[0], got


def test_G18_1_P158_the_line_is_in_the_json_as_next(world, monkeypatch, tmp_path):
    home, pb, lane = world
    set_up(lane)
    refuses(world, monkeypatch, tmp_path)
    rc, out, _ = run("uninstall", "--folder", str(lane), "--apply", "--json")
    got = json.loads(out)
    assert rc == L.INCOMPLETE and f"claude plugin uninstall {PLUGIN} --scope local" in got["data"]["next"]
    assert len(got["data"]["tell"]) == 1 and "Pit Board is off in" not in out


def test_G18_1_P158_an_uninstall_that_did_all_its_work_still_says_off(world):
    home, pb, lane = world
    set_up(lane)
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    assert rc == 0 and f"Pit Board is off in {lane}." in out.splitlines() and "did part of its work" not in out + err
