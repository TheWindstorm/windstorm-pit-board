"""P409 (G21.9): the first session start with a person in it, after the version that runs here changed, says so in one
line the operator sees: from which version to which, where to read what changed, and what a session that was open
before has to do. Once per home; never on a first install; "went back" for a step back; nothing with no person in the
session, and no network.

Seen on a Windows laptop: Pit Board went from 0.1.5 to 0.1.6 by itself, and nobody was told.
"""
import ast
import json
import os
import shutil

import pytest

from conftest import IS_ROOT, unreadable
from test_g21_9_p276_a_newer_release_is_said import CAT, LINE as NEWER, PB, ROOT, SID2, World, w  # noqa: F401

SAID = ("Pit Board {} from {} to {}. What changed: https://github.com/TheWindstorm/windstorm-pit-board/blob/v{}/"
        "CHANGELOG.md In each session that was open before, type /reload-plugins or start it again: until then it "
        "keeps the hooks it started with.")
FILES = ("bin/pitboard", "pitboard/leave.py", "pitboard/launch.py")


def said(was, now, how="was updated"):
    return SAID.format(how, was, now, now)


def set_up(w, d, was):
    """Pit Board's home as setup of version `was` left it: the launcher copy, and the version it came from."""
    for rel in FILES:
        (w.pb / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(d / rel), str(w.pb / rel))
    (w.pb / "pitboard" / "copied-from").write_bytes(f"{was}\n".encode())


def only(w, *versions, **more):
    """Claude Code's list after it moved the install: these versions and no other. Returns their folders."""
    w.rows.clear()
    shutil.rmtree(str(w.claude / "plugins" / "cache"), ignore_errors=True)
    return [w.install(v, **more) for v in versions]


def seen(w):
    f = w.pb / "update" / "last-seen-version"
    return f.read_text().strip() if f.exists() else None


def log(w):
    return (w.pb / "logs" / "pitboard.log").read_text(encoding="utf-8")


def test_G21_9_P409_the_first_start_after_an_update_tells_the_person_once(w):  # noqa: F811
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    was = w.prints()
    assert w.start(d) == said("0.8.9", "0.9.0")
    assert w.start(d) is None and w.start(d, source="compact") is None and w.start(d, sid=SID2) is None
    assert w.prints() == was                                 # not one byte of Claude Code's files changes
    d, = only(w, "0.10.0")                                   # numbers, not text
    assert w.start(d, sid=SID2) == said("0.9.0", "0.10.0") and w.start(d) is None


def test_G21_9_P409_the_line_is_the_operators_and_never_the_models(w):  # noqa: F811
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    out = json.loads(w.run(d, "hook", "session-start", stdin=json.dumps(
        {"session_id": SID2, "hook_event_name": "SessionStart", "source": "startup", "session_title": "Walk One"})))
    assert out["systemMessage"] == said("0.8.9", "0.9.0")
    assert "0.8.9" not in json.dumps(out["hookSpecificOutput"])


def test_G21_9_P409_a_step_back_says_back_and_the_way_up_is_told_anew(w):  # noqa: F811
    d = w.install("0.9.1")
    assert w.start(d) is None
    d, = only(w, "0.9.0")
    assert w.start(d) == said("0.9.1", "0.9.0", "went back") and w.start(d) is None
    d, = only(w, "0.9.1")
    assert w.start(d) == said("0.9.0", "0.9.1") and w.start(d) is None
    d, = only(w, "0.9.0")                                    # and the same step back a second time is told too
    assert w.start(d) == said("0.9.1", "0.9.0", "went back") and w.start(d) is None


def test_G21_9_P409_two_installs_of_two_versions_do_not_take_turns(w):  # noqa: F811
    """An older install of one folder beside the account's: no start of it is a step back."""
    old, new = only(w, "0.9.0", "0.9.1")
    assert w.start(old) is None                              # the first start in this home
    assert w.start(new) == said("0.9.0", "0.9.1")
    assert [w.start(d) for d in (old, new, old, new)] == [None] * 4 and seen(w) == "0.9.1"


@pytest.mark.parametrize("home", ["no home yet", "set up by this version", "a copy that names no version"])
def test_G21_9_P409_a_first_install_says_nothing(w, home):  # noqa: F811
    d = w.install("0.9.0")
    if home != "no home yet":
        set_up(w, d, "0.9.0")
    if home == "a copy that names no version":
        (w.pb / "pitboard" / "copied-from").unlink()
    assert w.start(d) is None and w.start(d) is None and seen(w) == "0.9.0"
    d, = only(w, "0.9.1")                                    # and the next version is told
    assert w.start(d) == said("0.9.0", "0.9.1")


@pytest.mark.parametrize("known", ["by the launcher copy", "by the last start"])
def test_G21_9_P409_a_start_with_no_person_says_nothing_and_the_next_person_is_told(w, monkeypatch, known):  # noqa: F811
    d = w.install("0.9.0")
    set_up(w, d, "0.9.0" if known == "by the last start" else "0.8.9")
    (w.pb / "pitboard" / "launch.py").write_bytes(b"# an earlier launcher\n" + (d / FILES[2]).read_bytes())
    was = "0.8.9"
    if known == "by the last start":
        assert w.start(d) is None
        was, (d,) = "0.9.0", only(w, "0.9.1")
    stdin = json.dumps({"session_id": SID2, "hook_event_name": "SessionStart", "source": "startup"})
    asked = w.run
    monkeypatch.setattr("test_g21_9_p276_a_newer_release_is_said.scratch_env",
                        lambda e, _real=__import__("scratch").scratch_env: _real(dict(e, CLAUDE_CODE_ENTRYPOINT="sdk-cli")))
    assert asked(d, "hook", "session-start", stdin=stdin) == ""
    monkeypatch.undo()
    assert (w.pb / "pitboard" / "copied-from").read_text().strip() == d.name             # it refreshed the copy
    assert w.start(d) == said(was, d.name) and w.start(d) is None


@pytest.mark.skipif(IS_ROOT or os.name == "nt", reason="a folder's write bit stops no root, and nothing on Windows")
@pytest.mark.parametrize("noted", [True, False], ids=["a note can be kept", "nothing can be kept"])
def test_G21_9_P409_a_version_file_that_cannot_be_written_never_repeats_the_line(w, noted):  # noqa: F811
    """Told at most once: the line comes only from the one start that could note it first."""
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    up = w.pb / "update"
    (up / "generation-shown").mkdir(parents=True)
    (up / "last-seen-version").write_text("0.8.9\n")
    up.chmod(0o500)
    (up / "generation-shown").chmod(0o700 if noted else 0o500)
    try:
        assert [w.start(d) for _ in range(3)] == [said("0.8.9", "0.9.0") if noted else None, None, None]
        assert seen(w) == "0.8.9"
        assert ("last-seen-version could not be written" if noted else "not told") in log(w)
    finally:
        up.chmod(0o700)
        (up / "generation-shown").chmod(0o700)


def test_G21_9_P409_where_the_version_file_is_refused_the_line_comes_once_on_every_system(tmp_path, monkeypatch):
    """The same in one process, so that it is held on Windows too."""
    from pitboard import stablecopy, updated
    home = tmp_path / "pb"
    (home / "update").mkdir(parents=True)
    (home / "update" / "last-seen-version").write_text("0.8.9\n")
    monkeypatch.setattr(updated, "__version__", "0.9.0")
    monkeypatch.setattr(stablecopy, "misplaced", lambda *a: None)

    def refused(*a, **k):
        raise PermissionError(13, "refused")
    monkeypatch.setattr(stablecopy, "_write_whole", refused)
    got = [updated.at_start(str(home), True) for _ in range(3)]
    assert [line for line, _ in got] == [said("0.8.9", "0.9.0"), None, None]
    assert "last-seen-version could not be written (PermissionError)" in got[0][1]


def test_G21_9_P409_two_starts_at_once_tell_it_once(w):  # noqa: F811
    """The second one read the version file before the first wrote it."""
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    assert w.start(d) == said("0.8.9", "0.9.0")
    (w.pb / "update" / "last-seen-version").write_text("0.8.9\n")
    assert w.start(d, sid=SID2) is None


@pytest.mark.skipif(IS_ROOT, reason="root reads every file")
@pytest.mark.parametrize("rel", ["update/last-seen-version", "pitboard/copied-from"])
def test_G21_9_P409_a_version_that_could_not_be_read_is_no_first_install_and_no_update(w, rel):  # noqa: F811
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    if rel.startswith("update"):
        (w.pb / "update").mkdir()
        (w.pb / rel).write_text("0.8.9\n")
    give_back = unreadable(w.pb / rel)
    assert w.start(d) is None and "not known" in log(w)
    give_back()
    assert w.start(d) == said("0.8.9", "0.9.0")              # nothing was written over it: told once it can be read


def test_G21_9_P409_a_newer_release_is_said_under_it(w):  # noqa: F811
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    w.catalog()
    got = w.start(d).split("\n")
    assert got[0] == said("0.8.9", "0.9.0") and got[1] == NEWER
    assert w.start(d, sid=SID2).split("\n")[0] == NEWER


@pytest.mark.parametrize("what", ["a -dev version", "a folder that is no install"])
def test_G21_9_P409_a_version_nobody_released_or_installed_says_nothing_and_keeps_nothing(w, what):  # noqa: F811
    d = w.install("0.9.0-dev" if what == "a -dev version" else "0.9.0")
    set_up(w, d, "0.8.9")
    if what != "a -dev version":
        shutil.move(str(d), str(w.home / "clone"))
        d = w.home / "clone"
        only(w)
        (w.claude / "plugins" / "installed_plugins.json").write_text('{"version": 2, "plugins": {}}')
    assert w.start(d) is None and seen(w) is None


def test_G21_9_P409_every_uninstall_knows_what_it_keeps(w):  # noqa: F811
    from pitboard import launch, leave
    d = w.install("0.9.0")
    set_up(w, d, "0.8.9")
    assert w.start(d) == said("0.8.9", "0.9.0")
    notes = [n for n in os.listdir(str(w.pb / "update" / "generation-shown")) if n.startswith("version-")]
    assert notes == ["version-0.8.9-0.9.0"]
    for own in (leave.OWN_NAMES, launch.OWN_IN):
        assert own["update/generation-shown"].fullmatch(notes[0]) and own["update"].fullmatch("last-seen-version")
    assert [p for p in leave.foreign(str(w.pb)) if "update" in p] == []


def test_G21_9_P409_no_network_and_no_program_is_reached():
    with open(os.path.join(ROOT, "pitboard", "updated.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} \
        | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= {"os"}, names
