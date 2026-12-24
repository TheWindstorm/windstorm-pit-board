"""P276 (G21.9): Pit Board says that a newer release of it is out, from what is on this computer.

Seen 2026-12-13: a Mac ran 0.1.2 for 19 days while 0.1.3, 0.1.4 and 0.1.5 were released, and nothing told anyone.

Claude Code keeps a copy of each plugin catalog. Where the entry for Pit Board in the catalog this copy was installed
from names a release newer than the one running, one line says so, with the one step: at the top of the board while it
holds, and to the operator once per session per machine-day at session start. Only that copy is read: no network call,
and nothing of Claude Code's changes. A catalog that cannot be read is said by `pitboard version`, never taken for no
newer release.

Each world here is a made home whose plugin cache holds this checkout's code under a version of the test's own, run by
that folder's own launcher in a child, as Claude Code runs it.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from conftest import A_TIME, IS_ROOT, unreadable
from scratch import scratch_env

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PB, CAT = "windstorm-pit-board", "thewindstorm"
SID, SID2 = "00000000-0000-4000-8000-000000000276", "00000000-0000-4000-8000-0000000002ff"
MOVE = f"claude plugin update {PB}@{CAT}"
LINE = f"Pit Board 0.9.1 is out, 0.9.0 runs here: {MOVE}"
STALE = "The plugin catalog here is {} days old, so a newer Pit Board would not be seen. To refresh it:"
REFRESH = f"claude plugin marketplace update {CAT}"


class World:
    def __init__(self, tmp):
        self.home, self.claude, self.pb = tmp / "home", tmp / "home" / ".claude", tmp / "home" / ".pitboard"
        self.known, self.rows = {}, {}
        (self.claude / "plugins").mkdir(parents=True)

    def install(self, ver="0.9.0", cat=CAT, **more):
        d = self.claude / "plugins" / "cache" / cat / PB / ver
        for n in ("pitboard", "bin", "hooks"):
            shutil.copytree(os.path.join(ROOT, n), d / n, ignore=shutil.ignore_patterns("__pycache__"))
        (d / "pitboard" / "__init__.py").write_text(
            f'"""Windstorm Pit Board."""\n__version__ = "{ver}"\n# P417: the last line of __init__.py.\n')
        self.rows.setdefault(f"{PB}@{cat}", []).append(dict({"scope": "user", "installPath": str(d), "version": ver}, **more))
        (self.claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": self.rows}))
        return d

    def catalog(self, ref="v0.9.1", cat=CAT, days=0, entry=None, source=None):
        d = self.claude / "plugins" / "marketplaces" / cat
        (d / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        entry = entry or {"name": PB, "source": {"source": "url", "url": "https://example.invalid/pb.git", "ref": ref}}
        f = d / ".claude-plugin" / "marketplace.json"
        f.write_text(json.dumps({"name": cat, "plugins": [{"name": "another", "source": "./x"}, entry]}))
        at = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.123Z")
        self.known[cat] = {"source": source or {"source": "github", "repo": "TheWindstorm/x"}, "installLocation": str(d),
                           "lastUpdated": at}
        self.known_file.write_text(json.dumps(self.known))
        return f

    @property
    def known_file(self):
        return self.claude / "plugins" / "known_marketplaces.json"

    def run(self, d, *argv, stdin=""):
        env = scratch_env({"HOME": str(self.home), "PATH": os.environ["PATH"], "PITBOARD_TZ": "America/New_York",
                           "PITBOARD_MACHINE": "studio-1"})
        r = subprocess.run([sys.executable, "-I", str(d / "pitboard" / "launch.py"), *argv], input=stdin, env=env,
                           capture_output=True, encoding="utf-8", cwd=str(self.home), timeout=60)
        assert r.stderr == "", r.stderr
        return r.stdout

    def board(self, d, *more):
        if not (self.pb / "lanes" / "walk-one.jsonl").exists():
            self.run(d, "add", "--lane", "walk-one", "--title", "Merge it?", "--suggested", "Yes")
        out = self.run(d, "board", "--lane", "walk-one", "--plain", *more).splitlines()
        i = next(i for i, ln in enumerate(out) if ln.startswith("PIT BOARD"))
        return out[:i]                                       # what stands above the board's own first line

    def start(self, d, sid=SID, source="startup"):
        out = json.loads(self.run(d, "hook", "session-start", stdin=json.dumps(
            {"session_id": sid, "hook_event_name": "SessionStart", "source": source, "session_title": "Walk One"})))
        assert "Walk One" in out["hookSpecificOutput"]["additionalContext"]      # the reminder comes all the same
        return out.get("systemMessage")

    def version(self, d):
        return [ln for ln in self.run(d, "version").splitlines() if ln.lstrip().startswith("catalog ")]

    def prints(self):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(self.claude.rglob("*"))
                if p.is_file() and "__pycache__" not in p.parts}


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def silent(w, d):
    return w.board(d) == [] and w.start(d) is None


def test_G21_9_P276_a_newer_release_is_said_on_the_board_and_at_session_start(w):
    """The line, whole, at the top of the board as long as it holds; the operator's own line at session start once per
    session per machine-day; and not one byte of Claude Code's files changes."""
    d = w.install()
    w.catalog()
    was = w.prints()
    assert w.board(d) == [LINE] and w.board(d) == [LINE]
    assert len(LINE) <= 100
    assert w.start(d) == LINE
    assert w.start(d, source="compact") is None and w.start(d, source="resume") is None
    assert w.start(d, sid=SID2) == LINE and w.start(d, sid=SID2) is None and w.start(d) is None
    told = w.pb / "state" / "newer-release.reminded"
    kept = json.loads(told.read_text())
    told.write_text(json.dumps(dict(kept, day="2020-01-01")))                    # the next machine-day
    assert w.start(d) == LINE and w.start(d) is None
    assert w.board(d) == [LINE]
    assert w.prints() == was


def test_G21_9_P276_the_board_a_message_asks_for_says_it_too(w):
    d = w.install()
    w.catalog()
    out = json.loads(w.run(d, "hook", "user-prompt-submit", stdin=json.dumps(
        {"session_id": SID, "hook_event_name": "UserPromptSubmit", "prompt": "pb", "session_title": "Walk One"})))
    lines = json.dumps(out, ensure_ascii=False)
    assert LINE in lines and lines.index(LINE) < lines.index("PIT BOARD"), lines


@pytest.mark.parametrize("ref", ["v0.9.0", "0.9.0", "v0.8.9", "v0.9.1-dev", "main", "v0.9", ""])
def test_G21_9_P276_the_same_an_older_a_dev_version_and_a_branch_say_nothing(w, ref):
    """Beside each, the same world with a newer tag says the line: the silence is the entry's, not the world's."""
    d = w.install()
    w.catalog(ref)
    assert silent(w, d)
    w.catalog("v0.10.0")                                     # and versions are compared as numbers, not as text
    assert w.board(d) == [LINE.replace("0.9.1", "0.10.0")]


def test_G21_9_P276_a_dev_build_hears_of_its_own_release(w):
    d = w.install("0.9.1-dev")
    w.catalog("v0.9.0")
    assert silent(w, d)
    w.catalog("v0.9.1")
    assert w.board(d) == [LINE.replace("0.9.0", "0.9.1-dev")]


BROKEN = {
    "the catalog is not JSON": lambda w, f: f.write_text("{"),
    "the catalog is a list": lambda w, f: f.write_text("[]"),
    "the catalog's file is gone": lambda w, f: f.unlink(),
    "the list of catalogs is not JSON": lambda w, f: w.known_file.write_text("{"),
    "the list of catalogs does not name it": lambda w, f: w.known_file.write_text("{}"),
    "its place is no text": lambda w, f: w.known_file.write_text(json.dumps({CAT: {"installLocation": 7}})),
    "it has no entry for Pit Board": lambda w, f: f.write_text(json.dumps({"name": CAT, "plugins": []})),
    "its plugins are no list": lambda w, f: f.write_text(json.dumps({"name": CAT, "plugins": 7})),
}


@pytest.mark.parametrize("how", BROKEN)
def test_G21_9_P276_a_catalog_that_cannot_be_read_is_said_as_that(w, how):
    """Nothing false: the board and the session start do not speak of a release, and `version` says that the catalog
    was not read, never that it names none newer."""
    d = w.install()
    f = w.catalog()
    BROKEN[how](w, f)
    assert silent(w, d)
    said = w.version(d)
    assert len(said) == 1 and said[0].startswith(f"catalog {CAT}: could not be read ("), said


@pytest.mark.skipif(IS_ROOT, reason="root reads every file")
def test_G21_9_P276_a_catalog_this_account_may_not_open_is_said_as_that(w):
    d = w.install()
    f = w.catalog()
    unreadable(f)
    assert silent(w, d)
    assert w.version(d)[0].startswith(f"catalog {CAT}: could not be read (PermissionError)")


def test_G21_9_P276_version_names_the_catalogs_version_and_its_day(w):
    d = w.install()
    w.catalog("v0.9.0", days=3)
    said = w.version(d)
    assert len(said) == 1 and said[0].startswith(f"catalog {CAT} names 0.9.0; refreshed "), said
    assert re.search(A_TIME + "$", said[0]), said
    w.catalog("main")
    assert w.version(d)[0].startswith(f"catalog {CAT} names no release of Pit Board; refreshed ")
    w.known[CAT].pop("lastUpdated")
    w.known_file.write_text(json.dumps(w.known))
    assert w.version(d)[0] == f"catalog {CAT} names no release of Pit Board; when it was refreshed is not known"
    data = json.loads(w.run(d, "version", "--json"))
    assert data["ok"] is True


@pytest.mark.parametrize("how", ["cut", "a list", "a folder"])
def test_G21_9_P276_version_answers_where_pit_boards_settings_cannot_be_read(w, how):
    """`version` is the command a person runs to see what is wrong, and the launcher's own refresh asks it (G6.2): a
    config.json that cannot be read is said in it, and never ends it. (Where the read itself raises, the test in
    test_g6_version_copy.py holds it: seen red 2026-12-22. This one holds what a person sees, and was never red.)"""
    d = w.install()
    w.catalog()
    good = w.run(d, "version").splitlines()
    assert good[0].startswith("0.9.0 (")
    f = w.pb / "config.json"
    f.unlink(missing_ok=True)
    f.parent.mkdir(exist_ok=True)
    if how == "a folder":
        f.mkdir()
    else:
        f.write_text({"cut": "{", "a list": "[]"}[how])
    got = w.run(d, "version").splitlines()
    assert got[0] == good[0]
    assert any("config.json" in ln for ln in got[1:]), got


def test_G21_9_P276_with_two_catalogs_only_the_one_it_runs_from_is_read(w):
    """Each install hears of its own catalog's release, with the step that moves that install."""
    a, b = w.install(), w.install(cat="house-copy")
    w.catalog("v0.9.0")
    w.catalog("v0.9.1", cat="house-copy")
    w.catalog("v0.9.9", cat="never-installed-from")
    assert silent(w, a)
    assert w.board(b) == [LINE.replace(f"@{CAT}", "@house-copy")]
    assert w.version(a)[0].startswith(f"catalog {CAT} names 0.9.0") and "house-copy names 0.9.1" in w.version(b)[0]


def test_G21_9_P276_a_folder_named_as_windows_names_it_gives_its_catalog():
    from pitboard import newer
    at = "C:\\Users\\Zoë Q\\.claude\\plugins\\cache\\thewindstorm\\windstorm-pit-board\\0.1.6"
    assert newer.catalog_of(at) == newer.catalog_of(at + "\\") == CAT
    assert newer.catalog_of(at.replace("\\", "/")) == newer.catalog_of("\\\\?\\" + at) == CAT
    assert newer.catalog_of("C:\\src\\windstorm-pit-board") is None and newer.catalog_of("/src/x/windstorm-pit-board/1") is None


def test_G21_9_P276_a_copy_older_than_seven_days_is_said_once_a_day(w):
    d = w.install()
    w.catalog("v0.9.0", days=6)
    assert w.board(d) == []
    w.catalog("v0.9.0", days=8)
    assert w.start(d) is None                                # the board says it, not the session start
    assert w.board(d) == [STALE.format(8), "  " + REFRESH]
    assert w.board(d) == []
    told = w.pb / "state" / "newer-release.reminded"
    told.write_text(json.dumps(dict(json.loads(told.read_text()), day="2020-01-01")))
    assert w.board(d) == [STALE.format(8), "  " + REFRESH]
    w.catalog("v0.9.1", days=8)                              # what is seen is said beside it
    told.unlink()
    assert w.board(d) == [LINE, STALE.format(8), "  " + REFRESH] and w.board(d) == [LINE]
    told.unlink()
    w.catalog("v0.9.0", days=30, source={"source": "directory", "path": "/src/catalog"})   # a folder is no copy
    assert w.board(d) == []


def test_G21_9_P276_the_step_is_the_one_that_moves_this_install(w, tmp_path):
    """A pin, an install of one project, a version already installed, and one this home holds back: never a step that
    changes nothing."""
    d = w.install()
    w.catalog()
    (w.pb / "update").mkdir(parents=True, exist_ok=True)
    (w.pb / "update" / "pin").write_text("0.9.0\n")
    assert w.board(d) == ["Pit Board 0.9.1 is out, 0.9.0 is pinned here: pitboard self-update --unpin"]
    (w.pb / "update" / "pin").unlink()
    (w.pb / "update" / "bad-versions").write_text("0.9.1\n")                     # never run here: no step moves to it
    assert silent(w, d)
    (w.pb / "update" / "bad-versions").unlink()
    w.install("0.9.1")                                       # Claude Code moved it, and the launcher follows (P344)
    w.rows[f"{PB}@{CAT}"].pop(0)
    (w.claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": w.rows}))
    assert w.start(d).startswith("Pit Board was updated from 0.9.0 to 0.9.1. ")             # P409's line, once
    assert silent(w, d) and w.run(d, "version").startswith("0.9.1 (")
    (w.pb / "update" / "good-versions").write_text("0.9.0\n")                    # this home holds the older one
    assert w.run(d, "version").startswith("0.9.0 (")
    assert w.board(d) == ["Pit Board 0.9.1 is installed, 0.9.0 runs here: pitboard version shows what is picked"]


def test_G21_9_P276_an_install_of_one_project_is_moved_in_its_folder(w):
    p = str(w.home / "a project")
    d = w.install(scope="local", projectPath=p)
    w.catalog()
    want = f"Pit Board 0.9.1 is out, 0.9.0 runs here: in {p}, run: {MOVE} --scope local"
    assert "".join("".join(w.board(d)).split()) == "".join(want.split())          # a long folder is cut over two lines
    assert w.board(d)[-1].strip().endswith(MOVE + " --scope local")               # the command stands whole on a line


def test_G21_9_P276_said_all_the_same_where_the_mark_cannot_be_kept(w):
    """Twice may happen, never may not."""
    d = w.install()
    w.catalog()
    told = w.pb / "state" / "newer-release.reminded"
    (told / "in the way").mkdir(parents=True)
    assert w.start(d) == LINE and w.start(d) == LINE


def test_G21_9_P276_uninstall_knows_the_mark_and_no_catalog_is_no_word(w):
    from pitboard import leave, newer
    assert leave.OWN_NAMES["state"].fullmatch(newer.TOLD)
    d = w.install()
    (w.claude / "plugins" / "installed_plugins.json").write_text('{"version": 2, "plugins": {}}')
    w.catalog()
    shutil.move(str(d), str(w.home / "clone"))               # a clone, installed from no catalog
    assert silent(w, w.home / "clone") and w.version(w.home / "clone") == []


def test_G21_9_P276_no_network_and_no_program_is_reached():
    with open(os.path.join(ROOT, "pitboard", "newer.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} \
        | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= {"json", "os", "re", "datetime"}, names
