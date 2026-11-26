"""P93 (G6.5): a hand ask says why the thing is a person's, from a closed list, and `pitboard add --kind hand`
refuses one that does not; the board shows the reason on the hand ask's line; the skill's words tell the agent to
try what it can do itself first, and that a thing it could do, lacking only the authority, is a permission ask that
says exactly what it will do on yes.

Seen 2026-11-25 by the skill's owner: asks filed as needing a person were often things the agent could do itself;
"it just needs ... told that it has authority to do it". A hand ask needed steps, and no reason why a person must
do it.
"""
import io
import json
import os

import pytest

from pitboard import cli, contract as c, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "api-server"
# the closed list: the word `add` takes, and what the board says for it
YOURS = {"card": "your card or money", "signature": "your signature or consent", "login": "your own login",
         "device": "your own device or presence", "account": "a new account in your name"}
OTHER = "other: the hardware key is on their desk"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def hand(*more, title="Sign in to the registry"):
    return run("add", "--lane", KEY, "--kind", "hand", "--title", title, "--step", "Open the page", *more)


def test_G6_5_P93_a_hand_ask_says_why_it_is_a_persons_and_add_refuses_one_that_does_not(home, monkeypatch):
    faults = []

    # ---- the skill's words
    with open(os.path.join(ROOT, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        skill = " ".join(f.read().split())
    for words in ("first try what you can do yourself", "`--kind hand`", "`--yours", "why it is theirs",
                  "`card` (their card or money)", "`signature` (their signature, or their consent on a terms screen)",
                  "`login` (their own login)", "`device` (their own device or their presence)",
                  "`account` (a new account in their name)", "'other: <a few words>'",
                  "only lack the authority", "`--kind permission`", "exactly what you will do on yes",
                  "The answer is still theirs: do none of it before they give it."):
        if words not in skill:
            faults.append(f"the skill does not say: {words}")

    # ---- each refusal: exit 6, nothing recorded, the line says what to give
    refusals = [((), "--kind hand needs --yours"),                                   # no reason
                (("--yours", "pay"), "--yours takes one of"),                        # not of the closed list
                (("--yours", "other:"), "--yours takes one of"),                     # "other" with no words
                (("--yours", "other: x"), "--yours takes one of"),                   # nor with one letter
                (("--yours", "other: " + "w" * 61), "--yours takes one of"),         # nor with a paragraph
                (("--yours", "Login"), "--yours takes one of")]
    for more, words in refusals:
        code, out, err = hand(*more)
        if code != 6 or out or words not in err or "card, signature, login, device, account" not in err \
                or "'other: <a few words>'" not in err or max(len(ln) for ln in err.splitlines()) > 100 or "…" in err:
            faults.append(f"add --kind hand {' '.join(more)}: exit {code}: {err!r}")
    code, out, err = run("add", "--lane", KEY, "--title", "Merge now?", "--suggested", "yes", "--yours", "login")
    if code != 6 or "--yours is for --kind hand" not in err:
        faults.append(f"--yours on a question: exit {code}: {err!r}")
    if os.path.exists(s.log_path(KEY)):
        faults.append("a refused add recorded something")

    # ---- each reason of the list, and "other: ...": recorded, kept, and on the board's line and the list's
    for n, (word, said) in enumerate(list(YOURS.items()) + [(OTHER, OTHER[len("other: "):])], 1):
        code, out, err = hand("--yours", word, title=f"Hand ask {n}")
        if code != 0:
            faults.append(f"--yours {word!r}: exit {code}: {err!r}")
            continue
        got = json.loads(run("show", f"A{n}", "--lane", KEY, "--json")[1])["asks"][0].get("yours")
        if got != word:
            faults.append(f"--yours {word!r}: the ask holds {got!r}")
        for view in (("board",), ("list",), ("board", "--all")):
            # P94: a line also says what its ask stops, so in the flat views a long reason of the lane's own words
            # is cut at 100 columns (with P89's way); the reason is read here at 130
            monkeypatch.setenv("COLUMNS", "100" if view == ("board",) else "130")
            line = [ln for ln in run(*view, "--lane", KEY)[1].splitlines() if f"Hand ask {n}" in ln]
            monkeypatch.delenv("COLUMNS")
            if len(line) != 1 or f"Hand ask {n} · needs {said}" not in line[0]:
                faults.append(f"--yours {word!r}, {' '.join(view)}: the line does not show the reason: {line}")
        if f"yours: {word}" not in run("show", f"A{n}", "--lane", KEY)[1].splitlines():
            faults.append(f"--yours {word!r}: show does not print it")

    # ---- the contract: what a reader takes, from any writer
    def asked(**data):
        base = {"kind": "hand", "severity": "blocking", "title": "Plug in", "source": "agent", "steps": ["Plug it in"]}
        return c.make_event("asked", uid=c.new_id(), ask="A1", lane=KEY, lane_name="API Server", machine="studio-1",
                            session_id=None, by="agent", data=dict(base, **data))
    if not c.is_valid(asked()):
        faults.append("a hand ask with no reason, as every version before wrote it, is no longer valid to read")
    for word in list(YOURS) + [OTHER]:
        if not c.is_valid(asked(yours=word)):
            faults.append(f"the contract refuses yours={word!r}")
    for bad in ("pay", "other:", "other: " + "w" * 61, 7, ["login"]):
        if c.is_valid(asked(yours=bad)):
            faults.append(f"the contract takes yours={bad!r}")
    if c.is_valid(asked(kind="question", suggested="yes", steps=None, yours="login")):
        faults.append("the contract takes yours on a question")

    # ---- a hand ask an older version recorded, with no reason: read, shown as it was, and answerable
    s.append("old-lane", lambda view: asked(ask=None) if False else c.make_event(
        "asked", uid=c.new_id(), ask=view.next_ask_id(), lane="old-lane", lane_name="Old Lane", machine="studio-1",
        session_id=None, by="agent",
        data={"kind": "hand", "severity": "blocking", "title": "Plug in the phone", "source": "agent",
              "steps": ["Plug it in"]}))
    line = [ln for ln in run("board", "--lane", "old-lane")[1].splitlines() if "Plug in the phone" in ln]
    if len(line) != 1 or "needs" in line[0] or run("done", "--lane", "old-lane", "A1")[0] != 0:
        faults.append(f"an older hand ask with no reason: {line}")
    assert not faults, "\n".join(faults)
