"""P193 (SEP): native() turns only the "~/" path tokens of an expected line into the form Windows prints, and nothing
else; on Linux and macOS it changes nothing. A mixed form on Windows still fails an assert written with it."""
import os

import pytest

from conftest import native, same_path


def test_P193_SEP_on_linux_and_macos_nothing_changes():
    line = "  would go: status line setting in ~/.claude/settings.json (put back byte for byte)"
    assert native(line, sep="/") == line


def test_P193_SEP_on_windows_each_tilde_path_is_spelled_with_backslashes():
    got = native("  would go: status line setting in ~/.claude/settings.json (yours: ~/.claude/x.bak-1)", sep="\\")
    assert got == "  would go: status line setting in ~\\.claude\\settings.json (yours: ~\\.claude\\x.bak-1)"
    assert native("'~/.pitboard/config.json'", sep="\\") == "'~\\.pitboard\\config.json'"
    assert native("1. config file: ~/pb/config.json", sep="\\") == "1. config file: ~\\pb\\config.json"


@pytest.mark.parametrize("left", [
    "see https://github.com/TheWindstorm/windstorm-pit-board/issues",     # a URL
    "and/or the owner's read/write",                                       # a "/" in words
    "--folder/value and -x/y",                                             # a flag
    "/home/you/.claude/settings.json and /usr/bin/env",                    # an absolute POSIX path
    "a~/b and x.~/y",                                                      # "~/" inside a word is not a path's start
])
def test_P193_SEP_on_windows_everything_else_stays_as_written(left):
    assert native(left, sep="\\") == left


def test_P193_SEP_a_mixed_form_still_fails():
    printed = "status line setting in ~\\.claude/settings.json"            # half turned: not the native form
    assert native("status line setting in ~/.claude/settings.json", sep="\\") not in printed


def test_P193_SEP_the_default_is_this_systems_own_separator():
    assert native("~/a/b") == "~" + os.sep + "a" + os.sep + "b"


# same_path(got, want): one path Pit Board printed against the path a test wrote with "/", the way the person reads it
# on that system. Its only change is native()'s one swap, and only on Windows: no case folding, no dropping of the
# home part, no trimming (the maintainer's limits of 2026-12-17).
@pytest.mark.parametrize("got, want, sep, same", [
    ("C:\\a\\b", "~/a/b", "\\", False),        # the home part is never dropped or guessed
    ("\\a\\c", "/a/b", "\\", False),            # a different path stays different
    ("\\a\\b", "/a/b", "\\", True),             # on Windows the separator alone may differ
    ("\\a\\b", "/a/b", "/", False),               # off Windows it may not
    ("a\\b", "a/b", "/", False),                    # off Windows a "\\" stays a "\\"
    ("a\\b", "a\\b", "/", True),
    ("update\\pin", "update/pin", "\\", True),
    ("C:\\A\\b", "C:/a/b", "\\", False),        # no case folding
    ("~\\a\\b ", "~/a/b", "\\", False),         # no trimming
    ("~\\a/b", "~/a/b", "\\", False),            # a mixed form is not Windows' form (P189)
])
def test_P193_SEP_same_path_swaps_the_separator_alone_and_only_on_windows(got, want, sep, same):
    assert same_path(got, want, sep=sep) is same


def test_P193_SEP_same_path_by_default_reads_this_systems_own_separator():
    assert same_path(os.path.join("a", "b"), "a/b") is True
    assert same_path("a\\b", "a/b") is (os.sep == "\\")
