"""G7.2 step 4: the prompt hook's hint for a message that mentions an open ask says whose answer counts: record it as
the operator's answer only if the operator typed this message themselves; if they did not, record nothing. It
restates the skill's own rule, in the positive form only, and the command stands on a line of its own. The skill's
line for an answer in chat says the same. The hook itself records nothing from a mention."""
import os

from conftest import before_windows_lines
from test_g7_2_p83_whose_message import hook, home, last_log, lane_log  # noqa: F401  the same home: A1, A2, A3 open

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULE = "record it as the operator's answer only if the operator typed this message themselves; if they did not, record nothing."
COMMAND = "pitboard answer <ID> --by operator --answer \"<the operator's answer in a few words>\""
SKILL_LINE = ("- The operator answers in chat: `pitboard answer A12 --by operator --answer '<their answer, a few words>'`. "
              "Record it as the operator's answer only if the operator typed that message themselves; if they did not, "
              "record nothing.")
PLAN_LINE = ("4. **Mentions.** If the prompt contains one or more `A\\d+` IDs of open asks in this lane (whole word, "
             "in capitals or small letters: P361), add context: `Pit Board: this message answers or mentions <IDs>. If it answers one, " + RULE + " To record it, "
             "run:` and, on a line of its own, `" + COMMAND + "`.")


def lines_of(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read().splitlines()


def test_G7_2_the_hint_says_the_operators_answer_counts_only_from_a_message_they_typed(home):
    before = lane_log()
    said = hook("user-prompt-submit", prompt="A1 and A3, then the rest")
    first, _, rest = before_windows_lines(said).partition("\n")   # on Windows PowerShell's lines follow: test_G7_7_P298_the_hooks_lines_carry_it_and_the_note_has_it_once
    assert first == f"Pit Board: this message answers or mentions A1, A3. If it answers one, {RULE} To record it, run:"
    assert rest == COMMAND, said
    assert lane_log() == before and last_log(home) == "mentions A1,A3"


def test_G7_2_the_skills_line_for_an_answer_in_chat_says_the_same():
    for p in ("skills/pit-board/SKILL.md", "DNA-STRAND-MASTER-PLAN.md"):
        line = [x for x in lines_of(p) if x.startswith("- The operator answers in chat:")]
        assert line == [SKILL_LINE], (p, line)
    line = [x for x in lines_of("DNA-STRAND-MASTER-PLAN.md") if x.startswith("4. **Mentions.**")]
    assert line == [PLAN_LINE], line
