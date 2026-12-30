"""P396 (G10.7): where the installed version's folder misses a file of Pit Board's code, `pitboard version`, and every
command that needs that file, name it and give the one step that puts it back; never a traceback. In a session the
start's and the prompt's hook name it too, on the person's screen.

Seen 2026-12-23 in made homes on Linux, each file taken away in turn. Without pitboard/leave.py every command ended in
Python's traceback. Without setup.py, winacl.py, winline.py, newer.py or oldwrapper.py `version` said "unexpected
error" with no step. Without hooks.py `version` said all was well while each hook did nothing and wrote no log line.

The step is P232's, tried 2026-12-23 with Claude Code 2.1.356 in a made home: with the folder there, `claude plugin
list`, `plugin update` and `plugin install` each left it as it was, and the last two said that all was up to date or
installed; with the folder taken away, the next `claude plugin list` fetched it whole.

Seen the same day in real sessions with the code of 0.1.8: without hooks.py a typed `ok A1` was not recorded, and
nothing on the screen said so. A hook that ends 1 has its line on standard error shown under the prompt, about 150
characters of it (P416), so the path stands last and the step is the one that needs no path: uninstall and install,
walked too.
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from scratch import scratch_env
from test_g6_2_p64_version_says_what_is_there import ROOT, V, by_copy, world  # noqa: F401  (the fixture)
from test_g7_0_p238_each_hook_line_runs_in_sh_and_in_windows_powershell import EVENTS, LINES, SHELLS, run

FILES = sorted(n for n in os.listdir(os.path.join(ROOT, "pitboard")) if n.endswith(".py"))
STEP = "claude plugin list"
ADD = ("add", "--lane", "t", "--title", "second", "--suggested", "yes")
START = json.dumps({"session_id": "s1", "source": "startup", "hook_event_name": "SessionStart"})
AGAIN = r"Next step: uninstall the plugin and install it again\. The folder: "
# A session's start and a typed answer do their work without these: the start says that the file is missing, the prompt
# is silent. Not one of them is loaded where an answer is recorded and told.
WORKS_WITHOUT = {"alarm.py", "folder.py", "follow.py", "from_powershell.py", "newer.py", "oldwrapper.py", "page.py",
                 "setup.py", "shortcut.py", "updated.py", "updates.py", "winacl.py", "winline.py"}


def own(home, ver, *argv, **kw):
    """The same command by the version folder's own launcher, as a hook runs it."""
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})
    return subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), *argv], env=env, cwd=str(home),
                          input=kw.get("input", ""), capture_output=True, text=True, encoding="utf-8", timeout=60)


def faults_of(r, ver, name):
    """What is wrong with one run that was to name the file and give the step ([]: nothing)."""
    said = r.stdout + r.stderr
    return [f"{name}: {why}\n   exit {r.returncode}: {said.strip()[-400:]}" for bad, why in (
        (r.returncode == 0, "it ended 0"), ("Traceback" in said, "a traceback"),
        (name not in said.replace("\\", "/"), "the file is not named"),
        (STEP not in said or f"take away the folder {ver} (that folder only)" not in said, "no step")) if bad]


def test_G10_7_P396_version_names_each_missing_file_of_the_code_with_its_step(world):
    home, pb, ver, reg = world
    faults = []
    for n in FILES:
        os.rename(ver / "pitboard" / n, home / "aside")
        faults += faults_of(by_copy(home, "version"), ver, "pitboard/" + n)
        os.rename(home / "aside", ver / "pitboard" / n)
    r = by_copy(home, "version")
    assert r.returncode == 0 and "not whole" not in r.stdout, (r.returncode, r.stdout, r.stderr)     # whole: as before
    assert not faults, "\n".join(faults)


def test_G10_7_P396_without_leave_py_no_command_ends_in_a_traceback_and_nothing_is_recorded(world):
    home, pb, ver, reg = world
    first = by_copy(home, "add", "--lane", "t", "--title", "first", "--suggested", "yes")
    assert first.returncode == 0, first.stderr
    os.rename(ver / "pitboard" / "leave.py", home / "aside")
    faults = []
    for argv in (("list", "--lane", "t"), ADD, ("answer", "A1", "--lane", "t", "--by", "operator", "--answer", "ok"),
                 ("page",), ("alarm",), ("setup", "--minimal")):
        for r in (by_copy(home, *argv), own(home, ver, *argv)):
            faults += [f"{argv[0]}: {f}" for f in faults_of(r, ver, "pitboard/leave.py")]
            if "nothing run" not in r.stderr:
                faults.append(f"{argv[0]}: it does not say that nothing was run")
    for r in (by_copy(home, "status"), own(home, ver, "status")):           # the status line: a cause, or its mark
        if "Traceback" in r.stdout + r.stderr or not (r.stdout or r.returncode):
            faults.append(f"status: exit {r.returncode}, {r.stdout!r}, {r.stderr[-300:]!r}")
    os.rename(home / "aside", ver / "pitboard" / "leave.py")
    r = by_copy(home, "list", "--lane", "t")
    if "first" not in r.stdout or "second" in r.stdout:
        faults.append(f"after it was put back: {r.stdout!r} {r.stderr!r}")
    assert not faults, "\n".join(faults)


def typed(text):
    return json.dumps({"session_id": "s1", "prompt": text, "hook_event_name": "UserPromptSubmit"})


def no_sentence(r, ver, name):
    """What is wrong with a hook that was to say one line to the person and nothing to the agent ([]: nothing)."""
    m = re.match(r"Pit Board recorded nothing: (?P<why>[^.]*pitboard/\w+\.py[^.]*)\. " + AGAIN, r.stderr)
    return [f"{name}: {why}: exit {r.returncode}, {r.stdout[-200:]!r}, {r.stderr[-400:]!r}" for bad, why in (
        (r.returncode != 1, "it did not end 1"), (r.stdout != "", "it said something to the agent"),
        (len(r.stderr.splitlines()) != 1 or not m, "not the one line"),
        (m and "pitboard/" + name not in m["why"], "the file is not named"),
        (m and m.end() - len(" The folder: ") > 150, "Claude Code cuts it before the step ends"),
        (m and r.stderr[m.end():].strip() != str(ver), "not the folder")) if bad]


def test_G10_7_P396_a_typed_answer_is_recorded_and_told_or_the_screen_says_which_file_is_missing(world):
    home, pb, ver, reg = world
    assert own(home, ver, "hook", "session-start", input=START).returncode == 0
    lane = next((pb / "lanes").glob("*.jsonl"), None)
    faults, works = [], set()
    for i, n in enumerate((n for n in FILES if n != "launch.py"), 1):          # launch.py: the line's own, below
        r = own(home, ver, "add", "--lane", "session-s1", "--title", f"ask {i}", "--suggested", "yes")
        assert r.returncode == 0 and f"A{i} " in r.stdout, r
        lane = pb / "lanes" / "session-s1.jsonl"
        os.rename(ver / "pitboard" / n, home / "aside")
        start, prompt = (own(home, ver, "hook", *a, input=t) for *a, t in (("session-start", START),
                                                                            ("user-prompt-submit", typed(f"ok A{i}"))))
        kept = lane.read_text(encoding="utf-8").count('"answered"')
        os.rename(home / "aside", ver / "pitboard" / n)
        if prompt.returncode == 0:
            works.add(n)
            said = json.loads(start.stdout or "{}").get("systemMessage", "")
            line = "(?m)^Pit Board's folder has no pitboard/" + re.escape(n + ". ") + AGAIN + re.escape(str(ver)) + "$"
            faults += [f"{n}: {why}" for bad, why in (
                (start.returncode or start.stderr or f"A{i} " not in start.stdout, f"the start: {start}"),
                (not re.search(line, said), f"the start does not say it: {said!r}"),
                (kept != i or f"approved A{i}" not in prompt.stdout or prompt.stderr, f"the answer: {prompt}")) if bad]
            continue
        faults += no_sentence(start, ver, n) + no_sentence(prompt, ver, n)
        if kept != i - 1:
            faults.append(f"{n}: recorded, and the agent was not told")
        whole = own(home, ver, "hook", "user-prompt-submit", input=typed(f"ok A{i}"))        # the step: whole again
        if f"approved A{i}" not in whole.stdout or whole.stderr:
            faults.append(f"{n}: put back, the answer typed once more: {whole}")
    assert not faults, "\n".join(faults)
    assert works == WORKS_WITHOUT, works ^ WORKS_WITHOUT
    start = own(home, ver, "hook", "session-start", input=START)
    assert "systemMessage" not in start.stdout and "has no pitboard/" not in start.stdout, start      # whole: as before


@pytest.mark.parametrize("name", ["cli.py", "hooks.py", "leave.py", "render.py"])
def test_G10_7_P396_the_log_names_the_file_and_the_other_hooks_let_the_session_go_on_in_silence(world, name):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / name)
    for event in EVENTS:
        r = own(home, ver, "hook", event, input=START if event == "session-start" else typed("hello"))
        lines = (pb / "logs" / "pitboard.log").read_text(encoding="utf-8").splitlines()
        assert name in lines[-1] and f" {event} - " in lines[-1], (event, lines)
        if event in ("session-start", "user-prompt-submit"):
            assert no_sentence(r, ver, name) == [], event
        else:
            assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (event, r)


@pytest.mark.parametrize("name", ["newer.py", "oldwrapper.py"])
def test_G10_7_P396_a_board_asked_for_in_a_session_names_the_file_it_needs(world, name):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / name)
    r = own(home, ver, "hook", "user-prompt-submit", input=typed("/board"))
    assert no_sentence(r, ver, name) == []


@pytest.mark.parametrize("shell", SHELLS)
def test_G10_7_P396_without_launch_py_each_hooks_line_says_it_and_with_the_folder_gone_nothing(world, shell):
    """The version's folder gone (Claude Code's uninstall, an update): an open session goes on in silence (G7.0)."""
    home, pb, ver, reg = world
    env = dict(scratch_env({"HOME": str(home), "PATH": os.environ["PATH"]}), CLAUDE_PLUGIN_ROOT=str(ver))
    os.remove(ver / "pitboard" / "launch.py")
    for event in EVENTS:
        r = run(shell, LINES[event], env)
        said = r.stderr.decode("utf-8")
        assert (r.returncode, r.stdout) == (1, b"") and len(said.splitlines()) == 1, (event, r)
        assert "own file (FileNotFoundError). Next step: " in said and "install it again. The file: " in said, said
    os.rename(ver, home / "elsewhere")
    for event in EVENTS:
        r = run(shell, LINES[event], env)
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b""), (event, r)


@pytest.mark.parametrize("shell", SHELLS)
def test_G10_7_P396_a_folder_half_taken_away_or_half_fetched_gives_one_line_and_never_a_2(world, shell):
    home, pb, ver, reg = world
    env = dict(scratch_env({"HOME": str(home), "PATH": os.environ["PATH"]}), CLAUDE_PLUGIN_ROOT=str(ver))
    whole = home / "whole"
    os.rename(ver, whole)
    first = sorted(FILES)[:len(FILES) // 2]
    halves = {"an empty folder": [], "no pitboard folder": ["hooks/hooks.json"],
              "an empty pitboard folder": ["pitboard/"], "__pycache__ alone": ["pitboard/__pycache__/"],
              "launch.py alone": ["pitboard/launch.py"],
              "all but launch.py": ["pitboard/" + n for n in FILES if n != "launch.py"],
              "the first half": ["pitboard/" + n for n in first],
              "the other half": ["pitboard/" + n for n in FILES if n not in first]}
    for what, names in halves.items():
        for n in names:
            (ver / n if n.endswith("/") else (ver / n).parent).mkdir(parents=True, exist_ok=True)
            n.endswith("/") or shutil.copyfile(whole / n, ver / n)
        ver.mkdir(parents=True, exist_ok=True)
        r = run(shell, LINES["user-prompt-submit"], env, typed("ok A1"))
        said = r.stderr.decode("utf-8")
        assert (r.returncode, r.stdout) == (1, b"") and len(said.splitlines()) == 1, (what, r)
        assert said.startswith("Pit Board ") and "install it again" in said, (what, said)
        shutil.rmtree(ver)
        r = run(shell, LINES["user-prompt-submit"], env, typed("ok A1"))                    # and the next: gone
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b""), (what, r)
    os.rename(whole, ver)                                                                    # or fetched whole
    r = run(shell, LINES["user-prompt-submit"], env, typed("hello"))
    assert (r.returncode, r.stderr) == (0, b"") and b"Pit Board: you are lane" in r.stdout, r


@pytest.mark.parametrize("name,argv", [("page.py", ("page",)), ("alarm.py", ("page",)), ("alarm.py", ("alarm",)),
                                       ("setup.py", ("setup", "--minimal")), ("folder.py", ("setup", "--folder", "."))],
                         ids=["page", "page-alarm", "alarm", "setup", "setup-folder"])
def test_G10_7_P396_a_command_that_needs_the_file_names_it_and_one_that_does_not_runs(world, name, argv):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / name)
    r, other = by_copy(home, *argv), by_copy(home, *ADD)
    faults = faults_of(r, ver, "pitboard/" + name)
    assert not faults, "\n".join(faults)
    assert other.returncode == 0 and "recorded" in other.stdout, (other.returncode, other.stdout, other.stderr)


@pytest.mark.parametrize("name", ["leave.py", "winline.py", "render.py"])
def test_G10_7_P396_a_folder_claude_codes_list_does_not_name_is_never_told_to_be_taken_away(world, name):
    """A checkout run by hand may hold a person's own work: the file and the folder are named, and no line takes it."""
    home, pb, ver, reg = world
    reg.write_text(json.dumps({"version": 2, "plugins": {}}))
    aside = home / "checkout"
    os.rename(ver, aside)
    os.remove(aside / "pitboard" / name)
    r = own(home, aside, "version")
    said = r.stdout + r.stderr
    assert r.returncode == 1 and "Traceback" not in said and name in said and str(aside) in said, said
    assert "take away" not in said and "install it again" in said, said


@pytest.mark.parametrize("name", ["leave.py", "render.py"])
def test_G10_7_P396_a_hook_of_such_a_folder_names_that_folder(world, name):
    home, pb, ver, reg = world
    reg.write_text(json.dumps({"version": 2, "plugins": {"other@place": [{"scope": "user", "installPath": "x",
                                                                           "version": "1.0.0"}]}}))
    aside = home / "checkout"
    os.rename(ver, aside)
    os.remove(aside / "pitboard" / name)
    r = own(home, aside, "hook", "user-prompt-submit", input=typed("ok A1"))
    assert no_sentence(r, aside, name) == []


def test_G10_7_P396_the_list_version_goes_by_is_the_folders_own():
    from pitboard import cli
    assert sorted(n + ".py" for n in cli.CODE) == FILES, "cli.CODE and pitboard/*.py are not the same files"
