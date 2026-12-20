"""P267 (G2.1): on Windows Pit Board reads no access list of its home or of the files it writes, where on Linux and
macOS it reads their modes. Until it does, the README's one Windows sentence on who can open Pit Board's files says
that it neither sets nor reads that list, and that reading it is planned, no release named yet (issue #424): said in
that one place."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAID = "which Pit Board neither sets nor reads; reading it is planned, no release named yet (issue #424);"


def test_G2_1_P267_the_readme_says_windows_reads_no_access_list_yet():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert text.count(SAID) == 1, "the README's Windows sentence does not say once that reading the list is planned"
    i = text.index(SAID)
    start = text.rfind(". ", 0, i) + 2
    assert text[start:i].startswith("On Windows, who can open the files Pit Board makes"), text[start:i]
    assert text.count("(issue #424)") == 1, "issue 424 is said in more than one place"
