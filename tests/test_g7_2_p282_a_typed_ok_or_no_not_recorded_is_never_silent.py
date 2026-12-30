"""P282 (G7.2): an "ok" or "no" typed in a lane's session that Pit Board does not record is never silent, whatever
the cause. P119 said why for three causes (the ask is done, it is withdrawn, it already holds the operator's answer).

Read 2026-12-13 in the code, and seen here first: with a session renamed to a name longer than the lane log's
contract takes (120 characters), "ok A1", "no A1" and "ok all" each wrote nothing, told the agent nothing or only that
the message mentions A1, and left no word of the refusal in the log. Every other road to "nothing was recorded" that
this file walks was as silent. Since P358 such a name is cut and recorded, so the test plants an event the contract
refuses.
"""
import io
import json

import pytest

from conftest import before_windows_lines
from pitboard import cli, contract, lane, leave, store

SID = "00000000-0000-4000-8000-000000000282"
KEY, NAME = "api-server", "API Server"
TELL = "Tell the operator that the board does not hold that message."
RULE = "lane_name must be 1 to 120 characters"


def where(name=NAME):
    return f'Pit Board (lane "{name}", key {KEY})'


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)           # the lane's own commands: none is told back (P338)
    hook("session-start", source="startup")
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == "", (argv, code, err.getvalue())
    return out.getvalue()


def hook(event, title=NAME, **more):
    obj = dict({"session_id": SID, "hook_event_name": event, "cwd": "/home/user/project", "session_title": title}, **more)
    out = run("hook", event, stdin=json.dumps(obj))
    return (json.loads(out).get("hookSpecificOutput") or {}).get("additionalContext", "") if out else ""


def add(title, suggested="yes"):
    args = ["add", "--lane", KEY, "--title", title]
    run(*args + (["--kind", "hand", "--step", "Plug it in", "--yours", "device"] if suggested is None
                 else ["--suggested", suggested]))


def lane_log():
    with open(store.log_path(KEY), "rb") as f:
        return f.read()


def last_log(home):
    return (home / "pb" / "logs" / "pitboard.log").read_text(encoding="utf-8").splitlines()[-1]


def check(home, faults, text, want, logged, title=NAME, writes=False):
    """Type `text` in the lane's session: the whole of what the agent is told, the log's word for the case, and
    nothing written into the lane's log."""
    before = lane_log()
    said = hook("user-prompt-submit", title, prompt=text)
    if leave.TYPED.search(want):                                # on Windows PowerShell's lines follow a typed command
        said = before_windows_lines(said)
    if said != want:
        faults.append(f"{text!r}, the agent is told:\n{said or '(nothing)'}\nand not:\n{want}")
    if not writes and lane_log() != before:
        faults.append(f"{text!r}: the lane's log was written")
    if f" user-prompt-submit {KEY} {logged} v=" not in last_log(home):
        faults.append(f"{text!r}, the log does not say {logged!r}: {last_log(home)}")


def test_G7_2_P282_an_ok_or_no_the_contract_refuses_is_said_with_its_cause(home, monkeypatch):
    add("Merge now?", "merge now")                              # A1
    add("Second?")                                              # A2
    faults, name_of = [], contract.logged_name
    monkeypatch.setattr(contract, "logged_name", lambda name: "")       # an event the lane log's contract refuses
    for text, logged in (("ok A1", "refused A1:contract"), ("no A1", "refused A1:contract"),
                         ("approve a1, a2.", "refused A1,A2:contract"), ("ok all", "refused all:contract")):
        more = {"approve a1, a2.": " Nothing was written for any of A1, A2.",
                "ok all": " Nothing was written for any ask."}.get(text, "")
        check(home, faults, text, f'{where()}: nothing was recorded for the operator\'s "{text}": {RULE}.'
              f"{more} {TELL}", logged)
    check(home, faults, "pb ok A1", f'{where()}: nothing was recorded for the operator\'s "pb ok A1": '
          f"{RULE}. {TELL}", "pb refused A1:contract")
    assert [a["status"] for a in store.all_asks(KEY).values()] == ["open", "open"]
    monkeypatch.setattr(contract, "logged_name", name_of)
    said = hook("user-prompt-submit", prompt="ok A1")           # an event the contract takes again: recorded as ever
    if not said.startswith(f'{where()}: the operator approved A1: "merge now" (asked: "Merge now?").'):
        faults.append(f"with a whole event again: {said}")
    assert not faults, "\n".join(faults)


def test_G7_2_P282_an_ok_for_an_ask_with_no_suggested_answer_says_nothing_was_recorded_for_it(home):
    add("Merge now?", "merge now")                              # A1
    add("Plug in the phone", None)                              # A2: a hand ask, no suggested answer
    faults = []
    none = "A2 has no suggested answer to approve"
    tell = "Tell the operator that the board holds nothing for A2 from that message."
    hands = (" A2 is for the operator's own hands, and they may mean that it is done: look, or ask them. Where it is, "
             'run: pitboard answer A2 --by operator --answer "<the operator\'s words>"')                     # P441
    # one voice: the hint "this message answers or mentions A2 ... To record it, run:" does not follow that line
    check(home, faults, "ok A2", f'{where()}: nothing was recorded for A2 from the operator\'s "ok A2": {none}. {tell}{hands}',
          "refused A2:no-suggested-answer")
    check(home, faults, "ok A1 A2", f'{where()}: the operator approved A1: "merge now" (asked: "Merge now?"). Carry them out now. '
          "When each is finished, run: pitboard done <ID>. Say in your reply which question was answered.\n"
          f'{where()}: nothing was recorded for A2 from the operator\'s "ok A1 A2": {none}. {tell}{hands}',
          "approved A1 refused A2:no-suggested-answer", writes=True)
    said = hook("user-prompt-submit", prompt="pb ok A2")        # after pb the note says how to record it, as before
    if not said.startswith(f'{where()}: nothing was recorded for the operator\'s "pb ok A2": {none}. {TELL} After "pb"'):
        faults.append(f"'pb ok A2', the agent is told: {said}")
    run("answer", "A2", "--lane", KEY, "--answer", "plugged in", "--by", "agent")
    check(home, faults, "ok A2", f'{where()}: nothing was recorded for A2 from the operator\'s "ok A2": {none}. {tell}',
          "refused A2:no-suggested-answer")
    run("answer", "A2", "--lane", KEY, "--answer", "later", "--by", "operator")
    check(home, faults, "ok A2", f'{where()}: nothing was recorded for A2 from the operator\'s "ok A2": A2 already holds '
          f'the operator\'s answer, "later", and the board still holds it. {tell}', "refused A2:answered")
    assert not faults, "\n".join(faults)


def test_G7_2_P282_an_ok_all_with_no_open_ask_and_an_id_that_is_none_are_said(home):
    faults = []
    add("Merge now?", "merge now")                              # A1
    for text, bad in (("ok A0", "A0"), ("no A01", "A01"), ("ok A1, A01", "A01"), ("ok A\uff13", "A\uff13")):   # a wide 3
        more = " Nothing was written for any of A1, A01." if "," in text else ""
        check(home, faults, text, f'{where()}: nothing was recorded for the operator\'s "{text}": not an ask ID: {bad} '
              f"(they look like A12).{more} {TELL}", f"refused {'A1,' if ',' in text else ''}{bad}:exit-2")
    run("withdraw", "A1", "--lane", KEY, "--reason", "not needed")
    check(home, faults, "ok all", f'{where()}: nothing was recorded for the operator\'s "ok all": Pit Board found no '
          "open ask in this lane. Tell the operator so, and take the message as it reads.", "refused all:none-open")
    assert not faults, "\n".join(faults)


def test_G7_2_P282_an_id_of_two_asks_none_of_which_can_take_it_is_said(home):
    """P75's world: an older copy gave A1 out twice. With both done, no ask can take the answer."""
    add("Merge now?", "merge now")                              # A1
    with open(store.log_path(KEY), "rb") as f:
        first = json.loads(f.read().splitlines()[0])
    twin = dict(first, uid="b" * 32, event_id="c" * 32, data=dict(first["data"], title="Another A1?"))
    with open(store.log_path(KEY), "ab") as f:
        f.write(json.dumps(twin).encode("utf-8") + b"\n")
    faults = []
    said = hook("user-prompt-submit", prompt="ok A1")
    if "the operator's message was not recorded" not in said or " doubled" not in last_log(home):
        faults.append(f"two open asks under one ID: {said}\n{last_log(home)}")
    for uid in (first["uid"], "b" * 32):
        run("done", uid, "--lane", KEY)
    for word in ("ok", "no"):
        check(home, faults, f"{word} A1", f'{where()}: nothing was recorded for the operator\'s "{word} A1": A1 names 2 '
              f"asks in this lane; {word} needs one open or answered, and none is. {TELL}", "refused A1:exit-5")
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("text, words", [("ok A1", "A1 is done; ok needs it open or answered"),
                                         ("no A9", "A9 not found in this lane")])
def test_G7_2_P282_a_refusal_whose_longer_words_cannot_be_made_is_said_in_its_own(home, monkeypatch, text, words):
    from pitboard import hooks
    add("Merge now?", "merge now")
    run("done", "A1", "--lane", KEY)

    def fails(*a, **k):
        raise PermissionError(13, "made by the test")
    monkeypatch.setattr(hooks, "_cannot", fails)
    monkeypatch.setattr(hooks, "_not_here", fails)
    said = hook("user-prompt-submit", prompt=text)
    assert said == f'{where()}: nothing was recorded for the operator\'s "{text}": {words}. {TELL}'


@pytest.mark.parametrize("text, step", [("ok A1", "approve"), ("no A1", "decline"), ("pb ok A1", "answer_line")])
def test_G7_2_P282_a_cause_nobody_foresaw_is_said_as_not_known(home, monkeypatch, text, step):
    """An error of any other kind on the way to the log: the agent is told, by a line that claims no more than is
    known. The log names the error's kind, never a word of an ask."""
    add("Merge now?", "merge now")

    def fails(*a, **k):
        raise ValueError("made by the test")
    monkeypatch.setattr(cli, step, fails)
    said = hook("user-prompt-submit", prompt=text)
    for words in (f'it is not known whether the operator\'s "{text}" was recorded', "ValueError", "Tell the operator so",
                  "`pitboard board`"):
        assert words in before_windows_lines(said), said
    assert "not-known" in last_log(home) and "ValueError" in last_log(home), last_log(home)


@pytest.mark.parametrize("text", ["ok A1", "no A1", "pb ok A1"])
def test_G7_2_P282_a_check_before_the_answer_that_fails_does_not_silence_it(home, monkeypatch, text):
    add("Merge now?", "merge now")

    def fails(*a, **k):
        raise PermissionError(13, "made by the test")
    # the session's lane cannot be worked out: nothing is recorded, and that is said
    (home / "pb" / "lanes.json").unlink()
    before = lane_log()
    with monkeypatch.context() as m:
        m.setattr(lane, "resolve", fails)
        said = hook("user-prompt-submit", prompt=text)
        assert hook("user-prompt-submit", prompt="how is it going?") == ""       # no answer in it: quiet, as before
    assert lane_log() == before
    assert "the operator's message was not recorded by Pit Board" in said and "PermissionError" in said, said
    assert "Tell the operator so" in said, said
    # the reminder this session is still owed cannot be made: the answer is recorded all the same
    from pitboard import hooks
    with monkeypatch.context() as m:
        m.setattr(hooks, "_reminder", fails)
        hook("user-prompt-submit", prompt=text)
    assert [a["status"] for a in store.all_asks(KEY).values()] == ["answered"], last_log(home)
    assert "Pit Board" in hook("user-prompt-submit", prompt="how is it going?")   # and the reminder is given next time
