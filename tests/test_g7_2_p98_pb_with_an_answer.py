"""P98 (G7.2): a line that starts with `pb` and goes on with a whole answer records the answer just as the answer
alone does, then shows the board, with no model turn; a line that starts with `pb` and goes on with anything else
records nothing and reaches the agent with a note, never silently.

Seen 2026-11-25: `pb ok a3 a4` typed in a lane's session. The prompt hook knew `pb` alone and `ok A3 A4` alone, not
the two in one line: its log said "nothing", the line reached the agent as an ordinary message and cost a turn, and
an agent that did not record both answers itself would have left the operator's answer unrecorded, with no word.

A whole answer: after `pb`, one or more groups, each one verb (ok or no) followed by one or more IDs, with spaces or
commas between, and nothing else in the line; every ID an open ask of this session's lane, and no ID twice; or
`pb ok all`. Never half a line recorded, never a guess.
"""
import io
import json
import os

import pytest

from pitboard import cli, lane, store as s

API = ("00000000-0000-4000-8000-000000000098", "API Server", "api-server")
WEB = ("00000000-0000-4000-8000-000000000099", "Web Shop", "web-shop")
FORMS = 'After "pb", Pit Board records only a whole answer'
NOTHING = "nothing was recorded"
FIELDS = ("ask", "status", "answer", "answered_by", "answered_via")


@pytest.fixture
def homes(tmp_path, monkeypatch):
    """Each call gives a new Pit Board home with two lanes: API Server holds A1 to A5 (each with a suggested answer)
    and A6 (a hand ask, none); Web Shop holds A1 only. Both sessions have started."""
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    made = []

    def new():
        home = tmp_path / f"pb{len(made)}"
        made.append(home)
        monkeypatch.setenv("PITBOARD_HOME", str(home))
        for who in (API, WEB):
            hook("session-start", who)
        for n in range(1, 6):
            run("add", "--lane", API[2], "--title", f"Merge #{n} now?", "--suggested", f"yes {n}")
        run("add", "--lane", API[2], "--kind", "hand", "--title", "Sign in to the registry", "--step", "Sign in",
            "--yours", "login")
        run("add", "--lane", WEB[2], "--title", "Ship the shop?", "--suggested", "yes")
        return home
    return new


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(list(argv), stdout=out, stderr=err) == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def hook(name, who, **more):
    obj = dict({"session_id": who[0], "hook_event_name": name, "cwd": "/home/user/project", "session_title": who[1],
                "source": "startup"}, **more)
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(json.dumps(obj))
    try:
        code = cli.main(["hook", name], stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == "", (code, err.getvalue())
    return json.loads(out.getvalue()) if out.getvalue() else {}


def prompt(text, who=API):
    obj = hook("user-prompt-submit", who, prompt=text)
    return obj, (obj.get("hookSpecificOutput") or {}).get("additionalContext") or ""


def asks(key=API[2]):
    """What the lane holds, by ID: the fields an answer writes."""
    return {a["ask"]: tuple(a.get(f) for f in FIELDS) for a in s.all_asks(key).values()}


def logs():
    return {k: open(s.log_path(k), "rb").read() for k in (API[2], WEB[2])}


def last_log(home):
    return (home / "logs" / "pitboard.log").read_text().splitlines()[-1]


# what is typed after pb, the same answer typed alone (one line for each verb), what the lane then holds as answered
WHOLE = [
    ("ok a3 a4", ["ok A3 A4"], {"A3": "yes 3", "A4": "yes 4"}),                     # the owner's line, as typed
    ("ok A3, A4, A5", ["ok A3, A4, A5"], {"A3": "yes 3", "A4": "yes 4", "A5": "yes 5"}),
    ("no A4", ["no A4"], {"A4": "No."}),
    ("ok all", ["ok all"], {f"A{n}": f"yes {n}" for n in range(1, 6)}),
    ("ok A3 no A4", ["ok A3", "no A4"], {"A3": "yes 3", "A4": "No."}),
    ("no A1, A2 ok A5", ["no A1, A2", "ok A5"], {"A1": "No.", "A2": "No.", "A5": "yes 5"}),
]


def test_G7_2_P98_pb_with_a_whole_answer_records_it_and_shows_the_board_and_anything_else_reaches_the_agent(homes, monkeypatch):
    faults = []
    for rest, alone, want in WHOLE:
        home = homes()                                        # the answer typed alone, in a home of its own
        for line in alone:
            prompt(line)
        plain = asks()
        for line in ("pb " + rest, ("pb " + rest).upper(), ("pb " + rest).lower(), f"  Pb  {rest}  "):
            home = homes()
            web_before = logs()[WEB[2]]
            obj, said = prompt(line)
            got = asks()
            answered = {i: v[2] for i, v in got.items() if v[1] == "answered"}
            if answered != want or got != plain:
                faults.append(f"{line!r}: not recorded as the answer alone is: {answered} (want {want})")
                continue
            if not (obj.get("decision") == "block" and "PIT BOARD" in obj.get("reason", "") and said == ""
                    and obj["hookSpecificOutput"].get("suppressOriginalPrompt") is True):
                faults.append(f"{line!r}: recorded, but no board in place of a model turn: {obj}")
            for i in want:                                    # the person is told what was written, under the board
                if i not in obj.get("reason", "").split("PIT BOARD")[-1].split("Recorded")[-1]:
                    faults.append(f"{line!r}: the lines under the board do not name {i}: {obj.get('reason')!r}")
            if rest == "ok all" and '"ok all" left A6 open' not in obj.get("reason", ""):
                faults.append(f"{line!r}: the board does not say what ok all left open: {obj.get('reason')!r}")
            if logs()[WEB[2]] != web_before:
                faults.append(f"{line!r}: another lane's log changed")
            if " pb " not in last_log(home) + " " or "nothing" in last_log(home):
                faults.append(f"{line!r}: the log line does not say it: {last_log(home)!r}")
            # no model turn ran, so the agent is told with the session's next message, once
            _, later = prompt("go on")
            for i, answer in want.items():
                told = f"{i}" if answer == "No." else f'{i}: "{answer}"'
                if told not in later or 'Pit Board (lane "API Server", key api-server)' not in later:
                    faults.append(f"{line!r}: the next message does not tell the agent of {i}: {later!r}")
            if ("the operator approved" in later) != any(a != "No." for a in want.values()) \
                    or ("the operator declined" in later) != any(a == "No." for a in want.values()):
                faults.append(f"{line!r}: the next message's words do not fit the answers: {later!r}")
            _, once = prompt("and now?")
            if "the operator approved" in once or "the operator declined" in once:
                faults.append(f"{line!r}: the agent is told twice: {once!r}")
            if asks() != plain:
                faults.append(f"{line!r}: telling the agent changed the asks")

    # ---- anything else after pb: nothing is recorded, the line reaches the agent, with the note
    def refused(line, who=API, before=None, also=()):
        if before:
            before()
        was = logs()
        obj, said = prompt(line, who)
        if logs() != was:
            faults.append(f"{line!r}: something was recorded")
        if "decision" in obj or NOTHING not in said or FORMS not in said or said.count(FORMS) != 1:
            faults.append(f"{line!r}: it does not reach the agent with the note: {obj}")
        for words in also:
            if words not in said:
                faults.append(f"{line!r}: the note does not say {words!r}: {said!r}")
        if "--by operator" in said and who is WEB:
            faults.append(f"{line!r}: a lane that does not hold the IDs is led to record them: {said!r}")

    home = homes()
    plain = "record it: pitboard answer <ID> --by operator --answer"              # the note says how to record it, or
    ask = "If it is not, ask them."                                              # to ask
    refused("pb ok A3 no A4 because the price is wrong", also=['"because"', plain, ask])     # no verb and no ID
    refused("pb A3 ok A4", also=['"A3" stands before any ok or no', plain, ask])
    refused("pb ok A3 no A3", also=["A3 stands twice"])                          # one ID under both verbs
    refused("pb ok A3 A3", also=["A3 stands twice"])
    refused("pb ok A3 A9", also=["No ask of this lane", "A9", "for A3 neither"])  # a known ID beside an unknown one
    refused("pb ok A6", also=["A6 has no suggested answer"])
    refused("pb yes A3", also=['"yes"'])                                         # ok and no are the verbs
    refused("pb ok", also=["no ID"])
    refused("pb ok all A3", also=['"all"'])
    refused("pb looks wrong on my screen", also=['"looks"'])
    refused("PB OK A3 NO A4 BECAUSE", also=['"BECAUSE"'])
    if any(v[1] != "open" for v in asks().values()):
        faults.append(f"after every refused line an ask is no longer open: {asks()}")
    # a lane that does not hold the IDs (P82): said, with where an open one waits; never led to record it here
    for line in ("pb ok a3 a4", "PB OK A3 A4", "pb no A4", "pb ok A3 no A4"):
        refused(line, WEB, also=['No ask of this lane ("Web Shop", key web-shop) has the ID',
                                 'waits in: "API Server" (key api-server)', "do not act on that message here"])
    # an ID already answered: by the operator (P119's words), and by the agent
    prompt("ok A3")
    refused("pb ok A3 A4", also=["A3 already holds the operator's answer", "for A4 neither"])
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", API[0])      # the lane's own commands: none is told back (P338)
    run("answer", "--lane", API[2], "A5", "--answer", "later", "--by", "agent")
    refused("pb no A5", also=["A5 is answered"])
    run("done", "--lane", API[2], "A3")
    refused("pb ok A3", also=["A3 is done"])
    if " pb refused A3:done " not in last_log(home):
        faults.append(f"a refused line's log line: {last_log(home)!r}")
    assert not faults, "\n".join(faults)


def test_G7_2_P98_pb_ok_all_with_nothing_to_approve_shows_the_board_and_says_so(homes):
    homes()
    for n in range(1, 6):
        run("withdraw", "--lane", API[2], f"A{n}", "--reason", "not needed")
    was = logs()
    obj, said = prompt("pb ok all")
    assert logs() == was and said == ""
    assert obj.get("decision") == "block" and "PIT BOARD" in obj["reason"]
    assert 'Nothing was recorded: "ok all" left A6 open' in obj["reason"]
    _, later = prompt("go on")                                # nothing was recorded, so nothing is told later
    assert "the operator approved" not in later


def test_G7_2_P98_the_board_words_alone_are_as_they_were(homes):
    homes()
    was = logs()
    for line in ("pb", "pb all", "PB", "/board"):
        obj, said = prompt(line)
        assert obj.get("decision") == "block" and "PIT BOARD" in obj["reason"] and "Recorded" not in obj["reason"]
    assert logs() == was
    assert os.path.exists(s.log_path(API[2]))


def _refuse(*a, **k):
    raise OSError("refused by the test")


def test_G7_2_P98_when_the_note_for_the_agent_cannot_be_kept_the_agent_is_told_by_this_turn(homes, monkeypatch):
    """Recorded, and then the note for the next message cannot be written: the line reaches the agent now, with what
    was recorded. An answer the operator typed is never recorded and left untold."""
    home = homes()
    real = lane.untold
    monkeypatch.setattr(lane, "untold", _refuse)
    obj, said = prompt("pb ok A3 no A4")
    assert "decision" not in obj, obj
    assert 'the operator approved A3: "yes 3"' in said and "the operator declined A4" in said, said
    assert asks()["A3"][1:3] == ("answered", "yes 3") and asks()["A4"][1:3] == ("answered", "No.")
    assert " pb approved A3 declined A4 told-now " in last_log(home)
    monkeypatch.setattr(lane, "untold", real)
    assert "the operator approved" not in prompt("go on")[1]


def test_G7_2_P98_a_note_that_cannot_be_taken_out_is_told_once_more_never_none(homes, monkeypatch):
    homes()
    assert prompt("pb ok A3")[0].get("decision") == "block"
    real = lane.untold
    monkeypatch.setattr(lane, "untold", _refuse)
    for _ in range(2):
        assert 'the operator approved A3: "yes 3"' in prompt("go on")[1]
    monkeypatch.setattr(lane, "untold", real)
    assert 'the operator approved A3: "yes 3"' in prompt("go on")[1]
    assert "the operator approved" not in prompt("go on")[1]
    assert "untold" not in lane.read_map()[API[0]]


def test_G7_2_P98_a_pb_answer_is_not_dropped_in_silence_when_the_lane_map_cannot_be_read(homes):
    home = homes()
    was = logs()
    (home / "lanes.json").write_text("{ not json")
    obj, said = prompt("pb ok A3")
    assert "decision" not in obj and "the operator's message was not recorded by Pit Board" in said, obj
    assert logs() == was
