"""P97 (G10.5): the person's own status line command is kept whole by the wrapper setup writes on this system, whatever
characters it holds, and uninstall puts it back; where setup's record is gone the wrapper alone gives it back.

P97's own test runs the sh wrapper, so it never ran on Windows, where setup writes statusline.py: a Python file that
holds the command twice, as JSON (the line uninstall reads, and the word its last line runs)."""
import ast
import io
import json
import os
import shutil

import pytest

from pitboard import cli, leave as L, setup as S
from test_g18_1_p128_status_line_not_put_back import run, settings, text_of, world

OWN = {
    "quotes of both kinds": "printf '%s' \"it's\"; printf ' $HOME'",
    "a Windows path in quotes": '"C:\\Program Files\\my tool\\line.exe" --name "C:\\new\\table\\"',
    "percent, caret, ampersand": "echo %USERNAME% ^& echo 100%% & echo done | more",
    "PowerShell's": "& { $x = `\"a`\"; Write-Host \"$x ${env:USERNAME}\" }",
    "two lines": "echo L1\necho L2",
    "a carriage return": "echo one\r\necho two",
    "Pit Board's own mark": "echo '\n# pitboard-original-command: \"echo not mine\"\n'",
    "what ends a Python text": "echo ''' \"\"\" \\ {0} %s \\N{BULLET} \\u0041",
    "letters outside ASCII": "echo caf\u00e9 \u2026 \U0001f600 \u2028 end",
}


def wrapped(pb):
    """The command the wrapper runs, read out of the Python file as Python reads it (Windows' form only)."""
    call = ast.parse(S.windows_wrapper_text(S.original_from_wrapper(str(pb / L.wrapper_name())), str(pb))).body[-1]
    args = call.body[0].value.args[0].args
    return [utf16(ast.literal_eval(a)) for a in args]


def utf16(text):
    """As Windows is handed it: JSON writes a letter past U+FFFF as two halves, which are that letter in UTF-16."""
    return text.encode("utf-16-le", "surrogatepass")


@pytest.mark.parametrize("record", ["whole", "gone"])
@pytest.mark.parametrize("which", list(OWN))
def test_G10_5_P97_the_persons_command_is_kept_whole_and_put_back(tmp_path, monkeypatch, which, record):
    own = OWN[which]
    home, pb = world(tmp_path, monkeypatch, "whole")
    shutil.rmtree(pb)                                         # as before any setup, with a command of its own
    st = home / ".claude" / "settings.json"
    mine = json.dumps({"statusLine": {"type": "command", "command": own}, "model": "kept"}, indent=4) + "\n"
    st.write_bytes(mine.encode("utf-8"))
    for n in (1, 2):                                          # and setup once more over its own wrapper
        out, err = io.StringIO(), io.StringIO()
        assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
        assert L.wrapper_read(str(pb / L.wrapper_name())) == ("command", own), f"setup, run {n}"
        assert text_of(pb / L.wrapper_name()) == S.wrapper_text(own, str(pb))
        assert settings(home)["statusLine"]["command"] != own
    assert wrapped(pb) == [utf16(str(pb)), utf16(own)]
    if record == "gone":
        os.remove(pb / L.SETUP_RECORD)
    code, said, _ = run("--apply")
    assert code == 0 and settings(home) == json.loads(mine), said
    if record == "whole":
        assert st.read_bytes() == mine.encode("utf-8"), said
