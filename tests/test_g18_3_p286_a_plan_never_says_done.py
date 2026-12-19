"""P286 (G18.3): uninstall without --apply is a plan, and nothing in it says a thing is done. Read 2026-12-13 in a
plan's output (a name in the state folder that is not Pit Board's, in a Windows world): every census row said "would
go", and the plan's closing sentence said "Pit Board is off this computer. What it left in ..., and why, is named
above" above "Nothing changed. Run again with --apply to do it." The sentence is chosen by what is left, never by
--apply (leave.py, home_off), and a person or an agent that stops reading at it believes Pit Board is gone. With
--apply the sentence stays as it was.

Each world below is read whole, as the plan prints it, for words that say done.
"""
import re

import pytest

from pitboard import leave as L
from test_g18_3_uninstall import registry, run, world  # noqa: F401 - world is the fixture

CACHE = (".claude", "plugins", "cache", "thewindstorm", "windstorm-pit-board")
DONE = re.compile(r"\bis off this computer\b|\b(?:files|they) are removed\b|\b(?:was|were) (?:deleted|removed|taken "
                  r"(?:away|off))\b|\b(?:is|are) gone\b|\bwhat it left\b", re.I)


def done_sentences(text):
    """The sentences of text that say a thing is done: never one that says it is for --apply, nor a 'nothing ... was'."""
    found = []
    for s in re.split(r"(?<=[.:;])\s+|\n", text):
        m = DONE.search(s)
        if not m or "with --apply" in s.lower() or re.search(r"\bnothing\b[^.]*$", s[:m.start()]):
            continue
        found.append(s.strip())
    return found


def _stranger(pb):
    (pb / "notes.txt").write_text("mine\n")


def _install(home, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    ver = home.joinpath(*CACHE, "0.1.6")
    (ver / "bin").mkdir(parents=True)
    registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": str(ver)}])


def _empty(pb):
    for n in ("api.jsonl", "api.lock"):
        (pb / "lanes" / n).unlink()
    (pb / "logs" / "pitboard.log").unlink()


WORLDS = {
    "a home of Pit Board's alone": lambda home, pb, tmp: None,
    "a file in the home that is not Pit Board's": lambda home, pb, tmp: _stranger(pb),
    "that file, and an install Claude Code still lists": lambda home, pb, tmp: (_stranger(pb), _install(home, tmp)),
    "nothing of yours kept, and an install Claude Code still lists": lambda home, pb, tmp: (_empty(pb),
                                                                                            _install(home, tmp)),
}


def test_G18_3_P286_the_reading_finds_a_done_sentence_and_passes_a_plans_own():
    said = ("census:\n  would go: ~/.pitboard/bin\nPit Board is off this computer. What it left in ~/.pitboard, and why, "
            "is named above.\nNothing changed. Run again with --apply to do it.")
    assert done_sentences(said) == ["Pit Board is off this computer.", "What it left in ~/.pitboard, and why, is "
                                    "named above."], done_sentences(said)
    assert done_sentences("With --apply, Pit Board goes off this computer. What it leaves in X is named above. You "
                          "asked to delete them; so nothing there was deleted.") == []


@pytest.mark.parametrize("name", list(WORLDS))
def test_G18_3_P286_a_plan_never_says_a_thing_is_done(world, tmp_path, name):
    """(--delete-asks-and-log has no plan: without --apply it is refused, and says so.)"""
    home, pb, st = world
    WORLDS[name](home, pb, tmp_path)
    code, out, _ = run()
    assert "pitboard uninstall: the plan (nothing changes without --apply)" in out, out
    said = done_sentences(out)
    assert not said, f"{name}: the plan says done:\n" + "\n".join(said) + "\n----\n" + out
    assert out.count(L.IN_USE_PLAN) <= 1, out                 # said once, whichever road said it


def test_G18_3_P286_with_apply_the_closing_sentence_stays_as_it_was(world):
    home, pb, st = world
    _stranger(pb)
    code, out, _ = run("--apply")
    assert ("Pit Board is off this computer. What it left in " in " ".join(out.split())), out


def test_G18_3_P286_the_plan_says_what_apply_will_do(world):
    home, pb, st = world
    _stranger(pb)
    code, out, _ = run()
    assert "With --apply, Pit Board goes off this computer. What it leaves in " in " ".join(out.split()), out
