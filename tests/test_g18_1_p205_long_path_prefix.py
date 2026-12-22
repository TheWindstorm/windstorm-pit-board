"""P205 (G18.1), with a stand-in: setup's os.readlink gives every absolute target in Windows' long-path form, and setup
is told it runs on Windows. This holds the cure's logic on every system and claims no Windows proof; that proof is
read on the Windows leg, by name: P144's own tests and this file's pass there at the cured head (their Windows red:
CI at 69f8dcc, job 145756702842).

Seen there: where the account's settings file is a link into a folder that another home is set up for, os.readlink
gave the link's target as \\\\?\\C:\\..., and setup's stop named that form to the person; where the folder's .claude
was itself a link, the recorded-folder lookup compared the prefixed form with the recorded one, never matched, and
the stop named the folder holding the link's target, not the folder the person set up, in its words and in the
uninstall --folder step it hands. The cure drops the prefix from the link's target on Windows only (on other systems
a target starting \\\\?\\ is a real relative name).

Without the cure this stand-in fails with another face than Windows': on Linux a prefixed target is joined as a
relative name that is not there, so setup does not stop at all. Each red is read by name.

The step's folder is read the way the shell the step is written for reads it, never by rebuilding the product's own
form: today that is a POSIX shell's (shlex.split), the form the step is printed in on every system. When P200's cure
gives Windows its own form of the step, this parse follows it: the Windows form's own reading, on Windows.

The second road takes the step as printed, in the shell it is written for: on Windows, Git Bash, found as Claude Code
finds it (winline.git_bash). The made world's PATH holds no Python on Windows (its system folder is built from
/usr/bin and /bin), where a person's holds one as the README needs; so on Windows only, the step's PATH gains the
running Python's own folder, and the job's log lists the python names in it (a warning, never an assert). The step's
exit and its work are asserted before the check that no other folder's settings changed is counted."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import warnings

import pytest

from pitboard import folder as F
from pitboard import leave as L
from pitboard import setup as S
from pitboard import winline as W
from test_g18_1_p144_a_settings_file_that_is_a_link import LOCAL, a_folder_of, everything, link, run, world  # noqa: F401
from conftest import make_link

PREFIX = "\\\\?\\"


class _WindowsLinks:
    """setup's `os`, with readlink answering as Windows does for an absolute target."""

    def __getattr__(self, name):
        return getattr(os, name)

    @staticmethod
    def readlink(path, *a, **k):
        got = os.readlink(path, *a, **k)
        return got if not os.path.isabs(got) or got.startswith(PREFIX) else PREFIX + got


@pytest.fixture
def windows_links(monkeypatch):
    monkeypatch.setattr(S, "os", _WindowsLinks())
    monkeypatch.setattr(S, "_WINDOWS", True, raising=False)


def settings_files(top):
    """Every settings file under the made home, by its path, with its bytes."""
    return {k: v for k, v in everything(top).items() if os.path.basename(k).startswith("settings")}


ROADS = ["into another home, absolute", "into another home, relative", "into another home, a chain of two",
         "its .claude a link"]


@pytest.mark.parametrize("road", ROADS)
def test_G18_1_P205_a_link_read_with_the_long_path_prefix_names_the_folder_as_the_person_set_it_up(
        world, windows_links, road, monkeypatch):
    home = world
    if road == "its .claude a link":               # the second road: the folder named would be dots/, not work/lane
        lane, real = home / "work" / "lane", home / "dots" / "lane-claude"
        lane.mkdir(parents=True)
        real.mkdir()
        (real / "settings.local.json").write_text(LOCAL)
        make_link(str(real), str(lane / ".claude"))
        with monkeypatch.context() as m:
            m.setenv("PITBOARD_HOME", str(home / "y-pb"))
            code, said = run("setup", "--folder", str(lane), "--apply")
            assert code == 0 and (real / F.RECORD).is_file(), said
        ls = lane / ".claude" / "settings.local.json"
        make_link(str(ls), str(home / ".claude" / "settings.json"))
    else:
        lane, ls = a_folder_of(home, str(home / "y-pb"), monkeypatch)
        link(home / ".claude" / "settings.json", ls, {"into another home, absolute": "absolute",
                                                      "into another home, relative": "relative"}.get(road, "chain"))
    monkeypatch.setenv("PITBOARD_HOME", str(home / "x-pb"))
    before = settings_files(home)
    code, said = run("setup", "--minimal", "--apply")
    folder = os.path.realpath(str(lane))
    assert code == 6 and "Nothing changed." in said, said
    assert "\\\\?\\" not in said and "?\\" not in said, said                  # no form the person never typed
    assert f"  the folder: {L._short(folder)}\n" in said, said
    # the step in the person's numbered line, the one handed whole (the stop's own block may cut a long line short),
    # read as the shell it is written for reads it (a POSIX shell)
    line = [ln.strip() for ln in said.splitlines() if " uninstall --folder " in ln][-1]
    words = shlex.split(line)
    at = words.index("--folder")
    assert words[at - 1] == "uninstall" and words[at + 1:] == [folder, "--apply"], (words, said)
    assert settings_files(home) == before, "setup wrote before it stopped"
    if road != "its .claude a link":
        return
    # the step it hands, taken as printed: the plugin goes off where the person set it up, and nowhere else
    # in the shell it is written for: on Windows that is Git Bash, found as Claude Code finds it (a bare bash there
    # can be WSL's launcher, a different system: seen at 0d38e10, "no installed distributions", nothing run)
    sh = W.git_bash() if sys.platform == "win32" else shutil.which("bash")
    assert sh, "no Git Bash (on Windows) or bash to take the step in: the step cannot be read as taken"
    env = dict(os.environ)
    if sys.platform == "win32":
        # the made world's PATH holds no Python on Windows (NO_CLAUDE_PATH's system folder is built from /usr/bin and
        # /bin, which Windows has not; seen at c56b73e: "exec: python: not found", exit 127). A person's PATH holds
        # one, as the README needs: here the running Python's own folder, added for this step only. Which name the
        # launcher's probe took is listed, not asserted (P184's ground).
        py_dir = os.path.dirname(sys.executable)
        env["PATH"] = env.get("PATH", "") + os.pathsep + py_dir
        names = sorted(n for n in os.listdir(py_dir) if n.lower().startswith("python") and n.lower().endswith(".exe"))
        warnings.warn(f"P205's step: PATH gains the running Python's folder {py_dir}, holding {names}"
                      f" (python3.exe there: {'python3.exe' in [n.lower() for n in names]})")
    r = subprocess.run([sh, "-c", line], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60, cwd=str(home))
    out = r.stdout + r.stderr
    # the step did its work first: a step that changed nothing never lets the check below pass on its own
    assert r.returncode == 0 and not (real / F.RECORD).exists(), out
    assert (real / "settings.local.json").read_text() == LOCAL, out              # the person's own keys, as they were
    after = settings_files(home)
    elsewhere = {k for k in set(before) | set(after) if before.get(k) != after.get(k)
                 and not os.path.realpath(os.path.join(str(home), k)).startswith(str(real) + os.sep)}
    assert not elsewhere, f"LOSES: another folder's settings changed: {sorted(elsewhere)}\n{out}"
    assert L._short(folder) in out or folder in out, out                         # the step names the folder truly


@pytest.mark.parametrize("given, read", [
    ("\\\\?\\C:\\Users\\me\\dots\\lane", "C:\\Users\\me\\dots\\lane"),
    ("\\\\?\\UNC\\server\\share\\dots", "\\\\server\\share\\dots"),
    ("C:\\Users\\me\\dots", "C:\\Users\\me\\dots"),
    ("..\\dots\\lane", "..\\dots\\lane"),
], ids=["a drive path", "a share path", "no prefix", "a relative name"])
def test_G18_1_P205_the_prefix_is_dropped_on_windows_and_a_name_is_left_as_it_is_elsewhere(given, read, monkeypatch):
    monkeypatch.setattr(S, "_WINDOWS", True, raising=False)
    assert S._unprefixed(given) == read
    monkeypatch.setattr(S, "_WINDOWS", False, raising=False)
    assert S._unprefixed(given) == given                    # on other systems \\?\ starts a real relative name
