"""P56 (#156, G21.4): Pit Board's own programs get an environment Pit Board built, by name.

Seen 2026-11-24: Pit Board's own short programs were handed the whole environment
Claude Code gave the hook or the status line, and everything they started (tmux, ps, lsof, another Pit Board) was
handed it again.

What holds now. The launcher's first act keeps only the names in launch.NAMES (each with its reader there); a name not
on the list is gone before any of Pit Board's own modules is imported and before any program is started, and so is
gone from everything the launcher's code starts. A name that is set stays as it is, set to nothing included. The one
exception is Claude Code's own `claude plugin`, the person's program: it runs in the environment the launcher was
handed, kept aside in memory for that use alone, as when the person types the command. The Python that starts the
launcher (python3 -I) and the status line's shell and cap receive what Claude Code hands over and start nothing but
the launcher.

The test runs a stand-in plugin folder (the real launcher, bin/pitboard, hooks.json's command line and the wrapper
setup writes; a cli.py that starts the real readers of tmux, ps and claude) from each of the three places, with a made
name in the parent, and reads the NAMES each program received, never a value.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import pytest

import capped
import test_g2_settings as settings
from conftest import as_agent, claude_code_shell, stand_in_claude, with_python
from pitboard import launch, setup, winline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MADE = "PB_TEST_MADE_NAME"
EXTRA = {"__CF_USER_TEXT_ENCODING"} if sys.platform == "darwin" else set()   # macOS's own, set in every process
if os.name == "nt":       # P294: set by the launcher itself, so that no program is looked for in the current folder
    EXTRA = {"NODEFAULTCURRENTDIRECTORYINEXEPATH"}
# The list as ruled: the names the code reads, and the names read with no name in the code (each reader in launch.py).
# A change to launch.NAMES is a change here too.
RULED = settings.HOST | settings.OWN | {"PITBOARD_HOME", "PITBOARD_LANE", "PITBOARD_MACHINE", "PITBOARD_SELF_UPDATE",
                                        "PITBOARD_TZ"} | {"HOME", "PATH", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR",
                                                          "TMUX", "TERM", "PYTHONTZPATH"} \
    | {"USERPROFILE", "HOMEDRIVE", "HOMEPATH", "PATHEXT", "SYSTEMROOT"}            # P192: what Windows' Python reads

STAND_IN_CLI = '''import json, os, subprocess, sys
from . import realcli, leave, folder


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "seen", "code.json"), "w") as f:
        json.dump(sorted(os.environ), f)
    realcli._tmux("%1", "#{session_name}")
    if os.name != "nt":                # as folder._ps_lines: Windows has no ps, and _asked raises where there is none
        folder._asked(["ps", "-o", "pid="], "ps")
    leave.claude(["plugin", "list", "leave"], here)
    folder._claude(["plugin", "list", "folder"], here)
    return 0
# P417: the last line of cli.py.
'''

STAND_IN_PROGRAM = '''#!{python} -I
import json, os, sys
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
name = os.path.basename(sys.argv[0]).replace("_stand_in.py", "")
name += "-" + sys.argv[-1] if name == "claude" else ""
with open(os.path.join(here, "seen", name + ".json"), "w") as f:
    json.dump(sorted(os.environ), f)
'''


@pytest.fixture
def root(tmp_path):
    """A plugin folder that is also Pit Board's home: the real package, its cli.py a stand-in; a bin folder of
    stand-in tmux, ps and claude, each writing the names it was handed."""
    r = tmp_path / "plugin"
    shutil.copytree(os.path.join(ROOT, "pitboard"), r / "pitboard",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), r / "bin")
    os.rename(r / "pitboard" / "cli.py", r / "pitboard" / "realcli.py")
    with open(r / "pitboard" / "realcli.py", "a", encoding="utf-8") as f:
        f.write("# P417: the last line of realcli.py.\n")
    (r / "pitboard" / "cli.py").write_text(STAND_IN_CLI)
    (r / "seen").mkdir()
    (r / "fake").mkdir()
    stand_in_claude(r / "fake", STAND_IN_PROGRAM.format(python=sys.executable))
    for name in ("tmux", "ps"):
        p = r / "fake" / name
        p.write_text(STAND_IN_PROGRAM.format(python=sys.executable))
        p.chmod(0o755)
    (tmp_path / "home").mkdir()
    return r


def parent(root, **more):
    env = {"HOME": str(root.parent / "home"), "PATH": str(root / "fake") + os.pathsep + os.environ.get("PATH", ""),
           "LANG": "C.UTF-8", "TMUX": "/tmp/made-socket,1,0", "TMUX_PANE": "%1", "PITBOARD_HOME": str(root),
           "CLAUDE_PLUGIN_ROOT": str(root), "NO_COLOR": "", MADE: "made value"}
    if os.name == "nt":       # Claude Code hands it on there, and Python 3.9 does not start without it
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    env.update(more)
    return env


def hook_place(root, env):
    with open(os.path.join(ROOT, "hooks", "hooks.json")) as f:
        line = json.load(f)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    # Claude Code's shell:
    return subprocess.run([claude_code_shell("/bin/sh"), "-c", line], input='{"session_id": "s"}',
                          env=with_python(env), capture_output=True, text=True, timeout=60)        # Git Bash on Windows


def bin_place(root, env):
    # an agent's way in: Git Bash on Windows
    argv, env = as_agent([root / "bin" / "pitboard", "add"], env)
    return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)


# Windows has no tmux and no ps, and starts no script by its bare name: there Pit Board starts neither
OURS = ("code", "tmux", "ps") if os.name != "nt" else ("code",)
SEEN = (*OURS, "claude-leave", "claude-folder")


def wrapper_place(root, env):
    """The status line runs Pit Board under its 1 s cap (G10.5), never changed for a test. A redraw the cap cut leaves
    some or none of the names files and keeps no segment; under load that is the cap at work, not this row's fault. So
    each redraw starts with no names files, and it is made again only while it was cut (P142's capped helper), which
    fails after its tries with words that say every try was cut at the cap, and each try's time."""
    if os.name == "nt":       # P191, P217: the setting names statusline.cmd, which runs statusline.py beside it
        with open(root / "statusline.py", "w", encoding="utf-8") as f:
            f.write(setup.wrapper_text(None, str(root)))
        with open(root / "statusline.cmd", "w", newline="") as f:
            f.write(setup.speaker_text(f'"{sys.executable}"'))
        argv = [str(root / "statusline.cmd")]
    else:
        w = root / "statusline.sh"
        w.write_text(setup.wrapper_text(None, str(root)))
        argv = ["/bin/sh", str(w)]

    def redraw():
        for name in SEEN:
            p = root / "seen" / (name + ".json")
            if p.exists():
                p.unlink()
        return subprocess.run(argv, input=said, env=env, capture_output=True, text=True, timeout=60)
    said = '{"session_id": "s"}'
    if os.name == "nt":       # three Pythons one after the other do not end within the cap there; the read that was cut
        said = '{"session_id":"s"}'          # goes on to its own limit (P351), where the wrapper can tell the session
        (root / "state").mkdir()             # (as Claude Code writes it, no space) and the home has its state folder
        r, end = redraw(), time.monotonic() + winline.READ_LIMIT_SECONDS + 5
        while not all(whole(root, n) for n in SEEN) and time.monotonic() < end:
            time.sleep(0.1)
        return r
    return capped.again_while_cut(redraw, lambda r: all((root / "seen" / (n + ".json")).exists() for n in SEEN))


def whole(root, name):
    try:
        return bool(seen(root, name))
    except (OSError, ValueError):                             # not there yet, or half written
        return False


def seen(root, name):
    with open(root / "seen" / (name + ".json")) as f:
        return set(json.load(f))


@pytest.mark.parametrize("place", [hook_place, bin_place, wrapper_place], ids=["hook", "bin", "status line"])
def test_G21_4_P56_every_program_pit_board_starts_gets_the_named_set_and_claude_the_persons_own(root, place):
    env = parent(root)
    r = place(root, env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    faults, named = [], getattr(launch, "NAMES", frozenset())
    for name in OURS:
        got = seen(root, name)
        if MADE in got:
            faults.append(f"{name} was handed the made name")
        if got - named - EXTRA:
            faults.append(f"{name} was handed {len(got - named - EXTRA)} name(s) not on the list")
        missing = {n for n in env if n in RULED} - got
        if missing:
            faults.append(f"{name} lost names on the list: {sorted(missing)}")
    for name in ("claude-leave", "claude-folder"):
        got = seen(root, name)
        if MADE not in got or set(env) - got:
            faults.append(f"{name} was not handed the person's own environment: missing {sorted(set(env) - got)}")
    assert not faults, "\n".join(faults)


def test_G21_4_P56_a_name_set_to_nothing_stays_set_to_nothing_and_an_unset_one_stays_unset(root):
    env = parent(root, NO_COLOR="")
    env.pop("TMUX")
    r = bin_place(root, env)
    assert r.returncode == 0, (r.stdout, r.stderr)
    got = seen(root, "code")
    assert "NO_COLOR" in got and "TMUX" not in got


def test_G21_4_P56_the_list_is_the_one_ruled():
    assert sorted(getattr(launch, "NAMES", frozenset()) ^ RULED) == []


def test_G21_4_P56_every_name_the_code_reads_is_on_the_list():
    """A new read in the code with no line in launch.NAMES would be dropped at the launcher's first act. One name is
    read only in what the launcher kept aside, where nothing is dropped (P348)."""
    names = getattr(launch, "NAMES", frozenset())
    assert sorted(settings.code_reads(settings._code()) - names - settings.TAKEN_OUT - settings.HANDED) == []
    assert not names & settings.HANDED
    assert not names & settings.TAKEN_OUT                   # P129: taken out on the way in, never kept for a child


def test_G21_4_P56_each_name_on_the_list_stands_with_what_reads_it():
    """In launch.py's own list: the names read by name in the code stand under one line that says so, and each of the
    others has what reads it beside it, on its own line."""
    with open(os.path.join(ROOT, "pitboard", "launch.py"), encoding="utf-8") as f:
        block = f.read().split("NAMES = frozenset((\n", 1)[1].split("\n))\n", 1)[0]
    by_name, others = block.split("    # read with no name in the code\n")
    assert by_name.startswith("    # read by name in Pit Board's code: "), by_name
    named = set(re.findall(r'"([A-Z_]+)"', by_name))
    rest = set(re.findall(r'"([A-Z_]+)"', others))
    assert sorted(named - settings.code_reads(settings._code())) == []      # each of these, a read of it in the code
    bare = [ln for ln in others.splitlines() if not re.search(r'",?\s+# \S.{9,}', ln)]
    assert bare == [] and named | rest == set(launch.NAMES), bare
