"""P306 (c): the words after an uninstall run never say Pit Board is off this computer, or that its own files are
removed, while a home of Pit Board is left with its files: they say it is not yet off, with the step below.

Seen 2026-12-18 on a Windows 11 seat at the cure head: with an install Claude Code still lists (Claude Code not on the
PATH, so its install list still named Pit Board) and a file in Pit Board's home that could not be removed (a read-only
copy a refused refresh had left in a .refresh-* folder), uninstall --apply named each kept file and ended "did not
finish" with its step, yet its closing sentence said "Pit Board's own files are removed from this account's home, but
an install Claude Code still lists loads Pit Board again...". The run left unfinished got "not yet off" only where no
install was listed (leave.py: the in-use lead was said whatever the run's failure said).

Each case here leaves one file of Pit Board's own that cannot be removed, made as each system makes one: on Windows a
read-only file (os.remove refuses it), on Linux and macOS a file in a folder that cannot be written. Every closing road
is read with that one failure: the home alone (off), an install still listed (in use), each with --delete-asks-and-log,
the account's own install with Claude Code found and with none, and the uninstall for one folder.
"""
import os
import stat

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH
from pitboard import leave as L
from test_g18_3_p236_the_plugin_cache_on_every_road import _folder
from test_g18_3_uninstall import Tty, folder, registry, run, run_cli, world  # noqa: F401 - world, folder: fixtures

FALSE_WHEN_LEFT = ("Pit Board is off this computer", "own files are removed", "own files are gone")


def _cannot_be_removed(pb):
    """A .refresh-* folder of Pit Board's own with one copy in it that this system will not let uninstall remove.
    Returns a function that makes it removable again (the test's own clean up, after the run is read)."""
    sub = pb / ".refresh-p306" / "pitboard"
    sub.mkdir(parents=True)
    old = sub / "launch.py.old"
    old.write_text("# an older copy\n", encoding="utf-8")
    if os.name == "nt":
        os.chmod(old, stat.S_IREAD)                                      # read-only: os.remove refuses it

        def undo():
            os.chmod(old, stat.S_IREAD | stat.S_IWRITE)
    else:
        os.chmod(sub, 0o555)                                             # its folder cannot be written

        def undo():
            os.chmod(sub, 0o755)
    return old, undo


ROADS = [("off", []), ("off", ["--delete-asks-and-log"]), ("in use", []), ("in use", ["--delete-asks-and-log"]),
         ("the account's install, claude found", []), ("the account's install, no claude", [])]


@pytest.mark.skipif(IS_ROOT, reason="root removes a file from a folder that cannot be written")
@pytest.mark.parametrize("road,extra", ROADS, ids=[f"{r}{' ' + e[0] if e else ''}" for r, e in ROADS])
def test_G18_3_P306_a_run_left_unfinished_never_says_its_files_are_removed(world, tmp_path, monkeypatch, road, extra):
    home, pb, st = world
    if road.startswith("the account's install"):       # its plugin step waits on Pit Board's own step (never run after a
        ver = _folder(home, "0.1.6")                     # step that did not finish); with no claude it is named as kept
        registry(home, [{"scope": "user", "version": "0.1.6", "installPath": str(ver)}])
        if road.endswith("no claude"):                   # the seat of 2026-12-18: Claude Code not on the PATH
            monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    if road == "in use":                                 # a repository's shared install: the account's uninstall never
        repo = tmp_path / "repo"                         # takes it off, so Claude Code still lists it after the run
        repo.mkdir()
        ver = _folder(home, "0.1.6")
        registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": str(ver)}])
    old, undo = _cannot_be_removed(pb)
    try:
        at = dict(stdin=Tty("2\n"), stdout=Tty()) if extra else {}   # --delete-asks-and-log: at a terminal, the
        code, out, err = run("--apply", *extra, **at)                # count typed (its own tests read the refusals)
        assert old.exists(), out                                         # the world held: the file is still there
    finally:
        undo()
    prompt = "Type 2 to do both, or anything else to change nothing: "
    if extra:                                            # the words after the run: at a terminal the lines before the
        assert prompt in out, out                        # count is typed say what it will do (P28), never done
        out = out.split(prompt, 1)[1]
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE, (code, out, err)
    assert "launch.py.old (could not be removed" in flat, out            # named as kept, with why
    for words in FALSE_WHEN_LEFT:
        assert words not in flat, f"said {words!r} with a home of Pit Board left with its files:\n{out}"
    assert "Pit Board is not yet off this computer" in flat, out
    if road == "in use":                                 # the in-use words stay, true, after the lead
        assert ("An install Claude Code still lists loads Pit Board again in its sessions, as named above, until that "
                "install is taken off too.") in flat, out


@pytest.mark.skipif(IS_ROOT or os.name == "nt", reason="root writes a folder that cannot be written; on Windows this "
                    "version's setup --folder refuses (it cannot count sessions), so no folder is set up to take off")
def test_G18_3_P306_the_uninstall_for_one_folder_left_unfinished_never_says_it_is_off_there(world, folder):
    """The folder's own file cannot be removed (its .claude folder cannot be written): never "off" in that folder."""
    home, pb, st = world
    lane, _ = folder
    cd = lane / ".claude"
    os.chmod(cd, 0o555)
    try:
        code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
        assert (cd / L.FOLDER_RECORD).exists(), out                     # the world held: its record is still there
    finally:
        os.chmod(cd, 0o755)
    flat = " ".join((out + err).split())
    assert code != 0, (code, out, err)
    assert f"Pit Board is off in {lane}" not in flat, out + err
    for words in FALSE_WHEN_LEFT:
        assert words not in flat, f"said {words!r} with the folder left set up:\n{out}{err}"


FAILED_READS = [("a folder at mode 000", "mode"), ("a listing refused", "refused")]


@pytest.mark.parametrize("how,kind", FAILED_READS, ids=[h for h, _ in FAILED_READS])
def test_G18_3_P306_a_plan_whose_read_failed_keeps_its_own_in_use_sentence(world, tmp_path, monkeypatch, how, kind):
    """The swap of (c) is for a run left unfinished: a plan (no --apply) whose read of the home failed keeps a
    sentence of the plan's own (P328's: --apply stops there; and the install Claude Code still lists).
    Caught by hand 2026-12-18: the in-use sentence of a run is inside the plan's own, so a swap made in a plan too
    printed "With --apply, Pit Board is not yet off this computer: ...". A folder at mode 000 is the read as Linux and
    macOS fail it; a listing refused at the home's walk is the same failure on every system (Windows has no mode 000)."""
    if kind == "mode" and (IS_ROOT or os.name == "nt"):
        pytest.skip("root lists a folder at mode 000; Windows has no mode-000 folder")
    home, pb, st = world
    repo = tmp_path / "repo"                             # in use: a repository's shared install that Claude Code lists
    repo.mkdir()
    ver = _folder(home, "0.1.6")
    registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": str(ver)}])
    shut = pb / "views"
    shut.mkdir(exist_ok=True)
    (shut / "x").write_text("x", encoding="utf-8")
    if kind == "mode":
        os.chmod(shut, 0)
    else:
        walk = L._files_in

        def refused(home_, rel, *a, **k):                # the walk's own fault, as its onerror raises it
            if rel == "views":
                raise L.Unread(f"{shut} could not be read (PermissionError)")
            return walk(home_, rel, *a, **k)
        monkeypatch.setattr(L, "_files_in", refused)
    try:
        code, out, err = run()
    finally:
        if kind == "mode":
            os.chmod(shut, 0o755)
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE, (code, out, err)
    assert f"{shut} could not be read (PermissionError); nothing in this home was changed" in flat, out   # named
    said = L.UNREAD_PLAN.format(L._short(str(pb))) + L.UNREAD_STEP + " " + L.IN_USE_TAIL.strip()
    assert said in flat and L.IN_USE_PLAN not in flat, f"the plan's own sentence is not there word for word:\n{out}"
    assert "With --apply, Pit Board is not yet off" not in flat, out
    assert (shut / "x").exists() and (pb / "bin" / "pitboard").exists(), out          # a plan changes nothing
