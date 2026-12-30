"""G21.14: PROMISES.json, a lesson from real use is a gate.

These tests refuse the version in .claude-plugin/plugin.json while a promise due in it is not built,
and the version after it until the promise was seen to work on a real machine. Each test checks the
real file, and also that a planted bad copy is refused, so the gate itself cannot go soft.
"""
import ast
import collections
import copy
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import warnings
import xml.etree.ElementTree as ET

import pytest

import conftest
from conftest import OWED_SAID, SHORT_TMP, make_link
# P242: the join after every leg reads with these same rules, from one place
from gate_join import (FAILED_LINES, REPLACED, _due_after, _v, asked, gate_version, junit_cases,  # noqa: F401
                       junit_outcomes, owed_block, replaced_by, systems_problems)
from test_g21_versions import RELEASE_WORD, release_tags_at_head, tags_unread

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WHOLE = ("id", "seen", "promise", "codon", "owner", "first_ship_in", "ship_in")
# The limit of the rows' run. Measured 2026-12-25 on a busy Linux workstation, one process: 1,599 cases of 386 names in
# 1,069 s, over the limit of 900 s set for 115 names. Now two processes share the files, 553 and 474 s of those; the
# limit is about twice the longer half, for a slow Mac and for a machine that runs two suites at a time.
RUN_SECONDS = 1200 if os.name != "nt" else 3000
NO_REASON = ("", "unconditional skip")                       # what pytest writes for a skip given no reason
INNER = "PITBOARD_PROMISES_GATE_INNER"
PLATFORMS = ("win32", "darwin", "linux")                     # test_on's keys: sys.platform values only


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def twice_defined(tests_dir):
    """Plan 1.20: test names defined twice in one file (module level or in one class). Only the last
    definition runs, and the runner still reports a pass under that name."""
    out = []
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        bodies = [("", tree.body)] + [(n.name + ".", n.body) for n in tree.body if isinstance(n, ast.ClassDef)]
        for prefix, body in bodies:
            count = collections.Counter(d.name for d in body
                                        if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef)) and d.name.startswith("test_"))
            out += [f"{name}: {prefix}{t} is defined {c} times, and only the last one runs"
                    for t, c in sorted(count.items()) if c > 1]
    return out


def _skips_always(node):
    """True for a skip that does not depend on the machine: a `skip` mark (called or not), or a `skipif`
    whose condition is the constant True."""
    f = node.func if isinstance(node, ast.Call) else node
    if not isinstance(f, ast.Attribute):
        return False
    if f.attr == "skip":
        return isinstance(f.value, ast.Attribute) and f.value.attr == "mark"
    if f.attr == "skipif" and isinstance(node, ast.Call) and node.args:
        return isinstance(node.args[0], ast.Constant) and node.args[0].value is True
    return False


def _skips_in_body(body):
    """A `pytest.skip(...)` that is not under a condition (top level of the test, or in a `with`)."""
    for st in body:
        if isinstance(st, ast.With) and _skips_in_body(st.body):
            return True
        if (isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and isinstance(st.value.func, ast.Attribute)
                and st.value.func.attr == "skip" and isinstance(st.value.func.value, ast.Name)
                and st.value.func.value.id == "pytest"):
            return True
    return False


def always_skipped(tests_dir):
    """Plan 1.20: test names skipped unconditionally, so they run on no machine, whatever the reason."""
    out = set()
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        whole_file = any(isinstance(st, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets)
                         and any(_skips_always(n) for n in ast.walk(st.value)) for st in tree.body)
        groups = [(whole_file, tree.body)] + [(whole_file or any(_skips_always(d) for d in c.decorator_list), c.body)
                                              for c in tree.body if isinstance(c, ast.ClassDef)]
        for always, body in groups:
            for d in body:
                if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef)) and d.name.startswith("test_"):
                    if always or any(_skips_always(x) for x in d.decorator_list) or _skips_in_body(d.body):
                        out.add(d.name)
    return out


# P170: a skip is on the machine when its condition reads one of these: the system, its account, programs or Python.
MACHINE = re.compile(r"(os\.(name|gete?uid|environ)|sys\.(platform|version_info)|platform\.\w+|shutil\.which)$"
                     r"|(has|get)attr\(os, ")
# The other conditions on the machine, each with what it reads of it. A condition not seen here is one on the data.
ON_THE_MACHINE = {
    ("conftest.py", "getattr(e, 'winerror', None) == 1314"): "Windows lets this account make no link",
    ("conftest.py", "getattr(e, 'winerror', None) == 448"): "Windows follows no link this account made here",
    ("conftest.py", "not ZONE_LIST"): "this machine's Python has no list of time zones",
    ("test_g10_2_p88", "except (TypeError, OSError)"): "this system gives a file no such name",
    ("test_g10_5_p191", "' ' in py"): "where this machine's Python stands",
    ("test_g10_5_p217_on", "not leave._WIN_PY.fullmatch(os.path.dirname(py).replace('\\\\', '/'))"):
        "where this machine's Python stands",
    ("test_g10_5_p371", "'~' not in line"): "this disk makes no short names",
    ("test_g10_5_p371", "ntpath.basename(line).lower() != 'statusline.cmd' or '~' not in line"):
        "this disk makes no short names",
    ("test_g18_1_p389", "getattr(e, 'winerror', None) == 1314"): "Windows lets this account make no link",
    ("test_g18_1_p402", "r.returncode != 0"): "this account may not give a file to another owner",
    ("test_g18_3_p319", "try passed"): "this account deletes past a deny",
    ("test_g18_3_p383", "L.claude_place()[0] is None"): "a stand-in is no program this system starts by its place",
    ("test_g18_3_uninstall", "fcntl is None"): "this system's Python has no fcntl",
    ("test_g21_4_p181", "not _git()"): "git is not found, or this is no checkout",
    ("test_g21_9_p348", 'any(os.path.isdir(d) for d in ("/etc/claude-code", "/Library/Application Support/ClaudeCode", '
                        'r"C:\\Program Files\\ClaudeCode"))'): "Claude Code is managed on this machine",
    ("test_g21_promises", "try passed"): "this account reads a folder closed to it",
    ("test_g2_1_p267", "except OSError"): "this account may not change the list",
    ("test_g2_1_p268", "owner in winacl.MACHINE"): "this account is an administrator",
    ("test_g4_5_p185", "except ZoneInfoNotFoundError"): "this machine has no list of time zones",
    ("test_g4_5_p230", "except ZoneInfoNotFoundError"): "this machine has no list of time zones",
    ("test_g4_5_p380", "timefmt._zoneinfo('America/New_York') is None"): "this machine has no list of time zones",
    ("test_g7_7_p305", "not (ON_WINDOWS and os.path.isfile(PS51))"): "Windows' own PowerShell is not found",
    ("test_g7_p201", "argv and not PROC_ARGS"): "this system shows no process's arguments as a file",
}


def _values(name, tests_dir, read):
    """{name: [the expressions given to it]} at the top of a test file, with what it takes from another file there."""
    if name in read:
        return read[name][1]
    with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    out, todo = {}, list(tree.body)
    read[name] = (tree, out)
    while todo:
        st = todo.pop()
        if isinstance(st, ast.ImportFrom) and os.path.isfile(os.path.join(tests_dir, f"{st.module}.py")):
            theirs = _values(f"{st.module}.py", tests_dir, read)
            for a in st.names:
                out.setdefault(a.asname or a.name, []).extend(theirs.get(a.name, []))
        elif not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            _given(st, out)
            todo += [x for x in ast.iter_child_nodes(st) if isinstance(x, (ast.stmt, ast.ExceptHandler))]
    return out


def _given(st, out):
    for t in st.targets if isinstance(st, ast.Assign) else ():
        if isinstance(t, ast.Name):
            out.setdefault(t.id, []).append(st.value)


def _on_machine(e, names, seen=()):
    """The condition holds by something of the machine: of an `or` every part, of an `and` one. A name is read where
    the test or its file gives it its value."""
    if isinstance(e, ast.BoolOp):
        return (any if isinstance(e.op, ast.And) else all)(_on_machine(v, names, seen) for v in e.values)
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not) and isinstance(e.operand, ast.BoolOp):
        parts = [ast.UnaryOp(ast.Not(), v) for v in e.operand.values]              # not (a or b): not a and not b
        return _on_machine(ast.BoolOp(ast.Or() if isinstance(e.operand.op, ast.And) else ast.And(), parts), names, seen)
    return any(MACHINE.match(ast.unparse(n)) for n in ast.walk(e) if isinstance(n, (ast.Attribute, ast.Call))) or any(
        _on_machine(v, names, seen + (n.id,)) for n in ast.walk(e) if isinstance(n, ast.Name) and n.id not in seen
        for v in names.get(n.id, ()))


def _words(e, names):
    """What a reason written as `e` reads as: a pattern, each part that is not known here any words."""
    if isinstance(e, ast.Constant):
        return re.escape(str(e.value))
    if isinstance(e, ast.JoinedStr):
        return "".join(_words(v, names) for v in e.values)
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
        return _words(e.left, names) + _words(e.right, names)
    given = names.get(e.id, []) if isinstance(e, ast.Name) else []
    return _words(given[0], {}) if len(given) == 1 else ".*"


def skips(tests_dir):
    """P170: [(file, first line, last line, the reason's pattern, the condition, on the machine)] of every skip under a
    condition in the test files: a skipif mark, and a pytest.skip() by the ifs and excepts it stands under."""
    out, read = [], {}
    known = [(f, c if c.startswith(("except ", "try ")) else ast.unparse(ast.parse(c, mode="eval").body))
             for f, c in ON_THE_MACHINE]                               # written as this Python writes a condition
    for name in sorted(x for x in os.listdir(tests_dir) if x.endswith(".py")):
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            if "skip" not in f.read():
                continue
        top, tree = _values(name, tests_dir, read), read[name][0]
        above = {k: n for n in ast.walk(tree) for k in ast.iter_child_nodes(n)}
        for n in ast.walk(tree):
            its = n.func.attr if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) else None
            mark = its == "skipif" and n.args
            if not mark and not (its == "skip" and ast.unparse(n.func) == "pytest.skip"):
                continue
            names, under, at = dict(top), [n.args[0]] if mark else [], n
            while not mark and at in above:
                child, at = at, above[at]
                if isinstance(at, ast.If):
                    under.append(at.test if child in at.body else ast.UnaryOp(ast.Not(), at.test))
                elif isinstance(at, ast.ExceptHandler):
                    under.append(f"except {ast.unparse(at.type) if at.type else ''}")
                elif isinstance(at, ast.Try) and child in at.orelse:
                    under.append("try passed")
                elif isinstance(at, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    own = {}
                    for st in ast.walk(at):
                        _given(st, own)
                    names.update(own)
                    break
            why = next((k.value for k in n.keywords if k.arg == "reason"), None if mark or not n.args else n.args[0])
            said = [u if isinstance(u, str) else ast.unparse(u) for u in under]
            out.append((name, n.lineno, n.end_lineno, _words(why, names) if why else "", " and ".join(said),
                        any(not isinstance(u, str) and _on_machine(u, names) for u in under)
                        or any(name.startswith(f) and c in said for f, c in known)))
    return out


class Outcomes(dict):
    """P170: what runner_outcomes gives, and in `cases` each test's cases: [(case, its outcome, on the machine)]."""
    cases = {}


def _judged(cases, tests_dir):
    """Each case with whether its skip is on the machine: by the line that skipped it, else by the marks of its reason.
    One that no condition in the test files explains (a list of cases that came out empty) is not."""
    found = skips(tests_dir)

    def machine(got, where):
        here = [s[5] for s in found if s[0] == where[0] and s[1] <= where[1] <= s[2]]
        here = here or [s[5] for s in found if s[3].replace(".*", "") and re.fullmatch(s[3], got[1], re.S)]
        return bool(here) and all(here)
    return {t: [(c, got, got[0] == "skipped" and machine(got, where)) for c, got, where in its]
            for t, its in cases.items()}


def on_data(t, w):
    """P170: ["[case] (reason)"] of each case of test t that was skipped here on something other than the machine."""
    its = getattr(w["runner"], "cases", {}).get(t, ())
    return [f"[{c}] ({got[1]})" if c else f"({got[1]})" for c, got, machine in its
            if got[0] == "skipped" and not machine]


_SYSTEM_NAMES = {("os", "name"), ("sys", "platform")}


def _names_the_system_by_hand(node):
    """P266: a call or an assignment in a test that sets os.name or sys.platform itself (monkeypatch.setattr(os,
    "name", ...), setattr("sys.platform", ...), os.name = ...): such a test passes the same on every system."""
    def owner(e):
        return e.id if isinstance(e, ast.Name) else e.attr if isinstance(e, ast.Attribute) else None
    if isinstance(node, ast.Call) and owner(node.func) == "setattr" and node.args:
        a = node.args
        if isinstance(a[0], ast.Constant) and isinstance(a[0].value, str):
            return tuple(a[0].value.rsplit(".", 1)[-2:]) in _SYSTEM_NAMES
        return len(a) > 1 and isinstance(a[1], ast.Constant) and (owner(a[0]), a[1].value) in _SYSTEM_NAMES
    if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return any(isinstance(t, ast.Attribute) and (owner(t.value), t.attr) in _SYSTEM_NAMES for t in targets)
    return False


def by_hand(tests_dir):
    """P266: test names that set the system's name by hand, in their own body or through a function or fixture of
    their own file that does: such a name is never a test_on name. A helper from another file is not followed."""
    out = set()
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        defs = [d for d in ast.walk(tree) if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef))]
        sets = {d.name for d in defs if any(_names_the_system_by_hand(n) for n in ast.walk(d))}
        for _ in range(3):                                   # a helper that calls a helper that sets it
            sets |= {d.name for d in defs if any(isinstance(n, ast.Name) and n.id in sets for n in ast.walk(d))}
        out |= {d.name for d in defs if d.name.startswith("test_")
                and (d.name in sets or any(a.arg in sets for a in d.args.args))}
    return out


# Where the gate's own folder is made: the system's temporary folder, except on Windows, which keeps it inside the
# home the suite's watch guards (P193); there this run's own folder (conftest.SHORT_TMP).
GATE_TMP = None if os.name != "nt" else SHORT_TMP


def _system32(name):
    """A Windows system program by its full path, never by its bare name."""
    return os.path.join(os.environ["SystemRoot"], "System32", name)


def _pid_on_windows(pid):
    """Is this process id running, read by Windows' own tasklist: "gone", "still there" or "could not be read"."""
    try:
        r = subprocess.run([_system32("tasklist.exe"), "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return "could not be read"
    if r.returncode != 0:
        return "could not be read"
    rows = [ln for ln in r.stdout.splitlines() if ln.startswith('"')]
    return "still there" if any(ln.split('","')[1:2] == [str(pid)] for ln in rows) else "gone"


def _stop(p):
    """Stop the child: its whole process group when it leads its own, else only the child by its exact
    process id. Never the suite's group (or a person's shell), even if the new session did not take.
    On Windows, which has no process groups, the child's own tree by its exact process id (taskkill /T, by its
    full path); its exit is read: 0, or 128 (not found: it had ended), and anything else fails here."""
    if os.name == "nt":
        r = subprocess.run([_system32("taskkill.exe"), "/F", "/T", "/PID", str(p.pid)], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        assert r.returncode in (0, 128), f"taskkill ended {r.returncode}: {r.stdout}{r.stderr}"
        p.communicate()
        return
    try:
        group = os.getpgid(p.pid)
    except ProcessLookupError:
        group = None
    if group is not None and group == p.pid and group != os.getpgrp():
        os.killpg(group, signal.SIGKILL)
    else:
        p.kill()
    p.communicate()



# The nested run ends itself when the run that started it is gone. It leads its own process group (so the time limit
# can stop all of it), and so a signal sent to the suite's group never reaches it; and a suite ended by SIGTERM or
# SIGKILL runs no finally, so _stop never runs. Seen 2026-12-07 on a shared Linux workstation: a suite stopped by
# `timeout` left its nested run going for 8 minutes, writing about 20 GB. So the nested run watches its parent: once
# that is gone it ends its own group (only its own: never one it does not lead). Windows keeps a dead parent's id, so
# there it holds a handle on its parent from the start, waits on it, and ends its own tree by taskkill /T. The watch is
# a daemon thread of the nested run's own process: a run that ends as it should leaves no thread and no process.
# Where PB_GATE_WATCH_LOG names a file (a test's own), the watch says there what it did: a line before its end, and on
# Windows taskkill's exit and words after it. No line after means taskkill ended the watch itself; no line at all, that
# it never came to its end. Without it, nothing is written (the gate's own runs).
WATCHED = """import os, signal, subprocess, sys, threading, time
def _say(line):
    log = os.environ.get("PB_GATE_WATCH_LOG")
    if log:
        try:
            with open(log, "a", encoding="utf-8") as f:
                f.write(line + chr(10))
        except OSError:
            pass
def _watch(parent, wait=time.sleep):        # its own: a test may replace time.sleep for the whole process
    while os.getppid() == parent:
        wait(0.5)
    _say(f"parent {parent} gone; ending group {os.getpgrp()} (this run {os.getpid()})")
    if os.getpgrp() == os.getpid():
        os.killpg(os.getpid(), signal.SIGKILL)
    os.kill(os.getpid(), signal.SIGKILL)
def _watch_windows(parent):
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    k.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    handle = k.OpenProcess(0x00100000, 0, parent)
    if not handle:
        return
    k.WaitForSingleObject(handle, 0xFFFFFFFF)
    _say(f"parent {parent} gone; taskkill /F /T /PID {os.getpid()}")
    r = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "taskkill.exe"), "/F", "/T", "/PID",
                        str(os.getpid())], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    _say(f"taskkill ended {r.returncode}: {r.stdout}{r.stderr}".rstrip())
    os._exit(1)
threading.Thread(target=_watch_windows if os.name == "nt" else _watch, args=(os.getppid(),), daemon=True).start()
import json, pytest
with open(sys.argv[1], encoding="utf-8") as f:
    given = json.load(f)
sys.exit(pytest.main(given))
"""


def _nested_cmd(root, report, base, names, files=None):
    """The nested run's words lie in a file beside its report: with every row's test and half the test files they are
    about 54,000 characters, and Windows starts no program with a command line over 32,767."""
    words = ["-q", "-p", "no:cacheprovider", "-o", "junit_family=xunit2", f"--junitxml={report}", f"--basetemp={base}",
             "-k", " or ".join(sorted(names)), *(files or [os.path.join(root, "tests")])]
    with open(report + ".words", "w", encoding="utf-8") as f:
        json.dump(words, f)
    return [sys.executable, "-c", WATCHED, report + ".words"]


def _halves(root):
    """The test files under root/tests, as pytest looks for them, every second one to each half (one file: one run)."""
    files = sorted(os.path.join(d, f) for d, _, fs in os.walk(os.path.join(root, "tests")) for f in fs
                   if f.endswith(".py") and (f.startswith("test_") or f.endswith("_test.py")))
    return [h for h in (files[::2], files[1::2]) if h]


def runner_outcomes(root, names, seconds=RUN_SECONDS):
    """Plan 1.20: what the test runner itself reports for each name, from its own JUnit report:
    {name: ("passed",) | ("skipped", reason) | ("xfailed", reason) | ("failed", its last lines)}. A name the runner does
    not collect is absent.
    P209: a failed case carries the last FAILED_LINES lines of what the runner said of it (its traceback), so a red seen
    only in this inner run says its own cause, never the bare word "fails".
    P240: a test run as several cases is failed if any case failed, passed if none failed and one passed, and skipped
    only when every case was skipped (with the first case's reason).
    P170: the answer's `cases` has every case by itself, each skipped one with whether that was on the machine.
    Runs only those tests (never the gate), in two processes side by side, each with half the files, in its own process
    group, with one time limit, and leaves nothing behind: their reports and temporary folders are in one folder removed
    whatever happens."""
    if not names:
        return {}
    if os.environ.get(INNER) and os.path.realpath(root) == os.path.realpath(ROOT):
        raise RuntimeError("the promise gate does not run itself again")
    out = {}
    with tempfile.TemporaryDirectory(prefix="pitboard-gate-", dir=GATE_TMP) as tmp:
        report, whole, runs = os.path.join(tmp, "report.xml"), ET.Element("testsuites"), []
        until = time.monotonic() + seconds
        try:
            for i, files in enumerate(_halves(root)):
                its, log = os.path.join(tmp, f"{i}.xml"), open(os.path.join(tmp, f"{i}.log"), "wb")
                runs.append((its, log, subprocess.Popen(
                    _nested_cmd(root, its, os.path.join(tmp, f"b{i}"), names, files), cwd=root, stdin=subprocess.DEVNULL,
                    stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, **{INNER: "1"}), start_new_session=True)))
            for _, _, p in runs:
                p.wait(timeout=max(0, until - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise AssertionError(f"the rows' run was cut at {seconds} s: no row's test counts as passed") from None
        finally:
            for _, log, p in runs:
                if p.returncode is None:
                    _stop(p)
                log.close()
        for its, log, _ in runs:
            if not os.path.exists(its):
                with open(log.name, "rb") as f:
                    raise AssertionError("the test runner wrote no report:\n" + f.read()[-2000:].decode("utf-8", "replace"))
            whole.extend(ET.parse(its).getroot())
        ET.ElementTree(whole).write(report, encoding="utf-8")
        out = Outcomes(junit_outcomes(report, names))         # P242: the join reads each leg with the same rules
        out.cases = _judged(junit_cases(report, names), os.path.join(root, "tests"))
    return out


class Once:
    """What `run` gave the first time, for every later call. A failure too: a run that was cut would be cut again, and
    each test of this file started one more. It is said at once (conftest): the runner's own words come at the end."""
    def __init__(self, run):
        self.run, self.out, self.failed = run, None, None

    def __call__(self):
        if self.run:
            run, self.run = self.run, None
            try:
                self.out = run()
            except Exception as e:
                self.failed = str(e)
                conftest.SAY_NOW.append(self.failed)
        if self.failed is not None:
            raise AssertionError(self.failed)
        return self.out


@Once
def _real_runner():
    doc = json.loads(_read("PROMISES.json"))
    here = {"platform": sys.platform}
    return runner_outcomes(ROOT, {asked(r, here)[0] for r in doc["rows"] if asked(r, here)[0]})


def _world():
    """The real promises, version and plan text, and what the test runner reports for the rows' tests."""
    return {
        "doc": json.loads(_read("PROMISES.json")),
        "version": gate_version(ROOT),
        "plan": _read("DNA-STRAND-MASTER-PLAN.md"),
        "runner": copy.deepcopy(_real_runner()),
        "platform": sys.platform,
        "twice": twice_defined(os.path.join(ROOT, "tests")),
        "always_skipped": always_skipped(os.path.join(ROOT, "tests")),
        "by_hand": by_hand(os.path.join(ROOT, "tests")),
        "red_first": red_first_marks(os.path.join(ROOT, "tests")),
    }


def _rows_world():
    """The real promises, version and plan text alone, with no run of the tests. A row's own test reads this one: the
    gate runs a row's test inside its nested run, which never runs the gate again, so such a test never calls _world()."""
    return {"doc": json.loads(_read("PROMISES.json")),
            "version": gate_version(ROOT),
            "plan": _read("DNA-STRAND-MASTER-PLAN.md")}


def whole_problems(w):
    out, ids = [], [r.get("id") for r in w["doc"]["rows"]]
    if len(ids) != len(set(ids)):
        out.append("two rows share an id")
    for r in w["doc"]["rows"]:
        out += [f"{r.get('id')}: '{k}' is empty" for k in WHOLE if not r.get(k)]
        if r.get("owner") not in ("person", "maintainer"):
            out.append(f"{r.get('id')}: owner must be 'person' or 'maintainer'")
        if "kind" in r and r["kind"] != "guard":                                # plan 1.23
            out.append(f"{r.get('id')}: kind, when given, must be 'guard'")
        if "proven_after_release" in r and not str(r["proven_after_release"] or "").strip():   # plan 1.29, P18
            out.append(f"{r.get('id')}: proven_after_release, when given, names the reason")
        if r.get("proof_owed") is not None and not isinstance(r["proof_owed"], str):   # P74: words, or nothing
            out.append(f"{r.get('id')}: proof_owed, when given, is words")
        # a promise whose words changed after the row was written says so in a field of its own: which part, the day,
        # by whose word. `moved_why` keeps its one job, a moved date.
        if "promise_changed" in r and not re.search(r"\bPart \([a-z]\).* changed on 20[0-9]{2}-[0-9]{2}-[0-9]{2} by ",
                                                    str(r["promise_changed"] or "")):
            out.append(f"{r.get('id')}: promise_changed, when given, says which part changed, the day and by whose word")
        if "replaced" in r:                     # a row a later row replaced: the form, and the row it names
            m = REPLACED.match(r["replaced"]) if isinstance(r["replaced"], str) else None
            by = next((x for x in w["doc"]["rows"] if m and x.get("id") == m.group(2)), None)
            if not m:
                out.append(f"{r.get('id')}: replaced, when given, begins \"Replaced in X.Y.Z by PNNN\"")
            elif by is None:
                out.append(f"{r.get('id')}: replaced names {m.group(2)}, which is not a row")
            elif not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(by.get("ship_in", ""))) \
                    or _v(by["ship_in"]) > _v(m.group(1)):
                out.append(f"{r.get('id')}: replaced names {m.group(2)}, which is not due in {m.group(1)} or earlier")
        for k in ("first_ship_in", "ship_in"):
            if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(r.get(k, ""))):
                out.append(f"{r.get('id')}: {k} is not MAJOR.MINOR.PATCH")
        if r.get("codon") and not re.search(r"\*\*" + re.escape(r["codon"]) + r"(?![0-9])", w["plan"]):
            out.append(f"{r['id']}: codon {r['codon']} is not in the plan")
        out += systems_problems(r)                                       # P266: the systems a claim is about
    return out


# A row a later row replaced (the promise's words no longer hold from that version on): its field begins "Replaced in
# X.Y.Z by PNNN". From X.Y.Z on, the row is not asked for its own test, only while the row it names is due in X.Y.Z or
# earlier and is built, its test PASSED by the runner here. Before X.Y.Z it is asked as any row. Its proof is still
# owed as any row's (unproven_problems does not read this field).
FILED = re.compile(r"By the (maintainer|owner)'s word, 20[0-9]{2}-[0-9]{2}-[0-9]{2}: ")


def filed(r):
    """A row whose `filed` holds text waits for a real report: kept, and due in no version."""
    return bool(str(r.get("filed") or "").strip())


def filed_problems(w):
    """The text's first words say whose word filed the row, and the day. A person's row is filed by the owner only.
    A filed row with no test names its kind, MISS, and never LOSES, RUNS or FALSE (only a miss is filed). The kind
    words are read in capitals only: a lowercase "loses" in the text is a plain word, not a kind."""
    out = []
    for r in w["doc"]["rows"]:
        if not filed(r):
            continue
        m = FILED.match(r["filed"]) if isinstance(r["filed"], str) else None
        if not m:
            out.append(f"{r.get('id')}: filed, when given, begins with whose word it was and the day")
        elif r.get("owner") == "person" and m.group(1) != "owner":
            out.append(f"{r.get('id')}: only the owner's word files a row whose owner is 'person'")
        if not str(r.get("test") or "").strip():         # unbuilt, so due in no version: a MISS only
            held = [k for k in ("LOSES", "RUNS", "FALSE") if re.search(r"\b" + k + r"\b", str(r["filed"]))]
            if held:
                out += [f"{r.get('id')}: an unbuilt filed row names {k}: a fault of that kind holds a version, "
                        "and is never filed" for k in held]
            elif not re.search(r"\bMISS\b", str(r["filed"])):
                out.append(f"{r.get('id')}: an unbuilt filed row names its kind, MISS: only a miss is filed")
    return out


def declined_problems(w):
    return ["a declined lesson needs what was heard and why it was not taken"
            for d in w["doc"].get("declined", []) if not (d.get("heard") and d.get("why"))]


def asked_lines(w):
    """The gate's log: for each row with a test_on, which name it asked on this leg, why, and what the runner said."""
    out = []
    for r in w["doc"]["rows"]:
        if "test_on" in r:
            t, why = asked(r, w)
            out.append(f"{r['id']} on {w.get('platform', sys.platform)}: asked {t} ({why}), "
                       f"{w['runner'].get(t, ('not collected',))[0]}")
    return out


def platform_name_problems(r):
    """test_on, when given, maps sys.platform values to test names; any other key is named."""
    on = r.get("test_on")
    if not isinstance(on, dict) or not on:
        return [f"{r.get('id')}: test_on, when given, maps a sys.platform value to a test name"]
    return [f"{r.get('id')}: test_on names {k!r}, which is not a sys.platform value ({', '.join(PLATFORMS)})"
            if k not in PLATFORMS else f"{r.get('id')}: test_on's {k} names no test"
            for k, v in on.items() if k not in PLATFORMS or not (isinstance(v, str) and v.strip())]


FAULT, DUE, OWED, HELD = "a fault", "due and not built", "owed", "owed, and not this run's to build"      # P320


def unbuilt_problems(w):
    """Every line of gate_lines but what is not this run's to build: a row held to other systems (P333), or a red-first
    test of a row due later. Read by the release gate's own tests; P320 sorts the same lines by kind."""
    return [line for kind, line in gate_lines(w) if kind != HELD]


def gate_lines(w):
    """[(kind, line)]: every line the gate has on a row's test here, and which kind it is (P320). A FAULT turns every
    job red; DUE (due by this version, no test) holds a tag only; OWED and HELD are printed and never red.
    Plan 1.20: a row's test counts only when the runner collects it and runs it to a pass. Every row that
    names a test is checked at every version; a row due by this version must name one. P240: a test every case of which
    was skipped here for a written reason (held to another system, say) is listed too: it is not counted as built on
    this leg, so a release head needs it passed, by name, on a leg where it runs. P333: a row whose systems field does
    not name this leg's system, its test skipped here for a written reason, is not this leg's to build and is no
    problem here (not_run_here lists it); the join needs it passed on a leg of each system it names. P320: a test that
    fails as its xfail mark says is owed while its row is due later, and a fault from the row's own version on. P170: a
    test with no passed case here, a case of which was skipped on something other than the machine, is a fault."""
    out, red = [], red_first_problems(w)

    def say(line, kind=FAULT):
        out.append((kind, line))
    for x in red:
        say(x)
    for r in w["doc"]["rows"]:
        if "test_on" in r:
            for x in platform_name_problems(r):
                say(x)
            for x in [f"{r['id']}: test_on's {k} names {v}, which sets the system's name by hand, so its pass says "
                      f"nothing of {k} (P266)" for k, v in sorted(r["test_on"].items()) if v in w.get("by_hand", ())]:
                say(x)
        t = asked(r, w)[0]
        rep = replaced_by(r, w)
        if rep and w["version"] >= rep[0]:
            by = rep[1]
            if not (_v(by["ship_in"]) <= rep[0] and asked(by, w)[0]
                    and w["runner"].get(asked(by, w)[0], ("",))[0] == "passed"):
                say(f"{r['id']}: replaced by {by['id']}, which is not built with its test passed here")
            continue
        if not t:
            if _v(r["ship_in"]) <= w["version"] and not filed(r):
                say(f"{r['id']} ({r['promise'][:60]}...) is due in {r['ship_in']} and has no test. "
                    "Build it, or have its date moved (see how_to_use in PROMISES.json).", DUE)
            continue
        if not t.startswith("test_" + r["codon"].replace(".", "_") + "_"):
            say(f"{r['id']}: its test {t} is not named with its codon {r['codon']}")
        got = w["runner"].get(t)
        if got is None:
            say(f"{r['id']}: its test {t} is not one the test runner collects (renamed, in a string, "
                "under a helper, or missing)")
        elif got[0] == "failed":                                      # P209: with its own last lines, when read
            say(f"{r['id']}: its test {t} fails" + (f", its last lines:\n{got[1]}" if got[1:] and got[1] else ""))
        elif got[0] == "xfailed":                                     # P320: red first, and marked so
            say(f"{r['id']}: its test {t} is red first ({got[1]}), and the row is due in {r['ship_in']}",
                HELD if _due_after(r, w["version"]) else FAULT)
        elif got[0] == "skipped" and got[1] in NO_REASON:
            say(f"{r['id']}: its test {t} is skipped with no reason")
        elif got[0] == "skipped" and t in w["always_skipped"]:
            say(f"{r['id']}: its test {t} is skipped unconditionally ({got[1]}), so it runs on no machine")
        elif got[0] == "skipped" and on_data(t, w):                   # P170: no other machine would run it either
            say(f"{r['id']}: its test {t} has no passed case here, and was skipped on a condition of its data, not of "
                f"this machine: {', '.join(on_data(t, w))}", OWED if _due_after(r, w["version"]) else FAULT)
        elif got[0] == "skipped" and held_elsewhere(r, w):
            say(f"{r['id']}: its test {t} was not run here ({got[1]})", HELD)     # P333: not this system's to build
        elif got[0] == "skipped":                       # P240: every case skipped here, by a mark or in its body
            say(f"{r['id']}: its test {t} was skipped here ({got[1]}), so it is not counted as built "
                f"on {w.get('platform', sys.platform)}",                 # P320: a fault on a system the row names only
                FAULT if r.get("systems") and not _due_after(r, w["version"]) else OWED)
        for x in w["twice"]:
            if f" {t} is defined " in x or f".{t} is defined " in x:
                say(f"{r['id']}: {x}")
    return out


def red_first_marks(tests_dir):
    """P320: [(where, the reason or None, strict)] of every xfail in the test files. Only a mark can be read here: a
    pytest.xfail() call in a test's body has no reason that this can hold to a row, so it reads as None."""
    out = []
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        marks = {id(n.func): n for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Attribute) and n.attr == "xfail":
                said = {k.arg: k.value.value for k in getattr(marks.get(id(n)), "keywords", ())
                        if isinstance(k.value, ast.Constant)}
                out.append((f"{name}:{n.lineno}", said.get("reason"), said.get("strict") is True))
    return out


def red_first_problems(w):
    """P320: an xfail keeps a job green, so each one names, in its reason, the rows it is red first for, each not built or
    due later, and is strict: the day the row's cure is in, the mark itself turns the job red and is taken off. The one
    other use is a test that fails on purpose, and its reason begins so."""
    by_id, out = {r["id"]: r for r in w["doc"]["rows"]}, []
    for where, reason, strict in w.get("red_first", ()):
        if strict and str(reason or "").startswith("fails on purpose"):
            continue
        rows = [by_id.get(i) for i in re.findall(r"\bP[0-9]+\b", str(reason or ""))]
        if not strict or not rows or not all(r and (not asked(r, w)[0] or _due_after(r, w["version"])) for r in rows):
            out.append(f"{where}: an xfail is strict and names, in its reason, the rows it is red first for, each not "
                       "built or due in a later version")
    return out


def faults(w):
    """P320: what turns a job red on every run."""
    return [line for kind, line in gate_lines(w) if kind == FAULT]


def owed(w):
    """P320: (how many rows, the lines) of what is owed and is no fault: printed on every run, never red."""
    lines = [line for kind, line in gate_lines(w) if kind != FAULT] + unproven_problems(w)
    later = {}
    for r in w["doc"]["rows"]:
        if _due_after(r, w["version"]) and not asked(r, w)[0] and not filed(r):
            later.setdefault(r["ship_in"], []).append(r["id"])
    lines += [f"not built, due in {v}: {' '.join(ids)}" for v, ids in sorted(later.items(), key=lambda x: _v(x[0]))]
    ids = {re.match(r"\w+", x).group(0) for x in lines if not x.startswith("not built")}
    return len(ids.union(*later.values())), lines


def release_gate(w, root):
    """P320: the gate that holds a tag. Where a release tag stands at the checkout (or the release step says its tag),
    all the gate asked of every run before P320: each fault, each row due that is not built or was not run here (P240),
    and each proof owed from an earlier version. Elsewhere nothing: a branch's job is not red for what is owed. In a
    git checkout whose tags could not be read it is red and says that: such a run is not known to be a branch's."""
    if os.environ.get(RELEASE_WORD) is None and tags_unread(root):
        return [tags_unread(root)]
    if os.environ.get(RELEASE_WORD) is None and not release_tags_at_head(root):
        return []
    return unbuilt_problems(w) + unproven_problems(w)


def held_elsewhere(r, w):
    """P333: the row's systems field is a valid list of the systems its claim is about, and this run's is not one of
    them. Its test skipped here for a written reason is then no fault here: the join after every leg needs it passed,
    by name, on a leg of each system it names (P266). A row with no systems field is never held elsewhere."""
    s = r.get("systems")
    return isinstance(s, list) and not systems_problems(r) and w.get("platform", sys.platform) not in s


def not_run_here(w):
    """Rows whose test was skipped here for a written reason: listed, and not a pass."""
    return [f"{r['id']}: its test {t} was not run here ({w['runner'][t][1]})"
            for r, t in ((r, asked(r, w)[0]) for r in w["doc"]["rows"])
            if t and w["runner"].get(t, ("",))[0] == "skipped"
            and w["runner"][t][1] not in NO_REASON and t not in w["always_skipped"]]


def some_skipped(w):
    """P170: a row's test that passed here with some of its cases skipped, told case by case: how many passed, and each
    skipped one with its reason. It stands, and is never told as not run."""
    out = []
    for r in w["doc"]["rows"]:
        t = asked(r, w)[0]
        its = getattr(w["runner"], "cases", {}).get(t, ()) if w["runner"].get(t, ("",))[0] == "passed" else ()
        held = [f"[{c}] ({got[1]})" for c, got, _ in its if got[0] == "skipped"]
        if held:
            out.append(f"{r['id']}: its test {t}: {len(its) - len(held)} of {len(its)} cases passed here, skipped: "
                       + ", ".join(held))
    return out


def unproven_problems(w):
    """P74: a row due in an earlier version is proven when its proven line is not empty and its proof_owed, what is
    still to be seen on a real machine, holds nothing (absent, empty or spaces). No word in the proven line decides."""
    out = []
    for r in w["doc"]["rows"]:
        if _v(r["ship_in"]) < w["version"] and not filed(r):
            owed = r["proof_owed"].strip() if isinstance(r.get("proof_owed"), str) else str(r.get("proof_owed") or "")
            if not str(r.get("proven") or "").strip():
                out.append(f"{r['id']} was due in {r['ship_in']} and no real machine has proven it yet"
                           + (f"; owed: {owed}" if owed else ""))
            elif owed:
                out.append(f"{r['id']} was due in {r['ship_in']} and part of its proof is owed: {owed}")
    return out


def unissued_problems(w):
    """P77: a row not yet built (it names no test) carries its tracking issue, whatever version it is due in. A filed
    row waits for a real report and opens no issue (the family's filing rule wins over P77), so it is not asked one."""
    return [f"{r['id']} is due in {r['ship_in']}, is not built, and has no issue. Give it its tracking issue."
            for r in w["doc"]["rows"]
            if not str(r.get("test") or "").strip() and not filed(r)
            and (isinstance(r.get("issue"), bool) or not str(r.get("issue") or "").strip() or str(r["issue"]).strip() == "0")]


def moved_problems(w):
    out = []
    for r in w["doc"]["rows"]:
        if r["ship_in"] != r["first_ship_in"]:
            if not r.get("moved_why"):
                out.append(f"{r['id']}: its date moved with no reason written")
            if r["owner"] == "person" and not r.get("moved_by_person"):
                out.append(f"{r['id']}: only the person who saw it can move its date")
    return out


OWNERS_WORD = re.compile(r"\bmoves only by (?:their|the owner's) word\b")
# Moved to 0.1.7 on 2026-12-11 by the maintainer with no word of the owner's on record (found 2026-12-22): named here
# as they stand, and refused at any later version.
MOVED_WITHOUT = {"P88": "0.1.7", "P89": "0.1.7", "P90": "0.1.7"}


def owners_word_problems(w):
    """A row whose promise says that it moves only by the owner's word, whatever its owner field says: from the running
    version on, a moved one carries that word in moved_by_person, naming the version it was moved to. A word given for
    one version moves the row to no other."""
    out = []
    for r in w["doc"]["rows"]:
        if (OWNERS_WORD.search(r["promise"]) and r["ship_in"] != r["first_ship_in"] and _v(r["ship_in"]) >= w["version"]
                and MOVED_WITHOUT.get(r["id"]) != r["ship_in"]
                and not re.search(rf"\bto {re.escape(r['ship_in'])}(?!\.?[0-9])", str(r.get("moved_by_person") or ""))):
            out.append(f"{r['id']}: its promise says it moves only by the owner's word, and moved_by_person holds no "
                       f"word that moves it to {r['ship_in']}")
    return out


def _planted(w, **row):
    """A copy of the real world with one more row (whole unless the caller says otherwise)."""
    p = copy.deepcopy(w)
    base = {"id": "PX", "seen": "planted", "promise": "planted promise", "codon": "G10.5", "owner": "person",
            "first_ship_in": "0.1.0", "ship_in": "0.1.0", "test": "test_G10_5_wrapper_joins_the_operator_line_and_the_segment",
            "proven": "planted", "moved_why": "", "moved_by_person": ""}
    base.update(row)
    p["doc"]["rows"].append(base)
    return p


def test_G21_14_every_row_is_whole_and_its_codon_is_in_the_plan():
    w = _world()
    assert whole_problems(w) == []
    assert whole_problems(_planted(w, seen="")) == ["PX: 'seen' is empty"]
    assert whole_problems(_planted(w, codon="G99.1")) == ["PX: codon G99.1 is not in the plan"]
    assert whole_problems(_planted(w, id=w["doc"]["rows"][0]["id"])) == ["two rows share an id"]
    assert whole_problems(_planted(w, kind="guard")) == []
    assert whole_problems(_planted(w, kind="lesson")) == ["PX: kind, when given, must be 'guard'"]
    assert whole_problems(_planted(w, proven_after_release="a count over two days")) == []
    assert whole_problems(_planted(w, proven_after_release=" ")) == ["PX: proven_after_release, when given, names the reason"]
    assert whole_problems(_planted(w, promise_changed="Part (c) changed on 2026-11-25 by the maintainer's ruling: ...")) == []
    for bare in (" ", "The promise changed.", "Part (c) changed by the maintainer."):
        assert whole_problems(_planted(w, promise_changed=bare)) == [
            "PX: promise_changed, when given, says which part changed, the day and by whose word"]


def test_G21_14_a_row_that_moves_only_by_the_owners_word_is_not_moved_without_it():
    w = _world()
    assert owners_word_problems(w) == []
    said = dict(owner="maintainer", promise="planted. It moves only by the owner's word.", first_ship_in="0.1.5",
                ship_in="99.0.0", moved_why="Moved by the maintainer's ruling.")
    for word in ("", "the maintainer", "14DEC26, the owner: moved to 98.0.0", "the owner: to 99.0.01"):
        assert len(owners_word_problems(_planted(w, moved_by_person=word, **said))) == 1, word
    assert owners_word_problems(_planted(w, moved_by_person="1JAN27, the owner: moved to 99.0.0.", **said)) == []
    assert owners_word_problems(_planted(w, **dict(said, first_ship_in="99.0.0"))) == []           # not moved
    assert owners_word_problems(_planted(w, **dict(said, promise="planted"))) == []
    p = copy.deepcopy(w)
    for r in p["doc"]["rows"]:
        if r["id"] in ("P88", "P91"):
            r["ship_in"] = "99.0.0"
    assert [x.split(":")[0] for x in owners_word_problems(p)] == ["P88", "P91"]      # one named above; one moved again


def test_G21_14_a_lesson_not_taken_is_written_down_with_its_reason():
    w = _world()
    assert declined_problems(w) == []
    p = copy.deepcopy(w)
    p["doc"].setdefault("declined", []).append({"heard": "something", "why": ""})
    assert len(declined_problems(p)) == 1


def test_G21_14_P320_a_job_is_red_for_a_fault_and_what_is_owed_is_printed_by_row():
    w = _world()
    OWED_SAID[:] = owed_block(*owed(w))                                        # printed at the run's end (conftest)
    assert faults(w) == []


def test_G21_14_P320_the_release_gate_holds_a_tag_until_what_is_due_is_built_and_proven():
    assert release_gate(_world(), ROOT) == []


def test_G21_14_no_version_ships_while_a_promise_due_in_it_is_not_built():
    w = _world()
    base = unbuilt_problems(w)                      # P320: the file's own rows are read by the two tests above

    def unbuilt(p):
        return [x for x in unbuilt_problems(p) if x not in base]
    for line in asked_lines(w):
        warnings.warn(line)                                                      # which name was asked here, and why
    warnings.warn(f"P266: {len(w['by_hand'])} tests set the system's name by hand, so a pass of theirs says nothing "
                  "of another system; none of them may be a row's test_on name")          # the count, at each run
    for line in not_run_here(w) + some_skipped(w):
        warnings.warn(line)                                 # listed, and not a pass; or passed, and which cases did not
    assert len(unbuilt(_planted(w, test=""))) == 1                                # due now, no test
    assert len(unbuilt(_planted(w, test="test_G10_5_does_not_exist"))) == 1
    assert len(unbuilt(_planted(w, test="test_INV2_cache_can_be_deleted_without_loss"))) == 1            # wrong codon
    assert unbuilt(_planted(w, test="", first_ship_in="99.0.0", ship_in="99.0.0")) == []                 # not due yet
    assert len(unbuilt(_planted(w, test="test_G10_5_does_not_exist", first_ship_in="99.0.0",
                                ship_in="99.0.0"))) == 1                         # a named test: checked at any version


def test_G21_14_a_replaced_row_is_not_asked_for_its_own_test_only_while_its_replacing_row_is_built(tmp_path):
    """A row whose promise a later row replaced: from the replacing version on, its own test may leave the tree, while
    the row it names is due no later and its test passed here. Every other shape is refused by name; the gate's
    other refusals hold with such a row present."""
    w = _world()
    by_id, no_row = "P" + str(9998), "P" + str(9999)      # made row numbers, built so no text names them (P78)
    base_u, base_w = unbuilt_problems(w), whole_problems(w)        # the real world as it is: only what is new is read

    def new(got, base):
        return [x for x in got if x not in base]
    now = ".".join(str(n) for n in w["version"])
    nxt = f"{w['version'][0]}.{w['version'][1]}.{w['version'][2] + 1}"
    passed = next(t for t, got in w["runner"].items() if got[0] == "passed" and t.startswith("test_G10_5_"))
    by = dict(id=by_id, codon="G10.5", owner="maintainer", test=passed, first_ship_in=now, ship_in=now)
    gone = "test_G18_1_PX_this_test_left_the_tree"
    good = f"Replaced in {now} by {by_id} (the setup it promised is built); this row held for 0.0.1."

    def world(replaced, by_row=by, test=gone, **more):
        p = _planted(w, **by_row)
        return _planted(p, codon="G18.1", owner="maintainer", test=test, replaced=replaced, **more)

    p = world(good)
    assert new(unbuilt_problems(p), base_u) == [] and new(whole_problems(p), base_w) == []
    later = dict(w, version=_v(nxt))
    assert new(unbuilt_problems(dict(p, version=_v(nxt))), unbuilt_problems(later)) == []    # and in every later version
    early = world(f"Replaced in {nxt} by {by_id}.", by_row=dict(by, first_ship_in=nxt, ship_in=nxt))
    assert new(unbuilt_problems(early), base_u) == [f"PX: its test {gone} is not one the test runner collects (renamed, in a "
                                       "string, under a helper, or missing)"]          # before its version: asked
    for bad in (f"Replaced by {by_id}.", f"replaced in {now} by {by_id}", "", 7, f"In {now}, replaced by {by_id}."):
        assert 'PX: replaced, when given, begins "Replaced in X.Y.Z by PNNN"' in whole_problems(world(bad)), bad
    assert f"PX: replaced names {no_row}, which is not a row" in whole_problems(world(f"Replaced in {now} by {no_row}."))
    late = world(good, by_row=dict(by, first_ship_in=nxt, ship_in=nxt))
    assert f"PX: replaced names {by_id}, which is not due in {now} or earlier" in whole_problems(late)
    assert new(unbuilt_problems(late), base_u) == [f"PX: replaced by {by_id}, which is not built with its test passed here"]
    for t in ("", "test_G10_5_does_not_exist"):                                   # the replacing row not built
        got = unbuilt_problems(world(good, by_row=dict(by, test=t)))
        assert f"PX: replaced by {by_id}, which is not built with its test passed here" in got, (t, got)
    failing = dict(w["runner"], **{passed: ("failed", "")})
    assert f"PX: replaced by {by_id}, which is not built with its test passed here" in unbuilt_problems(dict(p, runner=failing))
    for row, n in ((dict(test=""), 1), (dict(test="test_G10_5_does_not_exist"), 1),            # the gate's other
                   (dict(test="test_INV2_cache_can_be_deleted_without_loss"), 1),             # refusals hold with
                   (dict(test="", first_ship_in="99.0.0", ship_in="99.0.0"), 0),             # a replaced row there
                   (dict(test="test_G10_5_does_not_exist", first_ship_in="99.0.0", ship_in="99.0.0"), 1)):
        q = copy.deepcopy(p)
        q["doc"]["rows"].append(dict(q["doc"]["rows"][-1], id="PZ", replaced=None, codon="G10.5", **row))
        q["doc"]["rows"][-1].pop("replaced")
        assert len([x for x in unbuilt_problems(q) if x.startswith("PZ")]) == n, row
    assert len(unproven_problems(_planted(dict(p, version=_v(nxt)), id="PW", proven="", first_ship_in=now,
                                          ship_in=now))) >= 1                    # the proof gate is not touched
    root = _scratch(tmp_path)                                    # P11's six ways still refuse with a replaced row there
    got = runner_outcomes(str(root), {f"test_G1_1_{n}" for n in SCRATCH_NAMES})
    six = {"doc": {"rows": [{"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"}
                            for n in SCRATCH_NAMES]},
           "version": (0, 1, 0), "runner": got, "twice": twice_defined(str(root / "tests")),
           "always_skipped": always_skipped(str(root / "tests"))}
    before = unbuilt_problems(six)
    six["doc"]["rows"] += [dict(id=by_id, codon="G1.1", ship_in="0.1.0", promise=by_id, test="test_G1_1_real"),
                           dict(id="PX", codon="G1.1", ship_in="0.1.0", promise="PX", test="test_G1_1_PX_gone",
                                replaced=f"Replaced in 0.1.0 by {by_id}.")]
    assert len(before) == 9 and unbuilt_problems(six) == before


SCRATCH = '''import os
import time

import pytest


def test_G1_1_real():
    assert True


@pytest.mark.skipif(not os.environ.get("PB_GATE_NEVER_SET"), reason="another system")
def test_G1_1_skipped_for_a_reason():
    assert True


@pytest.mark.skip
def test_G1_1_skipped_bare():
    assert True


@pytest.mark.skip(reason="later")
def test_G1_1_skipped_always_with_a_reason():
    assert True


def test_G1_1_skipped_in_its_body():
    pytest.skip("not today")


_TEXT = """
def test_G1_1_in_a_string():
    assert True
"""


def _helper():
    return None

    def test_G1_1_after_a_return():
        assert True


if False:
    def test_G1_1_under_if_false():
        assert True


def test_G1_1_shadowed():
    assert False


def test_G1_1_shadowed():
    pass


def test_G1_1_fails():
    assert False


def test_G1_1_hangs():
    with open(os.environ["PB_GATE_PIDS"], "a") as f:
        f.write(f"{os.getpid()}\\n")
    time.sleep(60)
'''
SCRATCH_NAMES = ("real", "skipped_for_a_reason", "skipped_bare", "skipped_always_with_a_reason", "skipped_in_its_body",
                 "in_a_string", "after_a_return", "under_if_false", "shadowed", "fails")


def _scratch(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(SCRATCH)
    return tmp_path


def test_G21_14_the_gate_counts_only_tests_the_runner_runs(tmp_path):
    """P11: a planted test that cannot run, six ways, is refused; only the real one counts."""
    root = _scratch(tmp_path)
    names = {f"test_G1_1_{n}" for n in SCRATCH_NAMES}
    got = runner_outcomes(str(root), names)
    assert got["test_G1_1_fails"][0] == "failed" and "assert False" in got["test_G1_1_fails"][1], got   # P209
    got["test_G1_1_fails"] = ("failed",)                                         # the rest of the check, as before
    assert got == {"test_G1_1_real": ("passed",), "test_G1_1_skipped_for_a_reason": ("skipped", "another system"),
                   "test_G1_1_skipped_bare": ("skipped", "unconditional skip"),
                   "test_G1_1_skipped_always_with_a_reason": ("skipped", "later"),
                   "test_G1_1_skipped_in_its_body": ("skipped", "not today"), "test_G1_1_shadowed": ("passed",),
                   "test_G1_1_fails": ("failed",)}          # in a string, after a return, under if False: not collected
    w = {"doc": {"rows": [{"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"}
                          for n in SCRATCH_NAMES]},
         "version": (0, 1, 0), "runner": got, "twice": twice_defined(str(root / "tests")),
         "always_skipped": always_skipped(str(root / "tests"))}
    problems = unbuilt_problems(w)
    assert [p.split(":")[0] for p in problems] == ["skipped_for_a_reason", "skipped_bare",
                                                   "skipped_always_with_a_reason", "skipped_in_its_body", "in_a_string",
                                                   "after_a_return", "under_if_false", "shadowed", "fails"]
    assert problems[0] == ("skipped_for_a_reason: its test test_G1_1_skipped_for_a_reason was skipped here (another "
                           f"system), so it is not counted as built on {sys.platform}")                    # P240
    assert "skipped unconditionally (later), so it runs on no machine" in problems[2]
    assert "defined 2 times, and only the last one runs" in problems[7]
    assert not_run_here(w) == ["skipped_for_a_reason: its test test_G1_1_skipped_for_a_reason was not run here (another system)"]


def test_G21_14_P209_a_failing_inner_run_carries_its_tests_last_40_lines(tmp_path):
    """P209: a test the inner run sees fail (made to fail here on purpose, its words 60 numbered lines) is named by the
    gate with the last 40 lines the runner said of it, so a red seen only there is read by its own cause."""
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(
        'def test_G1_1_says_why():\n'
        '    assert False, "\\n".join(f"cause line {i:02d}" for i in range(60))\n')
    got = runner_outcomes(str(tmp_path), {"test_G1_1_says_why"})["test_G1_1_says_why"]
    assert got[0] == "failed" and len(got) == 2, f"the inner run kept no lines of the failure: {got}"
    lines = got[1].splitlines()
    assert len(lines) == FAILED_LINES == 40, lines
    assert "cause line 59" in got[1] and "cause line 00" not in got[1], got[1]     # the last 40, not the first
    w = {"doc": {"rows": [{"id": "PX", "codon": "G1.1", "ship_in": "0.1.0", "promise": "x", "test": "test_G1_1_says_why"}]},
         "version": (0, 1, 0), "runner": {"test_G1_1_says_why": got}, "twice": [], "always_skipped": set()}
    said = unbuilt_problems(w)
    assert len(said) == 1 and said[0].startswith("PX: its test test_G1_1_says_why fails, its last lines:\n"), said
    assert said[0].endswith(got[1]) and "cause line 59" in said[0], said


WIN = "test_G1_1_on_windows_itself"
OK, BAD = ("passed",), ("failed", "assert False")


def _one_row(platform, runner, **row):
    """A world of one row, its runner's word given, on one system (sys.platform's value)."""
    r = {"id": "PX", "codon": "G1.1", "ship_in": "0.1.0", "promise": "x", "test": "test_G1_1_here"}
    r.update(row)
    return {"doc": {"rows": [r]}, "version": (0, 1, 0), "runner": runner, "twice": [], "always_skipped": set(),
            "platform": platform}


TEST_ON = {
    "a_the_name_it_gives_fails": ("win32", {"test_G1_1_here": OK, WIN: BAD}, {"win32": WIN},
                                  [f"PX: its test {WIN} fails, its last lines:\nassert False"]),
    "b_the_name_it_gives_is_not_collected": ("win32", {"test_G1_1_here": OK}, {"win32": WIN},
                                             [f"PX: its test {WIN} is not one the test runner collects (renamed, in a "
                                              "string, under a helper, or missing)"]),
    "c_the_name_it_gives_has_the_wrong_codon": ("win32", {"test_G1_1_here": OK, "test_G2_1_on_windows": OK},
                                                {"win32": "test_G2_1_on_windows"},
                                                ["PX: its test test_G2_1_on_windows is not named with its codon G1.1"]),
    "d_on_its_system_its_name_is_asked_not_test": ("win32", {"test_G1_1_here": BAD, WIN: OK}, {"win32": WIN}, []),
    "d_elsewhere_test_is_asked_not_its_name": ("linux", {"test_G1_1_here": BAD, WIN: OK}, {"win32": WIN},
                                               ["PX: its test test_G1_1_here fails, its last lines:\nassert False"]),
    "e_a_key_that_is_not_a_sys_platform_value": ("win32", {"test_G1_1_here": OK, WIN: OK}, {"windows": WIN},
                                                 ["PX: test_on names 'windows', which is not a sys.platform value "
                                                  "(win32, darwin, linux)"]),
}


@pytest.mark.parametrize("case", sorted(TEST_ON))
def test_G21_14_test_on_names_the_test_one_system_asks_instead(case):
    """A row whose test can run on one system only names it in test_on, keyed by sys.platform's value. On that system
    the gate asks that name, not 'test', for every check; elsewhere it asks 'test'. Any other key is named."""
    platform, runner, test_on, said = TEST_ON[case]
    assert unbuilt_problems(_one_row(platform, runner, test_on=test_on)) == said


def test_G21_14_test_on_the_gate_says_which_name_it_asked_and_why():
    assert asked_lines(_one_row("win32", {"test_G1_1_here": OK, WIN: OK}, test_on={"win32": WIN})) == [
        f"PX on win32: asked {WIN} (test_on), passed"]
    assert asked_lines(_one_row("linux", {"test_G1_1_here": OK}, test_on={"win32": WIN})) == [
        "PX on linux: asked test_G1_1_here (test), passed"]
    assert asked_lines(_one_row("linux", {"test_G1_1_here": OK})) == []                 # no test_on: nothing to say
    skipped = {"test_G1_1_here": OK, WIN: ("skipped", "kernel32's own conversion: the Windows leg")}
    assert not_run_here(_one_row("win32", skipped, test_on={"win32": WIN})) == [
        f"PX: its test {WIN} was not run here (kernel32's own conversion: the Windows leg)"]


def test_G21_14_the_gate_has_a_time_limit_and_leaves_nothing_behind(tmp_path, monkeypatch):
    root = _scratch(tmp_path)
    pids = tmp_path / "pids"
    monkeypatch.setenv("PB_GATE_PIDS", str(pids))
    where = GATE_TMP or tempfile.gettempdir()
    before = set(os.listdir(where))
    with pytest.raises(AssertionError, match="the rows' run was cut at 5 s"):
        runner_outcomes(str(root), {"test_G1_1_hangs"}, seconds=5)
    pid = int(pids.read_text().split()[0])     # the test that hung: it runs inside the child itself (pytest, one process)
    if os.name == "nt":                     # os.kill(pid, 0) would end it there: Windows' own list is read instead
        assert _pid_on_windows(pid) == "gone", (pid, _pid_on_windows(pid))
    else:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    assert [n for n in set(os.listdir(where)) - before if n.startswith("pitboard-gate-")] == []


def test_G21_14_the_rows_run_in_two_halves_reads_every_file_once_and_a_cut_ends_both(tmp_path, monkeypatch):
    """Two runs side by side, half the files each: together what one run of the whole folder collects, one answer from
    both reports (a red in either half is a red), and at the time limit neither half goes on."""
    d = tmp_path / "tests"
    (d / "more").mkdir(parents=True)
    ok, bad = "def test_G1_1_%s():\n    assert True\n", "def test_G1_1_%s():\n    assert False, 'its own words'\n"
    for name, body in (("test_a.py", ok % "a"), ("test_b.py", ok % "b"), ("test_c.py", ok % "both"),
                       ("test_d.py", bad % "both"), ("more/test_e.py", ok % "e"), ("f_test.py", ok % "f"), ("no.py", ok % "no")):
        (d / name).write_text(body)
    halves = _halves(str(tmp_path))
    assert len(halves) == 2 and sorted(os.path.basename(f) for h in halves for f in h) == [
        "f_test.py", "test_a.py", "test_b.py", "test_c.py", "test_d.py", "test_e.py"]
    everything = {"test_G1_1_" + n for n in ("a", "b", "both", "e", "f", "no")}
    got = runner_outcomes(str(tmp_path), everything)
    assert {n: o[0] for n, o in got.items()} == {
        "test_G1_1_a": "passed", "test_G1_1_b": "passed", "test_G1_1_both": "failed", "test_G1_1_e": "passed",
        "test_G1_1_f": "passed"}
    assert "its own words" in got["test_G1_1_both"][1] and len(got.cases["test_G1_1_both"]) == 2
    hang = "import os, time\n\n\ndef test_G1_1_%s():\n    open(os.environ['PB_GATE_PIDS'] + '%s', 'w').write(str(os.getpid()))\n    time.sleep(60)\n"
    for name in ("a", "b"):
        (d / f"test_{name}.py").write_text(hang % (name, name))
    monkeypatch.setenv("PB_GATE_PIDS", str(tmp_path / "pid"))
    with pytest.raises(AssertionError, match="the rows' run was cut at 8 s"):
        runner_outcomes(str(tmp_path), {"test_G1_1_a", "test_G1_1_b"}, seconds=8)
    pids = [int((tmp_path / f"pid{n}").read_text()) for n in ("a", "b")]
    assert pids[0] != pids[1]
    for pid in pids:
        if os.name == "nt":
            assert _pid_on_windows(pid) == "gone", pid
        else:
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)


def test_G21_14_the_rows_run_starts_on_windows_however_many_rows_there_are(tmp_path):
    """Seen 2026-12-25 on GitHub's Windows, all three Pythons: the rows' tests and half the test files stood in the
    nested run's command line, about 54,000 characters; Windows starts nothing over 32,767, so no row's test ran there
    and seven tests of this file were red for it, with words of a file held open."""
    doc = json.loads(_read("PROMISES.json"))
    names = {asked(r, {"platform": "win32"})[0] for r in doc["rows"] if asked(r, {"platform": "win32"})[0]}
    for i, files in enumerate(_halves(ROOT)):
        cmd = _nested_cmd(ROOT, str(tmp_path / f"{i}.xml"), str(tmp_path / "b"), names, files)
        assert len(subprocess.list2cmdline(cmd)) < 8000


def test_G21_14_the_rows_run_goes_once_also_when_it_was_cut(monkeypatch):
    """A cut run was started again by each test of this file: a suite of 40 minutes was over an hour in it and never
    came to its end. Now the first outcome is kept, a failure too, and it is said at once, not at the suite's end."""
    runs, said = [], []

    def cut():
        runs.append(1)
        raise AssertionError("the rows' run was cut at 5 s")
    monkeypatch.setattr(conftest, "SAY_NOW", said)
    one = Once(cut)
    for _ in range(3):
        with pytest.raises(AssertionError, match="the rows' run was cut at 5 s"):
            one()
    assert runs == [1] and said == ["the rows' run was cut at 5 s"]
    two = Once(lambda: runs.append(2) or {"a": 1})
    assert two() is two() and runs == [1, 2] and len(said) == 1


def test_G21_14_a_line_to_say_now_is_printed_with_the_next_report(monkeypatch):
    lines = []
    monkeypatch.setattr(conftest, "SAY_NOW", ["one", "two"])
    monkeypatch.setattr(conftest, "_terminal", [type("T", (), {"write_line": staticmethod(lines.append)})()])
    conftest.pytest_runtest_logreport(None)
    conftest.pytest_runtest_logreport(None)
    assert lines == ["", "one", "two"]


def test_G21_14_the_time_limit_never_stops_the_suites_own_group(monkeypatch, tmp_path):
    """If the child did not get its own process group, only the child is stopped, by its exact process id."""
    if os.name == "nt":
        pytest.skip("Windows has no process groups: there _stop ends the child's own tree by its process id, which "
                    "never holds the suite, its parent; the time-limit test holds that road on Windows")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                   # P51: never the real home, even to sleep
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE)  # suite's group
    groups = []
    monkeypatch.setattr(os, "killpg", lambda g, sig: groups.append(g))
    _stop(child)
    assert groups == [] and child.returncode is not None and child.returncode < 0
    own = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE,
                           start_new_session=True)
    monkeypatch.undo()
    _stop(own)
    assert own.returncode is not None and own.returncode < 0


def _start_suite(cmd, root):
    """A stand-in for the suite: a process that starts the nested run `cmd` (in its own session, its output dropped)
    and waits on it. P246: both start in `root`, the scratch root the nested run tests, as the gate's own runs do, never
    in the suite's folder: from there the test runner's collection could walk the folder around the checkout, and a
    shared one may hold an entry this account cannot read."""
    return subprocess.Popen([sys.executable, "-c", "import subprocess, sys; "
                             "subprocess.Popen(sys.argv[1:], start_new_session=True, stdin=subprocess.DEVNULL, "
                             "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).wait()", *cmd],
                            stdin=subprocess.DEVNULL, cwd=root)


def test_G21_14_a_nested_run_whose_suite_is_gone_ends_itself(tmp_path, monkeypatch):
    """The suite that started the nested run is killed outright (SIGKILL: no handler, no finally). The nested run sees
    its parent gone and ends: the test it was running is gone within 20 s, not at the end of its 60 s sleep. And a nested
    run that ends as it should exits by itself: the watch keeps nothing running."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                   # P51: never the real home, even to sleep
    (tmp_path / "root").mkdir()
    root = _scratch(tmp_path / "root")
    pids = tmp_path / "pids"
    monkeypatch.setenv("PB_GATE_PIDS", str(pids))
    said = tmp_path / "watch.txt"                                        # what the nested run's watch did, if anything
    monkeypatch.setenv("PB_GATE_WATCH_LOG", str(said))
    cmd = _nested_cmd(str(root), str(tmp_path / "report.xml"), str(tmp_path / "base"), {"test_G1_1_hangs"})
    suite = _start_suite(cmd, str(root))
    def gone(pid):
        if os.name == "nt":                     # os.kill(pid, 0) would end it there: Windows' own list is read instead
            return _pid_on_windows(pid) == "gone"
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        return False

    pid = held = None
    try:
        end = time.monotonic() + 60
        while not (pids.exists() and pids.read_text().strip()) and time.monotonic() < end and suite.poll() is None:
            time.sleep(0.2)
        assert pids.exists() and pids.read_text().strip(), "the nested run never reached its test"
        pid = int(pids.read_text().split()[0])
        held = os.pidfd_open(pid) if hasattr(os, "pidfd_open") else None     # it cannot come to mean another process
        suite.kill()
        suite.wait()
        end = time.monotonic() + 20
        while time.monotonic() < end and not gone(pid):
            time.sleep(0.2)
        watch = said.read_text(encoding="utf-8", errors="replace").strip() if said.exists() else ""
        assert gone(pid), (f"the nested run's test {pid} outlived the suite that started it; its watch said: "
                           f"{watch or 'nothing (it never came to its end)'}")
    finally:
        if suite.poll() is None:
            suite.kill()
            suite.wait()
        if pid is not None and not gone(pid):
            if os.name == "nt":
                subprocess.run([_system32("taskkill.exe"), "/F", "/T", "/PID", str(pid)], stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=60)
            elif held is not None:                                         # the nested run itself, by the hold on it
                signal.pidfd_send_signal(held, signal.SIGKILL)
            elif os.getpgid(pid) == pid:                                   # no such hold here: only a group it leads
                os.killpg(pid, signal.SIGKILL)
        if held is not None:
            os.close(held)
    ok = subprocess.run(_nested_cmd(str(root), str(tmp_path / "ok.xml"), str(tmp_path / "base2"), {"test_G1_1_real"}),
                        cwd=str(root), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    assert ok.returncode == 0, ok.stdout.decode("utf-8", "replace")[-2000:]


def test_G21_14_P246_a_nested_run_started_beside_an_entry_it_cannot_read_still_reaches_its_test(tmp_path, monkeypatch):
    """P246: the suite runs from a checkout in a shared folder (a machine's shared temporary folder) that also holds an
    entry this account cannot read: here a link into a folder of mode 000, as another account's link into its own
    private folder is. The nested run the suite starts reaches its test and reports it passed; it never walks the
    folder around the checkout."""
    if os.name == "nt":
        pytest.skip("a folder of mode 000 and a link into it are a POSIX world: on Windows neither stops a read")
    shared = tmp_path / "shared"
    locked = shared / "locked"
    locked.mkdir(parents=True)
    make_link(str(locked / "theirs"), str(shared / "theirs"))
    (shared / "checkout").mkdir()
    (shared / "root").mkdir()
    root = _scratch(shared / "root")
    locked.chmod(0)
    try:
        try:
            os.stat(str(shared / "theirs"))
        except PermissionError:
            pass
        else:
            pytest.skip("this account reads a folder of mode 000 (it is root): the shared folder's world cannot be made")
        monkeypatch.chdir(shared / "checkout")                       # the suite's own folder, beside the entry
        monkeypatch.setenv("HOME", str(tmp_path / "home"))           # P51: never the real home
        report = tmp_path / "report.xml"
        suite = _start_suite(_nested_cmd(str(root), str(report), str(tmp_path / "base"), {"test_G1_1_real"}), str(root))
        try:
            suite.wait(timeout=120)
        finally:
            if suite.poll() is None:
                suite.kill()
                suite.wait()
        assert report.exists(), "the nested run wrote no report: it never reached its test"
        got = junit_outcomes(str(report), {"test_G1_1_real"})
        assert got == {"test_G1_1_real": ("passed",)}, report.read_text(encoding="utf-8", errors="replace")[-1500:]
    finally:
        locked.chmod(0o700)


def test_G21_14_the_version_after_needs_proof_on_a_real_machine():
    w = _world()                                    # P320: what the file's own rows owe is printed, and holds a tag
    now = ".".join(str(n) for n in w["version"])        # the planted row is due in the version being built
    after = dict(w, version=(w["version"][0], w["version"][1], w["version"][2] + 1))
    planted = [x for x in unproven_problems(_planted(after, proven="", first_ship_in=now, ship_in=now))
               if x.startswith("PX ")]
    assert len(planted) == 1                                                     # the next version is refused
    assert not [x for x in unproven_problems(_planted(w, proven="", first_ship_in=now, ship_in=now))
                if x.startswith("PX ")]                                          # its own version is not


def test_G21_14_P74_a_proven_line_that_still_owes_part_is_not_proof():
    """P74: the gate after a release reads proof_owed, in rows made here: the gate sees what is set on one of the
    file's proven rows, and on planted rows. Whether the file's own rows past due are proven is
    test_G21_14_the_version_after_needs_proof_on_a_real_machine's to say (it names them, and stays red until a real
    machine has proven them), so here only what this row adds is read: the problems the file's rows already have are
    the same before and after each plant, and each check reads what the plant adds."""
    w = _rows_world()
    before = unproven_problems(w)
    assert "PX" not in {r["id"] for r in w["doc"]["rows"]}         # each plant's id is one the file does not hold,
    assert not [g for g in before if g.startswith("PX ")]         # so no line of the file's own can hide a plant's

    def added(world):
        return [g for g in unproven_problems(world) if g not in before]

    past = next(r for r in w["doc"]["rows"] if _v(r["ship_in"]) < w["version"] and str(r.get("proven") or "").strip()
                and not str(r.get("proof_owed") or "").strip() and not filed(r))
    assert not [g for g in before if g.startswith(past["id"] + " ")]
    p = copy.deepcopy(w)
    next(r for r in p["doc"]["rows"] if r["id"] == past["id"])["proof_owed"] = "the Mac half"
    got = added(p)
    assert len(got) == 1 and got[0].startswith(past["id"] + " ") and "the Mac half" in got[0], got
    for word in ("", "  ", None):                                 # nothing owed
        assert added(_planted(w, proof_owed=word)) == [], word
    assert "PX: proof_owed, when given, is words" in whole_problems(_planted(w, proof_owed=["the Mac half"]))
    assert "PX: proof_owed, when given, is words" not in whole_problems(_planted(w, proof_owed=""))
    got = added(_planted(w, proven="seen on Linux", proof_owed="a round on a Mac"))
    assert len(got) == 1 and got[0].startswith("PX ") and "a round on a Mac" in got[0], got
    got = added(_planted(w, proven="", proof_owed="a round on a Mac"))
    assert len(got) == 1 and "a round on a Mac" in got[0] and "no real machine" in got[0], got
    got = added(_planted(w, proven="   "))
    assert len(got) == 1 and got[0].startswith("PX ") and "no real machine" in got[0], got
    assert added(_planted(w, proven="Seen on Linux; not proven yet on a Mac.")) == []   # words decide nothing
    now = ".".join(str(n) for n in w["version"])
    assert added(_planted(w, proof_owed="a round on a Mac", first_ship_in=now, ship_in=now)) == []


def test_G21_14_P77_a_row_not_yet_built_carries_its_issue():
    """P77: from 0.1.5, a row that is not built names its issue, in this version and in every later one."""
    w = _rows_world()
    assert unissued_problems(w) == []
    later = dict(test="", proven="", first_ship_in="99.0.0", ship_in="99.0.0")
    for empty in (None, "", " ", 0, "0"):
        got = unissued_problems(_planted(w, issue=empty, **later))
        assert len(got) == 1 and got[0].startswith("PX "), (empty, got)
    for given in (227, "227"):
        assert unissued_problems(_planted(w, issue=given, **later)) == [], given
    now = ".".join(str(n) for n in w["version"])
    got = unissued_problems(_planted(w, test="", issue="", first_ship_in=now, ship_in=now))      # in this version too
    assert len(got) == 1 and got[0].startswith("PX "), got
    p = _planted(w, **later)
    p["doc"]["rows"][-1].pop("issue", None)                       # no field at all
    assert len(unissued_problems(p)) == 1
    assert unissued_problems(_planted(w, issue="", test="test_G10_5_wrapper_joins_the_operator_line_and_the_segment",
                                      first_ship_in="99.0.0", ship_in="99.0.0")) == []   # built: not looked at here
    # a filed row waits for a real report and opens no issue (the filing rule wins over P77), now and later
    by_word = "By the maintainer's word, 2026-12-05: waits for a real report."
    for when in (later, dict(later, first_ship_in=now, ship_in=now)):
        for empty in (None, "", "0"):
            assert unissued_problems(_planted(w, owner="maintainer", filed=by_word, issue=empty, **when)) == [], empty
    got = unissued_problems(_planted(w, filed="   ", issue="", **later))          # blank text is no filing
    assert len(got) == 1 and got[0].startswith("PX "), got


def test_G21_14_a_date_moves_only_with_a_reason_and_a_persons_row_only_by_their_word():
    w = _world()
    assert moved_problems(w) == []
    assert moved_problems(_planted(w, ship_in="0.2.0")) == [
        "PX: its date moved with no reason written", "PX: only the person who saw it can move its date"]
    assert moved_problems(_planted(w, ship_in="0.2.0", moved_why="late")) == [
        "PX: only the person who saw it can move its date"]
    assert moved_problems(_planted(w, owner="maintainer", ship_in="0.2.0", moved_why="late")) == []
