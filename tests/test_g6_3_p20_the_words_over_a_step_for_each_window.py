"""P419 (G6.3): the words over the person's step say how many lines there are to type.

Read 2026-12-23 in what Pit Board prints on Windows: a step is said there for each window, one line under each window's
name, and the words over it still said "the numbered line below" and "the command below". Only the names told the person
which of the lines is theirs. Where a step is said once, as on Linux and macOS, the words are what they were.
"""
import io
import json

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from told import WINDOWS, head_faults, told
from pitboard import cli, folder, leave

ONE = ("numbered line below", "the command below", "the line below,", "with this line")


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({"model": "x"}) + "\n")
    listed_for_the_account(tmp_path / ".claude")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in ("PITBOARD_HOME", "CLAUDE_CODE_SESSION_ID", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def windows_steps(monkeypatch):
    """Every step handed to the person in each window's own form, as on Windows (there: its own)."""
    monkeypatch.setattr(leave, "person_step", lambda posix, cmds, clear=None: leave.Steps(cmds, clear))


def setup(*more):
    out = io.StringIO()
    assert cli.main(["setup", "--minimal", *more], stdout=out, stderr=out) == 0, out.getvalue()
    return out.getvalue()


def faults(text, what):
    lines = text.rstrip("\n").split("\n")
    at = next(i for i, ln in enumerate(lines) if ln.startswith("tell the person 1 of "))
    block = " ".join(ln.strip() for ln in lines[at - 1:])
    out = head_faults(lines[at:], lines[at - 1])
    if not any(ln.strip() in WINDOWS for ln in lines[at:]):
        out.append("the world meant: no step for each window in the block")
    return [f"{what}: {f}: {block}" for f in out + [f"it says {w!r}" for w in ONE if w in block]]


def test_G6_3_P419_over_a_step_for_each_window_the_words_never_call_it_one_line(home, monkeypatch):
    windows_steps(monkeypatch)
    said = [("setup --apply", setup("--apply"))]
    for what, text in (("the way back for a folder", folder._way_back(str(home / "work"), str(home / ".pitboard"))),
                       ("the read-only mark", leave.clear_it(str(home / "a file")) + ".\n"
                        + leave.clear_line(str(home / "a file")))):
        said.append((what, "\n".join(leave.tell_block([text]))))
    found = [f for what, text in said for f in faults(text, what)]
    eyes = leave.tell_block([folder._way_back(str(home / "work"), str(home / ".pitboard"))], here=True)
    found += [f"at the person's own terminal: {f}" for f in head_faults(eyes[1:], eyes[0])]
    assert not found, "\n".join(found)
    assert "type the one for yours. It takes Pit Board off your account and keeps your asks." in " ".join(
        told(said[0][1])[0][-1].split())


def test_G6_3_P419_over_a_step_said_once_the_words_are_as_they_were():
    """Asked with steps that are the same in every window, and with none: the block's count and "the command below"."""
    step = leave.Steps([["claude", "plugin", "list"]])
    text = leave.way_back(step, "it takes Pit Board off.")
    assert text == "The way back is the command below: it takes Pit Board off.\nclaude plugin list"
    assert leave.tell_block([text])[0] == "Give the person the numbered line below whole, word for word, numbers included:"
    assert leave.tell_block(["a", "b"])[0] == \
        "Give the person the 2 numbered lines below whole, word for word, numbers included:"
    assert leave.tell_block(["a", "b"], here=True)[0] == "Read the 2 numbered lines below before anything changes:"
