"""P359 (G9.1): what the skill says of a typed `ok A12` is what the prompt hook does.

Read 2026-12-22: the skill told the agent that a typed `ok A12` "is already recorded; just act on it", also where it
was refused or could not be written.
"""
import io
import os
import re

import pytest

from pitboard import cli, contract, store
from test_g7_2_p83_whose_message import KEY, hook, home  # noqa: F401  the same home: A1, A2, A3 open

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "- The operator types `ok A12` or `no A12`: "
YES = ["the operator approved", "the operator declined"]
NO = ["nothing was recorded", "was not recorded", "it is not known"]


def the_line(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        lines = [ln for ln in f.read().splitlines() if ln.startswith(START)]
    assert len(lines) == 1, (p, lines)
    return lines[0]


def raises(e):
    def act(*a, **k):
        raise e
    return act


def typed(text, monkeypatch, cause=None):
    """The hook's own words for a typed `text`, with nothing in its way or with a cause planted."""
    with monkeypatch.context() as m:
        if cause == "the lane log's contract":
            real = contract.make_event
            m.setattr(contract, "make_event", lambda *a, **k: real(*a, **dict(k, lane_name="")))
        elif cause:
            for act in ("approve", "decline"):
                m.setattr(cli, act, raises(cause))
        return hook("user-prompt-submit", prompt=text)


def statuses():
    return [a["status"] for a in store.all_asks(KEY).values()]


def test_G9_1_P359_the_skill_says_of_a_typed_ok_what_the_hook_says(home, monkeypatch):  # noqa: F811
    """The words the skill quotes are the hook's own: two for an answer that is recorded, three for one that is not
    or may not be. Every such answer carries one of the three and none of the two."""
    line = the_line("skills/pit-board/SKILL.md")
    assert "already recorded" not in line, line
    parts = line[len(START):].split(": ")
    assert [re.findall(r'"([^"]+)"', p) for p in parts] == [YES, NO, [], []], line
    assert parts[1].startswith("just act on it. ") and parts[2].startswith("tell the operator, "), line
    assert YES[0] in typed("ok A1", monkeypatch) and YES[1] in typed("no A2", monkeypatch)
    seen = set()
    for text, cause in (("ok A1", None), ("no A2", None), ("ok A9", None), ("no A9", None),
                        ("ok A3", PermissionError(13, "x", store.log_path(KEY))),
                        ("no A3", PermissionError(13, "x", store.log_path(KEY))),
                        ("ok A3", cli.Fail(7, "pitboard: lane busy")), ("no A3", cli.Fail(7, "pitboard: lane busy")),
                        ("ok A3", store.NotKnown("x", OSError(5, "x"), OSError(5, "x"))), ("no A3", store.NotKnown("x", OSError(5, "x"), OSError(5, "x")))):
        said = typed(text, monkeypatch, cause)
        here = [w for w in NO if w in said]
        assert here and not any(w in said for w in YES), (text, cause, said)
        seen.update(here)
    assert seen == set(NO)                                          # each of the three is one the hook does say
    assert statuses() == ["answered", "answered", "open"]


@pytest.mark.parametrize("text", ["ok A3", "no A3"])
def test_G9_1_P359_with_no_line_of_these_the_answer_is_recorded_by_the_agent_or_its_refusal_seen(
        home, monkeypatch, text):  # noqa: F811
    """An answer the lane log's contract refuses: the hook never says it was recorded, and may say nothing. The skill
    then has the agent record it: a refusal of that is seen by its exit code and its words, and with nothing in the
    way it is recorded."""
    assert the_line("skills/pit-board/SKILL.md").endswith(
        " No line of these: record the answer as above, and tell the operator if that is refused.")
    said = typed(text, monkeypatch, "the lane log's contract")
    assert not any(w in said for w in YES) and statuses() == ["open"] * 3, said

    def answer():
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["answer", "A3", "--lane", KEY, "--by", "operator", "--answer", "yes"], stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()
    with monkeypatch.context() as m:
        real = contract.make_event
        m.setattr(contract, "make_event", lambda *a, **k: real(*a, **dict(k, lane_name="")))
        code, out, err = answer()
    assert code == 6 and not out and "lane_name must be 1 to 120 characters" in err, (code, out, err)
    assert statuses() == ["open"] * 3
    assert answer()[0] == 0 and statuses() == ["open", "open", "answered"]


def test_G9_1_P359_the_plans_text_of_the_skill_has_the_same_line():
    assert the_line("DNA-STRAND-MASTER-PLAN.md") == the_line("skills/pit-board/SKILL.md")
