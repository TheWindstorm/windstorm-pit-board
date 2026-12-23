"""P231 (G10.4, issue 350, due 0.1.6), the Windows wrapper (statusline.py, pitboard/winline.py): where Pit Board's
part cannot be shown (past the cap, its run failed, or it could not be started), the wrapper prints NOT_READ in its
place, joined exactly as a segment is; a part that read and found nothing open prints nothing; the mark is never kept.

Run in each shell Claude Code may run the setting in (Git Bash and Windows PowerShell on Windows; bash elsewhere, where
the wrapper's own code is the same). The sh wrapper's cases: test_g10_4_p231_a_part_not_shown_is_marked.py."""
import io
import sys
import time

import pytest

from pitboard import setup as S, winline as W
from test_g10_5_p191_the_status_line_on_windows import (OWN_BASH, SHELLS, SID, installed, redraw, run,  # noqa: F401
                                                        sample, world)

PARTS = {                                               # a planted Pit Board part, as the launcher the wrapper starts
    "a segment": "import sys; sys.stdin.buffer.read(); sys.stdout.write('SEG')",
    "nothing open": "import sys\nmain = sys.stdin.buffer.read\nsys.exit(main() and 0)",      # whole to its last line (P360)
    "past the cap": "import time; time.sleep(30)",
    "a failed run": "import sys; sys.stdout.write('HALF'); sys.exit(1)",
}


def plant(installed, part):
    launch = installed["pb"] / "pitboard" / "launch.py"
    if part is None:
        launch.unlink()                                 # not there: Python starts and cannot run it
    else:
        launch.write_text(part + "\n")


def kept(installed):
    return (installed["pb"] / "state" / f"{SID}.seg").exists()


@pytest.fixture
def asks(installed):
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    return installed


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
@pytest.mark.parametrize("fault", ["past the cap", "a failed run", "not there"])
def test_G10_4_P231_on_windows_a_part_past_the_cap_failed_or_not_there_shows_the_mark_where_a_segment_stands(
        asks, kind, shell, fault):
    """One try on purpose: the planted part is the cut or the failure, and the mark is what this test reads. The same
    redraw with a part that prints SEG, with SEG put back by the mark, is what is printed: the same join, byte for
    byte, in each shell."""
    plant(asks, PARTS["a segment"])
    code, seg, err = redraw(asks, shell, sample(), OWN_BASH)
    assert code == 0 and seg == "SEG · mine", (seg, err)
    plant(asks, PARTS.get(fault))
    t = time.monotonic()
    code, out, err = redraw(asks, shell, sample(), OWN_BASH)
    assert (code, out) == (0, seg.replace("SEG", S.NOT_READ)), (out, err)
    took = time.monotonic() - t
    assert not kept(asks) and took < 15, took
    assert took >= S.STATUS_CAP_SECONDS or fault != "past the cap", took     # the cut was the cap's


@pytest.mark.skipif(not OWN_BASH, reason="the own lines here are sh text, run by Git Bash as Claude Code runs them")
@pytest.mark.parametrize("own", ["", "echo mine", "printf 'L1\\nL2\\n'"], ids=["no own line", "one line", "two lines"])
def test_G10_4_P231_on_windows_the_mark_stands_where_a_segment_stands_beside_each_own_line(asks, own):
    def line(part):
        plant(asks, PARTS[part])
        out = io.BytesIO()
        assert W.main(str(asks["pb"]), own, stdin=io.BytesIO(sample()), stdout=out, bash=OWN_BASH,
                      python=sys.executable) == 0
        return out.getvalue()
    seg = line("a segment")
    assert b"SEG" in seg, seg
    assert line("a failed run") == seg.replace(b"SEG", S.NOT_READ.encode("ascii"))


def test_G10_4_P231_on_windows_a_python_that_cannot_be_started_shows_the_mark(asks, tmp_path):
    """The cap's own answer for a run that could not start (127): the mark, never nothing."""
    plant(asks, PARTS["a segment"])
    out = io.BytesIO()
    assert W.main(str(asks["pb"]), "", stdin=io.BytesIO(sample()), stdout=out, bash=OWN_BASH or "",
                  python=str(tmp_path / "no-such-python" / "python.exe")) == 0
    assert out.getvalue() == S.NOT_READ.encode("ascii") and not kept(asks)
    assert W.capped([str(tmp_path / "no-such-python" / "python.exe")], b"")[0] == 127


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_4_P231_on_windows_the_mark_is_never_kept_two_redraws_of_a_failing_part_show_it_both_times(asks, kind,
                                                                                                       shell):
    plant(asks, PARTS["a failed run"])
    for n in (1, 2):
        code, out, err = redraw(asks, shell, sample(), OWN_BASH)
        assert (code, out) == (0, S.NOT_READ + " · mine"), (n, out, err)
        assert not kept(asks), n


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_4_P231_on_windows_a_part_that_found_nothing_prints_nothing_and_a_failed_one_the_mark(asks, kind, shell):
    plant(asks, PARTS["nothing open"])
    empty = redraw(asks, shell, sample(), OWN_BASH)[1]
    plant(asks, PARTS["a failed run"])
    failed = redraw(asks, shell, sample(), OWN_BASH)[1]
    assert (empty, failed) == ("mine", S.NOT_READ + " · mine")


def test_G10_4_P231_both_wrappers_say_one_mark():
    """Setup's mark is winline's, and the Windows wrapper's own text (statusline.py, written whole) holds it, so the
    two wrappers can never say it in two ways."""
    assert S.NOT_READ is W.NOT_READ
    assert f"NOT_READ = {S.NOT_READ!r}".replace("'", '"') in S.windows_wrapper_text("echo mine", "/h")
    assert f"|| pb='{S.NOT_READ}'" in S.sh_wrapper_text("echo mine", "/h")
