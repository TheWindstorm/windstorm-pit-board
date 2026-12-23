"""P302 (a) (G7.1, issue 456): a leading UTF-8 byte order mark is no part of a text another program wrote.

Seen 2026-12-14 on Windows: the session start hook, given its input through a Windows PowerShell pipe that puts the mark
first, logged "error JSONDecodeError" and said nothing. Read the same day in the code: a settings.json that begins with
the mark, as Windows PowerShell's `Set-Content -Encoding UTF8` writes it, stopped setup with "could not be read as JSON
(line 1, column 1)", which was not true of its JSON.

The hooks and `status` are real processes with real pipes. What Claude Code itself does with such a settings file is not
seen here.
"""
import json
import os
import shutil

import pytest

from claude_list import taken_off_by_claude_code
from pitboard import cli, folder as F, hooks, leave as L
from pitboard import setup as S
from test_g10_3_p353_status_and_the_hooks_never_wait_for_ever_for_their_input import Call, home  # noqa: F401
from test_g10_5_p191_the_status_line_on_windows import installed, sample, world as _windows_world  # noqa: F401
from test_g18_3_uninstall import MINE, MINE_TEXT, STAND_IN, run as leaves, run_cli, world as set_up  # noqa: F401
from conftest import NO_CLAUDE_PATH, stand_in_claude

BOM = b"\xef\xbb\xbf"
PROMPT = sample()[:-1] + b',"hook_event_name":"UserPromptSubmit","prompt":"pb"}'


@pytest.fixture
def world(_windows_world):  # noqa: F811
    return _windows_world


def both_ways(home, data, *argv):  # noqa: F811
    """The command's answer to the same input closed after it, and left open after it."""
    ends = []
    for close in (True, False):
        c = Call(home, *argv).say(data)
        if close:
            c.p.stdin.close()
        ends.append(c.end())
    return ends


def test_G7_1_P302_a_hook_and_status_read_an_input_that_begins_with_a_byte_order_mark(home):  # noqa: F811
    """Closed after it, or left open; with the line end PowerShell's pipe adds. The answer is as without the mark."""
    for argv, data, word in ((("hook", "user-prompt-submit"), PROMPT, "Pick the venue"),
                             (("status",), sample(), "1 ask")):
        plain = Call(home, *argv).say(data)
        plain.p.stdin.close()
        code, out, err = plain.end()
        assert code == 0 and word in out.decode("utf-8") and err == b"", (argv, code, out, err)
        for code, out, err in both_ways(home, BOM + data + b"\r\n", *argv):
            log = (home["pb"] / "logs" / "pitboard.log").read_text(encoding="utf-8")
            assert "JSONDecodeError" not in log, log
            assert code == 0 and word in out.decode("utf-8") and err == b"", (argv, code, out, err)


def with_the_mark(path, text):
    path.write_bytes(BOM + text.encode("utf-8"))


def fresh(set_up):  # noqa: F811
    """The world before any setup, the person's settings file with the mark first."""
    home_, pb, st = set_up
    shutil.rmtree(pb)
    for n in os.listdir(st.parent):
        if ".bak-" in n:
            os.remove(st.parent / n)
    with_the_mark(st, MINE_TEXT)
    return home_, pb, st


def test_G7_1_P302_setup_reads_a_settings_file_with_the_mark_and_uninstall_puts_it_back_whole(set_up):  # noqa: F811
    home_, pb, st = fresh(set_up)
    code, out, err = run_cli("setup", "--minimal", "--apply")
    assert code == 0, out + err
    d = json.loads(st.read_text(encoding="utf-8"))                     # what setup writes begins with no mark
    assert d["model"] == "x" and L.setting_kind(d["statusLine"]["command"], S.wrapper_path(str(pb))) == "ours"
    assert S.original_from_wrapper(S.wrapper_path(str(pb))) == "echo mine"
    taken_off_by_claude_code(home_ / ".claude")
    code, out, err = leaves("--apply")
    assert code == 0, out + err
    assert st.read_bytes() == BOM + MINE_TEXT.encode("utf-8")


def test_G7_1_P302_the_mark_in_the_record_or_a_file_changed_since_hides_no_line_of_yours(set_up):  # noqa: F811
    """The file is saved by such an editor after setup too: Pit Board's entry goes and the person's own comes back,
    from the record's text, which begins with the mark. The wrapper, which holds the command too, is gone here."""
    home_, pb, st = fresh(set_up)
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    wpath = S.wrapper_path(str(pb))
    assert S.original_from_record(str(pb), str(st), wpath) == ("echo mine", True)
    with_the_mark(st, json.dumps(dict(json.loads(st.read_text(encoding="utf-8")), theme="dark")))
    assert S.read_back(str(st), wpath) is True
    assert "keep (already points at the wrapper)" in run_cli("setup", "--minimal")[1]
    said = L.own_line_said(str(pb))
    assert "is in" in said and "could not be read" not in said, said
    os.remove(wpath)
    taken_off_by_claude_code(home_ / ".claude")
    code, out, err = leaves("--apply")
    assert json.loads(st.read_text(encoding="utf-8")) == dict(MINE, theme="dark"), out + err


def test_G7_1_P302_the_mark_hides_no_wrapper_of_pit_boards_own(tmp_path):
    """P371's guard: a text kept as the one from before setup that runs Pit Board's own wrapper is known as that."""
    wpath = str(tmp_path / ".pitboard" / L.wrapper_name())
    text = json.dumps({"statusLine": {"type": "command", "command": L._shell(wpath) if os.name != "nt" else wpath}})
    assert L._names_wrapper(text, wpath) is L._names_wrapper("\ufeff" + text, wpath)


def test_G7_1_P302_the_update_switch_is_read_in_a_file_with_the_mark(tmp_path):
    from pitboard import newer, updates
    p = tmp_path / "settings.json"
    with_the_mark(p, '{"extraKnownMarketplaces": {"thewindstorm": {"autoUpdate": true}}}')
    assert updates._object(str(p)) == newer._json(str(p)) == L.read_object(str(p))


@pytest.mark.skipif(os.name == "nt", reason="setup for one folder is refused on Windows by design")
@pytest.mark.parametrize("text", ['{"model": "y"}\n', "", "\r\n"], ids=["an object", "nothing", "an empty line"])
def test_G7_1_P302_setup_for_one_folder_reads_it_and_its_undo_puts_it_back_whole(
        set_up, tmp_path, monkeypatch, text):  # noqa: F811
    home_, pb, st = set_up
    lane = tmp_path / "work" / "lane"
    (lane / ".claude").mkdir(parents=True)
    ls = lane / ".claude" / "settings.local.json"
    with_the_mark(ls, text)
    (tmp_path / "bin").mkdir()
    # this stand-in for Claude Code reads the file with the mark: whether Claude Code does is not seen
    stand_in_claude(tmp_path / "bin", STAND_IN.replace("open(ls)", 'open(ls, encoding="utf-8-sig")'))
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    code, out, err = run_cli("setup", "--folder", str(lane), "--apply")
    assert code == 0, out + err
    code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 0 and ls.read_bytes() == BOM + text.encode("utf-8"), out + err
