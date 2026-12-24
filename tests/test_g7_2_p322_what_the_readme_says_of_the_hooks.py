"""P322 (G7.2): three things the README says of Pit Board's hooks, each held here.

(a) The hook on CronCreate and ScheduleWakeup never approves or rewrites a call: its only answers are a refusal or
nothing. (b) The prompt hook writes no prompt's text to Pit Board's log, but for the IDs of asks typed in it. (c) No
part of Pit Board's own code (its hooks and the pitboard tool) opens a network connection, but for the one address the
person gave the alarm with `pitboard alarm send --address`; there is none until they do.

For (c) every command of the parser's own list and every hook runs as a program of its own, and each Python program it
starts of Pit Board's runs the same way, under Python's audit hook: a connection, a name looked up on the network, a
socket opened to listen or a packet sent is written down and refused. A hook swallows every error, so what is written
down is what counts, not how the command ended. The code is also read: which files import what can reach a network.
"""
import argparse
import ast
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading

import pytest

from claude_list import listed_for_the_account
from pitboard import cli, hooks, lane, store
from test_g18_1_folder import world  # noqa: F401 (the fixture: a made home, a stand-in claude)
from test_g7_2_p136_a_scheduled_prompt_is_not_an_answer import (
    ANSWERS, KEY, NAME, NOT_ANSWERS, ROOT, SID, TOOLS, fixture, home, run)  # noqa: F401 (home: the fixture)
from test_g22_1_p340_the_alarm_tells_what_waits import joined

# ---------------------------------------------------------------- (a) the hook on CronCreate and ScheduleWakeup

REFUSAL = {"hookEventName", "permissionDecision", "permissionDecisionReason"}


def not_a_refusal(out):
    """What an answer of the hook is, where it is neither nothing nor a refusal; None where it is one of the two."""
    if out == "":
        return None
    try:
        got = json.loads(out)
        inner = got["hookSpecificOutput"]
        if set(got) == {"hookSpecificOutput"} and set(inner) == REFUSAL and inner["permissionDecision"] == "deny":
            return None
    except (ValueError, KeyError, TypeError):
        pass
    return out


def only_refuses(request, monkeypatch):
    request.getfixturevalue("home")
    texts = ANSWERS + NOT_ANSWERS + [None, 7, ["ok A1"], {"a": "ok A1"}, "ok A1\n" * 50, "x" * 100000, "ok A99", "\x00"]
    calls = []
    for tool in TOOLS + ["Bash", "croncreate", None]:
        for text in texts:
            obj = fixture("CronCreate")
            obj.update(tool_name=tool, tool_input=dict(obj["tool_input"], prompt=text))
            calls.append(json.dumps(obj))
    calls += ["", "{", "[]", "null", '{"tool_name": "CronCreate"}', '{"tool_name": "CronCreate", "tool_input": []}']
    said = [run("hook", "pre-tool-use", stdin=c) for c in calls]
    assert [x for x in map(not_a_refusal, said) if x] == []
    assert sum(bool(x) for x in said) == len(TOOLS) * (len(ANSWERS) + 1)             # the control: it did refuse
    for what in ("the lane map cannot be read", "the log cannot be written", "no person in the session"):
        with monkeypatch.context() as m:
            if what == "no person in the session":
                m.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")
            else:
                def broken(*a, **k):
                    raise OSError(what)
                m.setattr(*((lane, "read_map") if "map" in what else (hooks, "_open_log")), broken)
            assert [x for x in (not_a_refusal(run("hook", "pre-tool-use", stdin=c)) for c in calls) if x] == [], what


# ---------------------------------------------------------------- (b) the prompt hook and the log

SECRET = "zebraquux"                                      # a word of the prompt's own, in no name and no word of ours
FORMS = ["{w}", "{w} A1", "ok A1 {w}", "ok A1, A2 then {w}", "no A2 {w}", "ok {w}", "no {w}", "ok all {w}", "pb {w}",
         "pb ok A1 {w}", "pb ok {w} A1", "pb no A1 ok {w}", "pb A1 {w}", "pb ok A1 A1 {w}", "pb all {w}", "/board {w}",
         "/board all {w}", "/{w} A1", "<{w}>A1</{w}>",
         "<cross-session-message from=\"{w}\">ok A1</cross-session-message>",
         "<task-notification>{w} A2</task-notification>", "A1 {w}\nok A1\n{w}", "{w}{w} A01 A0 A999", "yes A1 {w}!",
         "decline A1 {w}.", "  {w}  ", "\u00e9{w}\u2713 A1", "A1 password={w}"]
WHOLE = ["ok A1", "OK a1.", "ok A2", "yes A3, A1", "approve A99", "ok A01", "no A3", "decline A3!", "ok all", "pb",
         "pb all", "/board", "/board all", "pb ok A4", "pb no A5 ok A6", "pb ok all", "pb A7", "pb ok", "ok A5 a6", ""]
BREAKS = [(lane, "read_map"), (lane, "resolve"), (store, "read_state"), (store, "append"), (store, "all_asks"),
          (cli, "approve"), (cli, "decline"), (cli, "answer_line"), (hooks, "_board"), (hooks, "mark_activity")]


def logged(home):
    folder = home / "pb" / "logs"
    return "".join((folder / n).read_text(encoding="utf-8") for n in sorted(os.listdir(str(folder))))


def logs_no_prompt(request, monkeypatch):
    home = request.getfixturevalue("home")
    for n in range(5):
        run("add", "--lane", KEY, "--title", f"More {n}?", "--suggested", "yes")

    def prompt(text, broken):
        given = io.StringIO(json.dumps({"session_id": SID, "hook_event_name": "UserPromptSubmit",
                                        "cwd": "/home/user/project", "session_title": NAME, "prompt": text}))
        out, err = io.StringIO(), io.StringIO()
        with monkeypatch.context() as m, contextlib.redirect_stderr(err):
            m.setattr(cli.sys, "stdin", given)
            code = cli.main(["hook", "user-prompt-submit"], stdout=out, stderr=err)
        said = err.getvalue()                            # P417: a fault at a typed answer is said in one line, exit 1
        assert (code, said) == (0, "") or broken and code == 1 and said.count("\n") == 1, (text, code, said)
        assert "ValueError" in said or not said, said
        assert SECRET not in said.lower() and (len(text) < 9 or text not in said), said
    faults = []
    for broken in [None] + BREAKS:
        for form in FORMS + WHOLE if broken is None else FORMS[1:12] + WHOLE[:3] + WHOLE[6:16]:
            text, before = form.replace("{w}", SECRET), logged(home)
            with monkeypatch.context() as m:
                if broken:                                # a fault whose own words hold the prompt, as a parser's do
                    def fails(*a, **k):
                        raise ValueError(f"cannot read {text}")
                    m.setattr(*broken, fails)
                prompt(text, broken)
            new = logged(home)[len(before):]
            if not new or SECRET in new.lower():
                faults.append((broken and broken[1], text, new))
            # of a whole answer or a board word the log holds IDs and Pit Board's own words, never the line as typed
            ours = re.sub(r"\bA\d+\b", "", new)
            typed = re.sub(r"\bA\d+\b", "", text, flags=re.I).split()
            if form in WHOLE and len(typed) > 1 and " ".join(typed) != "pb all" and " ".join(typed) in ours:
                faults.append((broken and broken[1], text, new))
    assert not faults, faults[:3]
    assert re.search(r"user-prompt-submit " + KEY + r" .*approved A1\b", logged(home))    # the control: IDs do stand


# ---------------------------------------------------------------- (c) no network connection, as run

BOOT = r'''
import json, os, runpy, subprocess, sys
SELF, LOG, FREE = __SELF__, __LOG__, __FREE__
NET = ("socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto",
       "socket.sendmsg", "socket.bind")
def seen(event, args):
    if event not in NET:
        return
    at = args[1] if event in ("socket.connect", "socket.sendto", "socket.sendmsg", "socket.bind") else args[:2]
    at = [str(x) for x in at[:2]] if isinstance(at, (tuple, list)) else [str(at)]
    free = event in ("socket.connect", "socket.getaddrinfo") and at == FREE
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"event": event, "at": at, "by": os.path.basename(sys.argv[0])}) + "\n")
    if not free:
        raise OSError("this test lets nothing connect: " + event)
sys.addaudithook(seen)
real = subprocess.Popen.__init__
def start(self, args, *a, **k):
    if isinstance(args, (list, tuple)) and args and k.get("executable") is None:
        args = [os.fspath(x) for x in args]
        if os.path.basename(args[0]) == "pitboard":                 # the starter: a shell file that runs launch.py
            args = [sys.executable, "-I", os.path.join(os.path.dirname(os.path.dirname(args[0])), "pitboard",
                                                        "launch.py")] + args[1:]
        if args[0] == sys.executable and args[1:2] == ["-I"] and len(args) > 2 and args[2].endswith(".py"):
            args = [args[0], "-I", SELF] + args[2:]
    real(self, args, *a, **k)
subprocess.Popen.__init__ = start
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


class Tool:
    """`pitboard ...` as a program of its own, run under BOOT, and what was seen of the network so far."""

    def __init__(self, tmp, tree=ROOT, free=None):
        self.tree, self.cwd, self.log, self.boot = str(tree), str(tmp), str(tmp / "net.jsonl"), str(tmp / "boot.py")
        with open(self.boot, "w", encoding="utf-8") as f:
            f.write(BOOT.replace("__SELF__", repr(self.boot)).replace("__LOG__", repr(self.log))
                    .replace("__FREE__", repr(free)))

    def __call__(self, *argv, stdin="", program="launch.py"):
        env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        path = os.path.join(self.tree, "pitboard", program)
        return subprocess.run([sys.executable, "-I", self.boot, path] + list(argv), input=stdin, capture_output=True,
                              encoding="utf-8", errors="replace", timeout=60, cwd=self.cwd, env=env)

    def net(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(ln) for ln in f]


def every_command():
    return set(next(a for a in cli.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices)


def hook_input(name):
    events = {"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit", "stop": "Stop",
              "cwd-changed": "CwdChanged", "session-end": "SessionEnd", "pre-tool-use": "PreToolUse"}
    return json.dumps({"session_id": SID, "hook_event_name": events[name], "session_title": NAME, "source": "startup",
                       "cwd": "/home/user/project", "prompt": "pb", "tool_name": "CronCreate", "reason": "other",
                       "tool_input": {"prompt": "ok A1"}})


A = ("--lane", KEY)
FIRST = [("setup", "--minimal"), ("setup", "--minimal", "--apply"), ("lanes",),
         ("add", *A, "--title", "One?", "--suggested", "yes"),
         ("add", *A, "--title", "Two?", "--suggested", "yes", "--severity", "urgent"),
         ("list", *A), ("list", "--all-lanes")]
LATER = [("update", "A1", *A, "--why", "now"), ("answer", "A1", *A, "--answer", "yes"),
         ("reopen", "A1", *A, "--reason", "no"),
         ("ok", "A1", *A), ("no", "A2", *A), ("done", "A1", *A), ("withdraw", "A2", *A, "--reason", "moot"),
         ("show", "A1", *A), ("board", *A), ("board", "--all", *A), ("export", "--all-lanes"), ("lane", *A), ("page",),
         ("shortcut",),
         ("version",), ("self-update", "--unpin"), ("status",), ("alarm", "--waits"),
         ("note", "tests run", *A), ("notes", *A)]
ALARM = [("alarm", "run"), ("alarm",), ("alarm", "status"), ("alarm", "later", "2h"), ("alarm", "send", "--nothing")]
# on Windows `off` reads this account's own registry, never the made home's: there the code is read, not run
ALARM += [("alarm", "off"), ("alarm", "on")] if os.name != "nt" else []
MAY_END = {("alarm", "on"): 1}                             # a made home gets no timer, and it says so
LAST = [("setup", "--folder", "LANE"), ("setup", "--folder", "LANE", "--apply"), ("uninstall", "--folder", "LANE"),
        ("uninstall", "--folder", "LANE", "--apply"), ("uninstall",), ("uninstall", "--apply")]
if os.name == "nt":                                        # setup for one folder is refused there: it counts no sessions
    MAY_END.update({a: 2 if a[0] == "setup" else 11 for a in LAST if "--folder" in a})


def opens_nothing(request, monkeypatch):
    home, _, folder = request.getfixturevalue("world")
    tmp = request.getfixturevalue("tmp_path")
    listed_for_the_account(home / ".claude")
    tool, wrong, ran = Tool(tmp), [], {"hook"}

    def step(argv):
        given = [str(folder) if a == "LANE" else a for a in argv]
        r = tool(*given, stdin=json.dumps({"session_id": SID, "session_name": NAME}) if argv[0] == "status" else "")
        ran.add(argv[0])
        if r.returncode != MAY_END.get(argv, 0):
            wrong.append((argv, r.returncode, r.stdout[-500:], r.stderr[-500:]))
        return r.stdout
    for argv in FIRST:
        step(argv)
    for name in list(hooks.HANDLERS) * 2:                  # in a new session, and in one that ended and goes on
        r = tool("hook", name, stdin=hook_input(name))
        wrong += [(name, r.returncode, r.stdout, r.stderr)] if r.returncode or r.stderr else []
        if name in ("session-start", "user-prompt-submit", "pre-tool-use"):
            assert "hookSpecificOutput" in r.stdout, (name, r.stdout)              # it did its work
    for argv in LATER:
        step(argv)
    joined(home, [("w1", 30 * 3600, None)])                # the alarm as setup joins it, with one wait of 30 hours
    for argv in ALARM:
        said = step(argv)
        assert argv != ("alarm",) or "desktop: not shown" in said, said            # a notice was made, and sent nowhere
    for argv in LAST:
        step(argv)
    assert ran == every_command()                          # a new command is not left out
    assert wrong == [], wrong[:2]
    assert tool.net() == []


class Posts(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.got.append(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *a):
        pass


def only_the_persons_address(request, monkeypatch):
    home, tmp = request.getfixturevalue("world")[0], request.getfixturevalue("tmp_path")
    joined(home, [("w1", 30 * 3600, None)])
    server = http.server.HTTPServer(("127.0.0.1", 0), Posts)
    server.got = []
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = str(server.server_address[1])
        tool = Tool(tmp, free=["127.0.0.1", port])

        def alarm_says(*argv):
            r = tool("alarm", *argv)
            assert r.returncode == 0, (argv, r.stdout, r.stderr)
            return len(tool.net())
        assert alarm_says("run") == 0                      # none is set: none is reached
        os.remove(str(home / ".windstorm" / "alarm" / "state.json"))
        chosen = alarm_says("send", "--address", f"http://127.0.0.1:{port}/told")
        told = alarm_says("run")
        assert 0 < chosen < told and len(server.got) == 2, tool.net()   # at the choice, then with the notice
        assert {tuple(n["at"]) for n in tool.net()} == {("127.0.0.1", port)}, tool.net()
        os.remove(str(home / ".windstorm" / "alarm" / "state.json"))
        assert alarm_says("send", "--nothing") == told and alarm_says("run") == told        # taken away: none again
    finally:
        server.shutdown()
        server.server_close()
        thread.join(30)


# ---------------------------------------------------------------- (c) no network connection, as read

REACH = {"socket", "_socket", "ssl", "urllib", "http", "ftplib", "smtplib", "poplib", "imaplib", "nntplib", "telnetlib",
         "xmlrpc", "socketserver", "asyncio", "webbrowser", "requests"}
PROGRAMS = re.compile(r"\b(curl|wget|nc|ncat|Invoke-WebRequest|Invoke-RestMethod|Net\.WebClient|Net\.Sockets|"
                      r"Start-BitsTransfer)\b|\bimport (%s)\b" % "|".join(sorted(REACH)))


def reaching(name, source):
    """What of a file can reach a network, [(file, the function it stands in, what)]: an import of a module that can
    (urllib.parse only reads text, and socket is there for the computer's own name alone), and a text that names a
    program or a module that can. A comment and a docstring run nothing."""
    out, tree = [], ast.parse(source)

    def walk(node, inside):
        for n in ast.iter_child_nodes(node):
            here = n.name if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else inside
            found = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
            out.extend((name, here, m) for m in found if m.split(".")[0] in REACH and m != "urllib.parse"
                       and not (m == "socket" and isinstance(n, ast.Import)))
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "socket" \
                    and n.attr != "gethostname":
                out.append((name, here, "socket." + n.attr))
            if isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", "")) in ("import_module",
                                                                                                "__import__"):
                out.extend((name, here, a.value) for a in n.args if isinstance(a, ast.Constant)
                           and str(a.value).split(".")[0] in REACH)
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
                continue
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and PROGRAMS.search(n.value):
                out.append((name, here, PROGRAMS.search(n.value).group(0)))
            walk(n, here)
    walk(tree, "")
    return out


def reads_as_nothing_but_the_alarms_one_place(request, monkeypatch):
    found, folder = [], os.path.join(ROOT, "pitboard")
    names = sorted(n for n in os.listdir(folder) if n.endswith(".py"))
    assert {"alarm.py", "cli.py", "hooks.py", "launch.py"} <= set(names)
    for n in names:
        with open(os.path.join(folder, n), encoding="utf-8") as f:
            found += reaching(n, f.read())
    assert found == [("alarm.py", "send", "urllib.request")]
    for parts in (("bin", "pitboard"), ("bin", "pitboard.ps1"), ("hooks", "hooks.json")):
        with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
            assert not PROGRAMS.search(f.read()), parts


PARTS = {"a: the scheduling hook only refuses": only_refuses, "b: the log holds no prompt": logs_no_prompt,
         "c: no command and no hook connects": opens_nothing,
         "c: but for the person's address": only_the_persons_address,
         "c: as the code reads": reads_as_nothing_but_the_alarms_one_place}


@pytest.mark.parametrize("part", sorted(PARTS))
def test_G7_2_P322_the_three_things_the_readme_says_of_the_hooks_hold(part, request, monkeypatch):
    PARTS[part](request, monkeypatch)


# ---------------------------------------------------------------- the checks themselves are not soft

PLANT = "import socket as s_; s_.create_connection(('127.0.0.1', 9), 1)"
PLANTS = {"a hook": ("hooks.py", "def stop(inp, cfg):\n", ("hook", "stop")),
          "a command": ("cli.py", "def cmd_lanes(args):\n", ("lanes",)),
          "a program a command starts": ("alarm.py", "def status(now=None):\n", ("alarm", "status"))}


@pytest.mark.parametrize("where", sorted(PLANTS))
def test_G7_2_P322_a_connection_planted_in_the_code_is_seen(world, tmp_path, where):  # noqa: F811
    name, at, argv = PLANTS[where]
    tree = tmp_path / "tree"
    for d in ("pitboard", "hooks", "bin", ".claude-plugin"):
        shutil.copytree(os.path.join(ROOT, d), str(tree / d), ignore=shutil.ignore_patterns("__pycache__"))
    src = tree / "pitboard" / name
    text = src.read_text(encoding="utf-8")
    assert text.count(at) == 1
    src.write_bytes(text.replace(at, at + "    " + PLANT + "\n").encode("utf-8"))
    joined(world[0])
    if name == "alarm.py":
        shutil.copyfile(str(src), str(world[0] / ".windstorm" / "alarm" / "alarm.py"))
    tool = Tool(tmp_path, tree=tree)
    r = tool(*argv, stdin=hook_input("stop"))
    assert [n["at"] for n in tool.net()] == [["127.0.0.1", "9"]], (r.returncode, r.stdout, r.stderr)
    assert argv[0] != "hook" or (r.returncode, r.stdout, r.stderr) == (0, "", "")     # a hook says nothing of it


@pytest.mark.parametrize("source, what", [
    ("import http.client\n", "http.client"), ("def f():\n    from urllib.request import urlopen\n", "urllib.request"),
    ("import socket\nsocket.create_connection(('x', 1))\n", "socket.create_connection"),
    ("from socket import socket\n", "socket"), ("X = ['curl', '-s']\n", "curl"),
    ("X = 'import ssl; ssl.wrap()'\n", "import ssl"), ("__import__('smtplib')\n", "smtplib"),
])
def test_G7_2_P322_a_file_that_can_reach_a_network_is_named(source, what):
    assert [w for _, _, w in reaching("x.py", source)] == [what]
    assert reaching("x.py", "import socket\nfrom urllib.parse import quote\nsocket.gethostname()\n") == []
