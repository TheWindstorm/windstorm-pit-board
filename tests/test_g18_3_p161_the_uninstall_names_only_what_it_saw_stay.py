"""P161 (G18.3): the uninstall's lines for the person name the log of what Pit Board did as staying only where the
run saw such a log, and the person's asks only where it saw some; where it could not look, it says that it could not.

Seen 2026-12-01 on a stock Linux guest, Claude Code 2.1.332: in a home where an ask had been kept and no log of what
Pit Board did had been written, the uninstall's line for the person said "Your asks and the log of what Pit Board did
stay where they are". The asks stayed; the log it names was not there (FALSE).

Each home is set up as a session leaves it (the uninstall tests' world: one lane log with two asks, and the log of
what Pit Board did), then made into the home of the case."""
import os
import shutil
import sys

import pytest

from conftest import IS_ROOT
from pitboard import leave as L
from test_g18_3_uninstall import run, world      # noqa: F401  (world is the fixture)

BOTH = "Your asks and the log of what Pit Board did stay where they are: they are yours, to keep or to delete."
ASKS = "Your asks stay where they are: they are yours, to keep or to delete."
LOG = "The log of what Pit Board did stays where it is: it is yours, to keep or to delete."


def told(out):
    """The lines for the person, as the person is given them, in one text."""
    lines = out.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("Give the person the ")), None)
    assert start is not None, out
    return " ".join(" ".join(ln.split()) for ln in lines[start + 1:])


def no_log(pb):
    shutil.rmtree(pb / "logs")


def no_ask(pb):
    for f in (pb / "lanes").iterdir():
        f.unlink()


@pytest.mark.parametrize("make,said,unsaid", [
    (lambda pb: None, BOTH, None),
    (no_log, ASKS, "the log of what Pit Board did"),
    (no_ask, LOG, "your asks"),
], ids=["asks-and-a-log", "asks-and-no-log", "a-log-and-no-ask"])
def test_G18_3_P161_the_uninstall_names_only_what_it_saw_stay(world, make, said, unsaid):
    home, pb, st = world
    make(pb)
    code, out, _ = run("--apply")
    text = told(out)
    assert code == 0 and said in text, text
    assert unsaid is None or unsaid not in text.lower(), text
    assert (pb / "logs").exists() == ("log of what" in said) and any((pb / "lanes").glob("*.jsonl")) == ("asks" in said)


@pytest.mark.skipif(IS_ROOT or sys.platform == "win32", reason="a folder with mode 000 is read by root, and Windows "
                    "has no such mode; the read refused is planted where it can be")
def test_G18_3_P161_where_the_logs_folder_cannot_be_read_it_says_so_and_names_nothing_as_staying(world):
    home, pb, st = world
    before = st.read_text()
    os.chmod(pb / "logs", 0)
    try:
        code, out, _ = run("--apply")
    finally:
        os.chmod(pb / "logs", 0o755)
    text = told(out)
    assert code != 0 and "PermissionError" in text and "logs" in text, text     # it could not look, and says where
    assert "stay where" not in text and "stays where" not in text, text
    assert st.read_text() == before and (pb / "logs" / "pitboard.log").exists()      # nothing changed


@pytest.mark.parametrize("mine,said", [
    ({"asks", "log"}, "your asks and the log of what Pit Board did are deleted too"),
    ({"asks"}, "your asks are deleted too"),
    ({"log"}, "the log of what Pit Board did is deleted too"),
], ids=["both", "asks", "log"])
def test_G18_3_P161_the_delete_line_names_only_what_the_run_saw(mine, said):
    census = L.Census(apply=False)
    census.gone("~/.pitboard/config.json")
    census.kept("in ~/.pitboard", "yours")
    census.mine = set(mine)
    text = " ".join(L.must_hear(census, delete=True))
    assert f"Because you gave --delete-asks-and-log, {said}, once you have typed their count." in text, text


NOT_COUNTED = ("Any asks of yours and any log of what Pit Board did stay where they are: this run did not count them, "
               "and the census says why.")


@pytest.mark.parametrize("mine,said", [
    (set(), None),
    ({"asks"}, ASKS),
], ids=["b-keeps-no-ask-and-no-log", "b-keeps-asks"])
def test_G18_3_P161_with_two_homes_one_not_counted_the_line_says_so_and_never_none(mine, said):
    """The reviewer's finding on 0381e72: home A could not be read (not counted); home B keeps something of the
    person's. The not-counted line is said in every case, and "holds no ask" is never said while a home went
    uncounted (P23)."""
    census = L.Census(apply=False)
    census.kept("Pit Board's files and your asks in ~/a/.pitboard", "PermissionError at ~/a/.pitboard/lanes; nothing "
                "in this home was changed", L.INCOMPLETE)
    census.failed = census.not_counted = True
    census.gone("~/b/.pitboard/config.json")
    census.kept("setup's record (setup.json) in ~/b/.pitboard" if not mine else
                "your asks (lanes/, 2 asks) in ~/b/.pitboard", "yours")
    census.mine = set(mine)
    text = " ".join(L.must_hear(census))
    assert NOT_COUNTED in text, text
    assert "holds no ask" not in text, text
    assert said is None or said in text, text
    assert "log of what Pit Board did stay" not in text.replace(NOT_COUNTED, ""), text
