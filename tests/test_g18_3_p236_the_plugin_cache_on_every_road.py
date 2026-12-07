"""P236 (G18.3): whatever road took the plugin off (Pit Board's own call to Claude Code, or the line it handed the
person, typed first), the account's uninstall names every version folder of Pit Board's code that Claude Code keeps
in its plugin cache, as what was read there, and its last lines never claim more than is true. Seen on the Windows
test laptop (2026-12-07, Claude Code 2.1.336): the person's road left a marked folder unnamed."""
import json
import os

import pytest

from conftest import IS_ROOT, native
from test_g18_3_uninstall import census, registry, run, world  # noqa: F401 - world is the fixture

CACHE = (".claude", "plugins", "cache", "thewindstorm", "windstorm-pit-board")


def _folder(home, ver, marked=False):
    d = home.joinpath(*CACHE, ver)
    (d / "bin").mkdir(parents=True)
    if marked:
        (d / ".orphaned_at").write_text("1765100000000")
    return d


def _short(ver):
    return native("~/" + "/".join(CACHE + (ver,)))


def _rows(out):
    return "\n".join(census(out))


MARKED = ("Pit Board's code, a version folder Claude Code keeps in its plugin cache after its own uninstall (it marked "
          "it .orphaned_at); Claude Code's to clean up, so Pit Board leaves it")
UNMARKED = ("Pit Board's code, a version folder in Claude Code's plugin cache that Claude Code has not marked and that "
            "no install in its list uses; Pit Board does not delete inside Claude Code's cache. It is safe to remove "
            "by hand:")


@pytest.mark.parametrize("apply", [False, True])
def test_G18_3_P236_the_persons_road_names_each_folder_claude_code_kept(world, apply):
    """The plugin taken off first by the line handed to the person: Claude Code's list holds no Pit Board, and its
    cache keeps 0.1.6 (marked) and 0.1.5 (not marked). Both are named, the plan and --apply alike; the unmarked one
    with its path as a line of its own, and never "Claude Code's to clean up"."""
    home, pb, st = world
    registry(home, None)
    _folder(home, "0.1.6", marked=True)
    _folder(home, "0.1.5")
    code, out, _ = run(*(["--apply"] if apply else []))
    rows = _rows(out)
    assert f"  kept: {_short('0.1.6')} ({MARKED})" in rows, rows
    assert f"  kept: {_short('0.1.5')} ({UNMARKED})\n      {_short('0.1.5')}" in rows, rows
    assert rows.count("windstorm-pit-board/0.1.5") == 2 and rows.count("windstorm-pit-board/0.1.6") == 1, rows
    assert (home.joinpath(*CACHE, "0.1.6")).is_dir() and (home.joinpath(*CACHE, "0.1.5")).is_dir()


def test_G18_3_P236_pit_boards_own_road_names_each_folder_once(world):
    """Pit Board's own call to Claude Code (P30): the folder its install used is named once, by what was read after
    the call; the plan before the call never calls it safe to remove by hand while the install uses it."""
    home, pb, st = world
    ver = _folder(home, "0.1.6")
    registry(home, [{"scope": "user", "version": "0.1.6", "installPath": str(ver)}])
    plan = _rows(run()[1])
    assert "windstorm-pit-board/0.1.6" not in plan, plan

    def effect(args):
        registry(home, None)
        (ver / ".orphaned_at").write_text("1765100000000")
    code, out, _ = run("--apply", effect=effect)
    rows = _rows(out)
    assert rows.count("windstorm-pit-board/0.1.6") == 1 and f"  kept: {_short('0.1.6')} ({MARKED})" in rows, rows


def test_G18_3_P236_a_folder_an_install_still_uses_is_named_with_what_that_means(world, tmp_path):
    """An install Claude Code still lists (here a repository's shared install, which the account's uninstall never
    takes off) loads Pit Board from the cache: its folder is named with that install, that sessions there still load
    Pit Board and make its home again, and Claude Code's own line that takes it off. No line says Pit Board is off
    this computer."""
    home, pb, st = world
    repo = tmp_path / "repo"
    repo.mkdir()
    ver = _folder(home, "0.1.6")
    registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": str(ver)}])
    for apply in (False, True):
        code, out, _ = run(*(["--apply"] if apply else []))
        rows = _rows(out)
        assert (f"  kept: {_short('0.1.6')} (Pit Board's code, in Claude Code's plugin cache, used by the install "
                f"Claude Code still lists (project scope, for {repo}). Sessions started in {repo} still load Pit Board, "
                "and their hooks make Pit Board's home again (its lane map and its log). To take that install off "
                "too, run:)") in rows, rows
        assert "claude plugin uninstall windstorm-pit-board@thewindstorm --scope project" in rows, rows
        assert "Pit Board is off this computer" not in out, out
        assert ver.is_dir()


def test_G18_3_P236_with_nothing_kept_of_yours_the_last_line_never_says_off_while_an_install_loads_it(world, tmp_path):
    home, pb, st = world
    for n in ("api.jsonl", "api.lock"):
        (pb / "lanes" / n).unlink()
    (pb / "logs" / "pitboard.log").unlink()
    repo = tmp_path / "repo"
    repo.mkdir()
    ver = _folder(home, "0.1.6")
    registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": str(ver)}])
    code, out, _ = run("--apply")
    assert "Pit Board is off this computer" not in out, out
    assert ("an install Claude Code still lists loads Pit Board again in its sessions, as named above, until that "
            "install is taken off too") in " ".join(out.split()), out


@pytest.mark.skipif(IS_ROOT or os.name == "nt", reason="root reads a folder with mode 000; Windows has no mode bits "
                    "that stop a listing (its access lists are another test's)")
def test_G18_3_P236_a_cache_folder_that_cannot_be_read_is_said_never_taken_as_nothing_kept(world):
    home, pb, st = world
    registry(home, None)
    _folder(home, "0.1.6", marked=True)
    top = home.joinpath(*CACHE)
    os.chmod(top, 0)
    try:
        code, out, _ = run("--apply")
    finally:
        os.chmod(top, 0o755)
    rows = _rows(out)
    assert (f"  kept: {native('~/' + '/'.join(CACHE))} (could not be read (PermissionError), so Pit Board cannot say "
            "what Claude Code kept there)") in rows, rows


def test_G18_3_P236_a_plugin_list_that_cannot_be_read_is_said_for_an_unmarked_folder(world):
    home, pb, st = world
    p = registry(home, None)
    _folder(home, "0.1.5")
    p.write_text(json.dumps({"version": 2, "plugins": []}))
    code, out, _ = run("--apply")
    rows = _rows(out)
    assert (f"  kept: {_short('0.1.5')} (Pit Board's code, a version folder in Claude Code's plugin cache that Claude "
            "Code has not marked; whether an install in its list uses it could not be read") in rows, rows
