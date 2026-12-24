"""P254 (G21): a line handed to a person to type is printed whole where the home's path holds spaces, as it does for an
account named after a first and a last name. The printer wraps other long lines at their spaces (P420 is about a path
in such a line), so a space inside the path is where a typed line would break first. The CLI has two printers: a stop's
wraps by words (P339), a view's cuts with the mark (G6.8). Both are asked."""
import io

import pytest

import test_g21_p254_a_line_handed_to_type_is_printed_whole as P254
from pitboard import cli, leave as L
from test_g21_p200_every_line_handed_to_type_is_one_form import _nt

long_home = P254.long_home
SPACED = " ".join(["Jane Q Doe"] * 7) + " pb home"             # over the width by itself, a space every few letters


@pytest.fixture
def spaced_home(monkeypatch, request):
    monkeypatch.setattr(P254, "LONG", SPACED)
    return request.getfixturevalue("long_home")


def test_G21_P254_every_line_the_commands_hand_to_type_is_whole_where_the_homes_path_holds_spaces(spaced_home, capsys):
    """Setup, then each command. Which of them name the home in a line to type differs by system; setup's way back
    does on each."""
    broken, typed = [], {}
    for command in ["setup"] + sorted(set(P254.COMMANDS) - {"setup"}):
        cli.main(P254.COMMANDS[command])
        out = capsys.readouterr()
        lines = [ln.strip() for ln in (out.out + out.err).split("\n")]
        typed[command] = sorted(s for s in L.KEPT if SPACED in s)
        broken += [f"{command}: {s}" for s in typed[command] if s not in lines]
    assert typed["setup"] and min(map(len, typed["setup"])) > cli.WIDTH, (typed, "the world is not there")
    assert not broken, "\n".join(broken)


@pytest.mark.parametrize("builder, where", [(b, w) for b in sorted(P254.BUILDERS) for w in ("on windows", "here")
                                            if (b, w) != ("copy_line", "on windows")])       # P162: not a Windows line
def test_G21_P254_every_builders_line_is_whole_where_the_homes_path_holds_spaces(spaced_home, monkeypatch, builder, where):
    if where == "on windows":
        with _nt(monkeypatch):
            step = P254.BUILDERS[builder](spaced_home)
    else:
        step = P254.BUILDERS[builder](spaced_home)
    assert SPACED in str(step), step
    faults = []
    for whole in (True, False):
        said, buf = cli.Out("Run this at your own terminal:\n" + L.indented(step, "  ")), io.StringIO()
        said.whole = whole
        cli._emit(said, False, 0, buf, buf)
        faults += [f"{'a stop' if whole else 'a view'}: {f}" for f in P254.faults_of(buf.getvalue(), step, "  ")]
    assert not faults, "\n".join(faults)
