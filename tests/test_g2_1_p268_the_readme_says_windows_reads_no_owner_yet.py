"""P268 (G2.1): on Windows setup reads no owner. Where it reads one on Linux and macOS (the folders and files that
decide what Pit Board runs, and the folders above them), on Windows its plan says once that it reads none of theirs
(NOT_READ_ON_WINDOWS, P188). Until the owner is read there by the account's SID, the README's Windows lines say so,
with the issue and that no release is named for it yet, and no README line says that setup reads a Windows owner."""
import os
import re
import sys

from pitboard import setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINE = ("- On Windows, setup does not read who owns the folders and files that decide what Pit Board runs (Pit Board's "
        "installed copy, and the folders above it and above your settings file), so it never names one that another "
        "account owns, as it does on Linux and macOS: its plan says once that it reads no access list of theirs and does "
        "not say whether another account can write there. A folder another account owns has not been made on Windows to see this "
        "(issue #425, planned, no release named yet).")


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def not_yet(text):
    """The list of what this release does not do yet: from its heading to the next one."""
    m = re.search(r"\n## What [0-9.]+ does not do yet\n", text)
    assert m, "the README has no list of what this release does not do yet"
    return text[m.end():text.index("\n## ", m.end())]


def test_G2_1_P268_the_readme_says_windows_reads_no_owner_yet(monkeypatch):
    text = readme()
    assert text.count(LINE) == 1, "the README does not say once that setup reads no owner on Windows"
    assert LINE in not_yet(text).split("\n"), "the line is not in the list of what this release does not do yet"
    claims = [s for s in re.split(r"(?<=\.)\s", text) if "On Windows" in s
              and re.search(r"\b(reads|names|checks) (who owns|the owner|an owner|the account's SID)", s)]
    assert claims == [], claims
    # held to the code: on Windows no owner is read, and the plan's one item says it reads no list of theirs
    monkeypatch.setattr(sys, "platform", "win32")
    assert S.posix_owners() is False
    assert "Pit Board reads none and sets none" in " ".join(S.NOT_READ_ON_WINDOWS.split())
