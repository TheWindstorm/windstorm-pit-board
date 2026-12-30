"""P91 (G1.3): an ask that is a choice carries two or three numbered options, the lane's recommended one first.

Seen 2026-11-25 by the skill's owner after typing `pb` in several lanes: an ask carries one suggested answer, and a
choice between two or three ways had to be put into its words. Now `pitboard add --option` gives each its own number;
`A3 2` typed at the prompt takes the second, `ok A3` the first, `no A3` declines, and words of the person's own are an
answer as before. No ask is answered by a default or by time.

The options are new data in a lane's log, which copies of earlier releases read too (their own code reads here, from
the same fixtures as P85's test).
"""
import io
import json
import os
import shutil

import pytest

from conftest import before_windows_lines
from pitboard import cli, contract as c, hooks, leave, page, render, store, timefmt
from test_g1_13_p85_an_ask_names_the_lane_it_is_held_for import LOOKS, READERS, code_of, read_by
from test_g7_2_p83_whose_message import KEY as LANE, NAME, SID, hook, last_log, run as ran
from test_g7_2_p83_whose_message import home as p83_home  # noqa: F401  its lane holds A1, A2, A3, each with one answer

KEY = "desk"                                              # the lane P85's readers read
FIRST, SECOND, THIRD = "Ship it today", "Ship it on Friday", "Keep it back"
OPTIONS = ("--option", FIRST, "--option", SECOND, "--option", THIRD)
ELSE = "something else: type it in your own words"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pit(*argv, code=0, lane=LANE):
    out, err = io.StringIO(), io.StringIO()
    got = cli.main([*argv, "--lane", lane], stdout=out, stderr=err)
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


def ask(ref, lane=LANE):
    return next(a for a in store.all_asks(lane).values() if a["ask"] == ref)


def log(lane=LANE):
    with open(store.log_path(lane), "rb") as f:
        return f.read()


@pytest.fixture
def home(p83_home):                                       # noqa: F811
    """A4: a choice of three. A1 to A3 have one suggested answer each."""
    planted("When do we ship?", [FIRST, SECOND, THIRD])
    return p83_home


def planted(title, options, lane=LANE):
    """An ask with options written into the lane's log as `add` writes it: an earlier code reads it as a field it does
    not know."""
    cfg = store.config()
    data = {"kind": "question", "severity": "blocking", "title": title, "source": "agent", "suggested": options[0],
            "options": options}
    store.append(lane, lambda view: c.make_event(
        "asked", uid=c.new_id(), ask=view.next_ask_id(), lane=lane, lane_name=NAME, machine=cfg["machine"],
        session_id=None, by="agent", data=data), cfg=cfg)


def typed(text):
    return before(hook("user-prompt-submit", prompt=text))


def before(said):
    return before_windows_lines(said) if "pitboard " in said else said


# ---------------------------------------------------------------- the promise

def test_G1_3_P91_an_ask_with_three_options_is_shown_numbered_and_answered_each_way(p83_home):  # noqa: F811
    for n in range(4, 10):
        planted(f"When do we ship {n}?", [FIRST, SECOND, THIRD])
    board = pit("board", "--plain", "--width", "100").splitlines()
    at = next(i for i, ln in enumerate(board) if "When do we ship 4?" in ln)
    assert [ln.strip() for ln in board[at + 1:at + 5]] == [
        f"1. (recommended) {FIRST}", f"2. {SECOND}", f"3. {THIRD}", ELSE]
    # each way of answering, typed at the prompt
    assert f'the operator chose A4: option 2, "{SECOND}". Carry them out now.' in typed("A4 2")
    assert f'the operator approved A5: "{FIRST}"' in typed("ok A5")
    assert "the operator declined A6" in typed("no A6")
    assert f'chose A7: option 1, "{FIRST}"; A8: option 3, "{THIRD}". Carry them out now.' in typed("a7 1, A8 3.")
    said, was = typed("A9: on Monday, please"), log()
    assert "this message answers or mentions A9" in said and "or something of their own" not in said
    pit("answer", "A9", "--by", "operator", "--answer", "on Monday")
    assert log().startswith(was)
    assert [(ask(f"A{n}")["answer"], ask(f"A{n}")["option"], ask(f"A{n}")["answered_by"]) for n in range(4, 10)] == [
        (SECOND, 2, "operator"), (FIRST, None, "operator"), ("No.", None, "operator"), (FIRST, 1, "operator"),
        (THIRD, 3, "operator"), ("on Monday", None, "operator")]
    pit("add", "--title", "When do we ship 10?", *OPTIONS)   # the same ask by the command
    assert [ask("A10")[k] for k in ("options", "suggested", "status")] == [[FIRST, SECOND, THIRD], FIRST, "open"]
    assert ask("A1")["status"] == ask("A2")["status"] == ask("A3")["status"] == "open"


# ---------------------------------------------------------------- typed at the prompt: what is an answer

@pytest.mark.parametrize("text, why, hinted", [
    ("A4 4", "A4 has no option 4 (it has 1 to 3)", True),
    ("A4 0", "A4 has no option 0 (it has 1 to 3)", True),
    ("A1 2", "A1 has no option 2 (it carries no options)", True),
    ("A4 2, A1 1", "A1 has no option 1 (it carries no options)", True),       # whole or not at all
    ("A4 1, A4 2", "A4 stands twice", True),
    ("A4 2 A99 1", "A99 not found in this lane", False),
    ("A99 2", "A99 not found in this lane", False)])
def test_G1_3_P91_a_number_that_is_no_option_of_an_open_ask_records_nothing_and_is_told(home, text, why, hinted):
    was, said = log(), typed(text)
    assert log() == was
    assert f'nothing was recorded for the operator\'s "{text}": {why}.' in said, said
    assert ("this message answers or mentions" in said) is hinted, said


def test_G1_3_P91_a_closed_ask_takes_no_option_and_the_answer_it_holds_is_told(home):
    typed("A4 2")
    was, said = log(), typed("A4 3")
    assert log() == was and ask("A4")["answer"] == SECOND
    assert f'A4 already holds the operator\'s answer, "{SECOND}", and the board still holds it' in said
    pit("done", "A4")
    was, said = log(), typed("A4 3")
    assert log() == was and "A4 is done" in said


@pytest.mark.parametrize("text", [
    "I think A4 2 is right", "A4 2 is right",
    "take A4 2", "ok A4 2", "no A4 2", "A4 2 3", "A4 2nd", "A4 200", "A4 2 A1",
    "A4-2", "A42", "A4 two", "see A4\n\n2 things are open", "A4 2?"])
def test_G1_3_P91_a_sentence_that_holds_an_id_and_a_number_is_no_answer(home, text):
    was, said = log(), typed(text)
    assert log() == was and ask("A4")["status"] == "open"
    assert "the operator chose" not in said and "nothing was recorded" not in said, said
    if "A42" not in text:
        assert "this message answers or mentions A4" in said
        assert said.endswith(
            "\nWhere it names an option of A4: pitboard answer A4 --by operator --option <its number>"), said
    typed("A4 2")                                         # the control: the same ask takes it, alone
    assert ask("A4")["option"] == 2


def test_G1_3_P91_after_pb_an_option_is_recorded_whole_and_shown(home):
    planted("Which name?", ["Blue", "Green"])
    out = json.loads(ran("hook", "user-prompt-submit", stdin=json.dumps(
        {"session_id": SID, "hook_event_name": "UserPromptSubmit", "cwd": "/home/user/project", "session_title": NAME,
         "prompt": "pb A4 3, a5 2 ok A1 no A2"})))
    assert out["decision"] == "block" and "A4 option 3, A5 option 2; A1 approved; A2 declined" in out["reason"], out
    assert last_log(home) == "pb chose A4,A5 approved A1 declined A2 board"
    assert [ask(f"A{n}")["answer"] for n in (1, 2, 4, 5)] == ["yes", "No.", THIRD, "Green"]
    told = typed("go on")
    assert f'the operator chose A4: option 3, "{THIRD}"; A5: option 2, "Green". Carry them out now.' in told, told


@pytest.mark.parametrize("text, why", [
    ("pb A4 9", "A4 has no option 9 (it has 1 to 3)"), ("pb A3 1 ok A1", "A3 has no option 1 (it carries no options)"),
    ("pb A4 1 ok A4", "A4 stands twice"), ("pb ok A1 2", '"2" is neither ok, no nor an ID'),
    ("pb no A4 2", '"2" is neither ok, no nor an ID'), ("pb A4", '"A4" stands before any ok or no')])
def test_G1_3_P91_after_pb_what_is_no_whole_answer_records_nothing_and_is_told(home, text, why):
    was, said = log(), typed(text)
    assert log() == was and f'nothing was recorded for the operator\'s "{text}": {why}' in said, said


def test_G1_3_P91_an_option_that_could_not_be_recorded_is_never_silent(home, monkeypatch):
    for error, words in ((cli.Fail(7, "pitboard: lane busy"), "the operator's choice on A4 was not recorded"),
                         (PermissionError(13, "no", store.log_path(LANE)),
                          "the operator's choice on A4 was not recorded"),
                         (ValueError("x"), "it is not known whether the operator's \"A4 2\" was recorded")):
        def fails(*a, **k):
            raise error
        with monkeypatch.context() as m:
            m.setattr(cli, "_write", fails)
            said = typed("A4 2")
        assert words in said and ask("A4")["status"] == "open", (error, said)
        assert SECOND not in (home / "pb" / "logs" / "pitboard.log").read_text(encoding="utf-8")


def test_G1_3_P91_every_place_that_knows_an_answer_reads_the_same_ones():
    """The prompt hook, the refusal of a scheduled prompt (P136) and the
    line for an answer that would be lost (P417)."""
    texts = [f"{a}{b}{c_}{d}" for a in ("", " ", "pb ", "PB\t", "ok ", "pb ok ", "so ")
             for b in ("A4", "a4 2", "A4 2", "A4, 2", "A4 22", "A4 222", "A4 2 A5 1", "A4 2, a5 1", "A4 2 A5", "A0 2",
                       "A4 2 ok A1", "A4 2 no A1 A2", "ok A1 A4 2", "2", "A4 2 all", "A4 \u0662")
             for c_ in ("", ".", "!", "?", " now") for d in ("", " \n", ",")]
    wrong = [t for t in texts if leave.is_answer(json.dumps({"prompt": t})) != hooks.reads_as_an_answer(t)]
    assert not wrong, wrong
    want = {"A4 2", "a4 2", "A4, 2.", "A4 2, a5 1!", "pb A4 2", "PB\tA4 2 no A1 A2", "pb A4 2 ok A1", "A4 22"}
    read = {t for t in texts if hooks.reads_as_an_answer(t)}
    assert want <= read, want - read
    assert not read & {"ok A4 2", "pb ok A4 2", "so A4 2", "A4 2?", "A4", "A4 222", "A4 2 now"}
    for tool in hooks.SCHEDULERS:
        out = hooks.pre_tool_use({"tool_name": tool, "tool_input": {"prompt": "A4 2"}}, {})
        assert out["hookSpecificOutput"]["permissionDecision"] == "deny"


# ---------------------------------------------------------------- the commands

def test_G1_3_P91_the_agents_command_records_the_options_words_and_its_number(home):
    assert f'A4 answered: option 3, "{THIRD}".' in pit("answer", "A4", "--by", "operator", "--option", "3")
    assert (ask("A4")["answer"], ask("A4")["option"], ask("A4")["answered_via"]) == (THIRD, 3, "text")
    was = log()
    for argv, code, words in ((("A1", "--option", "1"), 6, "A1 has no option 1 (it carries no options)"),
                              (("A1", "--option", "1", "--answer", "x"), 2, "--option or --answer, not both"),
                              (("A1", "--option", "two"), 2, "--option"), (("A1",), 2, "are required: --answer")):
        assert words in pit("answer", *argv, "--by", "operator", code=code), argv
    assert log() == was
    pit("reopen", "A4", "--reason", "asked anew")
    assert (ask("A4")["option"], ask("A4")["options"]) == (None, [FIRST, SECOND, THIRD])


@pytest.mark.parametrize("argv, words", [
    (("--option", "a", "--option", "b", "--suggested", "a"), "--option or --suggested, not both"),
    (("--option", "a"), "options must be two or three (it is 1)"),
    (("--option", "a", "--option", "b", "--option", "c", "--option", "d"), "options must be two or three (it is 4)"),
    (("--option", "a", "--option", ""), "option 2 must be 1 to 500 characters (it is 0)"),
    (("--option", "a", "--option", "b" * 501), "option 2 must be 1 to 500 characters (it is 501)"),
    (("--option", "a", "--option", "b\nc"), "option 2 must be one line"),
    (("--option", "a", "--option", "b", "--kind", "hand", "--step", "s", "--yours", "card"),
     "options are not for a hand item")])
def test_G1_3_P91_options_that_break_the_rules_are_refused_and_nothing_is_recorded(home, argv, words):
    was = log()
    assert words in pit("add", "--title", "Which?", *argv, code=6)
    assert log() == was
    assert " refused=" in (home / "pb" / "logs" / "pitboard.log").read_text(encoding="utf-8").splitlines()[-1]


def test_G1_3_P91_words_on_standard_input_give_options_too_and_a_secret_is_masked(home, tmp_path):
    words = tmp_path / "words.txt"
    words.write_text('title: Which "one"?\noption: The "blue" one\noption: password=hunter2abc\n', encoding="utf-8")
    pit("add", "--words", str(words))
    assert ask("A5")["options"] == ['The "blue" one', "password=" + c.MASK]
    assert ask("A5")["suggested"] == 'The "blue" one'
    words.write_text("option: Red\noption: Green\noption: Blue\n", encoding="utf-8")
    pit("update", "A5", "--words", str(words))
    assert (ask("A5")["options"], ask("A5")["suggested"]) == (["Red", "Green", "Blue"], "Red")


def test_G1_3_P91_an_update_with_one_suggested_answer_ends_the_choice_and_says_so(home):
    pit("update", "A4", "--why", "the fair is on Saturday")
    pit("update", "A4", "--suggested", FIRST)             # the same recommendation: nothing contradicts the options
    assert ask("A4")["options"] == [FIRST, SECOND, THIRD]
    assert "A4 carries no options now: one suggested answer stands in their place." in pit(
        "update", "A4", "--suggested", "Ask the fair first")
    assert (ask("A4")["options"], ask("A4")["suggested"]) == ([], "Ask the fair first")
    assert "→ Ask the fair first" in pit("board", "--plain")
    assert "A4 has no option 2 (it carries no options)" in typed("A4 2")
    pit("add", "--title", "Sign it", "--kind", "hand", "--step", "Sign", "--yours", "signature")
    assert "--option is not for a hand ask" in pit("update", "A5", "--option", "a", "--option", "b", code=2)
    assert "--option or --suggested, not both" in pit(
        "update", "A4", "--option", "a", "--option", "b", "--suggested", "a", code=2)


def test_G1_3_P91_in_powershell_an_option_goes_on_standard_input_and_its_number_as_it_is(home, monkeypatch):
    """Windows' refusal of words given as arguments (P295 (c)), with a stand-in for the system's name."""
    monkeypatch.setattr(leave, "_windows", lambda: True)

    def take(*argv):
        args = cli.parser().parse_args([*argv, "--lane", LANE])
        cli.take_words(args, real=True, marked=False)
        return args
    with pytest.raises(cli.Fail) as e:
        take("add", "--title", "Which?", "--option", 'the "blue" one', "--option", "the red one")
    assert e.value.code == 2 and str(e.value).count('option: the "blue" one\noption: the red one\n') == 2, str(e.value)
    assert take("answer", "A4", "--by", "operator", "--option", "2").option == 2


# ---------------------------------------------------------------- the views

def test_G1_3_P91_the_page_show_the_reminder_and_the_history_name_each_option(home, monkeypatch):
    text = page.build()
    assert (f"<dt>options</dt><dd><ol><li>(recommended) {FIRST}</li><li>{SECOND}</li><li>{THIRD}</li></ol>{ELSE}</dd>"
            in text), text
    assert "pb ok A4 takes option 1, pb A4 2 takes option 2 and pb no A4 declines" in text
    shown = pit("show", "A4").splitlines()
    at = shown.index("options:")
    assert [ln.strip() for ln in shown[at + 1:at + 5]] == [
        f"1. (recommended) {FIRST}", f"2. {SECOND}", f"3. {THIRD}", ELSE]
    said = render.reminder_text(LANE, NAME, "studio-1", list(store.all_asks(LANE).values()),
                                timefmt.zone("America/New_York"))
    assert (f"When do we ship? Options: 1. (recommended) {FIRST}. "
            f"2. {SECOND}. 3. {THIRD}. Or something else, in their own "
            "words.") in said, said
    assert "Suggested: " + FIRST not in said and "`--option`" in said
    assert "Answer: ok" not in pit("board", "--plain")       # P426: a lane named by --lane is answered in its own session
    monkeypatch.setenv("PITBOARD_LANE", LANE)
    hint = io.StringIO()
    assert cli.main(["board", "--plain"], stdout=hint, stderr=io.StringIO()) == 0
    monkeypatch.delenv("PITBOARD_LANE")
    hint = hint.getvalue().splitlines()
    assert any(ln.startswith("Answer: ok A1 A2 A3 A4 · A4 2 = option 2 · no A4 · or just reply") for ln in hint), hint
    typed("A4 2")
    assert f"When do we ship? → {SECOND} (option 2)" in pit("board", "--all", "--plain")


def test_G1_3_P91_an_ask_with_one_suggestion_is_shown_as_before(home):
    board = pit("board", "--plain")
    assert board.count("→ yes") == 3 and board.count("1. ") == 1 and board.count(ELSE) == 1


def test_G1_3_P91_long_options_are_cut_with_the_way_to_the_whole(home):
    pit("add", "--title", "Long?", "--option", "one " * 60, "--option", "two " * 60)
    rows = [ln for ln in pit("board", "--plain", "--width", "80").splitlines()
            if ln.strip()[:2] in ("1.", "2.") and "… " in ln]
    assert len(rows) == 2, rows
    assert all(ln.endswith("pitboard show A5 --lane api-server") and len(ln) <= 80 for ln in rows), rows


# ---------------------------------------------------------------- earlier releases on the same log

def test_G1_3_P91_every_earlier_release_reads_the_log_and_its_writes_keep_the_options(p83_home, tmp_path):  # noqa: F811
    a, home = {"lane": KEY}, p83_home / "pb"
    for n in range(4):                                    # A1 to A4: a choice of three
        pit("add", "--title", f"When do we ship {n}?", *OPTIONS, "--stops", "the release", **a)
    pit("answer", "A2", "--by", "operator", "--option", "3", **a)
    pit("update", "A3", "--option", "Red", "--option", "Blue", **a)
    for v in [v for v in sorted(READERS) + ["0.1.6"] if os.name != "nt" or v >= "0.1.5"]:
        code, old = code_of(v, tmp_path / v), tmp_path / f"home-{v}"
        shutil.copytree(str(home), str(old))
        got = read_by(code, old, LOOKS)
        assert all(x[1] == 0 and x[2] and not x[3] for x in got["out"]), (v, got["out"])
        assert (got["bad"], got["stats"]) == (0, {"invalid": 0, "skipped": 0}), (v, got["stats"])
        assert [(x["ask"], x["status"], x["suggested"], x["answer"]) for x in got["asks"]] == [
            ("A1", "open", FIRST, None), ("A2", "answered", FIRST, THIRD), ("A3", "open", "Red", None),
            ("A4", "open", FIRST, None)], (v, got["asks"])
        wrote = read_by(code, old, [["ok", "A1"], ["update", "A3", "--why", "it is due"],
                                    ["update", "A4", "--suggested", "Next week"], ["list"]])["out"]
        assert [x[1] for x in wrote] == [0, 0, 0, 0], (v, wrote)
        os.environ["PITBOARD_HOME"] = str(old)            # the fixture's monkeypatch puts it back
        assert [(x["answer"], x["option"], x["options"]) for x in (ask(f"A{n}", KEY) for n in (1, 2, 3, 4))] == [
            (FIRST, None, [FIRST, SECOND, THIRD]), (THIRD, 3, [FIRST, SECOND, THIRD]), (None, None, ["Red", "Blue"]),
            (None, None, [])], v                          # one suggested answer in place of the choice (G1.4)
        board = pit("board", "--plain", **a)              # from the lane's state, which the older copy wrote last
        assert "1. (recommended) Red" in board and "→ Next week" in board, (v, board)


def test_G1_3_P91_a_cache_that_an_earlier_reader_made_is_not_taken_for_one_that_holds_the_options(home):
    path = home / "pb" / "state" / f"{LANE}.json"
    st = json.loads(path.read_text(encoding="utf-8"))
    for a in st["asks"]:
        a.pop("options", None)
    st["reader"] = 4
    path.write_text(json.dumps(st), encoding="utf-8")
    assert f"2. {SECOND}" in pit("board", "--plain")


@pytest.mark.parametrize("bad", ["a", ["a"], ["a", "b", "c", "d"], ["a", 7], ["a", ""], ["a", "b\nc"], {"1": "a"}, []])
def test_G1_3_P91_a_value_that_is_no_choice_breaks_the_format(bad):
    ev = c.make_event("asked", uid=c.new_id(), ask="A1", lane=KEY, lane_name=KEY, machine="studio-1", session_id=None,
                      by="agent", data={"kind": "question", "severity": "blocking", "title": "T?", "suggested": "a",
                                        "source": "agent", "options": bad})
    assert [e for e in c.errors_of(ev) if e.startswith("option")], c.errors_of(ev)
    ev["data"]["options"] = ["a", "b"]
    assert c.is_valid(ev)


# ---------------------------------------------------------------- the words for the agent and the person

def test_G1_3_P91_the_skill_the_plan_and_the_readme_say_it():
    def words(*p):
        with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
            return f.read()
    skill, plan = words("skills", "pit-board", "SKILL.md"), words("DNA-STRAND-MASTER-PLAN.md")
    readme = words("README.md")
    lines = [ln for ln in skill.splitlines() if "--option" in ln]
    assert len(lines) == 2 and all(ln in plan for ln in lines), lines
    assert "| `options` |" in plan and "`A12 2`" in skill and readme.count("`A12 2`") == 4
