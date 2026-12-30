"""P363 (G21.4): the code of this version runs whole when an earlier version's launcher starts it.

After an update two launchers of the version before are still in use: the copy in Pit Board's home, which every command
and the status line run, until the next session's start writes it anew; and the version folder that a session opened
before the update still runs its hooks from. Both read Claude Code's plugin list and start the NEW code. Seen
2026-12-22, before 0.1.7 was out, with a real Claude Code on Linux: started by 0.1.6's launcher, every command ended in
a traceback, the status line said it was not read, and a typed `ok A1` was answered with exit 0 and no word while the
ask stayed open. The cause: the package's first lines called a function only the new launcher has.

Each release's own launcher is kept, byte for byte, beside its fixture home (tests/fixtures/releases/<version>/).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

from conftest import NO_CLAUDE_PATH, claude_code_shell, with_python
from pitboard import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RELEASES = os.path.join(ROOT, "tests", "fixtures", "releases")
SUMS = {                                              # a release's launcher never changes: its sum, the day it is saved
    "0.1.0": "d74629057b0beb4effe2f99366d386a2998149074335787c8a60bd50bdc39a50",
    "0.1.1": "d74629057b0beb4effe2f99366d386a2998149074335787c8a60bd50bdc39a50",
    "0.1.2": "a7877aa20ea809c87ac587d29e4eb2ea2c775dd15a733f577ecdc884962d5361",
    "0.1.3": "c4664f03737dae9fbe8f1d61a5a7dad0b1499c64ef6543b853941aa26d4b4fc1",
    "0.1.4": "c4664f03737dae9fbe8f1d61a5a7dad0b1499c64ef6543b853941aa26d4b4fc1",
    "0.1.5": "7ce17d20fd1a1da3dab3bfc0a77fe6e69ee17e007128c06c7b74506012751e29",
    "0.1.6": "260135e058b41d7f2cfd0be581dedb53677526906f7e7cf2c512d3c4295e5952",
    "0.1.7": "2967db821ec9df9203d5c9dc2d3ad665ce30b8fa7f364f953006febc18a74ae3",
    "0.1.8": "5c2cb857975c9880f105a78ec3313a501f6f8a2b792753cbf8fc8453b9c4c7ac",
}
SID = "0a1b2c3d-0000-4000-8000-000000000363"
PLACES = {"the copy in Pit Board's home": (".pitboard",),
          "the version folder an open session keeps": (".claude", "plugins", "cache", "thewindstorm",
                                                       "windstorm-pit-board")}


def test_G21_4_P363_every_release_has_its_launcher_kept():
    versions = sorted(v for v in os.listdir(RELEASES) if v != __version__)
    assert versions == sorted(v for v in SUMS if v != __version__), "save the release's pitboard/launch.py, and its sum"
    for v in versions:
        with open(os.path.join(RELEASES, v, "launch.py"), "rb") as f:
            assert hashlib.sha256(f.read()).hexdigest() == SUMS[v], v


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("version", sorted(SUMS))
def test_G21_4_P363_this_versions_code_runs_whole_under_an_earlier_launcher(tmp_path, version, place):
    home = tmp_path / "home"
    folder = home.joinpath(*PLACES[place], *(() if place.startswith("the copy") else (version,)))
    (folder / "pitboard").mkdir(parents=True)
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True, exist_ok=True)
    launcher = folder / "pitboard" / "launch.py"
    with open(os.path.join(RELEASES, version, "launch.py"), "rb") as f:
        kept = f.read()
    launcher.write_bytes(kept)
    (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": ROOT, "version": __version__}]}}),
        encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PATH=NO_CLAUDE_PATH, CLAUDE_CODE_SESSION_ID=SID,
               PYTHONIOENCODING="utf-8", COLUMNS="200")

    unmarked = sys.platform == "win32" and version < "0.1.6"      # P369: that starter gives no mark, so words as
    if unmarked:                                                  # arguments are refused: they go on standard input
        env["PITBOARD_WORDS_WHOLE"] = ""

    def run(*argv, words=None, **given):
        r = subprocess.run([sys.executable, str(launcher), *argv], input=words or json.dumps(given), env=env, timeout=60,
                           capture_output=True, encoding="utf-8", cwd=str(tmp_path))
        assert r.returncode == 0 and "Traceback" not in r.stderr, (version, argv, r.returncode, r.stdout, r.stderr)
        return r.stdout

    said = {"session_id": SID, "cwd": str(tmp_path), "transcript_path": str(tmp_path / "t.jsonl")}
    assert __version__ in run("version")
    run("hook", "session-start", hook_event_name="SessionStart", source="startup", **said)
    launcher.write_bytes(kept)                # that start may have written the home's copy anew: the old one, put back
    if unmarked:
        run("add", "--stops-nothing", "--words", "-", words="check: \u00e9\u2713\ntitle: Paint the door?\nsuggested: yes\n")
    else:
        run("add", "--title", "Paint the door?", "--suggested", "yes", "--stops-nothing")
    assert "Paint the door?" in run("board", "--plain") and "Paint the door?" in run("list")
    bar = run("status", **said)
    assert "1" in bar and "not read" not in bar, bar
    told = run("hook", "user-prompt-submit", hook_event_name="UserPromptSubmit", prompt="ok A1", **said)
    assert "A1" in told, f"the typed answer was taken in silence: {told!r}"
    assert "Paint the door?" not in run("board", "--plain"), "the typed answer was lost: the ask is still open"
    assert launcher.read_bytes() == kept, "the walk no longer ran the earlier launcher"


@pytest.mark.parametrize("version", sorted(SUMS))
def test_G21_4_P368_this_versions_starter_runs_an_earlier_whole_launcher_and_not_a_cut_one(tmp_path, version):
    """A refresh that stops between two files leaves this version's bin/pitboard beside the earlier launch.py, whole.
    It runs; and one that is cut, wherever its cut is, is still said as damaged (P129)."""
    home = tmp_path / "home"
    pb = home / ".pitboard"
    (pb / "bin").mkdir(parents=True)
    (pb / "pitboard").mkdir()
    (home / ".claude" / "plugins").mkdir(parents=True)
    starter, launcher = pb / "bin" / "pitboard", pb / "pitboard" / "launch.py"
    shutil.copyfile(os.path.join(ROOT, "bin", "pitboard"), str(starter))
    with open(os.path.join(RELEASES, version, "launch.py"), "rb") as f:
        kept = f.read()
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": ROOT, "version": __version__}]}}),
        encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PATH=NO_CLAUDE_PATH, PYTHONIOENCODING="utf-8", COLUMNS="200")

    def ends(data):
        launcher.write_bytes(data)
        r = subprocess.run([claude_code_shell("sh"), str(starter), "version"], env=with_python(env), timeout=60, capture_output=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, cwd=str(tmp_path))
        return r.returncode, r.stdout, r.stderr
    code, out, err = ends(kept)
    assert code == 0 and out.startswith(__version__) and "damaged" not in err, (version, code, out, err)
    lines = kept.rstrip().split(b"\n")
    runs = max(i for i, x in enumerate(lines) if x.strip().startswith(b"sys.exit("))    # from 0.1.7 a comment stands after it
    for cut in (b"", b"\n".join(lines[:runs]) + b"\n", b"\n".join(lines[:len(lines) // 2]) + b"\n", kept.rstrip()[:-3]):
        code, out, err = ends(cut)
        assert code == 12 and "damaged" in err, (version, len(cut), code, out, err)


WAY_BACK = "0.1.7"                    # the release one pins to go back from this version; its own code, as it was tagged
CODE = {"0.1.7": "d5ca17673ef4912277c0bbf8f4cc303d454536b5a6aef9268654c12ada7a2284",
        "0.1.6": "19e2727469d32e8e351149dbb5abd47e62c83836ff15d9ce96f3cca42bd20c22"}


def test_G21_4_P363_this_versions_launcher_runs_the_code_of_the_release_before_whole(tmp_path):
    """The other way round, after a way back: `pitboard self-update --pin 0.1.6` leaves this version's launcher in Pit
    Board's home, and it starts 0.1.6's code for every command, the status line and a home's own hook."""
    def number(v):
        return tuple(int(n) for n in v.split("-")[0].split("."))
    before = max((v for v in os.listdir(RELEASES) if number(v) < number(__version__)), key=number)
    assert WAY_BACK == before, ("keep the code of the release before: git archive --format=zip -9 -o tests/fixtures/"
                                f"releases/{before}/code.zip v{before} pitboard .claude-plugin/plugin.json hooks")
    kept = os.path.join(RELEASES, WAY_BACK, "code.zip")
    with open(kept, "rb") as f:
        assert hashlib.sha256(f.read()).hexdigest() == CODE[WAY_BACK]
    home = tmp_path / "home"
    plugins = home / ".claude" / "plugins"
    cached = plugins / "cache" / "thewindstorm" / "windstorm-pit-board"
    with zipfile.ZipFile(kept) as z:
        z.extractall(str(cached / WAY_BACK))
    (home / ".pitboard" / "pitboard").mkdir(parents=True)
    launcher = home / ".pitboard" / "pitboard" / "launch.py"
    for name in ("launch.py", "leave.py"):
        shutil.copyfile(os.path.join(ROOT, "pitboard", name), str(launcher.with_name(name)))
    ours = launcher.read_bytes()
    (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": ROOT, "version": __version__}]}}),
        encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PATH=NO_CLAUDE_PATH, CLAUDE_CODE_SESSION_ID=SID,
               PYTHONIOENCODING="utf-8", COLUMNS="200")

    def run(*argv, **given):
        r = subprocess.run([sys.executable, str(launcher), *argv], input=json.dumps(given), env=env, timeout=60,
                           capture_output=True, encoding="utf-8", cwd=str(tmp_path))
        assert r.returncode == 0 and "Traceback" not in r.stderr, (argv, r.returncode, r.stdout, r.stderr)
        return r.stdout

    said = {"session_id": SID, "cwd": str(tmp_path), "transcript_path": str(tmp_path / "t.jsonl")}
    assert __version__ in run("version").splitlines()[0]
    run("hook", "session-start", hook_event_name="SessionStart", source="startup", **said)
    run("add", "--title", "Asked before the way back?", "--suggested", "yes", "--stops-nothing")
    (cached / WAY_BACK / ".orphaned_at").write_text("1766460000000", encoding="utf-8")     # as Claude Code leaves it (P367)
    run("self-update", "--pin", WAY_BACK)
    assert WAY_BACK in run("version").splitlines()[0], "the launcher does not run the pinned release's code"
    run("hook", "session-start", hook_event_name="SessionStart", source="startup", **said)
    run("add", "--title", "Paint the door?", "--suggested", "yes", "--stops-nothing")
    board = run("board", "--plain")
    assert "Paint the door?" in board and "Paint the door?" in run("list"), board
    bar = run("status", **said)
    assert "not read" not in bar and any(c.isdigit() for c in bar), bar
    ask = re.search(r"(A\d+)\D[^\n]*(?:\n[^\n]*)?Paint the door", board).group(1)
    told = run("hook", "user-prompt-submit", hook_event_name="UserPromptSubmit", prompt="ok " + ask, **said)
    assert ask in told and "approved" in told, f"the typed answer was taken in silence: {told!r}"
    assert "Paint the door?" not in run("board", "--plain"), "the typed answer was lost: the ask is still open"
    assert launcher.read_bytes() == ours, "the walk no longer ran this version's launcher"
