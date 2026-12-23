"""P364 (G18.3): the README says that the uninstall line which deletes the asks too is typed in place of the plain one.

Seen 2026-12-22 on a Windows 11 and a Windows 10 laptop, the README of 0.1.6 typed line by line: the plain
`uninstall --apply` stands above the line with `--delete-asks-and-log`, so it was typed first. It took Pit Board's own
copy away, as it says, and the second line then ended in Python's "can't open file ... launch.py", with no word of what
to do. The README now says the order where each of the two forms of that line stands, and what to do after the plain
one."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLAG = "--delete-asks-and-log"


def test_G18_3_P364_the_readme_says_the_delete_line_goes_in_place_of_the_plain_one():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    part = text[text.index("\n## Uninstall\n"):]
    part = part[:part.index("\n## ", 5)] if "\n## " in part[5:] else part
    unix, windows = part.split("**On Windows, at a terminal of your own**", 1)
    before = unix[unix.index("To delete your asks and the log too"):unix.index("bin/pitboard uninstall --apply " + FLAG)]
    assert "in place of `uninstall --apply`, not after it" in before, before
    assert "takes Pit Board's own copy away" in before and "`~/.pitboard`" in before and "yours to delete" in before, before
    before = windows[:windows.index("In PowerShell:")]
    assert f"The line with `{FLAG}` goes in place of the one above it, not after it" in before, before
