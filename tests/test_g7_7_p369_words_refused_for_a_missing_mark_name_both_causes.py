"""P369 (G7.7): an ask's words refused because the sh launcher's mark is missing: both causes named, both forms given.

Seen 2026-12-22 on a Windows 11 laptop of ours, in Git Bash: a session opened under 0.1.5 and left open over an update
runs 0.1.5's own bin/pitboard, which starts the new code and gives no mark. `pitboard add --title ...` there was
refused, nothing recorded, with "on Windows, outside Git Bash", which was not so, and with PowerShell's form alone.
Pit Board sees only that the mark is missing, so the words name both causes and say which form is for which shell;
MSYSTEM picks the order and never the sentence, because a PowerShell started from Git Bash inherits it.

The Git Bash form is taken from the printed refusal and run as printed: by sh on every system, and on Windows by the
real Git Bash under 0.1.4's and 0.1.5's kept launchers.
"""
import json
import os
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, claude_code_shell
from pitboard import __version__, cli, leave

ON_WINDOWS = sys.platform == "win32"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDS = ['say "hi" for $HOME and `date`', "it's C:\\new\\ \u2014 caf\u00e9 \u2713", "PITBOARD", "/login !! 100% *"]


def git_bash_form(said):
    """The Git Bash form of a refusal, as printed: from the line after its name to the here-document's end."""
    lines = said.replace("\r\n", "\n").split("\n")
    start = lines.index("In Git Bash:") + 1
    return "\n".join(lines[start:lines.index("PITBOARD", start) + 1]) + "\n"


def refusal(monkeypatch, tmp_path, *words):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setattr(leave, "_windows", lambda: True)
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: "& 'python.exe' -I 'launch.py'")
    args = cli.parser().parse_args(["add", "--lane", "api", *words])
    with pytest.raises(cli.Fail) as e:
        cli.take_words(args, True, False)
    return str(e.value)


@pytest.mark.parametrize("msystem", [None, "MINGW64"])
def test_G7_7_P369_the_refusal_names_both_causes_and_msystem_picks_only_the_order(tmp_path, monkeypatch, msystem):
    monkeypatch.delenv("MSYSTEM", raising=False)
    plain = refusal(monkeypatch, tmp_path, "--title", "x", "--suggested", "y")
    if msystem:
        monkeypatch.setenv("MSYSTEM", msystem)
    said = refusal(monkeypatch, tmp_path, "--title", "x", "--suggested", "y")
    flat = " ".join(said.split())
    assert "Either this is PowerShell" in flat and "this session was opened before Pit Board was updated" in flat, said
    assert "outside Git Bash" not in flat and "nothing was recorded" in flat and "a new session ends that" in flat, said
    first, second = said.index("In Git Bash:"), said.index("In PowerShell:")
    assert (first < second) is bool(msystem), said
    assert said[:min(first, second)] == plain[:min(plain.index("In Git Bash:"), plain.index("In PowerShell:"))]
    assert sorted(said.split("\n")) == sorted(plain.split("\n"))            # the same lines, in another order


def test_G7_7_P369_msystem_is_read_as_the_launcher_was_handed_it(tmp_path, monkeypatch):
    """The launcher drops every name that is not on its list (P56), MSYSTEM too: it is read in what was kept aside."""
    monkeypatch.delenv("MSYSTEM", raising=False)
    monkeypatch.setattr(sys.modules["__main__"], "HANDED", {"MSYSTEM": "MINGW64"}, raising=False)
    said = refusal(monkeypatch, tmp_path, "--title", "x", "--suggested", "y")
    assert said.index("In Git Bash:") < said.index("In PowerShell:"), said


@pytest.mark.parametrize("word", WORDS)
def test_G7_7_P369_the_git_bash_form_run_as_printed_brings_the_words_whole(tmp_path, monkeypatch, word):
    said = refusal(monkeypatch, tmp_path, "--title", word, "--suggested", word, "--stops-nothing")
    home = str(tmp_path / "pb")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
    env.update(PITBOARD_HOME=home, PITBOARD_WORDS_WHOLE="", PYTHONIOENCODING="utf-8")
    r = subprocess.run([claude_code_shell("sh"), "-s"], input=git_bash_form(said).encode("utf-8"), env=env,
                       capture_output=True, timeout=120, cwd=str(tmp_path))
    assert r.returncode == 0, (said, r.stdout, r.stderr)
    got = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "list", "--lane", "api",
                          "--json"], env=env, capture_output=True, encoding="utf-8", timeout=120)
    ask, = json.loads(got.stdout)["asks"]
    assert (ask["title"], ask["suggested"]) == (word, word)


def test_G7_7_P369_a_line_of_the_words_never_ends_the_form_early(tmp_path, monkeypatch):
    """What follows such a line would be run as a command: a line break in the words is a space in both forms."""
    said = refusal(monkeypatch, tmp_path, "--title", "t", "--suggested", "y", "--detail", "a\nPITBOARD\n'@\necho ran")
    lines = said.split("\n")
    assert "echo ran" not in lines and lines.count("PITBOARD") == 1 and "'@" not in lines, said
    assert lines.count("detail: a PITBOARD '@ echo ran") == 2, said
    assert "A line break in your words is a space there." in " ".join(said.split()), said


@pytest.mark.skipif(not ON_WINDOWS, reason="the mark is asked for on Windows only: the Windows leg")
@pytest.mark.parametrize("version", ["0.1.4", "0.1.5"])
def test_G7_7_P369_under_a_starter_with_no_mark_the_printed_git_bash_form_records_the_ask(tmp_path, version):
    home = tmp_path / "home"
    folder = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / version / "pitboard"
    folder.mkdir(parents=True)
    with open(os.path.join(ROOT, "tests", "fixtures", "releases", version, "launch.py"), "rb") as f:
        (folder / "launch.py").write_bytes(f.read())
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": ROOT, "version": __version__}]}}),
        encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE", "TMUX"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PATH=NO_CLAUDE_PATH, PITBOARD_LANE="api", COLUMNS="200",
               PYTHONIOENCODING="utf-8", PITBOARD_WORDS_WHOLE="")              # that starter gives no mark

    def run(*words):
        return subprocess.run([sys.executable, str(folder / "launch.py"), *words], env=env, capture_output=True,
                              encoding="utf-8", timeout=120, cwd=str(tmp_path))
    r = run("add", "--title", WORDS[0], "--suggested", WORDS[1], "--stops-nothing")
    said = r.stdout + r.stderr
    assert r.returncode == 2 and "opened before Pit Board was updated" in " ".join(said.split()), said
    assert json.loads(run("list", "--json").stdout)["asks"] == []
    done = subprocess.run([claude_code_shell("sh"), "-s"], input=git_bash_form(said).encode("utf-8"), env=env,
                          capture_output=True, timeout=120, cwd=str(tmp_path))
    assert done.returncode == 0, (said, done.stdout, done.stderr)
    assert [a["suggested"] for a in json.loads(run("list", "--json").stdout)["asks"]] == [WORDS[1]]
