"""P181 (G21.4): every checkout keeps LF line ends, Windows too.

Seen 2026-12-03: a Windows checkout made every text file CRLF (Git for Windows converts by default), and a script
whose first line is #!/bin/sh followed by a CR stops under Git Bash; bin/pitboard is such a script. `.gitattributes`
at the repository's root now says LF for every text file on every system, and names each binary kind so it is never
converted.
"""
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv", "venv"}


def _lines():
    with open(os.path.join(ROOT, ".gitattributes"), encoding="utf-8") as f:
        return [ln.split() for ln in f.read().split("\n") if ln.strip() and not ln.lstrip().startswith("#")]


def _git():
    return shutil.which("git") and os.path.exists(os.path.join(ROOT, ".git"))


def _files():
    """The repository's files: git's own list where git is here, else every file under the root but caches."""
    if _git():
        out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, timeout=60,
                             stdin=subprocess.DEVNULL, check=True).stdout
        return [p for p in out.decode("utf-8").split("\0") if p]
    found = []
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP]
        found += [os.path.relpath(os.path.join(d, n), ROOT).replace(os.sep, "/") for n in files]
    return found


def test_G21_4_P181_every_text_file_is_checked_out_with_lf_and_every_binary_kind_is_named():
    lines = _lines()
    assert ["*", "text=auto", "eol=lf"] in lines
    named = {ln[0] for ln in lines if "binary" in ln[1:] or "-text" in ln[1:]}
    unnamed = []
    for rel in _files():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            head = f.read(8000)                               # git's own test: a NUL in the first 8000 bytes
        if b"\0" in head and "*" + os.path.splitext(rel)[1].lower() not in named:
            unnamed.append(rel)
    assert unnamed == [], "binary files whose kind .gitattributes does not name as binary"


@pytest.mark.skipif(not _git(), reason="git is not here, or this is not a checkout")
@pytest.mark.parametrize("rel", ["bin/pitboard", "hooks/hooks.json"])
def test_G21_4_P181_git_reads_lf_for_the_launcher_and_the_hooks(rel):
    out = subprocess.run(["git", "-C", ROOT, "check-attr", "eol", "--", rel], capture_output=True, text=True,
                         timeout=60, stdin=subprocess.DEVNULL, check=True).stdout
    assert out == f"{rel}: eol: lf\n"
