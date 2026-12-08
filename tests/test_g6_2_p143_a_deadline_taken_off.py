"""P143 (G6.2), seen 2026-11-26 in a person's own use of 0.1.3: a hand ask whose deadline had passed, set to can-wait
and retitled, stayed first on the board, and no command took the deadline off (an empty value was refused). A
deadline is the lane's own statement: `update ID --deadline none` takes it off, recorded as an update event; an empty
value stays refused, and its refusal names none. A passed deadline keeps its rank until the lane moves it or takes it
off: the skill's text for agents says so."""
import io
import json
import os

import pytest

from pitboard import cli, contract as c, flags, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASSED = "2026-01-05T17:00:00Z"
STORED = "2026-01-05T17:00:00.000Z"          # the stored form of PASSED


@pytest.fixture(autouse=True)
def tmp_home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path / "pb"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def the_ask():
    return {a["ask"]: a for a in s.all_asks("api").values()}["A1"]


def log_bytes(home):
    with open(os.path.join(str(home), "lanes", "api.jsonl"), "rb") as f:
        return f.read()


def events(home):
    return [json.loads(ln) for ln in log_bytes(home).decode("utf-8").splitlines() if ln.strip()]


def the_seen_world():
    """A hand ask whose deadline has passed, then ruled to wait no more: set can-wait and retitled."""
    code, out, err = run("add", "--lane", "api", "--kind", "hand", "--title", "Sign the form", "--step", "Sign it",
                         "--yours", "signature", "--deadline", PASSED)
    assert code == 0, err
    code, out, err = run("update", "A1", "--lane", "api", "--severity", "can-wait", "--title", "Sign the form, no rush")
    assert code == 0, err
    assert flags.flag(the_ask()) == flags.BLINK_RED          # the passed deadline outranks the rest, as seen


def test_G6_2_P143_update_deadline_none_takes_the_deadline_off_as_an_update_event(tmp_home):
    the_seen_world()
    before = events(tmp_home)
    code, out, err = run("update", "A1", "--lane", "api", "--deadline", "none")
    assert (code, out, err) == (0, "A1 updated.\n", ""), (code, out, err)
    after = events(tmp_home)
    assert after[:len(before)] == before and len(after) == len(before) + 1
    ev = after[-1]
    assert ev["type"] == "updated" and ev["data"] == {"deadline": None}, ev
    a = the_ask()
    assert a["deadline"] is None and a["status"] == "open" and a["title"] == "Sign the form, no rush"
    assert flags.flag(a) == flags.BLUE                       # a hand ask with no deadline, as if none had been set


def test_G6_2_P143_an_event_a_copy_from_before_0_1_5_reads_as_a_change():
    """The event holds only `deadline`, one of the fields a copy from before 0.1.5 takes as a change; null is what
    their contract allows for a deadline ("null or a stored UTC time")."""
    assert "deadline" in c.MUTABLE_BEFORE_P94
    ev = {"v": 1, "type": "updated", "uid": "0" * 32, "ts": "2026-11-27T08:00:00.000Z", "lane": "api",
          "by": "agent", "data": {"deadline": None}}
    errors = []
    c._deadline(ev["data"], errors)
    assert errors == []


def test_G6_2_P143_none_in_any_case_and_with_spaces_takes_it_off(tmp_home):
    the_seen_world()
    code, out, err = run("update", "A1", "--lane", "api", "--deadline", "  None ")
    assert (code, err) == (0, ""), err
    assert the_ask()["deadline"] is None


@pytest.mark.parametrize("value", ["", "   "])
def test_G6_2_P143_an_empty_deadline_stays_refused_and_names_none(tmp_home, value):
    the_seen_world()
    start = log_bytes(tmp_home)
    code, out, err = run("update", "A1", "--lane", "api", "--deadline", value)
    assert code == 6 and out == "", (code, out, err)
    assert "--deadline none" in err and "take the deadline off" in err, err
    assert log_bytes(tmp_home) == start and the_ask()["deadline"] == STORED


def test_G6_2_P143_the_json_answer_shows_no_deadline(tmp_home):
    the_seen_world()
    code, out, err = run("update", "A1", "--lane", "api", "--deadline", "none", "--json")
    obj = json.loads(out)
    assert code == 0 and obj["ok"] is True and obj["ids"] == ["A1"] and obj["asks"][0]["deadline"] is None, out


def test_G6_2_P143_a_deadline_can_still_be_moved(tmp_home):
    the_seen_world()
    code, out, err = run("update", "A1", "--lane", "api", "--deadline", "+3d")
    assert code == 0, err
    assert the_ask()["deadline"] not in (None, STORED)


def test_G6_2_P143_the_skill_says_a_passed_deadline_stays_first_until_moved_or_taken_off():
    with open(os.path.join(ROOT, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        text = f.read()
    said = [ln for ln in text.splitlines() if "--deadline none" in ln]
    assert len(said) == 1, said
    line = said[0]
    assert "passed" in line and "first" in line and "update A12 --deadline +1d" in line, line
