"""P143 and P94 (G5.4): what the skill's words for agents say of a passed deadline is what the board's order does. The
level of what an ask stops comes first; a passed deadline marks the ask urgent and puts it first inside its own level,
never above an ask that stops more of the lane's work.

Read in the build for 0.1.5: the skill said a passed deadline "keeps the ask first on the operator's list", while the
order puts every ask that stops all of the lane's work before it."""
import os
from datetime import datetime, timezone

from pitboard import flags

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = datetime(2026, 11, 27, 17, 0, tzinfo=timezone.utc)


def ask(n, stopped, deadline=None):
    a = {"ask": f"A{n}", "status": "open", "kind": "question", "severity": "normal", "stopped": stopped,
         "asked_at": f"2026-11-2{n}T09:00:00.000Z"}
    if deadline:
        a["deadline"] = deadline
    return a


def test_G5_4_P143_a_passed_deadline_stands_first_inside_its_level_and_never_above_a_higher_one():
    passed = ask(1, "none", deadline="2026-11-26T09:00:00.000Z")
    order = [a["ask"] for a in flags.sort_asks([ask(5, "none"), passed, ask(3, "all"), ask(4, "one")], "stopped",
                                               now=NOW)]
    assert flags.flag(passed, NOW) == flags.BLINK_RED
    assert order == ["A3", "A4", "A1", "A5"], order
    late = ask(6, "one", deadline="2026-11-26T09:00:00.000Z")             # asked last in its level, and first in it
    order = [a["ask"] for a in flags.sort_asks([ask(4, "one"), ask(2, "one"), late, ask(5, "none"), ask(3, "all")],
                                               "stopped", now=NOW)]
    assert order == ["A3", "A6", "A2", "A4", "A5"], order


def test_G5_4_P143_the_skills_words_say_what_the_order_does():
    for p in ("skills/pit-board/SKILL.md", "DNA-STRAND-MASTER-PLAN.md"):
        text = " ".join(open(os.path.join(ROOT, p), encoding="utf-8").read().split())
        assert "keeps the ask first on the operator's list" not in text, p
        assert ("one that has passed marks the ask urgent, and it stands first among the asks that stop as much of "
                "your work as it does") in text, p
