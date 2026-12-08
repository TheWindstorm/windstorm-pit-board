"""P179 (G6.3): a command that has recorded something never reports a bare failure afterwards.

Seen 2026-12-03 on a real Windows machine: `pitboard add` appended the ask's line to the lane's log, then a later step
failed (the state file's write), and it said only "pitboard: unexpected error: ..." and exited 1. The ask was on the
board; an agent that read the exit would ask again, or tell its person that nothing was recorded.

Now whatever fails after the write is said with what was recorded, its ID and lane, and the run exits 0, so it is
never recorded twice. Planted here: the state file's write failing as it did there, a later step of the command
failing, and the command's own line that cannot be printed.
"""
import io
import json

import pytest

from pitboard import cli
from pitboard import store as s


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


ADD = ["add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes"]


def run(argv, stdout=None):
    out, err = stdout or io.StringIO(), io.StringIO()
    code = cli.main(argv, stdout=out, stderr=err)
    return code, (out.getvalue() if isinstance(out, io.StringIO) else ""), err.getvalue()


def asked():
    with open(s.log_path("api"), encoding="utf-8") as f:
        return [json.loads(ln) for ln in f.read().split("\n") if ln and json.loads(ln)["type"] == "asked"]


def _no_fchmod(*a, **k):
    raise AttributeError("module 'os' has no attribute 'fchmod'")


def test_G6_3_P179_a_state_file_that_cannot_be_written_after_the_ask_is_said_with_the_ask(monkeypatch):
    monkeypatch.setattr(s, "write_json_atomic", _no_fchmod)
    code, out, err = run(ADD)
    assert code == 0
    assert out.startswith("A1 recorded in lane api")
    assert err == ("pitboard: A1 recorded in lane api; then writing the lane's state file failed: AttributeError. "
                   "It is on the board: do not record it a second time.\n")
    assert "unexpected error" not in out + err
    assert [e["ask"] for e in asked()] == ["A1"]


def test_G6_3_P179_a_step_of_the_command_after_the_write_is_said_with_the_ask(monkeypatch):
    def broken(*a, **k):
        raise KeyError("flag")

    monkeypatch.setattr(cli, "_unsaid_lines", broken)        # the lines add prints after the ask, from the state
    code, out, err = run(ADD)
    assert code == 0
    assert err == ("pitboard: A1 recorded in lane api; then the step after it failed: KeyError. "
                   "It is on the board: do not record it a second time.\n")
    assert [e["ask"] for e in asked()] == ["A1"]


def test_G6_3_P179_a_line_that_cannot_be_printed_is_said_with_the_ask():
    class Cp1252Pipe(io.StringIO):
        def write(self, text):
            text.encode("cp1252")                    # raises UnicodeEncodeError on a character cp1252 does not have
            return super().write(text)

    code, out, err = run(ADD[:4] + ["Ship it → 東京 ✓", "--suggested", "yes"], stdout=Cp1252Pipe())
    assert code == 0
    assert err == ("pitboard: A1 recorded in lane api; then printing its line failed: UnicodeEncodeError. "
                   "It is on the board: do not record it a second time.\n")
    assert [e["ask"] for e in asked()] == ["A1"]


def test_G6_3_P179_an_answer_whose_state_file_cannot_be_written_is_said_with_the_ask(monkeypatch):
    assert run(ADD)[0] == 0
    monkeypatch.setattr(s, "write_json_atomic", _no_fchmod)
    code, out, err = run(["ok", "A1", "--lane", "api"])
    assert code == 0
    assert err.startswith("pitboard: A1 recorded in lane api; then writing the lane's state file failed: AttributeError.")
    with open(s.log_path("api"), encoding="utf-8") as f:
        assert [json.loads(ln)["type"] for ln in f.read().split("\n") if ln] == ["asked", "answered"]


def test_G6_3_P179_a_state_that_cannot_be_worked_out_after_the_ask_is_said_with_the_ask(monkeypatch):
    def broken(*a, **k):
        raise KeyError("flag")

    monkeypatch.setattr(s, "_state", broken)
    code, out, err = run(ADD)
    assert code == 0 and out.startswith("A1 recorded in lane api")
    assert err == ("pitboard: A1 recorded in lane api; then working out the lane's state failed: KeyError. "
                   "It is on the board: do not record it a second time.\n")
    assert [e["ask"] for e in asked()] == ["A1"]


def test_G6_3_P179_a_failure_before_anything_is_written_is_still_an_unexpected_error(monkeypatch):
    def broken(*a, **k):
        raise AttributeError("nothing written")

    monkeypatch.setattr(s, "_write_lines", broken)
    code, out, err = run(ADD)
    assert code == 1 and err.startswith("pitboard: unexpected error: AttributeError")
    assert "recorded" not in err
