"""P236 (G18.3), before the Enter: what a person hears before `uninstall --apply` never says that Pit Board's own files
are removed where the census above it keeps Pit Board's home. Seen 2026-12-23 on Linux at a terminal, in a made home,
with claude not on the PATH, by 0.1.6 and by the code of 0.1.7 and of 0.1.8.
"""
import os

import pytest

from pitboard import leave as L
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import at_home, parts
from test_g18_3_uninstall import Tty, run, world  # noqa: F401 - world is the fixture


def one(text):
    return " ".join(text.split())


@pytest.mark.parametrize("why", ["claude is not on the PATH", "the settings file is read-only"])
def test_G18_3_P236_before_the_enter_a_home_that_stays_is_never_said_to_be_removed(
        world, tmp_path, monkeypatch, why):  # noqa: F811
    home, pb, st = world
    if why == "claude is not on the PATH":
        at_home(home, tmp_path, monkeypatch)
    else:                                                     # the mark is Windows' own; steered here for the one file
        monkeypatch.setattr(L, "file_marks", lambda p: 1 if os.path.realpath(p) == os.path.realpath(st) else 0)
    code, out, _ = run("--apply", stdin=Tty("no\n"), stdout=Tty())
    rows, heard = parts(out)[0]
    kept = L._short(str(pb))
    assert os.path.isdir(pb) and code == 0 and f"Pit Board's files in {kept}" in "\n".join(rows), out
    assert "own files are removed" not in one(heard) and "takes Pit Board off your account" not in one(heard), out
    assert f"Pit Board's own files stay in {kept}" in one(heard) and "Press Enter alone" in heard, out


def test_G18_3_P236_before_the_count_what_stays_with_its_home_is_never_said_to_be_deleted(
        world, tmp_path, monkeypatch):  # noqa: F811
    home, pb, st = world
    at_home(home, tmp_path, monkeypatch)
    code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("2\n"), stdout=Tty())
    heard = one(parts(out)[0][1].split("This deletes ")[0])
    assert code == 11 and (pb / "lanes" / "api.jsonl").exists(), out            # the count typed, and they stay
    assert "deleted too" not in heard and "nothing of yours is deleted, whatever you type" in heard, out


def test_G18_3_P236_before_the_enter_a_home_that_goes_is_said_as_before(world):  # noqa: F811
    code, out, _ = run("--apply", stdin=Tty("\n"), stdout=Tty())
    assert code == 0 and "and Pit Board's own files are removed." in one(parts(out)[0][1]), out
