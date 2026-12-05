"""P125 (G6.2): the CSV export writes a text cell so that a spreadsheet program shows the ask's words as text.

Seen 2026-11-25 in made homes: `pitboard export --format csv` wrote an ask's text into its cell as it was, also when
the text began with a sign that a spreadsheet program takes as the start of a formula; the cell then shows an error
or a number where the ask's words belong.

How such a cell is written: one mark (') before it. The mark is also put before a text that begins with the mark
itself, so that a program reading the file undoes it with one rule: from every cell that begins with the mark, take
one off. The JSONL export and the stored event hold the text as it was given.
"""
import csv
import hashlib
import io
import json
import os
import sys

import pytest

from pitboard import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "api"
SID = "0f3a9c2e-1b2c-4d5e-8f90-123456789abc"
MARK = "\x27"
# the first signs, by number: what a text begins with when a spreadsheet program does not show it as text
SIGNS = {"sign 1 of 6": "\x3d", "sign 2 of 6": "\x2b", "sign 3 of 6": "\x2d", "sign 4 of 6": "\x40",
         "sign 5 of 6": "\x09", "sign 6 of 6": "\x0d"}
FIRSTS = dict(SIGNS, **{"the mark itself": MARK})
# every field of an ask that takes a person's or an agent's free words, and the CSV column it is written to
FIELDS = ("title", "suggested", "why", "detail", "answer", "done_note", "withdrawn_reason", "lane_name")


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


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


def ok(*argv, **kw):
    code, out, err = run(*argv, **kw)
    assert code == 0, (argv, code, out, err)
    return out


def plant(first, monkeypatch):
    """One lane whose name and whose three asks hold, in every free-text field, a text that begins with `first`.
    Returns {column: the text the ask holds} for the texts planted, by ask ID. A lane's name is kept without the
    white space around it, so a name given with sign 5 or 6 first does not begin with one: its cell is a control."""
    t = lambda word: first + "1+1 " + word                      # noqa: E731
    lane = t("lane").strip()
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    ok("hook", "session-start", stdin=json.dumps({"session_id": SID, "hook_event_name": "SessionStart",
                                                  "source": "startup", "cwd": "/tmp", "session_title": t("lane")}))
    ok("add", "--title=" + t("title"), "--suggested=" + t("suggested"), "--why=" + t("why"),
       "--detail=" + t("detail"), "--stops-nothing")
    ok("add", "--title=" + t("second"), "--suggested=yes", "--stops-nothing")
    ok("add", "--title=" + t("third"), "--suggested=yes", "--stops-nothing")
    ok("answer", "A1", "--answer=" + t("answer"))
    ok("done", "A2", "--note=" + t("done_note"))
    ok("withdraw", "A3", "--reason=" + t("withdrawn_reason"))
    return {"A1": {"title": t("title"), "suggested": t("suggested"), "why": t("why"), "detail": t("detail"),
                   "answer": t("answer"), "lane_name": lane},
            "A2": {"title": t("second"), "done_note": t("done_note"), "lane_name": lane},
            "A3": {"title": t("third"), "withdrawn_reason": t("withdrawn_reason"), "lane_name": lane}}


def cells(*lane):
    """The CSV export as a plain CSV reader gives it: (the header, {ask ID: {column: cell}}). The rows come in the
    order of the asks' numbers, so each is named here by its place; the ID's own cell is read by the tests."""
    out = ok("export", "--format", "csv", *lane)
    rows = list(csv.reader(io.StringIO(out, newline="")))
    head = rows[0]
    assert all(len(r) == len(head) for r in rows), [len(r) for r in rows]
    return head, {f"A{n}": dict(zip(head, r)) for n, r in enumerate(rows[1:], 1)}


def undo(cell):
    """The one rule a program reading the file needs."""
    return cell[1:] if cell.startswith(MARK) else cell


def state_text(value):
    """What the export wrote for a value before this promise: the text itself, JSON for a list or a table."""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return "" if value is None else str(value)


def log_sum(tmp):
    with open(tmp / "pb" / "lanes" / (lane_key() + ".jsonl"), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def lane_key():
    return json.loads(ok("export", "--format", "csv", "--json"))["asks"][0]["lane"]


@pytest.mark.parametrize("name", list(FIRSTS))
def test_G6_2_P125_a_text_cell_that_begins_with_a_first_sign_is_written_with_the_mark(name, monkeypatch):
    first = FIRSTS[name]
    given = plant(first, monkeypatch)
    head, got = cells()
    faults = []
    seen = set()
    for ask, texts in given.items():
        for col, text in texts.items():
            seen.add(col)
            cell = got[ask][col]
            if text[:1] not in FIRSTS.values():
                if cell != text:
                    faults.append(f"{ask} {col}: the cell is {cell!r}, wanted {text!r} as it is")
            elif cell != MARK + text:
                faults.append(f"{ask} {col}: the cell is {cell!r}, wanted the mark and then {text!r}")
            if undo(cell) != text:
                faults.append(f"{ask} {col}: one mark taken off the cell gives {undo(cell)!r}, not {text!r}")
    assert seen == set(FIELDS), sorted(set(FIELDS) ^ seen)
    with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:     # the plan says it, one line
        said = [ln for ln in f if ln.startswith("| `export ")]
    for words in ("In the csv (P125), a cell whose text begins with a sign that a spreadsheet program takes as a formula's "
                  "start", "is written with one `'` before it", "a program that reads the file takes one `'` off every cell "
                  "that begins with one", "The jsonl export and the stored event hold the text as given"):
        if len(said) != 1 or words not in said[0]:
            faults.append(f"the plan's export line does not say: {words}")
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("name", list(SIGNS))
def test_G6_2_P125_no_cell_of_any_column_begins_with_a_first_sign(name, monkeypatch):
    plant(SIGNS[name], monkeypatch)
    head, got = cells()
    faults = [f"{ask} {col}: {cell!r}" for ask, row in got.items() for col, cell in row.items()
              if cell[:1] in SIGNS.values()]
    assert not faults, f"{name}: {len(faults)} fault(s), each a cell that begins with a first sign:\n" + "\n".join(faults)


@pytest.mark.parametrize("name", list(FIRSTS))
def test_G6_2_P125_one_mark_taken_off_gives_every_cell_as_the_ask_holds_it(name, monkeypatch):
    plant(FIRSTS[name], monkeypatch)
    head, got = cells()
    asks = {a["ask"]: a for a in json.loads(ok("export", "--format", "csv", "--json"))["asks"]}
    assert set(asks) == set(got) == {"A1", "A2", "A3"}
    faults = [f"{ask} {col}: {undo(got[ask][col])!r}, the ask holds {state_text(asks[ask].get(col))!r}"
              for ask in asks for col in head if undo(got[ask][col]) != state_text(asks[ask].get(col))]
    faults += [f"{ask}: the cell of its ID is {got[ask]['ask']!r}" for ask in asks if got[ask]["ask"] != ask]
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)
    assert head == list(cli.CSV_COLUMNS)


def test_G6_2_P125_a_step_that_begins_with_a_first_sign_stays_inside_its_list():
    steps = [s + "open the page" for s in SIGNS.values()]
    ok("add", "--lane", KEY, "--kind", "hand", "--title", "Pay", "--yours", "card",
       *[a for s in steps for a in ("--step=" + s,)], "--stops-nothing")
    head, got = cells("--lane", KEY)
    cell = got["A1"]["steps"]
    faults = []
    if cell[:1] != "[":
        faults.append(f"the cell begins {cell[:1]!r}, not with the list's own first sign")
    elif json.loads(cell) != steps:
        faults.append(f"the list read back is {json.loads(cell)!r}, given {steps!r}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


def test_G6_2_P125_a_text_that_begins_with_no_first_sign_is_written_as_it_is():
    plain = {"title": "Merge 651 now? 1+1=2, a-b, c@d", "suggested": " =yes after a space", "why": "7 runs wait",
             "detail": "line one\n=line two, \"quoted\", with a comma"}
    ok("add", "--lane", KEY, *[f"--{k}={v}" for k, v in plain.items()], "--stops-nothing")
    head, got = cells("--lane", KEY)
    faults = [f"{col}: {got['A1'][col]!r}, given {text!r}" for col, text in plain.items() if got["A1"][col] != text]
    row = got["A1"]
    for col, want in (("ask", "A1"), ("lane", KEY), ("status", "open"), ("events", "1"), ("steps", "[]"),
                      ("answer", ""), ("deadline", "")):
        if row[col] != want:
            faults.append(f"{col}: {row[col]!r}, wanted {want!r}")
    faults += [f"{col}: {cell!r} begins with the mark" for col, cell in row.items() if cell.startswith(MARK)]
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("name", list(FIRSTS))
def test_G6_2_P125_the_stored_event_and_the_jsonl_export_hold_the_text_as_it_was_given(name, home, monkeypatch):
    first = FIRSTS[name]
    given = plant(first, monkeypatch)
    before = log_sum(home)
    cells()
    faults = [] if log_sum(home) == before else ["the CSV export changed the lane's log"]
    events = [json.loads(ln) for ln in ok("export").splitlines()]
    asked = {e["ask"]: e for e in events if e["type"] == "asked"}
    for ask, texts in given.items():
        for col in ("title", "suggested", "why", "detail"):
            if col in texts and asked[ask]["data"].get(col) != texts[col]:
                faults.append(f"{ask} {col}: the event holds {asked[ask]['data'].get(col)!r}")
    held = json.dumps(events, ensure_ascii=False)
    for word in ("answer", "done_note", "withdrawn_reason"):
        text = first + "1+1 " + word
        if json.dumps(text, ensure_ascii=False) not in held:
            faults.append(f"no event holds {text!r} as it was given")
        if json.dumps(MARK + text, ensure_ascii=False) in held:
            faults.append(f"an event holds the mark before {text!r}")
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)


def test_G6_2_P125_the_code_names_the_first_signs_and_the_plan_says_how_a_cell_is_written():
    faults = []
    named = getattr(cli, "CSV_TEXT_FIRST", None)
    if named is None:
        faults.append("the code names no list of first signs (cli.CSV_TEXT_FIRST)")
    elif sorted(named) != sorted(FIRSTS.values()):
        faults.append(f"the code's list is {sorted(named)!r}, this test plants {sorted(FIRSTS.values())!r}")
    with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:
        rows = [ln for ln in f if ln.startswith("| `export [--format")]
    if len(rows) != 1:
        faults.append(f"the plan has {len(rows)} rows for export, wanted 1")
    else:
        for words in ("one `'` before it", "takes one `'` off every cell that begins with one",
                      "`CSV_TEXT_FIRST`", "The jsonl export and the stored event hold the text as given"):
            if words not in rows[0]:
                faults.append(f"the plan's row for export does not say: {words}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
