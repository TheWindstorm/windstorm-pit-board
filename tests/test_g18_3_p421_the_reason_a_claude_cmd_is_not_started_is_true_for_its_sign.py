"""P421 (G18.3): where Pit Board does not start Claude Code's .cmd or .bat because of a sign in its path (P290), the
reason it gives is true for that sign.

Seen 2026-12-23 on Windows 11, with a small program named claude.cmd in a folder that held one sign at a time, started
as Python starts it (a path with no space is not quoted). It did not run with & ^ ; , = ( a no-break space, an
ideographic space and the control character 0085. It ran with an en dash, an em dash, a right single quote, the
control characters 007F and 009B, an emoji, a fullwidth ampersand, and + # @ [ { $ ! and a backtick; yet Pit Board
said of each that Command Prompt reads it as part of a command. Now it says so only of the first; of any other it says
that the sign is not among those it knows to be safe there. What is started and what is refused is as it was (P290;
P423 is about that).
"""
import os

import pytest

from pitboard import leave

READ = ["&", "^", ";", ",", "=", "(", "\u00a0", "\u3000", "\u0085"]
RAN = ["\u2013", "\u2014", "\u2019", "\x7f", "\x9b", "\U0001f600", "\uff06", *"+#@[{$!`"]
NOTHING_SEEN = [*")]}|<>\"*?", "\u00a9", "\u200d"]                     # no word of what Command Prompt does with these
NAMED = {"\u00a0": "U+00A0 (a no-break space)", "\u3000": "U+3000 (an ideographic space)", "\u0085": "U+0085",
         "\x7f": "U+007F", "\x9b": "U+009B", "\u200d": "U+200D"}     # none of these can be seen
IS_READ = "which Command Prompt reads as part of a command"
NOT_KNOWN = "not among the signs Pit Board knows to be safe there"
RULE = "Pit Board starts such a file only from a path made of signs it knows to be safe there"
ARGS = ["plugin", "uninstall", "x@y", "--scope", "user"]


def exe(sign, ext=".cmd"):
    return f"C:\\Users\\a{sign}b\\npm\\claude{ext}"


def said(sign):
    """Both sentences for a program in such a path, the sentence's own words alone (its path taken out)."""
    signs = leave.cmd_reads(exe(sign), ARGS, windows=True)
    return [leave.not_run_text(exe(sign), signs).replace(exe(sign), "PATH"), leave.no_sign_line(signs)]


@pytest.mark.parametrize("sign", READ + RAN + NOTHING_SEEN, ids=lambda s: f"U+{ord(s):04X}")
def test_G18_3_P421_the_reason_is_true_for_the_sign_and_names_it(sign):
    for text in said(sign):
        assert (IS_READ in text) == (sign in READ) and (NOT_KNOWN in text) == (sign not in READ), text
        assert f"its path holds {NAMED.get(sign, sign)}" in text and text.isprintable(), text
    assert RULE in said(sign)[0], said(sign)[0]


def test_G18_3_P421_two_kinds_in_one_path_are_both_said_each_truly():
    for text in said("\u2013&+;"):
        assert f"its path holds & ;, {IS_READ}" in text, text
        assert f"its path holds \u2013 +, which is {NOT_KNOWN}" in text, text
    for text in said("%x%"):                                  # a pair of % alone: what it was, and no word of a sign
        assert "two or more %" in text and "its path holds" not in text and RULE not in text, text
    for text in said("%\u2013%&"):
        assert "two or more %" in text and IS_READ in text and NOT_KNOWN in text, text


def test_G18_3_P421_what_is_started_and_what_is_refused_has_not_changed_by_one_sign(monkeypatch):
    """The rule of P290, written here by itself: letters and digits of any language, and these signs, and no other."""
    monkeypatch.setattr(leave, "WINDOWS", True)
    passes, faults, started = set(" \\:/._-~'%"), [], []
    for n in [*range(0x3100), *range(0xfb00, 0xfffe), 0x1f600, 0x1f468, 0x20000, 0xe0100]:
        sign = chr(n)
        refused = not (sign.isalnum() or sign in passes)
        if leave.cmd_reads(exe(sign), ARGS) != (sign if refused else ""):
            faults.append(f"U+{n:04X}")
    for sign in READ + RAN + NOTHING_SEEN + ["", " ", "%", "\u00e9"]:
        got, why = leave.start_claude(exe(sign, ".bat"), ARGS, lambda argv, **how: started.append(argv) or "ran")
        if (got, bool(why)) != (("ran", False) if sign in ("", " ", "%", "\u00e9") else (None, True)):
            faults.append(f"start_claude {sign!r}: {got} {why}")
    assert not faults and len(started) == 4, (faults[:20], started)


@pytest.mark.skipif(os.name != "nt", reason="Command Prompt itself: what it does with each sign")
@pytest.mark.parametrize("sign", [s for s in READ + RAN], ids=lambda s: f"U+{ord(s):04X}")
def test_G18_3_P421_on_windows_command_prompt_does_with_each_sign_what_the_words_say(tmp_path, sign):
    import subprocess
    folder = tmp_path / f"a{sign}b"
    folder.mkdir()
    program = folder / "claude.cmd"
    program.write_bytes(b'@echo off\r\n>"%~dp0ran.txt" echo RAN %*\r\n')
    try:
        subprocess.run([str(program), "x"], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except OSError:                                           # not started at all: not run whole either
        pass
    ran = (folder / "ran.txt").exists()
    signs = leave.cmd_reads(str(program))
    assert ran == (sign in RAN) and (IS_READ in leave.not_run_text(str(program), signs)) == (not ran), (sign, ran)
