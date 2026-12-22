"""P305 (G7.7): when an ask's words come on standard input and the check line is not the one Pit Board printed, the
words name the cause that changed it, and never a cause that was not it.

Seen 2026-12-15 on a Windows 10 test machine of ours: a .ps1 file saved as UTF-8 without a BOM held the printed form.
Windows PowerShell 5.1 reads such a file in the Windows code page, so the check line was already changed before the
pipe, with $OutputEncoding set; Pit Board said "set $OutputEncoding first", a step that changes nothing there.

Four answers, told apart by what came:
- "??": the pipe's encoding was ASCII (Windows PowerShell 5.1's default $OutputEncoding): set $OutputEncoding.
- the Windows code page's reading of the check's UTF-8 bytes: a script or file without a BOM: save it with a BOM.
- any other change: both possible causes, neither said as the one.
- no check line at all: said as that, with no encoding step.
Bytes that are not UTF-8 come only from the pipe's own encoding, and keep the $OutputEncoding step.
"""
import io
import json
import os
import subprocess
import sys
import types

import pytest

from pitboard import cli, leave

ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
KEY = "api"
CHECK = leave.WORDS_CHECK
CODE_PAGE_1252 = CHECK.encode("utf-8").decode("cp1252")         # 'Ã©âœ“', as seen
SET_FIRST = "set $OutputEncoding first"
CHANGED_BEFORE = "your words were changed before PowerShell sent them"
WITH_BOM = "save that file as UTF-8 with BOM"
NO_CHECK = "no check line came first"


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "UTC")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("PITBOARD_LANE", raising=False)
    monkeypatch.delenv("PITBOARD_WORDS_WHOLE", raising=False)
    return tmp_path


def windows(monkeypatch):
    """Windows, for Pit Board's one check of it: standard input then needs the check line."""
    monkeypatch.setattr(leave, "_windows", lambda: True)


def run(*argv, stdin=b"", monkeypatch=None):
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(cli, "_stdin_bytes", lambda: stdin)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin)))
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def asks(monkeypatch):
    code, out, _ = run("list", "--all", "--lane", KEY, "--json", monkeypatch=monkeypatch)
    return json.loads(out)["asks"] if code == 0 else []


def add(first, monkeypatch, nl="\n", lead=b""):
    data = lead + ((first + nl if first is not None else "") + "title: x" + nl + "suggested: y" + nl).encode("utf-8")
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=data, monkeypatch=monkeypatch)
    return code, " ".join((out + err).split()), out + err


def test_G7_7_P305_question_marks_name_output_encoding_alone(pb, monkeypatch):
    code, said, raw = add("check: ??", monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], said
    assert SET_FIRST in said and leave.PS_ENCODING in raw.split("\n"), said
    assert "BOM" not in said, said


@pytest.mark.parametrize("pages", [["cp1252"], ["cp1251", "cp1252"]], ids=["cp1252", "the system's own code page"])
def test_G7_7_P305_the_code_page_reading_names_the_file_without_a_bom_and_never_output_encoding(pb, monkeypatch,
                                                                                                 pages):
    monkeypatch.setattr(cli, "_code_pages", lambda: list(pages))
    came = CHECK.encode("utf-8").decode(pages[0])
    code, said, raw = add("check: " + came, monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], said
    assert CHANGED_BEFORE in said and WITH_BOM in said.replace("Save", "save") and repr(came) in said, said
    assert "$OutputEncoding" not in said and leave.PS_ENCODING not in raw.split("\n"), said


def test_G7_7_P305_the_code_page_seen_is_cp1252s_reading_of_the_check(pb, monkeypatch):
    assert CODE_PAGE_1252 == "\u00c3\u00a9\u00e2\u0153\u201c"
    code, said, _ = add("check: " + CODE_PAGE_1252, monkeypatch)
    assert code != 0 and CHANGED_BEFORE in said and "$OutputEncoding" not in said, said


@pytest.mark.parametrize("came", ["e", "\u00e9", "\u00e9\u2713\u2713", "??\u2713"])
def test_G7_7_P305_any_other_change_gives_both_causes_and_asserts_neither(pb, monkeypatch, came):
    code, said, raw = add("check: " + came, monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], said
    assert CHANGED_BEFORE in said and repr(came) in said, said
    assert leave.PS_ENCODING in raw.split("\n") and "UTF-8 with BOM" in said, said
    assert SET_FIRST not in said, said


def test_G7_7_P305_no_check_line_is_said_as_that_with_no_encoding_step(pb, monkeypatch):
    windows(monkeypatch)
    code, said, raw = add(None, monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], said
    assert NO_CHECK in said and leave.WORDS_CHECK_LINE in said, said
    assert "$OutputEncoding" not in said and "BOM" not in said and "pipe changed" not in said, said


@pytest.mark.parametrize("nl,lead,what", [("\n", b"\xef\xbb\xbf", "one BOM at the start: dropped, the check is read"),
                                          ("\r\n", b"", "CR LF: the CR dropped, the check is read"),
                                          ("\r\n", b"\xef\xbb\xbf", "both")])
def test_G7_7_P305_a_check_line_behind_one_bom_or_with_cr_is_the_check_line(pb, monkeypatch, nl, lead, what):
    windows(monkeypatch)
    code, said, _ = add(leave.WORDS_CHECK_LINE, monkeypatch, nl=nl, lead=lead)
    assert code == 0 and [(a["title"], a["suggested"]) for a in asks(monkeypatch)] == [("x", "y")], (what, said)


def test_G7_7_P305_a_bom_left_inside_the_words_is_named_and_never_said_as_no_check_line(pb, monkeypatch):
    windows(monkeypatch)
    code, said, _ = add("\ufeff" + leave.WORDS_CHECK_LINE, monkeypatch, lead=b"\xef\xbb\xbf")   # two: one is dropped
    assert code != 0 and asks(monkeypatch) == [], said
    assert "byte order mark" in said and "line 1" in said, said
    assert NO_CHECK not in said and "$OutputEncoding" not in said, said


def test_G7_7_P305_bytes_that_are_not_utf8_keep_the_output_encoding_step(pb, monkeypatch):
    windows(monkeypatch)
    data = b"check: \xe9\n" + b"title: x\nsuggested: y\n"
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=data, monkeypatch=monkeypatch)
    said = " ".join((out + err).split())
    assert code != 0 and asks(monkeypatch) == [] and SET_FIRST in said and "not UTF-8" in said, said


def pages_on_a_windows_whose_getacp_gives(monkeypatch, acp):
    """cli._code_pages() itself, on a stand-in Windows: ctypes is a stand-in whose GetACP gives acp (or raises it), and
    os.name is "nt" for that one call only."""
    def get_acp():
        if isinstance(acp, Exception):
            raise acp
        return acp
    kernel32 = types.SimpleNamespace(GetACP=get_acp)
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "ctypes", types.SimpleNamespace(windll=types.SimpleNamespace(kernel32=kernel32)))
        m.setattr(os, "name", "nt")
        return cli._code_pages()


def test_G7_7_P305_a_system_code_page_other_than_cp1252_is_read_from_getacp_and_its_reading_names_the_bom(pb,
                                                                                                         monkeypatch):
    pages = pages_on_a_windows_whose_getacp_gives(monkeypatch, 1251)
    assert pages == ["cp1251", "cp1252"], pages
    came = CHECK.encode("utf-8").decode("cp1251")                   # a script without a BOM, read in cp1251
    assert came != CODE_PAGE_1252, came
    monkeypatch.setattr(cli, "_code_pages", lambda: ["cp1252"])     # without the system's page: not told apart
    code, said, _ = add("check: " + came, monkeypatch)
    assert code != 0 and SET_FIRST not in said and "Two things change them" in said, said
    monkeypatch.setattr(cli, "_code_pages", lambda: list(pages))    # with it: the BOM, and never $OutputEncoding
    code, said, raw = add("check: " + came, monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], said
    assert CHANGED_BEFORE in said and WITH_BOM in said.replace("Save", "save") and repr(came) in said, said
    assert "$OutputEncoding" not in said and leave.PS_ENCODING not in raw.split("\n"), said


def test_G7_7_P305_a_getacp_that_fails_leaves_cp1252_alone(monkeypatch):
    assert pages_on_a_windows_whose_getacp_gives(monkeypatch, OSError("not read")) == ["cp1252"]


def test_G7_7_P305_the_code_pages_are_the_systems_own_then_cp1252():
    pages = cli._code_pages()
    assert pages[-1] == "cp1252" and all(p.startswith("cp") for p in pages), pages
    if ON_WINDOWS:
        import ctypes
        assert pages[0] == "cp%d" % ctypes.windll.kernel32.GetACP(), pages


def ps_env(pb):
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", NO_COLOR="1",
               PITBOARD_WORDS_WHOLE="")                     # PowerShell's road: no sh launcher before Python
    env.pop("PITBOARD_LANE", None)
    return env


def stored(env):
    r = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "pitboard", "launch.py"), "list", "--all", "--lane", KEY, "--json"], capture_output=True,
        text=True, encoding="utf-8", env=dict(env, PITBOARD_WORDS_WHOLE="1"), timeout=120)
    return json.loads(r.stdout or '{"asks": []}')["asks"]


@pytest.mark.skipif(not (ON_WINDOWS and os.path.isfile(PS51)), reason="Windows PowerShell 5.1: the Windows leg")
@pytest.mark.parametrize("bom", [False, True], ids=["saved without a BOM", "saved with a BOM"])
def test_G7_7_P305_on_windows_a_script_without_a_bom_gets_the_bom_words_and_with_one_is_recorded(pb, bom):
    """The printed form, saved as a .ps1 file and run by Windows PowerShell 5.1's -File, as a person's script runs."""
    env = ps_env(pb)
    form = leave.ps_words(leave.ps_pitboard(str(pb / "pb")), ["add", "--lane", KEY],
                          [("title", "x"), ("suggested", "y")])
    path = pb / ("bom.ps1" if bom else "nobom.ps1")
    path.write_bytes((b"\xef\xbb\xbf" if bom else b"") + (form + "\nexit $LASTEXITCODE").replace(
        "\n", "\r\n").encode("utf-8"))
    r = subprocess.run([PS51, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
    said = " ".join((r.stdout + r.stderr).split())
    if bom:
        assert r.returncode == 0 and [(a["title"], a["suggested"]) for a in stored(env)] == [("x", "y")], said
    else:
        assert r.returncode != 0 and stored(env) == [], said
        assert CHANGED_BEFORE in said and "$OutputEncoding" not in said, said
