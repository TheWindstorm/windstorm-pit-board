"""P98 (G7.2): what the prompt hook owes the agent is handed on. The lines a pb answer left for the session's next
message are taken out of the lane map only once that message's lines are made: a read or a mark that fails after
them still hands them on, and a hook stopped before its end leaves them for the next message. And an ok or a no
typed while another Pit Board command holds the lane is never dropped in silence: the agent is told that it was not
recorded, with the one step.

Read in the code of the build for 0.1.5: the lines were taken out of the map before the rest of the hook ran, so an
error after that point gave the session nothing and the lines were gone, while the board showed the ask approved; and
a typed ok that met a busy lane gave the session no Pit Board line at all. Each test makes a home of its own."""
import pytest

from pitboard import hooks, lane, store as s
from test_g7_2_p98_pb_with_an_answer import API, asks, homes, last_log, prompt  # noqa: F401  the same homes

APPROVED = 'the operator approved A3: "yes 3"'
BUSY = "was not recorded: another Pit Board command was writing this lane's log"


def _refuse(*a, **k):
    raise OSError("refused by the test")


@pytest.mark.parametrize("what", ["the state read", "the busy mark"])
def test_G7_2_P98_a_failure_after_the_told_lines_still_hands_them_on(homes, monkeypatch, what):
    home = homes()
    assert prompt("pb ok A3")[0].get("decision") == "block"
    assert lane.read_map()[API[0]].get("untold"), "the pb answer left no lines for the next message"
    where, name = (s, "read_state") if what == "the state read" else (hooks, "mark_activity")
    real = getattr(where, name)
    monkeypatch.setattr(where, name, _refuse)                               # the read at step 4, or the busy mark
    said = prompt("go on")[1]
    assert APPROVED in said, f"{what} failed after the told lines and the session got: {said!r}"
    assert "untold" not in lane.read_map()[API[0]], "lines handed on stay in the map: they would be told twice"
    if what == "the state read":
        assert " error OSError after: told-pb" in last_log(home), last_log(home)
    monkeypatch.setattr(where, name, real)
    assert lane.read_map()[API[0]] and APPROVED not in prompt("go on")[1]


def test_G7_2_P98_a_hook_stopped_before_its_end_leaves_the_told_lines_for_the_next_message(homes, monkeypatch):
    """The 5 s limit, stood in for by a stop the hook cannot catch: nothing is handed on, and nothing is lost."""
    homes()
    assert prompt("pb ok A3")[0].get("decision") == "block"

    class Stopped(BaseException):
        pass

    def stop(*a, **k):
        raise Stopped()

    real = s.read_state
    monkeypatch.setattr(s, "read_state", stop)
    with pytest.raises(Stopped):
        hooks.user_prompt_submit({"session_id": API[0], "prompt": "go on", "hook_event_name": "user-prompt-submit",
                                  "cwd": "/home/user/project", "session_title": API[1]}, _cfg())
    monkeypatch.setattr(s, "read_state", real)
    assert APPROVED in prompt("go on")[1], "a hook stopped before its end lost the lines it owed"


def _cfg():
    return s.config()


def test_G7_2_P98_an_error_with_no_line_owed_is_left_to_the_hooks_own_handling(homes, monkeypatch):
    homes()
    monkeypatch.setattr(s, "read_state", _refuse)
    with pytest.raises(OSError):
        hooks.user_prompt_submit({"session_id": API[0], "prompt": "go on", "hook_event_name": "user-prompt-submit",
                                  "cwd": "/home/user/project", "session_title": API[1]}, _cfg())


@pytest.mark.parametrize("typed, verb", [("ok A3", "ok"), ("no A3", "no")])
def test_G7_2_P98_a_typed_answer_that_meets_a_busy_lane_says_it_was_not_recorded(homes, monkeypatch, typed, verb):
    home = homes()
    was = asks()["A3"]
    monkeypatch.setattr(s, "LOCK_WAIT_HOOK", 0.2)
    with s.LaneLock(API[2], timeout=0.1):                                    # another Pit Board command holds the lane
        obj, said = prompt(typed)
    assert f"the operator's {verb} on A3 {BUSY}" in said and "Ask the operator to type it once more." in said, said
    assert asks()["A3"] == was, "the answer was recorded although the lane was busy"
    assert f" not-recorded {verb}" in last_log(home), last_log(home)
    obj, said = prompt(typed)
    assert BUSY not in said and asks()["A3"][1] == "answered", said


def test_G7_2_P98_an_answer_recorded_before_the_lane_turned_busy_is_not_called_unrecorded(homes, monkeypatch):
    homes()
    real = s.read_state

    def busy(*a, **k):
        raise s.LaneBusy("lane busy: api-server.lock")

    monkeypatch.setattr(s, "read_state", busy)                              # step 4, after the answer was recorded
    said = prompt("ok A3")[1]
    monkeypatch.setattr(s, "read_state", real)
    assert APPROVED in said and BUSY not in said, said
    assert asks()["A3"][1] == "answered"
