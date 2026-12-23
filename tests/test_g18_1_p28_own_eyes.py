"""P28 (G18.1): what a person must hear before `setup --apply` or `uninstall --apply` changes anything is printed by
that command, and at a real terminal it goes on only when they press a key. With no terminal (an agent's tool call)
it does not wait and does not hang, and the must-hear block is still the last thing it prints.

Seen 2026-11-23, read in the code: `setup --apply` and `uninstall --apply` changed things at once and waited for no
key; only `--delete-asks-and-log` asked at the person's terminal. So what a person must hear before the act reached
them only when an agent passed it on, in the agent's words.

The real-terminal road is run here on a real terminal device (a pty): the command's own stdin, stdout and stderr.
The block is one numbered run of lines, "tell the person 1 of N: ..." to "N of N", the same lines on both roads; a
command it names stands alone on a line of its own under its sentence, and is run here exactly as printed.
"""
import io
import json
import os
import re
import select
import signal
import stat
import subprocess
import time

import pytest

import winform
from conftest import NO_CLAUDE_PATH, stand_in_claude, claude_code_shell, typed_in_the_shell, with_python
from claude_list import LIST, listed_for_the_account, taken_off_by_claude_code   # P56: the stand-in's plugin list, as Claude Code's
from pitboard import cli, folder as F, leave as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PITBOARD = os.path.join(ROOT, "bin", "pitboard")
MINE = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=4) + "\n"
HERE = re.compile(r"Read the (\d+) numbered lines below before anything changes:")
PASTE = re.compile(r"Give the person the (\d+) numbered lines below whole, word for word, numbers included:")
NUMBERED = re.compile(r"tell the person (\d+) of (\d+): \S")
PRESS = "Press Enter alone to go on. Ctrl-C, or anything typed before Enter, stops it: nothing has changed yet."
NOT_GONE_ON = "No Enter alone was read. Nothing changed."
LIMIT = 60
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
ep = d.setdefault("enabledPlugins", {})
if sys.argv[2] == "install":
    ep[sys.argv[3]] = True
else:
    ep.pop(sys.argv[3], None)
    if not ep: d.pop("enabledPlugins")
os.makedirs(os.path.dirname(ls), exist_ok=True)
json.dump(d, open(ls, "w"))
as_claude_code_does()                     # P56: and its plugin list, as Claude Code does
'''


class Tty(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "COLUMNS", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    return home, tmp_path


def tree(top):
    """Everything under `top`: path -> (mode, bytes or link target). Backups are named by the second: told apart."""
    found = {}
    for d, dirs, names in os.walk(top):
        for n in dirs + names:
            p = os.path.join(d, n)
            st = os.lstat(p)
            found[p] = (stat.S_IMODE(st.st_mode), os.readlink(p) if stat.S_ISLNK(st.st_mode) else
                        open(p, "rb").read() if stat.S_ISREG(st.st_mode) else None)
    return found


def setting(home):
    return json.loads((home / ".claude" / "settings.json").read_text()).get("statusLine", {}).get("command")


def block_in(lines, head):
    """The must-hear block in the lines: (where its head line stands, the block's own lines after the head, a fault
    or None). The block ends where a line is neither numbered nor set in under a numbered one."""
    at = next((i for i, ln in enumerate(lines) if head.fullmatch(ln)), None)
    if at is None:
        return None, [], f"no head line of the block ({head.pattern!r})"
    n, body = int(head.fullmatch(lines[at]).group(1)), []
    for ln in lines[at + 1:]:
        if not (NUMBERED.match(ln) or (body and ln.startswith("  "))):
            break
        body.append(ln)
    nums = [(int(m.group(1)), int(m.group(2))) for m in map(NUMBERED.match, body) if m]
    if nums != [(i, n) for i in range(1, n + 1)] or n < 2:
        return at, body, f"the block is not numbered 1 of {n} to {n} of {n}: {body}"
    for ln in body:
        if not ln.startswith("    ") and (len(ln) > 100 or "…" in ln):       # a command stands whole, however long
            return at, body, f"a line of the block is cut or wider than 100 columns: {ln!r}"
        if "`" in ln or "$(" in ln:
            return at, body, f"a line of the block holds a mark a shell would run inside double quotes: {ln!r}"
    return at, body, None


def at_terminal(argv, keys, at_prompt=None, cwd=None):
    """Run pitboard with a real terminal device as its stdin, stdout and stderr. When the line that asks for the key
    shows: call `at_prompt`, see that the command still waits a second and a half later, then give `keys` (bytes
    typed, or a signal's number). Returns (the lines shown before the keys, every line shown, the exit code,
    whether it asked)."""
    import pty                       # Unix only (termios): imported here, so the file is collected on Windows
    master, slave = pty.openpty()
    p = subprocess.Popen([PITBOARD] + argv, stdin=slave, stdout=slave, stderr=slave, cwd=cwd, close_fds=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
    os.close(slave)
    shown, before, asked = b"", None, False
    end = time.monotonic() + LIMIT

    def more(wait):
        nonlocal shown
        if not select.select([master], [], [], wait)[0]:
            return None
        try:
            got = os.read(master, 65536)
        except OSError:                                        # Linux: the terminal is gone with the command
            return b""
        shown += got
        return got

    try:
        while time.monotonic() < end:
            got = more(0.2)
            if got == b"" or (got is None and p.poll() is not None):
                break
            if not asked and (PRESS + " ").encode() in shown:
                asked = True
                before = shown
                if at_prompt:
                    at_prompt()
                quiet = time.monotonic() + 1.5
                while time.monotonic() < quiet:
                    more(0.1)
                assert p.poll() is None, "the command did not wait at its question"
                assert shown == before, f"it printed more while it waited: {shown[len(before):]!r}"
                if isinstance(keys, bytes):
                    os.write(master, keys)
                else:
                    p.send_signal(keys)
        code = p.wait(timeout=max(1, end - time.monotonic()))
        while more(0.2):
            pass
    finally:
        if p.poll() is None:
            p.kill()                                           # this test's own child, by its own handle
            p.wait(timeout=10)
        os.close(master)

    def lines(b):
        return (b or b"").decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    return lines(before), lines(shown), code, asked


def no_terminal(argv, cwd=None, stdin_terminal=False):
    """Run pitboard as an agent's tool call does: stdout and stderr are pipes; stdin is a pipe nobody writes to and
    nobody closes (a command that read it would hang), or a terminal nobody types at."""
    master = slave = None
    if stdin_terminal:
        import pty
        master, slave = pty.openpty()
    p = subprocess.Popen([PITBOARD] + argv, stdin=slave if stdin_terminal else subprocess.PIPE, cwd=cwd,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        try:
            p.wait(timeout=LIMIT)
            hung = False
        except subprocess.TimeoutExpired:
            hung = True
            p.kill()
            p.wait(timeout=10)
        out = p.stdout.read()
    finally:
        if p.stdin:
            p.stdin.close()
        p.stdout.close()
        for fd in (master, slave):
            if fd is not None:
                os.close(fd)
    return out.split("\n")[:-1] if out.endswith("\n") else out.split("\n"), p.returncode, hung


@pytest.mark.skipif(os.name == "nt", reason="a real terminal here is a pty, and Python's pty module is Unix only "
                    "(it needs termios)")
def test_G18_1_P28_apply_prints_what_the_person_must_hear_and_at_a_real_terminal_goes_on_only_on_a_key(world):
    home, tmp = world
    faults = []
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    start = tree(home)

    # ---- (a) setup at the person's own terminal: each way of not going on changes nothing; Enter alone goes on
    blocks = {}
    for what, keys, want in (("Ctrl-C", signal.SIGINT, 130), ("Ctrl-D", b"\x04", 0), ("a word and Enter", b"no\n", 0),
                             ("Enter alone", b"\n", 0)):
        seen = {}
        before, shown, code, asked = at_terminal(["setup", "--minimal", "--apply"], keys,
                                                 at_prompt=lambda: seen.update(tree=tree(home)))
        if not asked:
            faults.append(f"setup --apply at a terminal, {what}: it did not ask for a key: {shown[-6:]}")
            continue
        if seen["tree"] != start:
            faults.append(f"setup --apply at a terminal: something had changed before the key: "
                          f"{sorted(set(seen['tree']) ^ set(start))[:4]}")
        at, body, fault = block_in(before, HERE)
        if fault or before[at + 1 + len(body):] != [PRESS + " "] or not any(ln.startswith("1. ") for ln in before[:at]):
            faults.append(f"setup --apply at a terminal: before the key it shows the plan, the block and the "
                          f"question, in that order: {fault or before[-8:]}")
        blocks["setup at a terminal"] = body
        if code != want:
            faults.append(f"setup --apply at a terminal, {what}: exit {code}, not {want}")
        if what == "Enter alone":
            if setting(home) in (None, "echo mine") or "Done: " not in "\n".join(shown[len(before):]):
                faults.append(f"setup --apply at a terminal, Enter alone: it did not go on: {shown[-5:]}")
        elif tree(home) != start or NOT_GONE_ON not in shown:
            faults.append(f"setup --apply at a terminal, {what}: it changed something, or does not say that "
                          f"nothing changed: {shown[-4:]}")

    # ---- (b) nothing to change: no block, no question, at a terminal too
    before, shown, code, asked = at_terminal(["setup", "--minimal", "--apply"], b"\n")
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    set_up = tree(home)
    if asked or code != 0 or "Nothing to change." not in shown or any(NUMBERED.match(ln) for ln in shown):
        faults.append(f"setup --apply with nothing to change: it asks, or prints a block: exit {code}, {shown[-6:]}")

    # ---- (c) uninstall at the person's own terminal
    for what, keys, want in (("Ctrl-C", signal.SIGINT, 130), ("Ctrl-D", b"\x04", 0), ("Enter alone", b"\n", 0)):
        seen = {}
        before, shown, code, asked = at_terminal(["uninstall", "--apply"], keys,
                                                 at_prompt=lambda: seen.update(tree=tree(home)))
        if not asked:
            faults.append(f"uninstall --apply at a terminal, {what}: it did not ask for a key: {shown[-6:]}")
            continue
        at, body, fault = block_in(before, HERE)
        if seen["tree"] != set_up or fault or before[at + 1 + len(body):] != [PRESS + " "] \
                or not any(ln.startswith("  would go: ") for ln in before[:at]):
            faults.append(f"uninstall --apply at a terminal: before the key it changes nothing and shows what would "
                          f"go, the block and the question, in that order: {fault or before[-8:]}")
        blocks["uninstall at a terminal"] = body
        if code != want:
            faults.append(f"uninstall --apply at a terminal, {what}: exit {code}, not {want}")
        if what == "Enter alone":
            if (home / ".claude" / "settings.json").read_text() != MINE or (home / ".pitboard").exists():
                faults.append(f"uninstall --apply at a terminal, Enter alone: it did not go on: {shown[-6:]}")
        elif tree(home) != set_up or NOT_GONE_ON not in shown:
            faults.append(f"uninstall --apply at a terminal, {what}: it changed something, or does not say that "
                          f"nothing changed: {shown[-4:]}")
    before, shown, code, asked = at_terminal(["uninstall", "--apply"], b"\n")      # nothing of Pit Board is here
    if asked or code != 0 or any(NUMBERED.match(ln) for ln in shown):
        faults.append(f"uninstall --apply with nothing to take off: it asks, or prints a block: {shown[-6:]}")

    # ---- (d) no terminal: no wait, no hang, the change is made, and the block is the last thing printed
    for stdin_terminal in (False, True):
        how = "stdin a terminal, stdout a pipe" if stdin_terminal else "no terminal"
        listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
        out, code, hung = no_terminal(["setup", "--minimal", "--apply"], stdin_terminal=stdin_terminal)
        taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
        at, body, fault = block_in(out, PASTE)
        if hung or code != 0 or setting(home) in (None, "echo mine"):
            faults.append(f"setup --apply, {how}: it waited, or did not make the change: exit {code}, {out[-4:]}")
        elif fault or out[at + 1 + len(body):] != [] or "Done: " not in "\n".join(out[:at]):
            faults.append(f"setup --apply, {how}: the block is not the last thing it prints: {fault or out[-6:]}")
        elif body != blocks.get("setup at a terminal"):
            faults.append(f"setup --apply, {how}: the block's lines are not the ones the terminal road shows: "
                          f"{body} / {blocks.get('setup at a terminal')}")
        blocks["setup"] = body
        commands = [ln[4:] for ln in body if ln.startswith("    ")]
        if len(commands) != 1 or not commands[0].endswith(" uninstall --apply"):
            faults.append(f"setup's block names the one command of the way back, alone on its line: {body}")
            continue
        r = subprocess.run([claude_code_shell("/bin/sh"), "-c", commands[0]], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=LIMIT, cwd=str(tmp), env=with_python(None))        # the way back, run exactly as printed
        out = (r.stdout + r.stderr).split("\n")[:-1]
        at, body, fault = block_in(out, PASTE)
        if r.returncode != 0 or (home / ".claude" / "settings.json").read_text() != MINE or (home / ".pitboard").exists():
            faults.append(f"the way back, run as printed ({commands[0]!r}), did not take Pit Board off: {out[-5:]}")
        elif fault or out[at + 1 + len(body):] != [] or not any(ln.startswith("  gone: ") for ln in out[:at]):
            faults.append(f"uninstall --apply, no terminal: the block is not the last thing it prints: "
                          f"{fault or out[-6:]}")
        elif body != blocks.get("uninstall at a terminal"):
            faults.append(f"uninstall --apply, no terminal: the block's lines are not the terminal road's: {body}")
    assert not faults, "\n".join(faults)


def run(*argv, stdin=None, stdout=None, main=cli.main):
    out, err = stdout or io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = stdin or io.StringIO("")
    try:
        code = main(list(argv), stdout=out, stderr=err) if main is cli.main else main(
            list(argv), stdin=cli.sys.stdin, stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, (out.getvalue() + err.getvalue()).split("\n")


def test_G18_1_P28_the_json_answer_carries_the_lines_and_never_waits(world):
    """`--json` is read by a program: no question even at a terminal, and the lines stand in data.tell as well as at
    the end of the message."""
    home, tmp = world
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    for argv in (["setup", "--minimal", "--apply", "--json"], ["uninstall", "--apply", "--json"]):
        code, out = run(*argv, stdin=Tty(""), stdout=Tty())
        d = json.loads(out[0])
        assert code == 0 and d["ok"] and PRESS not in d["message"], d
        at, body, fault = block_in(d["message"].split("\n"), PASTE)
        assert not fault and d["message"].split("\n")[at + 1 + len(body):] == [], (fault, d["message"])
        said = [ln for ln in body if NUMBERED.match(ln)]
        assert len(d["data"]["tell"]) == len(said) >= 2
        for n, (line, whole) in enumerate(zip(said, d["data"]["tell"]), 1):   # each sentence, unwrapped, its command too
            assert whole.split("\n")[0].startswith(line.split(": ", 1)[1].rstrip()[:40]), (line, whole)
    assert (home / ".claude" / "settings.json").read_text() == MINE


def test_G18_1_P28_with_the_delete_flag_the_block_stands_before_the_count_and_the_count_is_the_key(world):
    """`uninstall --apply --delete-asks-and-log` already goes on only when the person types the count of their asks
    at their own terminal. The block is shown above that question, and no second key is asked for."""
    home, tmp = world
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    lanes = home / ".pitboard" / "lanes"
    lanes.mkdir(exist_ok=True)
    (lanes / "api.jsonl").write_text(json.dumps({"type": "asked", "uid": "u1"}) + "\n")
    set_up = tree(home)
    code, out = run("--apply", "--delete-asks-and-log", stdin=Tty("7\n"), stdout=Tty(), main=L.main)   # a wrong count
    assert code == 0 and tree(home) == set_up and any("You did not type the count. Nothing changed." in ln for ln in out)
    code, out = run("--apply", "--delete-asks-and-log", stdin=Tty("1\n"), stdout=Tty(), main=L.main)
    at, body, fault = block_in(out, HERE)
    assert not fault, (fault, out)
    count = next(i for i, ln in enumerate(out) if ln.startswith("Type 1 to do both"))
    assert at + len(body) < count and not any(PRESS in ln for ln in out), out
    said = " ".join(ln.strip() for ln in body)
    assert "Because you gave --delete-asks-and-log, your asks are deleted too" in said   # P161: no log was written
    assert code == 0 and not (home / ".pitboard").exists() and (home / ".claude" / "settings.json").read_text() == MINE


def test_G18_1_P28_the_one_folder_road_waits_and_says_its_own_lines(world, monkeypatch):
    """`setup --folder DIR --apply` and `uninstall --folder DIR --apply`: the block names the folder and the way back
    for that folder; at a terminal nothing changes before Enter alone."""
    home, tmp = world
    bindir = tmp / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    lane = tmp / "work" / "my lane"
    lane.mkdir(parents=True)
    start = tree(tmp)
    code, out = run("setup", "--folder", str(lane), "--apply", stdin=Tty("x\n"), stdout=Tty())
    assert code == 0 and tree(tmp) == start and any(NOT_GONE_ON in ln for ln in out), out    # no echo here: one line
    code, out = run("setup", "--folder", str(lane), "--apply", stdin=Tty("\n"), stdout=Tty())
    at, body, fault = block_in(out, HERE)
    assert not fault and out[at + 1 + len(body)].startswith(PRESS), (fault, out)
    assert code == 0 and "Pit Board is on in" in "\n".join(out[at:]), out
    assert any("one folder" in ln for ln in body) and any(os.path.join("git", "ignore") in ln for ln in body), body
    step = "\n".join(ln[4:] for ln in body if ln.startswith("    "))     # one line; on Windows each shell's (P216)
    if os.name == "nt":
        argv = winform.own_argv(home / ".pitboard", "uninstall", "--folder", str(lane), "--apply")
        assert step == winform.said([argv]), body
    way_back = typed_in_the_shell(step)
    assert "\n" not in way_back and "uninstall --folder " in way_back and way_back.endswith(" --apply"), body
    code, out = run("setup", "--folder", str(tmp / "work"), stdin=Tty(""), stdout=Tty())       # a plan asks nothing
    assert code == 0 and not any(PRESS in ln for ln in out)
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", way_back], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=LIMIT, cwd=str(tmp), env=with_python(None))      # the way back, as printed
    out = (r.stdout + r.stderr).split("\n")[:-1]
    at, body, fault = block_in(out, PASTE)
    assert r.returncode == 0 and not fault and out[at + 1 + len(body):] == [], (r.returncode, fault, out)
    assert any("one folder" in ln for ln in body), body
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists()
