"""P130 (#226, G10.5): setup never drops the person's own status line in silence. Where it writes the wrapper anew and
cannot take the person's command from the old one, it takes it from its own record; where it has neither, the plan
and the apply say that their own status line is not shown, and how to get it back, before the write.

Seen 2026-11-25 in made homes with the 0.1.3 release head, and again 2026-12-20 on the released 0.1.5 and on 0.1.6's
release head, on Linux: with an empty wrapper, setup's plan line said "replace (backup kept)", the new wrapper held no
command of the person's, and neither the plan nor the apply said so; setup's record still held the settings file as
it was before setup, with the person's command in it.

The homes are P128's: set up over the person's own status line ("echo mine"), then the wrapper damaged each way. A
wrapper that cannot be opened is P129's (setup names a file of its own that it cannot read). On Windows the wrapper is
statusline.py (leave.wrapper_name)."""
import io
import json

import pytest

from conftest import native
from pitboard import cli, leave
from test_g18_1_p128_status_line_not_put_back import COMMAND_LINE, damage, text_of, world

WAYS = ["not there", "empty", "Pit Board's own, without the line for the command", "the person's own file",
        "the line for the command cut", "written anew, the command not known"]
NOT_SHOWN = "your own status line, if you had one before Pit Board, is not shown after this"
BACK = ("put your command back as statusLine.command in {}, then run setup again"
        .format(native("~/.claude/settings.json")))


def setup(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["setup", "--minimal", *argv], stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def recorded(pb):
    """The person's command as the new wrapper holds it: the text, "" for none, None for not known."""
    for ln in text_of(pb / leave.wrapper_name()).splitlines():
        if ln.startswith(COMMAND_LINE):
            return json.loads(ln[len(COMMAND_LINE):])
    return "the line is not there"


@pytest.mark.parametrize("record", ["whole", "gone"])
@pytest.mark.parametrize("how", WAYS)
def test_G10_5_P130_setup_never_drops_the_persons_status_line_in_silence(tmp_path, monkeypatch, how, record):
    """With setup's record whole, the new wrapper takes the person's command from it, and nothing says it is lost.
    With the record gone too, the plan and the apply say that their own status line is not shown, and how to get it
    back; the new wrapper holds the line for a command not known (P128), and the step, taken as said, brings it back."""
    home, pb = world(tmp_path, monkeypatch, record=record)
    damage(pb, how)
    faults = []
    for argv in ((), ("--apply",)):
        code, said = setup(*argv)
        flat = " ".join(said.split())
        if code != 0:
            faults.append(f"setup {' '.join(argv) or '(the plan)'}: exit {code}\n{said}")
        elif record == "whole" and NOT_SHOWN in flat:
            faults.append(f"setup {' '.join(argv) or '(the plan)'} says not shown, with the record whole:\n{said}")
        elif record == "gone" and (NOT_SHOWN not in flat or BACK not in flat):
            faults.append(f"setup {' '.join(argv) or '(the plan)'}: not said that their own status line is not shown "
                          f"and how to get it back:\n{said}")
    got = recorded(pb)
    if record == "whole":
        faults += [] if got == "echo mine" else [f"the new wrapper holds {got!r}, not the person's own command"]
        assert not faults, "\n".join(faults)
        return
    faults += [] if got is None else [f"the new wrapper holds {got!r}, not the line for a command not known"]
    settings = json.loads((home / ".claude" / "settings.json").read_text())   # the step, taken as said
    settings["statusLine"]["command"] = "echo mine"
    (home / ".claude" / "settings.json").write_text(json.dumps(settings))
    code, said = setup("--apply")
    faults += [] if code == 0 and recorded(pb) == "echo mine" else [f"the step taken: exit {code}, wrapper holds "
                                                                       f"{recorded(pb)!r}\n{said}"]
    assert not faults, "\n".join(faults)
