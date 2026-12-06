"""P214 (G18.1): what Pit Board says about a settings file it rewrites on Windows.

Every rewrite of a person's settings file (setup, setup --folder, uninstall) is a new temporary file beside it moved
into place, and setup's backup is a new file with the bytes copied. On Windows a new file takes the access list its
folder hands down and the move keeps it: a list the person set on the file itself is replaced by the folder's. Seen
on a laptop of ours (icacls: the account alone before; SYSTEM, Administrators and the account, inherited, after, on the
file and on its backup). So the README names Linux and macOS for "keeps the mode", its Windows sentence says what a
rewrite does, and setup's printed words on Windows say it too, never that Pit Board "changes none". Seen red first on
the README and words at d9011c5."""
import os
import re

from pitboard import setup as S
from test_g18_1_p188_setup_minimal_on_windows import run, windows  # noqa: F401
from test_g18_1_p213_who_can_open_pit_boards_files import ROOT, _sentences

REWRITE = "the file and its backup take its folder's"


def test_G18_1_P214_on_windows_a_rewrite_is_said_to_take_the_folders_access_list(windows):
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        said = _sentences(f.read())
    kept = [s for s in said if re.search(r"\bkeeps the mode\b", s)]
    assert kept, "the README says 'keeps the mode' nowhere: this check would hold nothing"
    bare = [s for s in kept if "Linux and macOS" not in s]
    assert not bare, "FALSE on Windows: 'keeps the mode' said with no system named:\n" + "\n".join(bare)
    on_windows = [s for s in said if s.startswith("On Windows") and "access list" in s]
    assert any(REWRITE in s and "in place of one set on the file itself" in s for s in on_windows), on_windows
    # setup's own words on Windows, by name and as printed (one item, in the plan and after --apply)
    flat = " ".join(S.NOT_READ_ON_WINDOWS.split())
    assert "changes none" not in flat, f"FALSE on Windows: setup says it changes no access list: {flat}"
    assert REWRITE in flat and "in place of a list set on the file itself" in flat, flat
    home, _ = windows
    for args in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
        rc, out, err = run(*args)
        assert rc == 0, err
        printed = " ".join(out.split())
        assert printed.count(flat) == 1, (args, out)
