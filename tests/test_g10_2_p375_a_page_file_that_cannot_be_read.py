"""P375 (G10.2): the file in the page's place cannot be read. `pitboard page` says so, with the step that works.

Seen 2026-12-23 on a Windows 11 laptop: with reading denied on views/asks.html, which Pit Board had just written, it was
called "a file that is not known as a page Pit Board wrote", and the step said to move it away. Windows refused that
move where reading was denied whole.

On Windows an access list closes the file, for its content alone and whole. On Linux and macOS its mode does."""
import os
import subprocess
import sys

import pytest

from conftest import given_back, shut, still_shut
from test_g10_2_p88_the_count_is_a_door import A, home, lane_of, run, told  # noqa: F401  the same homes

needs_modes = pytest.mark.skipif(os.name != "nt" and os.geteuid() == 0, reason="root reads every file")
NOT_KNOWN = "that is not known as a page Pit Board wrote"


def _page(home):  # noqa: F811
    run("add", "--lane", lane_of(A), "--title", "First ask?", "--suggested", "yes")
    run("page")
    return os.path.join(str(home), "views", "asks.html")


@needs_modes
@pytest.mark.parametrize("closed", ["its content", pytest.param("whole", marks=pytest.mark.skipif(
    os.name != "nt", reason="an access list tells the two apart"))])
@pytest.mark.parametrize("whose", ["Pit Board's page", "a file of the person's"])
def test_G10_2_P375_a_page_file_that_cannot_be_read_is_said_as_that_and_its_step_works(
        home, closed, whose):  # noqa: F811
    p = _page(home)
    if whose != "Pit Board's page":
        with open(p, "w") as f:
            f.write("mine\n")
    with open(p, "rb") as f:
        was = f.read()
    if closed == "whole":
        back = given_back(p)
        subprocess.run(["icacls", p, "/deny", "*S-1-1-0:(RD,RA,REA)"], check=True, stdout=subprocess.DEVNULL)
    else:
        back = shut(p)
    said = run("page", code=1)
    flat, (words, line) = " ".join(said.split()), told(said)
    assert NOT_KNOWN not in flat and "ove it somewhere else" not in flat, said
    assert "views/asks.html in Pit Board's home could not be read (PermissionError)" in flat, said
    assert p in [ln.strip() for ln in said.splitlines()] and "Pit Board writes nothing there." in flat, said
    held = "Close any program that has that file open, or give" if sys.platform == "win32" else "Give"     # P372
    assert words[-1].endswith(f"{held} yourself read permission on that file, then run:") and "page" in line, said
    assert still_shut(p), "the file was replaced"
    back()                                                     # the step done: the same command says what is there
    with open(p, "rb") as f:
        assert f.read() == was
    said = run("page", code=0 if whose == "Pit Board's page" else 1)
    assert (NOT_KNOWN in " ".join(said.split())) == (whose != "Pit Board's page"), said


def test_G10_2_P375_another_fault_of_the_read_is_never_a_missing_permission(home, monkeypatch):  # noqa: F811
    p, real = _page(home), os.open

    def broken(path, *a, **k):
        if os.fspath(path) == p:
            raise OSError(5, "Input/output error (planted)", p)
        return real(path, *a, **k)
    monkeypatch.setattr(os, "open", broken)
    said = " ".join(run("page", code=1).split())
    assert "could not be read (OSError)" in said and NOT_KNOWN not in said and "permission" not in said, said
    assert "Put right what stops that file being read, then run:" in said, said


@pytest.mark.parametrize("what", ["a folder", "an empty file"])
def test_G10_2_P375_what_was_read_or_is_no_file_keeps_its_words(home, what):  # noqa: F811
    p = _page(home)
    os.unlink(p)
    os.mkdir(p) if what == "a folder" else open(p, "w").close()
    said = " ".join(run("page", code=1).split())
    assert f"is {what} {NOT_KNOWN}" in said and "Move it somewhere else, then run:" in said, said
