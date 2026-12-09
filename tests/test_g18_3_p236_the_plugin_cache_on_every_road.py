"""P236 (G18.3): whatever road took the plugin off (Pit Board's own call to Claude Code, or the line it handed the
person, typed first), the account's uninstall names every version folder of Pit Board's code that Claude Code keeps
in its plugin cache, as what was read there, and its last lines never claim more than is true. Seen on the Windows
test laptop (2026-12-07, Claude Code 2.1.336): the person's road left a marked folder unnamed."""
import json
import re
import os

import pytest

from conftest import IS_ROOT, native
from pitboard import leave as L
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


def _tail(ver):
    return os.sep.join(("windstorm-pit-board", ver))


def _by_hand(path):
    """The lines under a row that give a path to take by hand, as the census sets them in."""
    return "\n".join("      " + line for line in L._person_path(str(path)).split("\n"))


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
    old = home.joinpath(*CACHE, "0.1.5")
    assert f"  kept: {_short('0.1.5')} ({UNMARKED})\n{_by_hand(old)}\n" in rows + "\n", rows
    assert rows.count(_tail("0.1.5")) == 1 + L._person_path(str(old)).count(_tail("0.1.5")), rows
    assert rows.count(_tail("0.1.6")) == 1, rows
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
    assert rows.count(_tail("0.1.6")) == 1 and f"  kept: {_short('0.1.6')} ({MARKED})" in rows, rows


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


@pytest.mark.skipif(os.name != "nt", reason="the forms of each Windows shell; off Windows the path is said as _shell "
                    "says it, which the tests above hold")
@pytest.mark.parametrize("name", ["Ann O'Neil", "a 100% folder"])
def test_G18_3_P236_on_windows_the_by_hand_path_is_in_each_shells_quoting_and_never_runs(tmp_path, name):
    """P236 (b), as P216 says a word: the full path, PowerShell's line first in its own quoting ('...' with a quote
    doubled), then Command Prompt's and Git Bash's; where a % would be changed by Command Prompt, it gets no line. No
    line starts with &, so none is run."""
    d = tmp_path / name / "0.1.5"
    said = L._person_path(str(d)).split("\n")
    w = str(d)
    assert said[:2] == ["In PowerShell:", "'" + w.replace("'", "''") + "'"], said
    if "%" in w:
        assert said[2:4] == ["In Git Bash:", "'" + w + "'"] and "Command Prompt gets no line" in said[4], said
    else:
        assert said[2:] == ["In Command Prompt or Git Bash:", f'"{w}"'], said
    assert not any(line.startswith("&") for line in said), said


# ------------------------------------------------------------------ the last lines where a home is kept (seen 12-09)
# Seen 2026-12-09 in a stock machine at 3f522a9 (Claude Code 2.1.340, from its own installer, not on the PATH of a
# plain terminal): Pit Board installed again by Claude Code after its own uninstall, the home's copy gone, setup's
# record noting a settings change. The uninstall put the setting back, kept Pit Board's home because the plugin could
# not go ("a step above was not finished"), handed the --claude line in the census, and then ended on "Pit Board's own
# files are removed from this account's home, ...": false, with the home kept, and the line to type no longer last.
from test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder import (  # noqa: E402
    NAME, ON_WINDOWS, _bash, _listed, _world)

CLAUDE_LINE = r"^\s*\S+ uninstall --apply --claude \S+$"


def _kept_world(tmp_path, monkeypatch, kind):
    """The plugin listed, claude not on the PATH, and Pit Board's home as each kind leaves it."""
    from pitboard import setup, store
    home, v, pb, claude, env = _world(tmp_path)
    settings = home / ".claude" / "settings.json"
    before = settings.read_bytes()
    if kind != "a stopped setup's config only":
        monkeypatch.setenv("PITBOARD_HOME", str(pb))
        store.ensure_home()
        setup.note(str(pb), made=["config.json"])
    if kind == "setup's record notes a change":
        after = json.dumps({"statusLine": {"type": "command", "command": f"{pb}/statusline.sh"}}).encode()
        settings.write_bytes(after)
        setup.note(str(pb), settings=(str(settings), before, 0o644, after))
    if kind == "an ask of the person's":
        (pb / "lanes" / "l1-lane.jsonl").write_text('{"id": "A1"}\n')
    return home, v, pb, env, settings, before


KINDS = ["a stopped setup's config only", "setup's record notes a change", "setup's record notes none",
         "an ask of the person's"]


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P236_a_home_kept_because_a_step_did_not_finish_is_never_said_removed(tmp_path, monkeypatch):
    """The stock machine's world of 2026-12-09, whole: the setting put back and said, the home kept and never said
    removed, the --claude line the last line; typed as printed, it ends 0: off the list, the home gone, the settings
    file byte for byte as before setup."""
    home, v, pb, env, settings, before = _kept_world(tmp_path, monkeypatch, "setup's record notes a change")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == L.INCOMPLETE and pb.is_dir() and _listed(home), said
    assert "status line setting" in said and settings.read_bytes() == before, said      # put back, and said
    assert "own files are removed" not in said, said                                    # never, with the home kept
    last = said.rstrip().splitlines()[-1]
    assert re.match(CLAUDE_LINE, last), said
    code, said2 = _bash(last.strip(), env)
    assert code == 0 and not _listed(home) and not pb.exists(), said2
    assert settings.read_bytes() == before, said2


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("apply", [True, False], ids=["--apply", "the plan"])
@pytest.mark.parametrize("kind", KINDS)
def test_G18_3_P236_where_the_claude_line_is_handed_it_is_the_last_line(tmp_path, monkeypatch, kind, apply):
    """Every world where the line naming claude by its place is handed, --apply and the plan (P248: the plan looks for
    claude as --apply does), it is the last line: what the person types next is never above a sentence."""
    home, v, pb, env, settings, before = _kept_world(tmp_path, monkeypatch, kind)
    code, said = _bash(f"{v}/bin/pitboard uninstall" + (" --apply" if apply else ""), env)
    handed = [ln for ln in said.splitlines() if re.match(CLAUDE_LINE, ln)]
    assert handed, said
    assert said.rstrip().splitlines()[-1] == handed[-1], said
    assert "own files are removed" not in said or not pb.is_dir(), said
