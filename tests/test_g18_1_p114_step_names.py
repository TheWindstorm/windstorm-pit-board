"""P114 (G18.1): a step a line prints changes only what the line says it is for.

Seen 2026-11-25 in a stock Linux guest coming from 0.1.2: the line `pitboard version` prints "to close them", typed
exactly as printed, took the write bits off three entries and also replaced the status line wrapper with the running
version's, keeping a backup beside it; version's own line said only "to close them". Version now names, under its
lines, everything else that step changes, and says nothing more when the step changes only what the line is for.
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile

import pytest

from conftest import NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE, SHORT_TMP, claude_code_shell, with_python
from pitboard import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALSO = "that step also changes:"
PATHS = {"status line wrapper": [".pitboard/statusline.sh"],             # what each name in the plan stands for
         "stable launcher copy": [".pitboard/bin/pitboard", ".pitboard/pitboard/launch.py",
                                  ".pitboard/pitboard/leave.py", ".pitboard/pitboard/copied-from"],
         "config file": [".pitboard/config.json"],
         "status line setting": [".claude/settings.json"]}
RECORD = ".pitboard/setup-record.json"                                     # setup's own note of what it did


@pytest.fixture
def home():
    d = tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP)
    os.chmod(d, 0o755)
    h = os.path.join(d, "home")
    reg = os.path.join(h, ".claude", "plugins", "installed_plugins.json")   # the install, as Claude Code records it
    os.makedirs(os.path.dirname(reg))
    with open(reg, "w") as f:
        json.dump({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "version": __version__, "installPath": ROOT}]}}, f)
    yield h
    shutil.rmtree(d)


def sh(home, line):
    env = {"HOME": home, "PATH": f"{os.path.join(ROOT, 'bin')}{os.pathsep}{NO_CLAUDE_PATH}", "PITBOARD_MACHINE": "studio-1"}
    return subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(env), capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL, cwd=home)


def everything(home):
    """Every entry under the home folder: (its bytes when it is a file, its mode)."""
    out = {}
    for top, dirs, files in os.walk(home):
        for n in dirs + files:
            p = os.path.join(top, n)
            st = os.lstat(p)
            data = open(p, "rb").read() if stat.S_ISREG(st.st_mode) else None
            out[os.path.relpath(p, home)] = (data, stat.S_IMODE(st.st_mode))
    return out


def the_step_and_what_it_names(home):
    """(the command under "to close them", the names under "that step also changes", version's lines)."""
    r = sh(home, "pitboard version")
    assert r.returncode == 0, r.stdout + r.stderr
    v = r.stdout.splitlines()
    assert max(len(ln) for ln in v) <= 100, v                              # no line is cut at the CLI's width
    steps = [ln.split(": ", 1)[1] for ln in v if ln.startswith("  to close them: ")]
    assert len(steps) == 1, v
    named = {}
    if ALSO in v:
        for ln in v[v.index(ALSO) + 1:]:
            if not ln.startswith("  "):
                break
            name, what = ln.strip().split(": ", 1)
            named[name] = what
    return steps[0], named, v


@NOT_ON_WINDOWS_MODE                                       # `version` prints that step for a mode alone (P188)
def test_G18_1_P114_the_step_version_prints_changes_only_what_its_lines_name(home):
    faults = []
    assert sh(home, "pitboard setup --minimal --apply").returncode == 0
    pb = os.path.join(home, ".pitboard")
    os.makedirs(os.path.join(pb, "state"), exist_ok=True)
    with open(os.path.join(pb, "state", "s1.activity"), "w") as f:
        f.write("idle 2026-11-25T00:00:00Z\n")
    open_ones = {".pitboard/bin": 0o775, ".pitboard/pitboard": 0o775, ".pitboard/state/s1.activity": 0o664}

    def older(with_wrapper):
        for rel, m in open_ones.items():
            os.chmod(os.path.join(home, rel), m)
        if with_wrapper:                                                   # a wrapper an older version wrote
            with open(os.path.join(pb, "statusline.sh"), "a") as f:
                f.write("# written by an older version\n")

    for with_wrapper in (True, False):
        older(with_wrapper)
        case = "a home with an older wrapper" if with_wrapper else "a home where only the modes are open"
        step, named, v = the_step_and_what_it_names(home)
        want = {"status line wrapper": "replace (backup kept)"} if with_wrapper else {}
        if named != want:
            faults.append(f"{case}: version names {named}, expected {want}")
        before = everything(home)
        r = sh(home, step)                                                 # typed exactly as printed
        if r.returncode != 0:
            faults.append(f"{case}: the step ended with exit {r.returncode}: {r.stdout}{r.stderr}")
        after = everything(home)
        may_change = {p for name in named for p in PATHS.get(name, [])}
        for rel in sorted(set(before) | set(after)):
            b, a = before.get(rel), after.get(rel)
            if b == a:
                continue
            if b is None:                                                  # new: only a backup beside a named file
                base = rel.split(".bak-")[0]
                if not (".bak-" in rel and base in may_change and "backup kept" in
                        next(w for n, w in named.items() if base in PATHS.get(n, []))):
                    faults.append(f"{case}: the step made {rel}, which no line named")
            elif a is None:
                faults.append(f"{case}: the step took {rel} away")
            elif b[0] != a[0]:
                if rel not in may_change and not (rel == RECORD and "status line setting" in named):
                    faults.append(f"{case}: the step changed the bytes of {rel}, which no line named")
            elif not (rel in open_ones and a[1] == b[1] & ~0o022):         # a mode alone: only the entries to close
                faults.append(f"{case}: the step changed the mode of {rel} from {b[1]:o} to {a[1]:o}")
        for name in named:                                                 # and what was named did change
            if not any(before.get(p) != after.get(p) for p in PATHS[name]):
                faults.append(f"{case}: {name} was named and did not change")
        left = [ln for ln in sh(home, "pitboard version").stdout.splitlines()
                if ln.startswith("Pit Board's own") or ln == ALSO or "setup --minimal --apply" in ln]
        if left:
            faults.append(f"{case}: after the step version still says {left}")
    assert not faults, "\n".join(faults)
