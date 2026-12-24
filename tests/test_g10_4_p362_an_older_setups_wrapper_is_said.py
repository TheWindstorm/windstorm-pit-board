"""P362 (G10.4): after an update the status line still runs the wrapper another version's setup wrote, for only setup
writes that file. Until P362 the changelog alone said so. Now the board, the list and `pitboard version` say it, with
the one command, until setup has been run; a wrapper the person changed by hand is said as that, never as old.

The wrappers in fixtures/wrappers are the released versions' own texts, with a home and a command to fill in. Each
world is a made home whose plugin cache holds this checkout's code, run by that folder's own launcher in a child.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from pitboard import oldwrapper, setup
from scratch import scratch_env

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRAPPERS = os.path.join(ROOT, "tests", "fixtures", "wrappers")
PB, CAT, NT = "windstorm-pit-board", "thewindstorm", sys.platform == "win32"
OLD = "Your status line still runs the file another version's setup wrote"
HAND = "The status line file in Pit Board's home was changed by hand"
SETUP = "setup --minimal --apply"


def text_of(name, home, command="echo mine"):
    """The released wrapper as that version's setup wrote it in this home, around this command of the person's."""
    with open(os.path.join(WRAPPERS, name), encoding="utf-8", newline="") as f:
        text = f.read()
    put = json.dumps if name.endswith(".py.txt") else shlex.quote
    text = text.replace('"echo COMMAND-HERE"', json.dumps(command)).replace("'echo COMMAND-HERE'", shlex.quote(command))
    if put is json.dumps:
        return text.replace('"/HOME-HERE"', json.dumps(home))
    return text.replace("/HOME-HERE/bin/pitboard", put(os.path.join(home, "bin", "pitboard"))).replace("/HOME-HERE", put(home))


class World:
    def __init__(self, tmp, own="echo mine"):
        self.home, self.pb = tmp / "home", tmp / "home" / ".pitboard"
        self.settings = self.home / ".claude" / "settings.json"
        self.d = self.home / ".claude" / "plugins" / "cache" / CAT / PB / "0.9.0"
        for n in ("pitboard", "bin", "hooks"):
            shutil.copytree(os.path.join(ROOT, n), self.d / n, ignore=shutil.ignore_patterns("__pycache__"))
        (self.d / "pitboard" / "__init__.py").write_text(
            '"""Windstorm Pit Board."""\n__version__ = "0.9.0"\n# P417: the last line of __init__.py.\n')
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            f"{PB}@{CAT}": [{"scope": "user", "installPath": str(self.d), "version": "0.9.0"}]}}))
        if own:
            self.settings.write_text(json.dumps({"statusLine": {"type": "command", "command": own}}))
        self.setup()
        self.wrapper = self.pb / os.path.basename(setup.wrapper_path(str(self.pb)))
        self.run("add", "--lane", "walk-one", *([] if NT else ["--title", "Merge it?", "--suggested", "Yes"]), stdin=(
            "check: é✓\ntitle: Merge it?\nsuggested: Yes\n" if NT else ""), more=["--words", "-"] if NT else [])

    def run(self, *argv, stdin="", more=(), rc=0):
        env = scratch_env({"HOME": str(self.home), "PATH": os.environ["PATH"], "PITBOARD_TZ": "America/New_York",
                           "PITBOARD_MACHINE": "studio-1", "PYTHONUTF8": "1", "COLUMNS": "100"})
        r = subprocess.run([sys.executable, "-I", str(self.d / "pitboard" / "launch.py"), *argv, *more], input=stdin,
                           env=env, capture_output=True, encoding="utf-8", cwd=str(self.home), timeout=120)
        assert r.returncode == rc, (argv, r.returncode, r.stdout, r.stderr)
        return r.stdout

    def setup(self):
        return self.run("setup", "--minimal", "--apply")

    def views(self):
        """What the board, `pb` typed in a session, and both lists print, each as one line of words."""
        said = self.run("hook", "user-prompt-submit", stdin=json.dumps({
            "session_id": "00000000-0000-4000-8000-000000000362", "hook_event_name": "UserPromptSubmit", "prompt": "pb",
            "session_title": "Walk One"}))
        out = {"board": self.run("board", "--lane", "walk-one", "--plain"), "pb": "\n".join(texts(json.loads(said))),
               "list": self.run("list", "--lane", "walk-one"), "every lane": self.run("list", "--all-lanes")}
        return {k: re.sub(r"\s+", " ", v) for k, v in out.items()}


def texts(x):
    return [x] if isinstance(x, str) else [t for v in (x.values() if isinstance(x, dict) else x if isinstance(x, list) else [])
                                          for t in texts(v)]


@pytest.fixture
def w(tmp_path):
    return World(tmp_path)


def names_the_step(text, w):
    """The one command, by the home's own copy, whole on its line."""
    return SETUP in text and (("launch.py" in text) if NT else f"~/.pitboard/bin/pitboard {SETUP}" in text)


@pytest.mark.parametrize("name", ["0.1.6.py.txt"] if NT else ["0.1.6.sh", "0.1.5.sh", "0.1.4.sh", "0.1.2.sh"])
def test_G10_4_P362_after_an_update_the_board_the_list_and_version_say_that_setup_is_still_to_run(w, name):
    assert not any(OLD in v or HAND in v for v in w.views().values()) and "status line wrapper" not in w.run("version")
    old = text_of(name, str(w.pb)).encode("utf-8")
    w.wrapper.write_bytes(old)
    for _ in range(2):                                       # as long as it holds, on each of them
        for where, said in w.views().items():
            assert said.count(OLD) == 1 and names_the_step(said, w) and HAND not in said, (where, said)
            assert "Merge it?" in said, (where, said)        # beside the asks, never in their place
    v = w.run("version")
    assert "status line wrapper: written by another version's setup\n" in v and names_the_step(v, w), v
    assert [a["title"] for a in json.loads(w.run("list", "--lane", "walk-one", "--json"))["asks"]] == ["Merge it?"]
    assert w.wrapper.read_bytes() == old                      # said, never written
    w.setup()                                                 # the step it names, and its words are gone
    assert w.wrapper.read_bytes() != old and "echo mine" in w.wrapper.read_text(encoding="utf-8")
    assert not any(OLD in v or HAND in v for v in w.views().values()) and "status line wrapper" not in w.run("version")


@pytest.mark.parametrize("which", ["this version's", "0.1.6's"])
def test_G10_4_P362_a_wrapper_changed_by_hand_is_said_as_that_and_never_as_old(w, which):
    was = w.wrapper.read_text(encoding="utf-8") if which == "this version's" else text_of(
        "0.1.6.py.txt" if NT else "0.1.6.sh", str(w.pb))
    lines = was.split("\n")
    mine = "\n".join(lines[:3] + ["# a line of my own"] + lines[3:]).encode("utf-8")
    w.wrapper.write_bytes(mine)
    said = w.run("board", "--lane", "walk-one", "--plain")
    flat = re.sub(r"\s+", " ", said)
    assert HAND in flat and "backup" in flat and OLD not in flat and names_the_step(flat, w), said
    assert not any(HAND in v or OLD in v for v in w.views().values())       # told once for this text of the file
    v = w.run("version")
    assert "status line wrapper: changed by hand (yours, left as it is)\n" in v and "another version" not in v, v
    assert w.wrapper.read_bytes() == mine
    w.wrapper.write_bytes(mine + b"# and one more\n")
    assert sum(HAND in v for v in w.views().values()) == 1    # another text: told once more


def test_G10_4_P362_nothing_is_said_where_the_persons_settings_do_not_run_the_wrapper(w):
    w.wrapper.write_bytes(text_of("0.1.6.py.txt" if NT else "0.1.6.sh", str(w.pb)).encode("utf-8"))
    w.settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    assert not any(OLD in v or HAND in v for v in w.views().values()) and "status line wrapper" not in w.run("version")


@pytest.mark.parametrize("home", ["/home/x/.pitboard", "/srv/a b/.pitboard", "C:\\Users\\a b\\.pitboard"])
@pytest.mark.parametrize("command", ["echo mine", "printf '%s' \"it's $HOME\" 2>/dev/null", ""])
@pytest.mark.parametrize("name", sorted(os.listdir(WRAPPERS)))
def test_G10_4_P362_each_released_wrapper_is_known_whatever_the_home_and_the_command(name, home, command):
    text = text_of(name, home, command or "echo COMMAND-HERE")
    if not command:                                           # the person had no status line: that version's own lines
        text = text.replace('"echo COMMAND-HERE"', '""')
        text = re.sub(r"(?m)^own=\$\(printf .*$", "own=", text)
    assert oldwrapper._called(text) == (home, command or None)
    assert oldwrapper._shape(text, home, command or None) in oldwrapper.RELEASED
    for by_hand in (text.replace("in=$(cat", "in=$(tee /dev/null") if name.endswith(".sh") else text.replace("import", "import  ", 1),
                    text + "\n"):
        assert by_hand != text and oldwrapper._shape(by_hand, home, command or None) not in oldwrapper.RELEASED


def test_G10_4_P362_the_wrapper_carries_the_sum_of_its_own_lines():
    for text in (setup.sh_wrapper_text("echo mine", "/home/x/.pitboard"), setup.windows_wrapper_text("echo mine", "C:\\x")):
        whole = oldwrapper.signed(text)
        assert whole.startswith(text) and whole.count("\n") == text.count("\n") + 1 and whole.endswith("\n")
        assert setup.wrapper_text("echo mine", "/h").split("\n")[-2].startswith(oldwrapper.SUM)
