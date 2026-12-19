"""P213 (G18.1): what the README says about who can open the files Pit Board makes holds on every system it names.

Mode 600 is a Linux and macOS fact: on Windows Pit Board sets no mode, and a new file takes the access list its folder
hands down, which Pit Board neither sets nor reads (setup's own printed words say so there, P188). So every README
sentence that says mode 600 names Linux and macOS, and one sentence says the Windows fact. Seen red first on the README
before the cure, where two sentences said mode 600 with no system named."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sentences(text):
    """The README's sentences: split after . ! or ? followed by a space, and at each line end."""
    return [s for s in re.split(r"(?<=[.!?])\s+|\n", text) if s.strip()]


def test_G18_1_P213_every_mode_600_in_the_readme_names_its_systems_and_windows_is_said_once():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        said = _sentences(f.read())
    six = [s for s in said if re.search(r"\bmode 600\b", s)]
    assert six, "the README says mode 600 nowhere: this check would hold nothing"
    bare = [s for s in six if "Linux and macOS" not in s]
    assert not bare, "FALSE on Windows: mode 600 said with no system named:\n" + "\n".join(bare)
    windows = [s for s in said if s.startswith("On Windows") and "access list" in s and "neither sets nor reads" in s]
    assert len(windows) == 1, f"the Windows fact must be said once, as one sentence: {windows}"
    assert "umask checks run on Linux and macOS only" in windows[0], windows[0]
