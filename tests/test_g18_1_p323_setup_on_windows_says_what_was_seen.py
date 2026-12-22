"""P323 (G18.1, issue 481): setup on Windows says what was seen of the status line in Claude Code and what was not, in
the README's own words. Setup still said that it was not yet seen there at all, while the README's list of what is
known would have said otherwise: a person on Windows reads setup, not the README, so the two are held to one text.

Seen red first on the code and README before this change: setup's line and the README's both said that nothing of it
had been seen."""
import os
import re

from pitboard import setup as S
from test_g10_5_p217_the_windows_status_line_is_said_not_yet_seen import run, windows  # noqa: F401  (its Windows)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_G18_1_P323_setups_windows_line_says_what_was_seen_and_what_was_not_in_the_readmes_words(windows):  # noqa: F811
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    rc, plan, err = run("setup", "--minimal")
    assert rc == 0, err
    said = re.search(r"^On Windows, .*?\(issue #295\)\.$", plan, re.M | re.S)
    assert said, plan
    said = said.group(0)
    assert max(map(len, said.split("\n"))) <= 80, said
    whole = " ".join(said.split("\n"))
    assert "Claude Code was seen to run Pit Board's status line" in whole, whole
    words, ask = whole.rsplit(". ", 1)                                           # its last sentence asks: setup's alone
    assert "tell us" in ask.lower()
    seen, not_seen = words.rsplit(". ", 1)
    assert "in PowerShell, with no Git Bash" in seen and "not yet" not in seen, seen
    assert re.search(r"\bcount\b.* not yet been seen", not_seen), not_seen       # the half that was not seen, said so
    assert readme.count(words + ".") == 1, f"the README does not say setup's words once: {words}"
    for text in (readme, plan):                                                  # and neither still says that none was
        assert "status line has not yet been seen in Claude Code" not in " ".join(text.split())
    assert S.WINDOWS_SEEN == said
