"""P92 (G11.2): the board, the reminder and the status line show two lists, each with its count: YOUR WORD
(question, decision and permission: the lane goes to work the moment the person answers) and YOUR HANDS (hand: only
a person can do it). Never mixed in one list, never more than two; a permission ask is marked as one inside the
first list.

Seen 2026-11-25 by the skill's owner: with four of one and seven of the other in "a big long list", seeing them
apart is "helpful rather than having them all commingled". The four kinds already held that split; the screen did
not show it.

The page (P88) shows the same two lists over every lane, each with its count, and is read here too.
"""
import html
import io
import json
import re

import pytest

from pitboard import cli

A = ("00000000-0000-4000-8000-000000000092", "API Server", "api-server")
B = ("00000000-0000-4000-8000-000000000093", "Web Shop", "web-shop")
C = ("00000000-0000-4000-8000-000000000094", "Mail Room", "mail-room")
WORD, HANDS = "YOUR WORD", "YOUR HANDS"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    # lane A: every kind, the hand asks recorded between the others; lane B: hands only; lane C: words only
    add(A, "question", "Which region first?", "--suggested", "eu")                    # A1
    add(A, "hand", "Sign in to the registry", "--step", "Sign in", "--yours", "login")                 # A2
    add(A, "decision", "Merge the rewrite now?", "--suggested", "yes")                # A3
    add(A, "permission", "Delete the old branch?")                                    # A4
    add(A, "hand", "Plug in the backup disk", "--step", "Plug it in", "--yours", "device")              # A5
    add(B, "hand", "Pay the invoice", "--step", "Pay it", "--yours", "card")                          # A1
    add(C, "question", "Send the newsletter?", "--suggested", "yes")                  # A1
    add(C, "permission", "Archive the old list?")                                     # A2
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def add(who, kind, title, *more):
    run("add", "--lane", who[2], "--kind", kind, "--title", title, *more)


def hook(name, who, **more):
    obj = dict({"session_id": who[0], "hook_event_name": name, "cwd": "/home/user/project", "session_title": who[1],
                "source": "startup"}, **more)
    text = run("hook", name, stdin=json.dumps(obj))
    return json.loads(text) if text else {}


def lists(lines, first, second):
    """The IDs under each of the two headings, in order: ({heading line: [IDs]}, the two heading lines)."""
    heads = [ln for ln in lines if ln.startswith((first, second))]
    under, cur = {}, None
    for ln in lines:
        if ln in heads:
            cur = ln
            under[cur] = []
        elif cur and ln.lstrip("- ").split(" ")[0][:1] == "A" and ln.lstrip("- ").split(" ")[0][1:].isdigit():
            under[cur].append(ln.lstrip("- ").split(" ")[0])
    return under, heads


WANT = {A[2]: (["A1", "A3", "A4"], ["A2", "A5"]), B[2]: ([], ["A1"]), C[2]: (["A1", "A2"], [])}


def test_G11_2_P92_the_board_the_reminder_and_the_status_line_show_your_word_and_your_hands_apart_with_counts(home):
    faults = []
    for who in (A, B, C):
        word, hands = WANT[who[2]]
        views = {"board": run("board", "--lane", who[2]),
                 "the board a prompt shows": None, "the reminder": None}
        ctx = hook("session-start", who)["hookSpecificOutput"]["additionalContext"]
        views["the board a prompt shows"] = hook("user-prompt-submit", who, prompt="pb")["reason"]
        views["the reminder"] = ctx
        for name, text in views.items():
            first, second = (WORD, HANDS) if name != "the reminder" else ("The operator's word", "The operator's hands")
            under, heads = lists(text.splitlines(), first, second)
            if len(heads) != 2 or not heads[0].startswith(f"{first} · {len(word)}") \
                    or not heads[1].startswith(f"{second} · {len(hands)}"):
                faults.append(f"{who[1]}, {name}: not two headings, each with its count: {heads or text!r}")
                continue
            got = (sorted(under[heads[0]], key=lambda i: int(i[1:])), sorted(under[heads[1]], key=lambda i: int(i[1:])))
            if got != (word, hands):
                faults.append(f"{who[1]}, {name}: the asks under the headings are {got}, not {(word, hands)}")
            marked = [ln for ln in text.splitlines() if "PERMISSION: " in ln]
            perm = {A[2]: ["A4"], B[2]: [], C[2]: ["A2"]}[who[2]]
            if [ln.lstrip("- ").split(" ")[0] for ln in marked] != perm:
                faults.append(f"{who[1]}, {name}: a permission ask is not marked as one: {marked}")
            if "YOUR HAND: " in text:
                faults.append(f"{who[1]}, {name}: a hand ask under its own heading is still marked line by line")
            if name != "the reminder" and "moment you answer" not in heads[0]:
                faults.append(f"{who[1]}, {name}: the first heading does not say what an answer does: {heads[0]!r}")
        seg = run("status", "--lane", who[2], "--plain", stdin="{}")
        n = len(word) + len(hands)
        apart = f"{len(word)} word, {len(hands)} hands" if word and hands else "word" if word else "hands"
        if f" {n} ask{'s' if n != 1 else ''} ({apart}) · oldest " not in seg:
            faults.append(f"{who[1]}, the status line: it does not say the two lists apart: {seg!r}")
    # the page: every lane's asks under the same two headings, each once, each with its count
    with open(home / "pb" / "views" / "asks.html", encoding="utf-8") as f:
        parts = re.split(r"<h2>(.*?)</h2>", f.read())
    heads, bodies = [html.unescape(h) for h in parts[1::2]], [html.unescape(b) for b in parts[2::2]]
    asked = {"first": ["Which region first?", "Merge the rewrite now?", "Send the newsletter?",
                       "PERMISSION: Delete the old branch?", "PERMISSION: Archive the old list?"],
             "second": ["Sign in to the registry", "Plug in the backup disk", "Pay the invoice"]}
    if len(heads) != 2 or not heads[0].startswith(f"{WORD} · 5 · ") or not heads[1].startswith(f"{HANDS} · 3 · "):
        faults.append(f"the page: not two headings, each with its count: {heads}")
    else:
        for here, there, titles in ((bodies[0], bodies[1], asked["first"]), (bodies[1], bodies[0], asked["second"])):
            faults += [f"the page: {t!r} is not under its own heading alone" for t in titles
                       if t not in here or t.replace("PERMISSION: ", "") in there]
        if "PERMISSION: " in bodies[1] or bodies[0].count("PERMISSION: ") != 2:
            faults.append("the page: the permission asks, and they alone, are not marked inside the first list")
    # a lane with nothing open: no heading, no number
    run("done", "--lane", B[2], "A1")
    if WORD in run("board", "--lane", B[2]) or run("status", "--lane", B[2], "--plain", stdin="{}") != "":
        faults.append("a lane with nothing open shows a heading or a count")
    assert not faults, "\n".join(faults)
