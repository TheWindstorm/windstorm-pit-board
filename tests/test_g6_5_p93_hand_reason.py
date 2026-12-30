"""P93 (G6.5): a hand ask says why the thing is a person's, from a closed list; the board shows the reason on the
hand ask's line; the skill's words tell the agent to try what it can do itself first, and that a thing it could do,
lacking only the authority, is a permission ask that says exactly what it will do on yes.

A hand ask that does not say why is never refused for it (the maintainer's ruling of 2026-11-25: Pit Board's one job
is that no ask gets lost, and a running session may carry older skill words): it is recorded on the hands list where
it was filed, shown "why yours: not said", and `add` prints the one update line that says it.

Seen 2026-11-25 by the skill's owner: asks filed as needing a person were often things the agent could do itself;
"it just needs ... told that it has authority to do it". A hand ask needed steps, and no reason why a person must
do it.
"""
import io
import json
import os
from datetime import datetime, timezone

import pytest

from conftest import before_windows_lines, display_zone
from pitboard import cli, contract as c, page, render as R, store as s, timefmt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "api-server"
# the closed list: the word `add` takes, and what the board says for it
YOURS = {"card": "your card or money", "signature": "your signature or consent", "login": "your own login",
         "device": "your own device or presence", "account": "a new account in your name"}
OTHER = "other: the hardware key is on their desk"
NOT_READ = "--yours was not read: what came is not one of the list below."


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    display_zone(monkeypatch)                                # P185: named only where it is read
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def shown(ref):
    """The asks `show` gives for an ID: one, or none when nothing was recorded under it."""
    got = run("show", ref, "--lane", KEY, "--json")[1]
    return json.loads(got)["asks"] if got.strip() else []


def hand(*more, title="Sign in to the registry"):
    return run("add", "--lane", KEY, "--kind", "hand", "--title", title, "--step", "Open the page", *more)


def test_G6_5_P93_a_hand_ask_says_why_it_is_a_persons_and_one_that_does_not_is_recorded_and_says_so(home, monkeypatch):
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
            # P94: a line also says what its ask stops, and P155 when it was asked and how long it has waited, so a
            # long reason of the lane's own words is cut at 100 columns (with P89's way); the reason is read at 130
            monkeypatch.setenv("COLUMNS", "130")
            line = [ln for ln in run(*view, "--lane", KEY)[1].splitlines() if f"Hand ask {n}" in ln]
            monkeypatch.delenv("COLUMNS")
            if len(line) != 1 or f"Hand ask {n} · needs {said}" not in line[0]:
                faults.append(f"--yours {word!r}, {' '.join(view)}: the line does not show the reason: {line}")
        if f"yours: {word}" not in run("show", f"A{n}", "--lane", KEY)[1].splitlines():
            faults.append(f"--yours {word!r}: show does not print it")

    # ---- an ask is never refused for what it does not say (the maintainer's ruling of 2026-11-25): a hand ask with
    # no reason, or with one that cannot be read, is recorded, exit 0, on the hands list, shown "why yours: not said",
    # and add gives the ONE line that says it
    first = len(YOURS) + 2
    bare = [(), ("--yours", "pay"), ("--yours", "other:"), ("--yours", "other: x"),
            ("--yours", "other: " + "w" * 61), ("--yours", "Login")]
    for n, more in enumerate(bare, first):
        code, out, err = hand(*more, title=f"Bare hand ask {n}")
        got = shown(f"A{n}")
        if code != 0 or err or len(got) != 1 or got[0]["kind"] != "hand" or got[0]["status"] != "open" or got[0].get("yours"):
            faults.append(f"add --kind hand {' '.join(more)}: exit {code}, {err!r}, recorded as {got}")
            continue
        lines = out.splitlines()
        if bool(more) != (NOT_READ in lines):
            faults.append(f"add --kind hand {' '.join(more)}: a reason that {'came' if more else 'did not come'}: {lines}")
        if f'A{n} does not say why only a person can do it: every list shows "why yours: not said"' not in out \
                or "card, signature, login, device, account" not in out or "'other: <a few words>'" not in out \
                or max(len(ln) for ln in before_windows_lines(out).splitlines()) > 100 or "…" in out:
            faults.append(f"add --kind hand {' '.join(more)}: its output does not say what is missing: {out!r}")
        typed = [ln.strip() for ln in lines if ln.startswith("  pitboard ")]
        if typed != [f'pitboard update A{n} --lane {KEY} --yours WHY --stops "WORDS"']:
            faults.append(f"add --kind hand {' '.join(more)}: not the one line that says it: {typed}")
        monkeypatch.setenv("COLUMNS", "130")
        board = run("board", "--lane", KEY)[1].splitlines()
        hands = board[next(i for i, ln in enumerate(board) if ln.startswith("YOUR HANDS")):]
        for name, view in (("the hands list of the board", hands), ("list", run("list", "--lane", KEY)[1].splitlines())):
            line = [ln for ln in view if f"Bare hand ask {n}" in ln]
            if len(line) != 1 or "why yours: not said" not in line[0] or "BLUE" not in line[0] or "needs" in line[0]:
                faults.append(f"add --kind hand {' '.join(more)}, {name}: {line}")
        monkeypatch.delenv("COLUMNS")
    ref = f"A{first}"
    as_printed = ["update", ref, "--lane", KEY, "--yours", "WHY", "--stops", "WORDS"]
    code, out, err = run(*as_printed)                          # typed as printed: a place is not taken for a word
    if code != 2 or "in place of WHY" not in err or "card, signature, login, device, account" not in err \
            or max(len(ln) for ln in err.splitlines()) > 100:
        faults.append(f"the printed line typed as printed: exit {code}: {err!r}")
    for bad, words in ((("--yours", "pay"), "--yours takes one of"), (("--yours", "Login"), "--yours takes one of")):
        code, out, err = run("update", ref, "--lane", KEY, *bad)
        if code != 2 or words not in err:
            faults.append(f"update {' '.join(bad)}: exit {code}: {err!r}")
    events = len(open(s.log_path(KEY), encoding="utf-8").read().splitlines())
    code, out, err = run("update", ref, "--lane", KEY, "--yours", "login", "--stops", "the registry push")
    now = (shown(ref) or [{}])[0]
    if code != 0 or now.get("yours") != "login" or "pitboard update" in out or "not said" in out:
        faults.append(f"the printed line with its two places filled: exit {code}, {out!r}{err!r}, yours {now.get('yours')!r}")
    code, out, err = run("update", f"A{first + 1}", "--lane", KEY, "--yours", "other: the card is theirs")
    written = [json.loads(ln) for ln in open(s.log_path(KEY), encoding="utf-8").read().splitlines()][events:]
    if code != 0 or len(written) != 2 or written[1]["data"] != {"yours": "other: the card is theirs", "severity": "blocking"}:
        faults.append(f"an update of the reason alone does not carry the unchanged severity, which a copy from before "
                      f"needs to read the event: {[w['data'] for w in written]}")
    monkeypatch.setenv("COLUMNS", "130")
    board = run("board", "--lane", KEY)[1]
    monkeypatch.delenv("COLUMNS")
    if f"Bare hand ask {first} · needs your own login" not in board or "· needs the card is theirs" not in board:
        faults.append(f"a reason said by update is not on the ask's line: {board}")
    # the reason on another kind of ask: the ask is recorded as what it is, the option is not, and that is said
    code, out, err = run("add", "--lane", KEY, "--title", "Merge now?", "--suggested", "yes", "--yours", "login")
    last = max(s.all_asks(KEY).values(), key=lambda x: c.ask_number(x["ask"]))
    if code != 0 or last["kind"] != "question" or last.get("yours") or last["title"] != "Merge now?" \
            or "--yours is for --kind hand and was not recorded: this ask is a question." not in out.splitlines():
        faults.append(f"--yours on a question: exit {code}: {out!r}{err!r}: {last}")
    code, out, err = run("update", last["ask"], "--lane", KEY, "--yours", "login")
    if code != 2 or "--yours is for a hand ask" not in err:
        faults.append(f"update --yours on a question: exit {code}: {err!r}")
    # the two refusals every released version has stay: a hand ask with no step, a question with no suggested answer
    before = len(s.all_asks(KEY))
    for argv, words in ((("--kind", "hand", "--title", "No step"), "needs at least one --step"),
                        (("--title", "No answer of mine?"), "needs --suggested")):
        code, out, err = run("add", "--lane", KEY, *argv)
        if code != 6 or words not in err or len(s.all_asks(KEY)) != before:
            faults.append(f"add {' '.join(argv)}: exit {code}: {err!r}")
    # the reminder counts the hand asks that do not say it
    asks = [x for x in s.all_asks(KEY).values() if x["status"] == "open"]
    told = R.reminder_text(KEY, "API Server", "studio-1", asks, timefmt.zone("America/New_York"),
                           datetime.now(timezone.utc), cfg={"reminder_max_items": 30})
    unsaid = len(bare) - 2
    if f"{unsaid} of the hand asks do not say why only a person can do them. Say it for each: " \
       "`pitboard update <ID> --yours login`" not in told:
        faults.append(f"the reminder does not count the {unsaid} hand asks without a reason: {told[-700:]!r}")
    # the page says it for each of them too
    html = page.build(now=datetime.now(timezone.utc), cfg=dict(s.DEFAULTS, machine="studio-1", display_tz="America/New_York"))
    if html.count("<dt>why yours</dt><dd>not said</dd>") != unsaid or html.count("<dt>needs</dt>") != len(YOURS) + 3:
        faults.append(f"the page: {html.count('<dt>why yours</dt><dd>not said</dd>')} hand asks say that the reason is "
                      f"not said (of {unsaid}), {html.count('<dt>needs</dt>')} say a reason (of {len(YOURS) + 3})")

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

    def updated(**data):
        return c.make_event("updated", uid=c.new_id(), ask="A1", lane=KEY, lane_name="API Server", machine="studio-1",
                            session_id=None, by="agent", data=data)
    if not c.is_valid(updated(yours="login", severity="blocking")) or not c.is_valid(updated(yours=OTHER)):
        faults.append("the contract refuses an update that says the reason")
    for bad in ("pay", "other:", 7):
        if c.is_valid(updated(yours=bad, severity="blocking")):
            faults.append(f"the contract takes an update with yours={bad!r}")

    # ---- a hand ask an older version recorded, with no reason: read, shown as it was, and answerable
    s.append("old-lane", lambda view: asked(ask=None) if False else c.make_event(
        "asked", uid=c.new_id(), ask=view.next_ask_id(), lane="old-lane", lane_name="Old Lane", machine="studio-1",
        session_id=None, by="agent",
        data={"kind": "hand", "severity": "blocking", "title": "Plug in the phone", "source": "agent",
              "steps": ["Plug it in"]}))
    monkeypatch.setenv("COLUMNS", "130")                     # P155's date and wait: the line whole, as above
    line = [ln for ln in run("board", "--lane", "old-lane")[1].splitlines() if "Plug in the phone" in ln]
    monkeypatch.delenv("COLUMNS")
    if len(line) != 1 or "needs" in line[0] or not line[0].rstrip().endswith("Plug in the phone · why yours: not said") \
            or run("done", "--lane", "old-lane", "A1")[0] != 0:
        faults.append(f"an older hand ask with no reason: {line}")
    assert not faults, "\n".join(faults)
